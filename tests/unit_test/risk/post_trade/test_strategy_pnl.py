"""
test_strategy_pnl.py - Unit tests of oxs.risk.post_trade.strategy_pnl.
"""

# %%
# Imports
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from oxs.risk import risk_pnl_gaps, risk_strategy_pnl

# %%
# Helpers

DAYS = pd.to_datetime(["2026-12-14", "2026-12-15", "2026-12-16"])
SESSIONS = [d.date() for d in DAYS]

# A filled order
def _order(day, side, qty, price, key="1", reason="open", multiplier=5.0):
    """
    OrderRecord-like order of strategy demo.
    """

    return SimpleNamespace(client_order_id=f"demo-{day}T1445-C{key}-{reason}", side=side, symbol=f"C{key}",
                           instrument_id=key, multiplier=multiplier, filled_qty=qty, filled_avg_price=price)

# %%
# P&L

def test_total_equals_cash_plus_open_value():
    """
    Longs, a flip to short and commissions add up to cash flow plus the value
    of what is still held.
    """

    orders = [_order("2026-12-14", "buy", 2, 100.0), _order("2026-12-15", "sell", 5, 104.0, reason="adjust")]
    fills = [{"client_order_id": o.client_order_id, "qty": o.filled_qty, "commission": 1.5} for o in orders]
    pnl = risk_strategy_pnl(orders, fills, pd.DataFrame({"1": [101.0, 103.0, 99.0]}, index=DAYS), SESSIONS)
    cash = (-2 * 100.0 + 5 * 104.0) * 5
    assert pnl["pnl"].sum() == pytest.approx(cash - 3 * 99.0 * 5 - 3.0)
    assert pnl["pnl"].tolist() == pytest.approx([8.5, 43.5, 60.0])

def test_roll_uses_each_contracts_own_prices():
    """
    A roll does not book the price gap between the two contracts.
    """

    orders = [_order("2026-12-14", "buy", 1, 100.0), _order("2026-12-15", "sell", 1, 101.0, reason="roll"),
              _order("2026-12-15", "buy", 1, 111.0, key="2")]
    closes = pd.DataFrame({"1": [100.0, 101.0, np.nan], "2": [110.0, 111.0, 112.0]}, index=DAYS)
    assert risk_strategy_pnl(orders, [], closes, SESSIONS)["pnl"].tolist() == [0.0, 5.0, 5.0]

def test_missing_close_moves_to_the_next_session():
    """
    A session without a close earns nothing; the next one earns both moves.
    """

    closes = pd.DataFrame({"1": [100.0, np.nan, 104.0]}, index=DAYS)
    pnl = risk_strategy_pnl([_order("2026-12-14", "buy", 1, 100.0)], [], closes, SESSIONS)
    assert pnl["pnl"].tolist() == [0.0, 0.0, 20.0]

def test_unfilled_orders_are_ignored():
    """
    Orders without a fill give no P&L and no gap.
    """

    orders = [_order("2026-12-14", "buy", 0, None)]
    assert (risk_strategy_pnl(orders, [], pd.DataFrame(), SESSIONS) == 0).all().all()
    assert risk_pnl_gaps(orders, [], pd.DataFrame(), {}) == []

# %%
# Gaps

def test_gaps_empty_when_everything_matches():
    """
    Full commissions, a close and the same position: nothing to report. A
    partly reported commission is a gap.
    """

    order = _order("2026-12-14", "buy", 2, 100.0)
    closes = pd.DataFrame({"1": [100.0]}, index=DAYS[:1])
    fill = {"client_order_id": order.client_order_id, "qty": 1.0, "commission": 0.62}
    assert risk_pnl_gaps([order], [fill, fill], closes, {"1": 2}) == []
    assert risk_pnl_gaps([order], [fill], closes, {"1": 2}) == ["commission missing for 1 of 1 filled orders"]
