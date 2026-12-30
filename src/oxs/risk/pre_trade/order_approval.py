'''
order_approval.py - risk_approve_orders (pre-trade, the last check before the
orders are sent): runs risk_orders and risk_margin on the planned orders and
wraps them in CheckedOrders only if nothing failed. The only place that
creates CheckedOrders, and oxs.execution sends nothing else, so no order can
be sent without these checks.
'''

# %%
# Imports
from oxs.broker_interface import CheckedOrders
from oxs.risk.pre_trade.margin_limits import risk_margin
from oxs.risk.pre_trade.order_limits import risk_orders

# %%
# Checks

# Approval of the planned orders
def risk_approve_orders(orders, order_type, prices, turnover, impact, capital, limits, earlier=()):
    """
    Check the planned orders and their margin, and approve them if these
    checks and every earlier one passed.

    Parameters
    ----------
    orders : list of OrderIntent
        Planned orders.
    order_type : {"market", "moc", "limit"}
        Order type `impact` was priced with; the orders are sent as this type.
    prices : dict of str to float
        Latest price per instrument_id.
    turnover : float
        One-way turnover of the orders, as a fraction of capital.
    impact : MarginImpact or None
        Output of broker.margin. None only if there are no orders.
    capital : float
        Capital the orders are sized on, in USD.
    limits : dict
        config.yaml paper.limits.
    earlier : iterable of str
        Failures of the checks before this one.

    Returns
    -------
    checked : CheckedOrders or None
        The approved orders. None if any check failed.
    failures : list of str
        Failures of the checks made here, without the earlier ones.

    Examples
    --------
    >>> from oxs.broker_interface import MarginImpact, OrderIntent
    >>> orders = [OrderIntent("2", "MESH7", "buy", 5, "demo-2026-12-14T1445-MESH7-open", 0.6, "open", 5.0)]
    >>> limits = {"max_orders": 5, "max_order_notional": 200_000, "max_turnover": 1.0, "max_margin": 0.3}
    >>> impact = MarginImpact(0.0, 14_800.0, 1_000_000.0)
    >>> checked, failures = risk_approve_orders(orders, "market", {"2": 7050.0}, 0.6, impact, 300_000, limits)
    >>> len(checked.orders), checked.order_type, failures
    (1, 'market', [])
    >>> risk_approve_orders(orders, "market", {"2": 7050.0}, 0.6, None, 300_000, limits)
    (None, ['no what-if margin for the orders'])
    >>> risk_approve_orders(orders, "market", {"2": 7050.0}, 0.6, impact, 300_000, limits, ["market data is stale"])
    (None, [])
    """

    failures = risk_orders(orders, prices, turnover, limits)

    # Margin of the orders; without orders there is nothing to price
    if impact is not None:
        failures += risk_margin(impact, capital, limits)
    elif orders:
        failures.append("no what-if margin for the orders")

    # Approve only if every check passed, the earlier ones too
    if failures or list(earlier):
        return None, failures

    return CheckedOrders(tuple(orders), order_type), failures
