"""
test_weight_limits.py - Unit tests of oxs.risk.pre_trade.weight_limits.
"""

# %%
# Imports
import numpy as np
import pandas as pd
import pytest

from oxs.risk import risk_weights

# %%
# Constants

# config.yaml paper.limits of strategy_example
LIMITS = {"max_gross": 1.0, "max_net": 1.0, "max_weight": 0.35, "allow_shorts": False}

# %%
# Weights

def test_limits_hold_at_the_boundary():
    """
    Weights exactly at the limits pass, float noise included.
    """

    weights = pd.Series({"A": 0.35, "B": 0.35, "C": 0.1 + 0.2})
    assert risk_weights(weights, LIMITS) == []

def test_net_limit_with_shorts():
    """
    With shorts allowed, a net exposure above max_net still fails.
    """

    limits = {**LIMITS, "max_gross": 2.0, "max_net": 0.5, "max_weight": 1.0, "allow_shorts": True}
    assert risk_weights(pd.Series({"A": 0.4, "B": 0.4, "C": -0.4}), limits) == []
    assert risk_weights(pd.Series({"A": -0.4, "B": -0.4}), limits) == ["net -0.800 > max_net 0.5"]

def test_infinite_weight_stops_other_checks():
    """
    An infinite weight is the only failure reported.
    """

    assert risk_weights(pd.Series({"A": np.inf, "B": -5.0}), LIMITS) == ["weights contain inf"]

def test_nan_and_empty_weights():
    """
    NaN weights are ignored; no weight at all passes.
    """

    assert risk_weights(pd.Series({"A": np.nan, "B": 0.3}), LIMITS) == []
    assert risk_weights(pd.Series(dtype=float), LIMITS) == []

@pytest.mark.parametrize("weight", [-0.01, -1e-12])
def test_any_short_fails_without_allow_shorts(weight):
    """
    Even a tiny negative weight breaks allow_shorts: false.
    """

    assert risk_weights(pd.Series({"A": weight}), LIMITS) == ["negative weights but allow_shorts is false"]
