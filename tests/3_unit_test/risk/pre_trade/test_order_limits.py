"""
test_order_limits.py - Unit tests of oxs.risk.pre_trade.order_limits.
"""

# %%
# Imports
import pytest

from oxs.live.brokers import OrderIntent
from oxs.risk import risk_orders

# %%
# Constants

# config.yaml paper.limits used by risk_orders
LIMITS = {"max_orders": 2, "max_order_notional": 120_000, "max_turnover": 2.0}

# %%
# Orders

# One order
def _order(symbol, qty, multiplier, instrument_id="1"):
    """
    A buy of `qty` contracts of strategy "demo".
    """

    return OrderIntent(instrument_id, symbol, "buy", qty, f"demo-2026-12-14T1445-{symbol}-open", 0.3, "open",
                       multiplier)

def test_notional_uses_multiplier():
    """
    Order notional = contracts * price * multiplier: 4 MES at 6,000 is
    120,000 (at the limit), 5 is over it.
    """

    assert risk_orders([_order("MESZ6", 4, 5.0)], {"1": 6000.0}, 0.1, LIMITS) == []
    assert risk_orders([_order("MESZ6", 5, 5.0)], {"1": 6000.0}, 0.1, LIMITS) == \
        ["MESZ6 order 150,000 > max_order_notional 120000"]

@pytest.mark.parametrize("prices", [{}, {"1": None}, {"1": 0.0}, {"1": -5.0}, {"1": float("nan")}])
def test_order_without_price_fails(prices):
    """
    The size of an order without a positive price cannot be checked, so it
    fails instead of counting as notional 0.
    """

    assert risk_orders([_order("MESZ6", 100, 5.0)], prices, 0.0, LIMITS) == \
        ["MESZ6 order: no price, its size cannot be checked"]

def test_count_and_turnover():
    """
    Too many orders and too much turnover each fail.
    """

    orders = [_order(s, 1, 5.0) for s in ("A", "B", "C")]
    assert risk_orders(orders, {"1": 1.0}, 2.5, LIMITS) == ["3 orders > max_orders 2", "turnover 2.50 > max_turnover 2.0"]

def test_no_orders():
    """
    No orders pass every limit.
    """

    assert risk_orders([], {}, 0.0, LIMITS) == []
