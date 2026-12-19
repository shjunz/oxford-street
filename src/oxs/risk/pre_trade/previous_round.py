"""
previous_round.py - Reconcile the strategy's previous round of orders before
a new one: latest status, cancel what is still open, then check the result.

risk_previous_round         ⑯ / ㉕.1-㉕.3: status of the earlier orders, cancel the open ones
risk_previous_round_check   ⑱: no open order left after the cancel (the unfilled ratio is only recorded)
"""

# %%
# Imports
from oxs.live.brokers.base import is_strategy_order, order_round

# %%
# Constants

# Order statuses that can still fill (as in OrderRecord.status)
OPEN_STATUSES = ("pending_new", "accepted", "new", "partially_filled", "pending_cancel",
                 "accepted_for_bidding", "pending_replace", "held")

# %%
# Previous Round

# Rebalance round of one of the strategy's orders
def _round(client_order_id, strategy):
    """
    Rebalance round (execution session and slot) of an order of the strategy.

    Parameters
    ----------
    client_order_id : str
        {strategy}-{exec_session}T{HHMM}-{symbol}-{reason}.
    strategy : str
        Strategy name.

    Returns
    -------
    round : str or None
        YYYY-MM-DDTHHMM (YYYY-MM-DD for ids from before slots); None for an
        order of another strategy (one named e.g. "demo-x" included) or an
        id without a round.

    Examples
    --------
    >>> _round("demo-2026-12-14T0900-MESH7-adjust", "demo")
    '2026-12-14T0900'
    >>> _round("flatten-2026-12-14-MESH7", "demo") is None
    True
    >>> _round("demo-x-2026-12-14T0900-MESH7-adjust", "demo") is None
    True
    """

    key = order_round(client_order_id) if is_strategy_order(client_order_id, strategy) else None

    return key

# Reconcile the previous round
def risk_previous_round(broker, strategy, before, since, cancel):
    """
    Get the latest status of the strategy's orders from rounds before this
    one (⑯.1), earlier slots of the same session included, cancel the ones
    still open (⑯.2) and get their status again. The IBKR adapter writes every status it reads into
    records/ibkr-orders.json (⑯.3).

    Parameters
    ----------
    broker : Broker
        The strategy's broker.
    strategy : str
        Strategy name, the client_order_id prefix before "-".
    before : str or date
        This run's round, {exec_session}T{HHMM}; its own orders are left
        alone. A date leaves alone every order of that session and later.
    since : datetime
        Only orders submitted after this time.
    cancel : bool
        True to send the cancels; False only reports the open orders (dry run).

    Returns
    -------
    result : dict
        round : str or None
            The latest earlier round, {exec_session}T{HHMM}; None if none.
        orders : int
            Orders in that round.
        unfilled_ratio : float
            Unfilled contracts / ordered contracts in that round, 0.0 if none.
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
    >>> rows = {"demo-2026-12-11T1445-MESZ6-adjust": ("filled", 10.0),
    ...         "demo-2026-12-14T0900-MESH7-roll": ("filled", 10.0),
    ...         "demo-2026-12-14T0900-MGCG7-open": ("partially_filled", 4.0),
    ...         "demo-2026-12-14T1445-MESH7-adjust": ("accepted", 0.0)}
    >>> def orders(prefix, since):
    ...     return [OrderRecord(cid, cid.split("-")[4], "buy", 10.0, filled, None, status, None)
    ...             for cid, (status, filled) in rows.items()]
    >>> def cancel_orders(ids):
    ...     for cid in ids:
    ...         rows[cid] = ("canceled", rows[cid][1])
    ...     return ids
    >>> broker = Broker(orders_with_prefix=orders, cancel_orders=cancel_orders)
    >>> result = risk_previous_round(broker, "demo", "2026-12-14T1445", datetime(2026, 12, 1), cancel=True)
    >>> result["round"], result["orders"], result["unfilled_ratio"], result["cancelled"], result["open"]
    ('2026-12-14T0900', 2, 0.3, ['demo-2026-12-14T0900-MGCG7-open'], [])

    A dry run only reports the open order:

    >>> rows["demo-2026-12-14T0900-MGCG7-open"] = ("partially_filled", 4.0)
    >>> risk_previous_round(broker, "demo", "2026-12-14T1445", datetime(2026, 12, 1), cancel=False)["open"]
    ['demo-2026-12-14T0900-MGCG7-open']
    """

    prefix = f"{strategy}-"
    before = before if isinstance(before, str) else before.isoformat()

    # Earlier orders of this strategy and their latest status
    def earlier():
        return [o for o in broker.orders_with_prefix(prefix, since)
                if (r := _round(o.client_order_id, strategy)) is not None and r < before]

    orders = earlier()

    # Cancel the earlier orders that can still fill, then read them again
    to_cancel = [o.client_order_id for o in orders if o.status in OPEN_STATUSES]
    cancelled = []
    if cancel and to_cancel:
        cancelled = broker.cancel_orders(to_cancel)
        orders = earlier()
    still_open = [o.client_order_id for o in orders if o.status in OPEN_STATUSES]

    # Unfilled part of the latest earlier round
    rounds = [_round(o.client_order_id, strategy) for o in orders]
    last = max(rounds) if rounds else None
    in_round = [o for o, r in zip(orders, rounds) if r == last]
    ordered = sum(o.qty for o in in_round)
    unfilled = sum(max(o.qty - o.filled_qty, 0.0) for o in in_round)

    result = {
        "round": last,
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
