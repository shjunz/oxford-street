"""
test_order_approval.py - Unit tests of oxs.risk.pre_trade.order_approval, and
the rule that only it creates CheckedOrders.
"""

# %%
# Imports
import ast
from pathlib import Path

import oxs
from oxs.broker_interface import MarginImpact, OrderIntent
from oxs.risk import risk_approve_orders

# %%
# Constants

# Source folder of the package
SRC = Path(oxs.__file__).parent

# One order of 5 MES within LIMITS
ORDER = OrderIntent("2", "MESH7", "buy", 5, "demo-2026-12-14T1445-MESH7-open", 0.6, "open", 5.0)
PRICES = {"2": 7050.0}
LIMITS = {"max_orders": 5, "max_order_notional": 200_000, "max_turnover": 1.0, "max_margin": 0.3}
MARGIN = MarginImpact(0.0, 14_800.0, 1_000_000.0)

# %%
# Approval

def test_approved_orders_keep_their_order_type():
    """
    Orders within every limit are approved with the order type their margin was priced with.
    """

    checked, failures = risk_approve_orders([ORDER], "limit", PRICES, 0.6, MARGIN, 300_000, LIMITS)
    assert failures == [] and checked.orders == (ORDER,) and checked.order_type == "limit"

def test_order_and_margin_failures_are_both_listed():
    """
    A failed order limit does not hide a failed margin limit.
    """

    limits = {**LIMITS, "max_order_notional": 100_000, "max_margin": 0.01}
    checked, failures = risk_approve_orders([ORDER], "market", PRICES, 0.6, MARGIN, 300_000, limits)
    assert checked is None and len(failures) == 2
    assert "max_order_notional" in failures[0] and "max_margin" in failures[1]

def test_earlier_failure_refuses_good_orders():
    """
    Orders within the limits are refused if an earlier check failed; the earlier failure is not repeated.
    """

    assert risk_approve_orders([ORDER], "market", PRICES, 0.6, MARGIN, 300_000, LIMITS, ["stale"]) == (None, [])

def test_nothing_to_trade_is_approved_without_margin():
    """
    Without orders there is no what-if margin and nothing to refuse.
    """

    checked, failures = risk_approve_orders([], "market", {}, 0.0, None, 300_000, LIMITS)
    assert failures == [] and checked.orders == ()

# %%
# Only Creator

def test_only_order_approval_creates_checked_orders():
    """
    No other module under src/oxs calls CheckedOrders(...), so orders cannot reach the broker unchecked.
    """

    creators = set()
    for path in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Call) and "CheckedOrders" in (getattr(node.func, "id", None),
                                                                  getattr(node.func, "attr", None)):
                creators.add(path.relative_to(SRC).as_posix())
    assert creators == {"risk/pre_trade/order_approval.py"}
