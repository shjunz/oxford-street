'''
margin_limits.py - risk_margin (pre-trade, after oxs.execution plans the
orders): the initial margin the account would need after the orders, from
the broker's what-if orders, within config.yaml paper.limits.max_margin and
the account's equity.
'''

# %%
# Checks

# Margin check
def risk_margin(impact, capital, limits):
    """
    Check the initial margin after the planned orders. Any order the broker
    refused to price (e.g. an order type the exchange does not take) is a
    failure too.

    Parameters
    ----------
    impact : MarginImpact
        Output of broker.margin.
    capital : float
        config.yaml paper.capital in USD.
    limits : dict
        config.yaml paper.limits: max_margin, initial margin / capital.

    Returns
    -------
    failures : list of str
        Empty if the margin holds.

    Examples
    --------
    >>> from oxs.broker_interface import MarginImpact
    >>> ok = MarginImpact(init_before=0.0, init_change=14_800.0, equity_with_loan=1_000_000.0)
    >>> risk_margin(ok, 300_000, {"max_margin": 0.3})
    []
    >>> high = MarginImpact(20_000.0, 80_000.0, 90_000.0,
    ...                     ("MESH7: IBKR what-if refused the moc order: 387 Unsupported order type",))
    >>> for f in risk_margin(high, 300_000, {"max_margin": 0.3}):
    ...     print(f)
    MESH7: IBKR what-if refused the moc order: 387 Unsupported order type
    initial margin after orders 100,000 > max_margin 0.3 * capital = 90,000
    initial margin after orders 100,000 > equity with loan 90,000
    """

    failures = list(impact.errors)
    after = impact.init_before + impact.init_change
    cap = float(limits["max_margin"]) * capital
    if after > cap:
        failures.append(f"initial margin after orders {after:,.0f} > max_margin {limits['max_margin']} "
                        f"* capital = {cap:,.0f}")
    if after > impact.equity_with_loan:
        failures.append(f"initial margin after orders {after:,.0f} > equity with loan {impact.equity_with_loan:,.0f}")

    return failures
