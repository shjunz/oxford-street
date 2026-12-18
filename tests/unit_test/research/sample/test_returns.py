"""
test_returns.py - Unit tests of oxs.research.sample.returns: forward and
volatility-adjusted returns.
"""

# %%
# Imports
import numpy as np
import pandas as pd
import pytest

from oxs.research.sample.returns import forward_returns, vol_adjusted_returns

# %%
# Constants

# Close prices of two instruments
CLOSE = pd.DataFrame({"A": [100.0, 110.0, 99.0, 99.0], "B": [10.0, 10.0, 12.0, np.nan]},
                     index=pd.date_range("2026-01-01", periods=4))

# %%
# Forward Returns

def test_forward_return_of_next_bar():
    """
    r(0) at bar t is close(t+1) / close(t) - 1; the last bar has none.
    """

    r0 = forward_returns(CLOSE)[0]
    assert r0["A"].tolist()[:3] == pytest.approx([0.1, -0.1, 0.0])
    assert r0["A"].isna().tolist() == [False, False, False, True]

def test_forward_returns_by_horizon():
    """
    r(k) is the one-bar return k bars ahead, with columns (k, instrument);
    a missing close gives NaN.
    """

    fwd = forward_returns(CLOSE, horizon=2)
    assert fwd.columns.tolist() == [(0, "A"), (0, "B"), (1, "A"), (1, "B"), (2, "A"), (2, "B")]
    assert fwd[(1, "A")].iloc[0] == pytest.approx(-0.1)
    assert fwd[(2, "A")].iloc[0] == pytest.approx(0.0)
    assert np.isnan(fwd[(1, "B")].iloc[1])

# %%
# Volatility Adjustment

def test_vol_adjustment_scales_to_target():
    """
    Returns are scaled by target / annualized volatility of the past window;
    zero volatility and too short a history give NaN.
    """

    close = pd.DataFrame({"A": [100.0, 101.0, 100.0, 101.0, 100.0], "B": [5.0] * 5})
    fwd = forward_returns(close)[0]
    adj = vol_adjusted_returns(fwd, close, sigma_tgt=0.1, window=2, bars_per_year=252)
    sigma = close["A"].pct_change().rolling(2).std() * np.sqrt(252)
    assert adj["A"].iloc[2] == pytest.approx(fwd["A"].iloc[2] * 0.1 / sigma.iloc[2])
    assert adj["A"].iloc[:2].isna().all()
    assert adj["B"].isna().all()
