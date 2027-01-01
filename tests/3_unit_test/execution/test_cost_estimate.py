"""
test_cost_estimate.py - Unit tests of oxs.execution.cost_estimate.
"""

# %%
# Imports
import pytest

from oxs.execution import execution_estimate_costs
from oxs.live.brokers import OrderIntent

# %%
# Constants

ORDERS = [OrderIntent("1", "MESZ6", "sell", 4, "demo-2026-12-11T1445-MESZ6-roll", 0.0, "roll", 5.0),
          OrderIntent("3", "MGCG7", "buy", 1, "demo-2026-12-11T1445-MGCG7-open", 0.3, "open", 10.0)]
PRICES, TICKS = {"1": 7000.0, "3": 3750.0}, {"1": 0.25, "3": 0.1}

# %%
# Costs

def test_buys_and_sells_both_cost():
    """
    Each contract's own tick and multiplier; a sell is a cost too.
    """

    costs = execution_estimate_costs(ORDERS, PRICES, TICKS, 0.5, 2)
    assert costs["commission"].tolist() == [2.0, 0.5]
    assert costs["slippage"].tolist() == [10.0, 2.0]
    assert costs["cost_bps"].tolist() == pytest.approx([12 / 140_000 * 1e4, 2.5 / 37_500 * 1e4])

def test_no_orders():
    """
    An empty table with its columns.
    """

    assert execution_estimate_costs([], {}, {}, 0.5, 1)["cost"].sum() == 0

@pytest.mark.parametrize("prices, ticks, commission, message", [
    ({"1": 7000.0}, TICKS, 0.5, "no price or min tick"), (PRICES, {}, 0.5, "no price or min tick"),
    (PRICES, TICKS, -1, "must be >= 0")])
def test_bad_input_raises(prices, ticks, commission, message):
    """
    A cost is never made up for a contract without a price or tick.
    """

    with pytest.raises(ValueError, match=message):
        execution_estimate_costs(ORDERS, prices, ticks, commission, 1)
