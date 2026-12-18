"""
test_performance_metrics.py - Unit tests of oxs.backtesting.performance_metrics.
"""

# %%
# Imports
import math

import numpy as np
import pandas as pd
import pytest

from oxs.backtesting.performance_metrics import BARS_PER_YEAR, metrics

# %%
# Metrics

def test_zero_returns_have_no_metrics():
    """
    Zero volatility gives NaN for every metric, not a division by zero.
    """

    assert all(math.isnan(v) for v in metrics(pd.Series([0.0] * 10)).values())

def test_constant_returns_have_no_sharpe():
    """
    Constant non-zero returns have no volatility either, so no Sharpe.
    """

    assert math.isnan(metrics(pd.Series([0.001] * 10))["Sharpe"])

def test_one_year_of_returns():
    """
    A year of daily returns compounds to the annual return.
    """

    r = pd.Series(np.tile([0.002, -0.001], BARS_PER_YEAR // 2))
    m = metrics(r)
    assert m["Annual return"] == pytest.approx((1 + r).prod() - 1)
    assert m["Sharpe"] == pytest.approx(r.mean() / r.std() * np.sqrt(BARS_PER_YEAR))

def test_max_drawdown_peak_to_trough():
    """
    Max drawdown is the worst fall from a running peak of equity: -10% from
    the second peak beats -9.75% from the first.
    """

    r = pd.Series([0.10, -0.05, -0.05, 0.20, -0.10])
    assert metrics(r)["Max drawdown"] == pytest.approx(-0.10)
