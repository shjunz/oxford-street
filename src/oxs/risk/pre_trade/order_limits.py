'''
order_limits.py - risk_orders (pre-trade, after oxs.execution plans the orders): planned orders within config.yaml paper.limits
(number of orders, notional of each order = contracts * price * multiplier, one-way turnover).
'''

# %%
# Checks

# Orders check
def risk_orders(orders, prices, turnover, limits):
    """
    Check the planned orders against the config.yaml paper.limits.

    Parameters
    ----------
    orders : list of OrderIntent
        Planned orders.
    prices : dict of str to float
        Latest price per instrument_id. An order without a positive price
        fails: its size cannot be checked.
    turnover : float
        One-way turnover of the orders, as a fraction of capital.
    limits : dict
        config.yaml paper.limits: max_orders, max_order_notional, max_turnover.

    Returns
    -------
    failures : list of str
        Empty if all limits hold.

    Examples
    --------
    >>> from oxs.broker_interface import OrderIntent
    >>> orders = [OrderIntent("1", "MGCG7", "sell", 2, "demo-2026-12-14T1445-MGCG7-close", 0.0, "close", 10.0),
    ...           OrderIntent("2", "MESH7", "buy", 5, "demo-2026-12-14T1445-MESH7-open", 0.6, "open", 5.0)]
    >>> prices = {"1": 3750.0, "2": 7050.0}
    >>> limits = {"max_orders": 1, "max_order_notional": 120_000, "max_turnover": 0.5}
    >>> risk_orders(orders, prices, turnover=0.26, limits=limits)
    ['2 orders > max_orders 1', 'MESH7 order 176,250 > max_order_notional 120000']
    >>> risk_orders(orders[:1], prices, turnover=0.01, limits=limits)
    []
    >>> risk_orders(orders[:1], {}, turnover=0.0, limits=limits)
    ['MGCG7 order: no price, its size cannot be checked']
    """

    failures = []

    # Number of orders
    if len(orders) > limits["max_orders"]:
        failures.append(f"{len(orders)} orders > max_orders {limits['max_orders']}")

    # Size of each order
    for o in orders:
        price = prices.get(o.instrument_id)
        if price is None or not price > 0:
            failures.append(f"{o.symbol} order: no price, its size cannot be checked")
            continue
        notional = o.qty * price * o.multiplier
        if notional > limits["max_order_notional"]:
            failures.append(f"{o.symbol} order {notional:,.0f} > max_order_notional {limits['max_order_notional']}")

    # Total traded value
    if turnover > limits["max_turnover"]:
        failures.append(f"turnover {turnover:.2f} > max_turnover {limits['max_turnover']}")

    return failures
