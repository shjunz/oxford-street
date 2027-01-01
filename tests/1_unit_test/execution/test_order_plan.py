"""
test_order_plan.py - Unit tests of oxs.execution.order_plan: whole-contract
orders, limit prices on the tick grid and turnover.
"""

# %%
# Imports
from datetime import date

import pytest

from oxs.execution import execution_limit_prices, execution_plan_orders, execution_turnover
from oxs.live.brokers import OrderIntent

# %%
# Constants

# Contract info of MES (two dated contracts) and MGC, as execution_trade_contracts gives it
MESZ6 = {"instrument_id": "1002", "symbol": "MESZ6", "product": "CONTFUT:MES:CME", "multiplier": 5.0,
         "min_tick": 0.25, "last_trade_date": date(2026, 12, 18)}
MESH7 = {**MESZ6, "instrument_id": "1003", "symbol": "MESH7", "last_trade_date": date(2027, 3, 19)}
MGCG7 = {"instrument_id": "1402", "symbol": "MGCG7", "product": "CONTFUT:MGC:COMEX", "multiplier": 10.0,
         "min_tick": 0.1, "last_trade_date": date(2027, 2, 24)}

# Prices of the contracts
PRICES = {"1002": 6000.0, "1003": 6050.0, "1402": 2600.0}

# %%
# Helpers

# Orders as (side, symbol, qty, reason)
def _plan(targets, contracts, positions, held, prices=PRICES, capital=300_000, min_notional=50.0):
    """
    execution_plan_orders of strategy "demo", round 2026-12-14T1445.

    Returns
    -------
    orders : list of tuple
        (side, symbol, qty, reason) per order.
    notes : list of str
        Notes of the plan.
    raw : list of OrderIntent
        The orders.
    """

    orders, notes = execution_plan_orders(targets, contracts, positions, held, prices, capital, min_notional,
                                          "demo", "2026-12-14T1445")

    return [(o.side, o.symbol, o.qty, o.reason) for o in orders], notes, orders

# %%
# Orders

def test_open_rounds_to_whole_contracts():
    """
    contracts = weight * capital / (price * multiplier), rounded: 0.3 *
    300,000 / (6,000 * 5) = 3; 0.3 * 300,000 / (2,600 * 10) = 3.46 -> 3.
    """

    orders, notes, raw = _plan({"CONTFUT:MES:CME": 0.3, "CONTFUT:MGC:COMEX": 0.3},
                               {"CONTFUT:MES:CME": MESZ6, "CONTFUT:MGC:COMEX": MGCG7}, {}, {})
    assert orders == [("buy", "MESZ6", 3, "open"), ("buy", "MGCG7", 3, "open")] and notes == []
    assert raw[0].target_weight == 0.3 and raw[0].multiplier == 5.0 and raw[0].instrument_id == "1002"

def test_adjust_existing_position():
    """
    A held position of the same sign is adjusted by the difference.
    """

    orders, _, _ = _plan({"CONTFUT:MES:CME": 0.5}, {"CONTFUT:MES:CME": MESZ6}, {"1002": 2}, {"1002": MESZ6})
    assert orders == [("buy", "MESZ6", 3, "adjust")]

def test_sign_flip_is_two_legs():
    """
    Going from long 4 to short 3 closes the long, then opens the short.
    """

    orders, _, raw = _plan({"CONTFUT:MES:CME": -0.3}, {"CONTFUT:MES:CME": MESZ6}, {"1002": 4}, {"1002": MESZ6})
    assert orders == [("sell", "MESZ6", 4, "close"), ("sell", "MESZ6", 3, "open")]
    assert [o.client_order_id for o in raw] == ["demo-2026-12-14T1445-MESZ6-close", "demo-2026-12-14T1445-MESZ6-open"]

