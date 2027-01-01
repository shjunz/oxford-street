"""
test_metrics.py - Unit tests of oxs.research.eval.cs.metrics on signals with
known answers.
"""

# %%
# Imports
import numpy as np
import pandas as pd
import pytest

from oxs.research.eval.cs import metrics as m

# %%
# Constants

# 30 timestamps x 10 instruments of random signals
RNG = np.random.default_rng(11)
INDEX = pd.date_range("2026-01-01", periods=30)
SIGNAL = pd.DataFrame(RNG.normal(size=(30, 10)), index=INDEX, columns=[f"I{i}" for i in range(10)])

# %%
# Rank IC

def test_rank_ic_of_monotone_returns():
    """
    Returns that rise with the signal give IC 1; falling, -1.
    """

    assert m.rank_ic(SIGNAL, SIGNAL * 2 + 1).tolist() == pytest.approx([1.0] * 30)
    assert m.rank_ic(SIGNAL, -SIGNAL).tolist() == pytest.approx([-1.0] * 30)

def test_rank_ic_aligns_and_drops_empty_rows():
    """
    Only shared timestamps and instruments count; a timestamp with fewer
    than 2 valid pairs is dropped.
    """

    fwd = SIGNAL.iloc[5:, :6].copy()
    fwd.iloc[0, 1:] = np.nan
    assert list(m.rank_ic(SIGNAL, fwd).index) == list(INDEX[6:])

# %%
# Quantile Spread

def test_bucket_returns_split_evenly():
    """
    10 instruments in 5 buckets put 2 in each, lowest signal in bucket 1;
    the spread is half of top minus bottom.
    """

    signal = pd.DataFrame([np.arange(10.0)], index=INDEX[:1], columns=SIGNAL.columns)
    buckets = m.bucket_returns(signal, signal * 0.01)
    assert buckets.iloc[0].tolist() == pytest.approx([0.005, 0.025, 0.045, 0.065, 0.085])
    assert m.quantile_spread(buckets).iloc[0] == pytest.approx(0.04)

def test_winsor_clips_extreme_returns():
    """
    winsor clips each timestamp's returns at its quantiles before bucketing.
    """

    signal = pd.DataFrame([np.arange(10.0)], index=INDEX[:1], columns=SIGNAL.columns)
    fwd = signal * 0.01
    fwd.iloc[0, -1] = 10.0
    upper = fwd.iloc[0].quantile(0.9)
    assert m.bucket_returns(signal, fwd)[5].iloc[0] == pytest.approx((0.08 + 10.0) / 2)
    assert m.bucket_returns(signal, fwd, winsor=0.1)[5].iloc[0] == pytest.approx((0.08 + upper) / 2)
    assert upper < 10.0

# %%
# Fama-MacBeth

def test_fama_macbeth_recovers_slope_on_z_score():
    """
    Returns linear in the z-scored signal give that slope every timestamp.
    """

    z = SIGNAL.sub(SIGNAL.mean(axis=1), axis=0).div(SIGNAL.std(axis=1), axis=0)
    assert m.fama_macbeth(SIGNAL, 0.02 + 0.5 * z).tolist() == pytest.approx([0.5] * 30)

# %%
# Direction Checks

def test_reverse_and_u_shape_checks():
    """
    reverse needs both IC and spread negative; U shape needs both end
    buckets on the same side of the middle.
    """

    neg, pos = pd.Series([-0.1, -0.2]), pd.Series([0.1, 0.2])
    assert m.reverse_check(neg, neg) and not m.reverse_check(neg, pos)
    assert m.u_shape_check(pd.DataFrame([[3.0, 1.0, 0.0, 1.0, 2.0]], columns=range(1, 6)))
    assert m.u_shape_check(pd.DataFrame([[-3.0, 1.0, 0.0, 1.0, -2.0]], columns=range(1, 6)))
    assert not m.u_shape_check(pd.DataFrame([[1.0, 2.0, 3.0, 4.0, 5.0]], columns=range(1, 6)))

# %%
# IC Decay

def test_ic_half_life_of_exponential_decay():
    """
    An exactly exponential decay gives its lambda and ln 2 / lambda; a
    rising IC has an infinite half-life.
    """

    k = np.arange(6)
    out = m.ic_half_life(pd.Series(0.1 * np.exp(-0.3 * k), index=k))
    assert out["lambda"] == pytest.approx(0.3, rel=1e-4)
    assert out["half_life"] == pytest.approx(np.log(2) / 0.3, rel=1e-4)
    assert m.ic_half_life(pd.Series(0.1 * np.exp(0.1 * k), index=k))["half_life"] == np.inf

def test_ic_decay_per_horizon():
    """
    ic_decay gives one mean IC per horizon of the forward returns.
    """

    fwd = pd.concat({0: SIGNAL, 1: -SIGNAL}, axis=1)
    assert m.ic_decay(SIGNAL, fwd).tolist() == pytest.approx([1.0, -1.0])

# %%
# Tail, Turnover And Equity

def test_quantile_cvar_takes_worst_share():
    """
    CVaR is the mean of the worst ceil(worst * n) values, at least one.
    """

    spread = pd.Series(np.arange(1.0, 41.0))
    assert m.quantile_cvar(spread) == pytest.approx(1.5)
    assert m.quantile_cvar(spread.iloc[:3]) == 1.0

def test_quantile_turnover_static_and_swapped():
    """
    An unchanged ranking has no turnover; reversing it replaces both ends.
    """

    signal = pd.DataFrame([np.arange(10.0), np.arange(10.0), np.arange(10.0)[::-1]], columns=SIGNAL.columns)
    turnover = m.quantile_turnover(signal)
    assert turnover["top"].tolist() == [0.0, 1.0] and turnover["bottom"].tolist() == [0.0, 1.0]
    assert m.summary_turnover(turnover)["mean"].iloc[0] == 0.5

def test_quantile_equity_books_on_next_bar():
    """
    The spread of bar t is earned on bar t+1; the last bar's spread is
    dropped; drawdown is in percent.
    """

    index = INDEX[:4]
    spread = pd.Series([0.1, -0.5, 0.2, 0.3], index=index)
    assert m.quantile_equity(spread, index, capital=100.0).tolist() == pytest.approx([100.0, 110.0, 55.0, 66.0])
    assert m.quantile_max_drawdown(spread, index) == pytest.approx(-50.0)

# %%
# Newey-West

def test_nw_test_mean_and_lag():
    """
    The Newey-West mean is the sample mean, the lag is at least the pilot
    lag, and the confidence interval contains the mean.
    """

    x = RNG.normal(0.1, 1.0, size=200)
    out = m.nw_test(x)
    assert out["mean"] == pytest.approx(x.mean())
    assert out["lag"] >= int(4 * (200 / 100) ** (2 / 9))
    assert out["ci_low"] < out["mean"] < out["ci_high"]
