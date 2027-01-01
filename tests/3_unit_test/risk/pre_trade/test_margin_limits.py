"""
test_margin_limits.py - Unit tests of oxs.risk.pre_trade.margin_limits.
"""

# %%
# Imports
from oxs.live.brokers import MarginImpact
from oxs.risk import risk_margin

# %%
# Margin

def test_margin_at_the_limit_passes():
    """
    Initial margin after the orders equal to max_margin * capital passes.
    """

    assert risk_margin(MarginImpact(10_000.0, 65_000.0, 500_000.0), 300_000, {"max_margin": 0.25}) == []

def test_margin_counts_existing_requirement():
    """
    The margin already needed before the orders counts toward the limit.
    """

    failures = risk_margin(MarginImpact(70_000.0, 10_000.0, 500_000.0), 300_000, {"max_margin": 0.25})
    assert failures == ["initial margin after orders 80,000 > max_margin 0.25 * capital = 75,000"]

def test_margin_reduced_by_closing_orders():
    """
    Orders that close positions lower the margin (negative change) and pass.
    """

    assert risk_margin(MarginImpact(90_000.0, -30_000.0, 500_000.0), 300_000, {"max_margin": 0.25}) == []

def test_refused_orders_come_first():
    """
    Orders the broker refused to price are failures, listed before the limits.
    """

    impact = MarginImpact(0.0, 0.0, 500_000.0, ("MESZ6: IBKR does not know conId 1002",))
    assert risk_margin(impact, 300_000, {"max_margin": 0.25}) == ["MESZ6: IBKR does not know conId 1002"]