def test_roll_and_close_reasons():
    """
    An older contract of a member with a target is closed as a roll; a
    member without a target is closed; sells come before buys.
    """

    orders, _, raw = _plan({"CONTFUT:MES:CME": 0.3}, {"CONTFUT:MES:CME": MESH7}, {"1002": 3, "1402": -2},
                           {"1002": MESZ6, "1402": MGCG7})
    assert orders == [("sell", "MESZ6", 3, "roll"), ("buy", "MESH7", 3, "open"), ("buy", "MGCG7", 2, "close")]
    assert [o.target_weight for o in raw] == [0.0, 0.3, 0.0]

def test_small_trades_skipped_but_closes_kept():
    """
    A trade below min_order_notional is skipped with a note; closing a
    position is always sent.
    """

    prices = {"1002": 10.0, "1402": 10.0}
    orders, notes, _ = _plan({"CONTFUT:MES:CME": 0.0006}, {"CONTFUT:MES:CME": MESZ6}, {"1002": 2, "1402": 1},
                             {"1002": MESZ6, "1402": MGCG7}, prices=prices, capital=100_000, min_notional=500.0)
    assert orders == [("sell", "MGCG7", 1, "close")]
    assert notes == ["MESZ6: trade of -1 contracts below min notional, skipped"]

def test_no_price_or_unknown_contract_leaves_position():
    """
    No price, or a held contract unknown to gold, leaves the position as it is.
    """

    orders, notes, _ = _plan({"CONTFUT:MES:CME": 0.3}, {"CONTFUT:MES:CME": MESZ6}, {"1002": 1, "999": 4},
                             {"1002": MESZ6}, prices={"1002": 0.0})
    assert orders == []
    assert notes == ["MESZ6: no price, position left unchanged",
                     "conId 999: not in the gold instrument table, position left unchanged"]

def test_nothing_to_do():
    """
    Positions already at target give no order.
    """

    orders, notes, _ = _plan({"CONTFUT:MES:CME": 0.3}, {"CONTFUT:MES:CME": MESZ6}, {"1002": 3}, {"1002": MESZ6})
    assert orders == [] and notes == []

# %%
# Limit Prices

# One order of one contract
def _order(side, instrument_id="1002", symbol="MESZ6"):
    """
    A one-contract order of strategy "demo".
    """

    return OrderIntent(instrument_id, symbol, side, 1, f"demo-2026-12-14T1445-{symbol}-open", 0.3, "open", 5.0)

@pytest.mark.parametrize("side,price,tick,limit", [
    ("buy", 6979.4, 0.25, 6979.25),
    ("sell", 6979.4, 0.25, 6979.5),
    ("buy", 6979.25, 0.25, 6979.25),
    ("sell", 3743.71, 0.1, 3743.8),
    ("buy", 3743.79, 0.1, 3743.7),
    ("sell", 3743.7, 0.1, 3743.7),
    ("buy", 71.236, 0.01, 71.23),
    ("buy", 44012.0, 1.0, 44012.0),
])
def test_limit_prices_on_tick_grid(side, price, tick, limit):
    """
    Buys round down and sells up to the tick grid; a price on the grid stays,
    without float noise.
    """

    [priced], failures = execution_limit_prices([_order(side)], {"1002": price}, {"1002": tick})
    assert failures == [] and priced.limit_price == limit

def test_limit_prices_missing_or_bad():
    """
    No limit price or a non-positive one is a failure; a missing tick
    defaults to 0.01.
    """

    orders = [_order("buy"), _order("buy", "1003", "MESH7"), _order("sell", "1402", "MGCG7")]
    priced, failures = execution_limit_prices(orders, {"1002": 0.0, "1402": 12.345}, {})
    assert [(o.symbol, o.limit_price) for o in priced] == [("MGCG7", 12.35)]
    assert failures == ["MESZ6: no limit price for a limit order", "MESH7: no limit price for a limit order"]

# %%
# Turnover

def test_turnover_counts_multiplier_and_missing_prices():
    """
    Turnover is half the traded notional (qty * price * multiplier) over
    capital; an order without a price adds nothing.
    """

    orders = [_order("buy"), _order("sell", "1402", "MGCG7")]
    assert execution_turnover(orders, {"1002": 6000.0}, 30_000) == pytest.approx(0.5)
    assert execution_turnover([], PRICES, 30_000) == 0.0
