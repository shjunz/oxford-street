"""
previous_round.py - Reconcile the strategy's previous round of orders before
a new one: latest status, cancel what is still open, then check the result.

risk_previous_round         ⑯ / ㉖.1-㉖.3: status of the earlier orders, cancel the open ones
risk_previous_round_check   ⑱: no open order left after the cancel (the unfilled ratio is only recorded)
"""

# %%
# Imports
from datetime import date

# %%
# Constants

# Order statuses that can still fill (Alpaca's vocabulary, as in OrderRecord)
OPEN_STATUSES = ("pending_new", "accepted", "new", "partially_filled", "pending_cancel",
                 "accepted_for_bidding", "pending_replace", "held")

# %%
# Previous Round

# Execution session in a client_order_id
def _exec_session(client_order_id, prefix):
    """
    Execution session written in a client_order_id after the strategy prefix.

    Parameters
    ----------
    client_order_id : str
        {strategy}-{exec_session}-{symbol}-{reason}.
    prefix : str
        {strategy}-.

    Returns
    -------
    session : date or None
        None if the id has no session date after the prefix.

    Examples
    --------
    >>> _exec_session("demo-2024-12-30-SPY-adjust", "demo-")
    datetime.date(2024, 12, 30)
    >>> _exec_session("flatten-2024-12-30-SPY", "demo-") is None
    True
    """

    if not client_order_id.startswith(prefix):
        return None
    try:
        session = date.fromisoformat(client_order_id[len(prefix):len(prefix) + 10])
    except ValueError:
        session = None

    return session

# Reconcile the previous round
def risk_previous_round(broker, strategy, exec_session, since, cancel):
    """
    Get the latest status of the strategy's orders from sessions before
    `exec_session` (⑯.1), cancel the ones still open (⑯.2) and get their
    status again. The IBKR adapter writes every status it reads into
    records/ibkr-orders.json (⑯.3).

    Parameters
    ----------
    broker : Broker
        The strategy's broker.
    strategy : str
        Strategy name, the client_order_id prefix before "-".
    exec_session : date
        This run's execution session; its own orders are left alone.
    since : datetime
        Only orders submitted after this time.
    cancel : bool
        True to send the cancels; False only reports the open orders (dry run).

    Returns
    -------
    result : dict
        round : str or None
            Execution session of the latest earlier round, None if none.
        orders : int
            Orders in that round.
        unfilled_ratio : float
            Unfilled shares / ordered shares in that round, 0.0 if none.
        cancelled : list of str
            client_order_id of each order a cancel was sent for.
        open : list of str
            client_order_id of each earlier order still open at the end.
        cancel : bool
            The `cancel` argument.

    Examples
    --------
    >>> from datetime import datetime
    >>> from types import SimpleNamespace as Broker
    >>> from oxs.live.brokers import OrderRecord
    >>> rows = {"demo-2024-12-27-SPY-adjust": ("filled", 10.0),
    ...         "demo-2024-12-30-SPY-adjust": ("filled", 10.0),
    ...         "demo-2024-12-30-QQQ-open": ("partially_filled", 4.0),
    ...         "demo-2024-12-31-SPY-adjust": ("accepted", 0.0)}
    >>> def orders(prefix, since):
    ...     return [OrderRecord(cid, cid.split("-")[4], "buy", 10.0, filled, None, status, None)
    ...             for cid, (status, filled) in rows.items()]
    >>> def cancel_orders(ids):
    ...     for cid in ids:
    ...         rows[cid] = ("canceled", rows[cid][1])
    ...     return ids
    >>> broker = Broker(orders_with_prefix=orders, cancel_orders=cancel_orders)
    >>> result = risk_previous_round(broker, "demo", date(2024, 12, 31), datetime(2024, 12, 1), cancel=True)
    >>> result["round"], result["orders"], result["unfilled_ratio"], result["cancelled"], result["open"]
    ('2024-12-30', 2, 0.3, ['demo-2024-12-30-QQQ-open'], [])

    A dry run only reports the open order:

    >>> rows["demo-2024-12-30-QQQ-open"] = ("partially_filled", 4.0)
    >>> risk_previous_round(broker, "demo", date(2024, 12, 31), datetime(2024, 12, 1), cancel=False)["open"]
    ['demo-2024-12-30-QQQ-open']
    """

    prefix = f"{strategy}-"

    # Earlier orders of this strategy and their latest status
    def earlier():
        return [o for o in broker.orders_with_prefix(prefix, since)
                if (s := _exec_session(o.client_order_id, prefix)) is not None and s < exec_session]

    orders = earlier()

    # Cancel the earlier orders that can still fill, then read them again
    to_cancel = [o.client_order_id for o in orders if o.status in OPEN_STATUSES]
    cancelled = []
    if cancel and to_cancel:
        cancelled = broker.cancel_orders(to_cancel)
        orders = earlier()
    still_open = [o.client_order_id for o in orders if o.status in OPEN_STATUSES]

    # Unfilled share of the latest earlier round
    sessions = [_exec_session(o.client_order_id, prefix) for o in orders]
    last = max(sessions) if sessions else None
    in_round = [o for o, s in zip(orders, sessions) if s == last]
    ordered = sum(o.qty for o in in_round)
    unfilled = sum(max(o.qty - o.filled_qty, 0.0) for o in in_round)

    result = {
        "round": last.isoformat() if last else None,
        "orders": len(in_round),
        "unfilled_ratio": round(unfilled / ordered, 4) if ordered else 0.0,
        "cancelled": cancelled,
        "open": still_open,
        "cancel": cancel,
    }

    return result

# Check the reconciliation
def risk_previous_round_check(result):
    """
    Check the previous round: no earlier order still open after the cancel.
    Its unfilled ratio is only recorded, never a failure.

    Parameters
    ----------
    result : dict
        Output of risk_previous_round.

    Returns
    -------
    failures : list of str
        Empty if no earlier order is still open after the cancel.

    Examples
    --------
    >>> ok = {"round": "2024-12-30", "unfilled_ratio": 0.3, "open": [], "cancel": True}
    >>> risk_previous_round_check(ok)
    []
    >>> bad = {"round": "2024-12-30", "unfilled_ratio": 0.3, "open": ["demo-2024-12-30-QQQ-open"], "cancel": True}
    >>> risk_previous_round_check(bad)
    ['previous round: 1 order(s) still open after cancel: demo-2024-12-30-QQQ-open']

    A dry run sends no cancel, so open orders are not a failure:

    >>> risk_previous_round_check({**bad, "cancel": False})
    []
    """

    failures = []
    if result["cancel"] and result["open"]:
        failures.append(f"previous round: {len(result['open'])} order(s) still open after cancel: "
                        + ", ".join(result["open"]))

    return failures
