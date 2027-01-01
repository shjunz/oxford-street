"""
test_combine.py - Unit tests of oxs.research.combination_factor.combine.
"""

# %%
# Imports
import numpy as np
import pandas as pd
import pytest

from oxs.research.combination_factor.combine import combine_factors, standardize

# %%
# Constants

A = pd.DataFrame([[1.0, 2.0, 3.0, 4.0], [4.0, 3.0, 2.0, np.nan]], columns=list("WXYZ"))
B = pd.DataFrame([[10.0, 10.0, 0.0, -5.0], [1.0, 2.0, 3.0, 4.0]], columns=list("WXYZ"))

# %%
# Standardize

def test_rank_and_zscore_are_centred():
    """
    Each row has mean 0, ties share a rank, NaN stays NaN.
    """

    ranks, scores = standardize(B), standardize(A, "zscore")
    assert ranks.iloc[0, 0] == ranks.iloc[0, 1]
    assert ranks.mean(axis=1).tolist() == pytest.approx([0, 0])
    assert scores.mean(axis=1).tolist() == pytest.approx([0, 0]) and scores.std(axis=1).tolist() == pytest.approx([1, 1])
    assert np.isnan(scores.iloc[1, 3])

@pytest.mark.parametrize("method", ["rank", "zscore"])
def test_row_without_spread_is_nan(method):
    """
    A constant row or a single value says nothing about the cross-section.
    """

    frame = pd.DataFrame([[0.1, 0.1, 0.1], [5.0, np.nan, np.nan]])
    assert standardize(frame, method).isna().all(axis=None)

# %%
# Combine

def test_negative_weight_flips_a_factor():
    """
    Equal weights of a factor and its mirror image cancel; -1 doubles it.
    """

    factors = {"a": A, "b": -A}
    assert combine_factors(factors).iloc[0].tolist() == pytest.approx([0, 0, 0, 0])
    pd.testing.assert_frame_equal(combine_factors(factors, {"a": 1, "b": -1}), standardize(A))

def test_missing_factor_is_nan_unless_its_weight_is_zero():
    """
    A value is never built from fewer factors than its row's other values.
    """

    assert np.isnan(combine_factors({"a": A, "b": B}).iloc[1, 3])
    assert combine_factors({"a": A, "b": B}, {"a": 0, "b": 1}).notna().all(axis=None)

def test_uses_no_later_rows():
    """
    Cutting later rows does not change earlier ones.
    """

    pd.testing.assert_frame_equal(combine_factors({"a": A, "b": B}).iloc[:1],
                                  combine_factors({"a": A.iloc[:1], "b": B.iloc[:1]}))

@pytest.mark.parametrize("factors, weights, message", [
    ({}, None, "no factors"), ({"a": A}, {"b": 1}, "weights must name the factors"), ({"a": A}, {"a": 0}, "all 0"),
    ({"a": A, "b": B.iloc[:1]}, None, "same index and columns")])
def test_bad_input_raises(factors, weights, message):
    """
    No factors, wrong names, all-zero weights, tables that do not line up.
    """

    with pytest.raises(ValueError, match=message):
        combine_factors(factors, weights)
