'''
order_submit.py - Send the planned orders to the broker, as market,
market-on-close or limit orders (config.yaml paper.order_type). CME futures
take no MOC orders; the margin what-if blocks such a run before this step.

execution_submit_gate  reasons orders cannot be sent now (disabled, closed, too late for MOC)
execution_submit       send each order once; skip any already sent for the slot, send a rejected one again;
                       retry temporary errors after checking the order did not arrive

execution_submit takes only CheckedOrders, which oxs.risk creates once every
pre-trade check passed.

The only file in oxs.execution that talks to the broker; it gets the broker
passed in, so it works with any adapter in oxs.live.brokers.
'''

# %%
# Imports
import time

from oxs.broker_interface.base import FAILED_STATUSES, OPEN_STATUSES, CheckedOrders

# %%
# Constants

# Errors worth a retry: the connection dropped or the broker did not answer in time
TEMPORARY_ERRORS = (ConnectionError, TimeoutError)

# %%
# Submit

# May orders be sent now?
def execution_submit_gate(paper, clock):
    """
    Reasons orders cannot be sent now: strategy disabled, market closed, or,
    for market-on-close orders, too close to the MOC cut-off.

    Parameters
    ----------
    paper : dict
        config.yaml paper: enabled, order_type, moc_cutoff_minutes.
    clock : MarketClock
        Market clock.

    Returns
    -------
    gate : list of str
        Empty if orders may be sent.

    Examples
    --------
    >>> from datetime import datetime
    >>> from types import SimpleNamespace as Clock
    >>> from zoneinfo import ZoneInfo
    >>> NY = ZoneInfo("America/New_York")
    >>> open_clock = Clock(timestamp=datetime(2024, 12, 31, 10, 0, tzinfo=NY), is_open=True,
    ...                    next_close=datetime(2024, 12, 31, 16, 0, tzinfo=NY))
    >>> execution_submit_gate({"enabled": True}, open_clock)
    []
    >>> late = Clock(timestamp=datetime(2024, 12, 31, 15, 50, tzinfo=NY), is_open=True,
    ...              next_close=datetime(2024, 12, 31, 16, 0, tzinfo=NY))
    >>> execution_submit_gate({"enabled": False, "order_type": "moc", "moc_cutoff_minutes": 15}, late)
    ['config.yaml paper.enabled is false', 'only 10 min to the close; MOC cut-off buffer is 15 min']

    Market orders have no cut-off:

    >>> execution_submit_gate({"enabled": True, "order_type": "market", "moc_cutoff_minutes": 15}, late)
    []
    """

    gate = []
    if not paper["enabled"]:
        gate.append("config.yaml paper.enabled is false")
    if not clock.is_open:
        gate.append("market is closed")
    # MOC orders only: enough time before the exchange's MOC cut-off
    minutes_left = (clock.next_close - clock.timestamp).total_seconds() / 60
    cutoff = float(paper.get("moc_cutoff_minutes") or 15)
    if paper.get("order_type", "market") == "moc" and clock.is_open and minutes_left < cutoff:
        gate.append(f"only {minutes_left:.0f} min to the close; MOC cut-off buffer is {cutoff:.0f} min")

    return gate

# Whether an order ended without any fill
def _failed(record):
    """
    True if the broker rejected or cancelled the order before any fill, so
    sending it again cannot trade twice.

    Parameters
    ----------
    record : OrderRecord
        Order the broker reports.

    Returns
    -------
    failed : bool
        True if the order can be sent again.

    Examples
    --------
    >>> from types import SimpleNamespace as Order
    >>> _failed(Order(status="rejected", filled_qty=0.0)), _failed(Order(status="canceled", filled_qty=2.0))
    (True, False)
    """

    failed = getattr(record, "status", None) in FAILED_STATUSES and not getattr(record, "filled_qty", 0)

    return failed

# What an earlier run of the slot already sent
def _sent_before(order, existing):
    """
    Status of an order an earlier run of the same slot already covers.

    Parameters
    ----------
    order : OrderIntent
        Order to send.
    existing : list of OrderRecord
        Orders already sent for the slot.

    Returns
    -------
    status : str or None
        "already_present" if the same client_order_id was sent and did not
        fail; "already_present: {client_order_id}" if another order on the
        same contract is still open, e.g. the rest of a partly filled order.
        None if the order can be sent.

    Examples
    --------
    >>> from oxs.broker_interface import OrderIntent, OrderRecord
    >>> sent = OrderRecord("demo-2026-12-14T1445-MESH7-open", "MESH7", "buy", 5.0, 2.0, 7000.0,
    ...                    "partially_filled", None, instrument_id="2")
    >>> rest = OrderIntent("2", "MESH7", "buy", 3, "demo-2026-12-14T1445-MESH7-adjust", 0.6, "adjust", 5.0)
    >>> _sent_before(rest, [sent])
    'already_present: demo-2026-12-14T1445-MESH7-open'
    """

    if any(o.client_order_id == order.client_order_id and not _failed(o) for o in existing):
        return "already_present"
    for o in existing:
        if getattr(o, "instrument_id", None) == order.instrument_id and o.status in OPEN_STATUSES:
            return f"already_present: {o.client_order_id}"

    return None

