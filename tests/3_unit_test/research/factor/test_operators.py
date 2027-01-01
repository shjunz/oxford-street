"""
test_operators.py - Unit tests of oxs.research.factor.operators against
pandas reference implementations.
"""

# %%
# Imports
import numpy as np
import pandas as pd
import pytest

from oxs.research.factor import operators as op

# %%
# Constants

# Random wide table with a few NaN cells and repeated values (ties)
RNG = np.random.default_rng(7)
X = pd.DataFrame(RNG.integers(0, 6, size=(40, 3)).astype(float), columns=["A", "B", "C"],
                 index=pd.date_range("2026-01-01", periods=40))
X.iloc[[5, 17], 0] = np.nan
X.iloc[30, 2] = np.nan

# Second table for ts_spearman
Y = pd.DataFrame(RNG.normal(size=(40, 3)), columns=X.columns, index=X.index)

# %%
# Helpers

# Rolling reference of one window statistic
def _rolling(x, d, fn):
    """
    fn over each full, NaN-free window of length d per column; NaN elsewhere.
    """

    # NaN if the window has a NaN, otherwise the statistic
    def stat(w):
        return np.nan if np.isnan(w).any() else fn(w)

    return x.rolling(d, min_periods=d).apply(stat, raw=True)

# Spearman reference of one window
def _spearman(x, y, d):
    """
    pandas rank correlation over each full window; NaN with a NaN in it.
    """

    out = pd.DataFrame(np.nan, index=x.index, columns=x.columns)
    for t in range(d - 1, len(x)):
        for j, c in enumerate(x.columns):
            xs, ys = x[c].iloc[t - d + 1:t + 1], y[c].iloc[t - d + 1:t + 1]
            if xs.notna().all() and ys.notna().all():
                out.iloc[t, j] = xs.rank().corr(ys.rank())
    return out

# %%
# Time-Series Operators

@pytest.mark.parametrize("d", [1, 3, 7])
def test_window_operators_match_pandas(d):
    """
    ts_min, ts_mean, ts_argmax and ts_argmin match rolling references; the
    arg operators count back from the current bar and take the most recent
    tie.
    """

    pd.testing.assert_frame_equal(op.ts_min(X, d), _rolling(X, d, np.min))
    pd.testing.assert_frame_equal(op.ts_mean(X, d), _rolling(X, d, np.mean))
    pd.testing.assert_frame_equal(op.ts_argmax(X, d), _rolling(X, d, lambda w: float(np.argmax(w[::-1]))))
    pd.testing.assert_frame_equal(op.ts_argmin(X, d), _rolling(X, d, lambda w: float(np.argmin(w[::-1]))))

@pytest.mark.parametrize("d", [0, 2, 39, 40])
def test_delay_matches_shift(d):
    """
    delay is shift(d), up to the full length of the table.
    """

    pd.testing.assert_frame_equal(op.delay(X, d), X.shift(d))

def test_delay_beyond_table_or_negative_is_nan():
    """
    A delay longer than the table, or negative, gives NaN.
    """

    assert op.delay(X, 41).isna().all().all()
    assert op.delay(X, -1).isna().all().all()

@pytest.mark.parametrize("d", [3, 8])
def test_spearman_matches_pandas(d):
    """
    ts_spearman matches pandas rank correlations, ties and NaN windows included.
    """

    pd.testing.assert_frame_equal(op.ts_spearman(X, Y, d), _spearman(X, Y, d), atol=1e-12)

def test_spearman_constant_window_is_nan():
    """
    A constant window has no rank correlation; the next window with a tie does.
    """

    x = pd.DataFrame({"A": [1.0, 1.0, 1.0, 2.0]})
    y = pd.DataFrame({"A": [1.0, 2.0, 3.0, 4.0]})
    out = op.ts_spearman(x, y, 3)["A"]
    assert np.isnan(out.iloc[2])
    assert out.iloc[3] == pytest.approx(1.5 / np.sqrt(3))

def test_window_per_cell():
    """
    A DataFrame d sets the window cell by cell; NaN or 0 windows give NaN.
    """

    x = pd.DataFrame({"A": [1.0, 2.0, 3.0, 4.0], "B": [4.0, 3.0, 2.0, 1.0]})
    d = pd.DataFrame({"A": [1, 2, np.nan, 4], "B": [0, 1, 3, 2]})
    expected = pd.DataFrame({"A": [1.0, 1.5, np.nan, 2.5], "B": [np.nan, 3.0, 3.0, 1.5]})
    pd.testing.assert_frame_equal(op.ts_mean(x, d), expected)

def test_misaligned_inputs_raise():
    """
    A window table or y with another index or columns raises ValueError.
    """

    d = pd.DataFrame(2, index=X.index[:-1], columns=X.columns)
    with pytest.raises(ValueError, match="same index and columns"):
        op.ts_mean(X, d)
    with pytest.raises(ValueError, match="y must have"):
        op.ts_spearman(X, Y[["A", "B"]], 3)

def test_integer_input_is_accepted():
    """
    Integer tables are read as floats.
    """

    assert op.ts_mean(pd.DataFrame({"A": [1, 2, 3]}), 2)["A"].tolist()[1:] == [1.5, 2.5]

def test_ts_step_scales_bar_count():
    """
    ts_step counts bars from 1 in every column, times c.
    """

    assert op.ts_step(0.5, X).iloc[-1].tolist() == [20.0, 20.0, 20.0]

# %%
# Element-Wise Operators

def test_log_of_non_positive_is_nan():
    """
    log is NaN where x <= 0.
    """

    out = op.log(pd.DataFrame({"A": [np.e, 0.0, -1.0]}))["A"]
    assert out.iloc[0] == pytest.approx(1.0) and out.iloc[1:].isna().all()

def test_max_where_and():
    """
    max propagates NaN, where takes scalars or tables, and_ is cell by cell.
    """

    a = pd.DataFrame({"A": [1.0, np.nan, 3.0]})
    b = pd.DataFrame({"A": [2.0, 1.0, 0.0]})
    m = op.max(a, b)["A"]
    assert m.iloc[0] == 2.0 and np.isnan(m.iloc[1]) and m.iloc[2] == 3.0
    c = a > 1.5
    assert op.where(c, 1.0, b)["A"].tolist() == [2.0, 1.0, 1.0]
    assert op.and_(c, b > 0.5)["A"].tolist() == [False, False, False]
