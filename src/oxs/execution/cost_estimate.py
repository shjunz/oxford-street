"""
cost_estimate.py - execution_estimate_costs: cost of each planned order
before it is sent.
"""

# The commission and slippage come from the strategy's config.yaml costs; no
# number is set here. rebalance writes the estimate into the run record.

# %%
# Imports
import pandas as pd

# %%
# Constants

# Columns of the estimate
COST_COLUMNS = ["client_order_id", "notional", "commission", "slippage", "cost", "cost_bps"]

# %%
# Cost Estimate

# Estimated cost per order
def execution_estimate_costs(orders, prices, min_ticks, commission_per_contract, slippage_ticks):
    """
    Estimated cost of each order:

        commission  contracts x commission_per_contract
        slippage    contracts x slippage_ticks x min_tick x multiplier
        cost        commission + slippage

    Parameters
    ----------
    orders : list of OrderIntent
        Planned orders.
    prices : dict of str to float
        Latest price per instrument_id.
    min_ticks : dict of str to float
        Minimum price increment per instrument_id (gold instrument.min_tick).
    commission_per_contract : float
        Commission and fees of one contract, one side, in USD.
    slippage_ticks : float
        Minimum price increments lost per contract.

    Returns
    -------
    costs : pd.DataFrame
        One row per order, in USD; cost_bps is the cost over the notional.

    Raises
    ------
    ValueError
        If an assumption is negative, or an order's contract has no positive
        price or tick.

    Examples
    --------
    >>> from oxs.broker_interface import OrderIntent
    >>> orders = [OrderIntent("2", "MESH7", "buy", 4, "demo-2026-12-11T1445-MESH7-open", 0.6, "open", 5.0)]
    >>> costs = execution_estimate_costs(orders, {"2": 7000.0}, {"2": 0.25}, 0.62, 1)
    >>> costs[["notional", "commission", "slippage", "cost"]].iloc[0].tolist()
    [140000.0, 2.48, 5.0, 7.48]
    """

    if commission_per_contract < 0 or slippage_ticks < 0:
        raise ValueError("commission_per_contract and slippage_ticks must be >= 0")

    rows = []
    for o in orders:
        price, tick = prices.get(o.instrument_id), min_ticks.get(o.instrument_id)
        if not price or not price > 0 or not tick or not tick > 0:
            raise ValueError(f"{o.symbol}: no price or min tick to estimate the cost")
        notional = o.qty * price * o.multiplier
        commission = o.qty * commission_per_contract
        slippage = o.qty * slippage_ticks * tick * o.multiplier
        cost = commission + slippage
        rows.append([o.client_order_id, notional, commission, slippage, cost, cost / notional * 1e4])

    return pd.DataFrame(rows, columns=COST_COLUMNS)