# Send orders
def execution_submit(broker, checked, prefix, since, retries=0, retry_seconds=0.0):
    """
    Send orders that passed the pre-trade checks, skipping any already sent
    and any on a contract that still has an open order of the same slot. An order
    the broker rejected or cancelled before any fill is sent again. A
    temporary error (connection dropped, timeout) is retried up to `retries`
    times; before each retry the broker is asked again for the order, and an
    order it already has is not sent again.

    Parameters
    ----------
    broker : Broker
        The strategy's broker.
    checked : CheckedOrders
        Orders to send and their order type, from risk_approve_orders.
    prefix : str
        client_order_id prefix of this strategy and slot.
    since : datetime
        Look for already-sent orders after this time.
    retries : int
        config.yaml paper.submit_retries: retries per order after a temporary error.
    retry_seconds : float
        config.yaml paper.submit_retry_seconds: wait before each retry.

    Returns
    -------
    submitted : list of dict
        client_order_id and status of each order.

    Raises
    ------
    TypeError
        If `checked` is not CheckedOrders: the orders skipped the pre-trade checks.

    Examples
    --------
    >>> from datetime import datetime
    >>> from types import SimpleNamespace as Broker
    >>> from oxs.broker_interface import CheckedOrders, OrderIntent
    >>> broker = Broker(
    ...     orders_with_prefix=lambda prefix, since: [
    ...         Broker(client_order_id="demo-2024-12-31-SPY-adjust")],
    ...     submit=lambda order, order_type: "accepted")
    >>> orders = [OrderIntent("1", "SPY", "buy", 10, "demo-2024-12-31-SPY-adjust", 0.5, "adjust"),
    ...           OrderIntent("2", "QQQ", "buy", 125, "demo-2024-12-31-QQQ-adjust", 0.5, "adjust")]
    >>> execution_submit(broker, CheckedOrders(tuple(orders), "market"), "demo-2024-12-31-", datetime(2024, 12, 28))
      demo-2024-12-31-QQQ-adjust: accepted
    [{'client_order_id': 'demo-2024-12-31-SPY-adjust', 'status': 'already_present'}, {'client_order_id': 'demo-2024-12-31-QQQ-adjust', 'status': 'accepted'}]

    A timeout whose order did reach the broker is not sent again:

    >>> sent = []
    >>> def submit(order, order_type):
    ...     sent.append(order.client_order_id)
    ...     raise TimeoutError("no answer")
    >>> def orders_with_prefix(prefix, since):
    ...     return [Broker(client_order_id=c, status="accepted") for c in sent]
    >>> broker = Broker(orders_with_prefix=orders_with_prefix, submit=submit)
    >>> execution_submit(broker, CheckedOrders(tuple(orders[1:]), "market"), "demo-2024-12-31-",
    ...                  datetime(2024, 12, 28), retries=2)
      demo-2024-12-31-QQQ-adjust: accepted
    [{'client_order_id': 'demo-2024-12-31-QQQ-adjust', 'status': 'accepted'}]
    """

    # Only orders the pre-trade checks approved
    if not isinstance(checked, CheckedOrders):
        raise TypeError(f"execution_submit takes CheckedOrders from risk_approve_orders, not {type(checked).__name__}")

    # Orders already sent for this slot by an earlier run
    existing = broker.orders_with_prefix(prefix, since)

    submitted = []
    for o in checked.orders:
        present = _sent_before(o, existing)
        if present:
            submitted.append({"client_order_id": o.client_order_id, "status": present})
            continue
        status = _submit_one(broker, o, prefix, since, checked.order_type, retries, retry_seconds)
        submitted.append({"client_order_id": o.client_order_id, "status": status})
        print(f"  {o.client_order_id}: {status}")

    return submitted

# Send one order with retries
def _submit_one(broker, order, prefix, since, order_type, retries, retry_seconds):
    """
    Send one order; after a temporary error, ask the broker for it and retry
    only if it is not there.

    Parameters
    ----------
    broker : Broker
        The strategy's broker.
    order : OrderIntent
        Order to send.
    prefix : str
        client_order_id prefix of this strategy and session.
    since : datetime
        Look for already-sent orders after this time.
    order_type : {"market", "moc", "limit"}
        config.yaml paper.order_type.
    retries : int
        Retries after a temporary error.
    retry_seconds : float
        Wait before each retry.

    Returns
    -------
    status : str
        Broker status, or "rejected: {reason}".

    Examples
    --------
    >>> from datetime import datetime
    >>> from types import SimpleNamespace as Broker
    >>> from oxs.broker_interface import OrderIntent
    >>> calls = []
    >>> def submit(order, order_type):
    ...     calls.append(1)
    ...     if len(calls) < 2:
    ...         raise ConnectionError("socket closed")
    ...     return "accepted"
    >>> broker = Broker(orders_with_prefix=lambda prefix, since: [], submit=submit)
    >>> order = OrderIntent("1", "SPY", "buy", 10, "demo-2024-12-31-SPY-adjust", 0.5, "adjust")
    >>> _submit_one(broker, order, "demo-2024-12-31-", datetime(2024, 12, 28), "market", 1, 0)
    'accepted'
    >>> calls.clear()
    >>> _submit_one(broker, order, "demo-2024-12-31-", datetime(2024, 12, 28), "market", 0, 0)
    'rejected: socket closed'
    """

    for attempt in range(int(retries) + 1):
        # Before a retry: did the earlier attempt reach the broker after all?
        if attempt:
            time.sleep(float(retry_seconds))
            # Cannot tell whether it arrived: do not risk a second send on this attempt
            try:
                found = [r for r in broker.orders_with_prefix(prefix, since)
                         if r.client_order_id == order.client_order_id and not _failed(r)]
            except TEMPORARY_ERRORS as exc:
                status = f"rejected: {exc}"
                continue
            if found:
                return found[-1].status
        try:
            return broker.submit(order, order_type)
        except TEMPORARY_ERRORS as exc:
            status = f"rejected: {exc}"
        except Exception as exc:   # one rejected order must not stop the others
            return f"rejected: {exc}"

    return status
