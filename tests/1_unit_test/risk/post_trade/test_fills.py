"""
test_fills.py - Unit tests of oxs.risk.post_trade.fills: fill quality per
order and its summary.
"""

# %%
# Imports
import math
from types import SimpleNamespace

import pandas as pd
import pytest

from oxs.risk import risk_fill_summary, risk_fills

# %%
# Helpers

# One order as the broker reports it
def _order(cid, side, qty, filled, price, instrument_id="1002", multiplier=5.0, symbol="MESZ6", status="filled"):
    """
    An OrderRecord-like order.
    """

    return SimpleNamespace(client_order_id=cid, side=side, symbol=symbol, instrument_id=instrument_id,
                           multiplier=multiplier, qty=qty, filled_qty=filled, filled_avg_price=price, status=status)

# Closes of 2026-12-14
CLOSES = pd.DataFrame({"1002": [6000.0], "SPY": [500.0]}, index=pd.to_datetime(["2026-12-14"]))

# %%
# Fills

def test_sell_below_close_is_positive_slippage():
    """
    A sell filled below the close is worse than the close: positive slippage.
    """

    ex = risk_fills([_order("demo-2026-12-14T1445-MESZ6-close", "SELL", 2, 2, 5994.0)], CLOSES, "demo")
    row = ex.iloc[0]
    assert row["side"] == "sell" and row["slippage_bps"] == pytest.approx(10.0)
    assert row["notional"] == 2 * 5994.0 * 5.0

def test_legacy_order_without_instrument_id_uses_symbol():
    """
    A ledger row from before futures (no instrument_id, multiplier 1) is
    matched to the close by symbol, and its session read from the id.
    """

    order = _order("demo-2026-12-14-SPY-open", "buy", 10, 10, 501.0, instrument_id=None, multiplier=None, symbol="SPY")
    row = risk_fills([order], CLOSES, "demo").iloc[0]
    assert row["session"] == pd.Timestamp("2026-12-14") and row["close"] == 500.0
    assert row["notional"] == 5010.0 and row["slippage_bps"] == pytest.approx(20.0)

def test_unmatched_id_falls_back_to_prefix_slice():
    """
    An id without a reason suffix still gives the session after the strategy name.
    """

    order = _order("demo-2026-12-14-manual", "buy", 1, 1, 6000.0)
    assert risk_fills([order], CLOSES, "demo").iloc[0]["session"] == pd.Timestamp("2026-12-14")

def test_missing_close_gives_no_slippage():
    """
    A contract or session without a close has NaN close and slippage.
    """

    order = _order("demo-2026-12-14T1445-MESH7-open", "buy", 1, 1, 6050.0, instrument_id="1003", symbol="MESH7")
    row = risk_fills([order], CLOSES, "demo").iloc[0]
    assert math.isnan(row["close"]) and math.isnan(row["slippage_bps"])

def test_no_orders_gives_empty_table():
    """
    No orders: an empty table with the columns.
    """

    ex = risk_fills([], CLOSES, "demo")
    assert ex.empty and ex.columns.tolist()[:3] == ["session", "symbol", "side"]

# %%
# Summary

def test_summary_partial_fills():
    """
    A partly filled order counts as not filled; the fill rate is by contracts.
    """

    orders = [_order("demo-2026-12-14T1445-MESZ6-open", "buy", 4, 3, 6003.0),
              _order("demo-2026-12-14T1445-SPY-open", "buy", 6, 6, 500.0, instrument_id="SPY", multiplier=1.0,
                     symbol="SPY")]
    s = risk_fill_summary(risk_fills(orders, CLOSES, "demo"))
    assert (s["orders"], s["filled"], s["not_filled"]) == (2, 1, 1)
    assert s["fill_rate"] == pytest.approx(0.9)
    notional = 3 * 6003.0 * 5.0
    assert s["slippage_bps"] == pytest.approx(5.0 * notional / (notional + 3000.0))
    assert s["slippage_usd"] == pytest.approx(5.0 / 1e4 * notional)

def test_summary_nothing_filled():
    """
    Nothing filled: no slippage, zero fill rate.
    """

    s = risk_fill_summary(risk_fills([_order("demo-2026-12-14T1445-MESZ6-open", "buy", 4, 0, None)], CLOSES, "demo"))
    assert s["fill_rate"] == 0.0 and math.isnan(s["slippage_bps"]) and s["slippage_usd"] == 0.0

def test_commission_per_order_sums_its_fills():
    """
    An order filled in two parts has both commissions; an order without a
    fill has 0, and the summary adds them up. Without the fill ledger the
    commission is unknown (NaN), not 0.
    """

    orders = [_order("demo-2026-12-14T1445-MESZ6-open", "buy", 3, 3, 6001.0),
              _order("demo-2026-12-14T1445-SPY-open", "buy", 2, 0, None, instrument_id="SPY", symbol="SPY")]
    fills = [{"client_order_id": orders[0].client_order_id, "commission": 1.24},
             {"client_order_id": orders[0].client_order_id, "commission": 0.62},
             {"client_order_id": "other-2026-12-14T1445-MESZ6-open", "commission": 9.0}]
    ex = risk_fills(orders, CLOSES, "demo", fills)
    assert ex["commission"].tolist() == pytest.approx([1.86, 0.0])
    assert risk_fill_summary(ex)["commission"] == pytest.approx(1.86)
    assert math.isnan(risk_fill_summary(risk_fills(orders, CLOSES, "demo"))["commission"])
