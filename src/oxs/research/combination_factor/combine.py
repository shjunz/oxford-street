"""
combine.py - Combine several factors into one signal.
"""

# %%
# Constants

# How each factor is put on a common scale before it is averaged
METHODS = ("rank", "zscore")

# %%
# Combination

# One factor on a common cross-sectional scale
def standardize(factor, method="rank"):
    """
    Put each row of a factor on a common scale, using that row only.

    Parameters
    ----------
    factor : pd.DataFrame
        Factor values. Index = timestamp, Columns = instrument_id.
    method : {"rank", "zscore"}
        rank: ranks spread evenly from -0.5 to 0.5, ties averaged; zscore:
        (value - mean) / standard deviation.

    Returns
    -------
    scores : pd.DataFrame
        Same shape as `factor`; NaN where the factor is NaN, and on a row
        whose values are all equal or fewer than 2.

    Raises
    ------
    ValueError
        Unknown method.

    Examples
    --------
    >>> import pandas as pd
    >>> standardize(pd.DataFrame({"A": [1.0], "B": [2.0], "C": [30.0]})).iloc[0].tolist()
    [-0.5, 0.0, 0.5]
    """

    if method not in METHODS:
        raise ValueError(f"method must be one of {METHODS}, got {method!r}")

    spread = factor.max(axis=1) - factor.min(axis=1)
    factor = factor.where(spread > 0)
    if method == "rank":
        ranks = factor.rank(axis=1)
        return ranks.sub(1).div(ranks.count(axis=1) - 1, axis=0) - 0.5

    return factor.sub(factor.mean(axis=1), axis=0).div(factor.std(axis=1), axis=0)

# Several factors as one signal
def combine_factors(factors, weights=None, method="rank"):
    """
    Weighted average of the standardized factors.

    Parameters
    ----------
    factors : dict of str to pd.DataFrame
        Factor values by name, all with the same index and columns.
        Index = timestamp, Columns = instrument_id.
    weights : dict of str to float or None
        Weight per factor; negative if a low value is good. Divided by the
        sum of their absolute values. Equal weights if None.
    method : {"rank", "zscore"}
        See standardize.

    Returns
    -------
    signal : pd.DataFrame
        Combined signal; NaN where any factor with a weight is NaN, so every
        value of a row is built from the same factors.

    Raises
    ------
    ValueError
        If there is no factor, the tables do not line up, the weights name
        other factors, or they are all 0.

    Examples
    --------
    >>> import pandas as pd
    >>> momentum = pd.DataFrame({"A": [1.0], "B": [2.0], "C": [3.0]})
    >>> volatility = pd.DataFrame({"A": [0.1], "B": [0.3], "C": [0.2]})
    >>> combine_factors({"mom": momentum, "vol": volatility}, {"mom": 3, "vol": -1}).iloc[0].tolist()
    [-0.25, -0.125, 0.375]
    """

    if not factors:
        raise ValueError("no factors to combine")
    weights = dict.fromkeys(factors, 1.0) if weights is None else weights
    if set(weights) != set(factors):
        raise ValueError(f"weights must name the factors {sorted(factors)}, got {sorted(weights)}")
    total = sum(abs(w) for w in weights.values())
    if not total > 0:
        raise ValueError("the weights are all 0")
    first = next(iter(factors.values()))
    if any(not f.index.equals(first.index) or not f.columns.equals(first.columns) for f in factors.values()):
        raise ValueError("the factors must have the same index and columns")

    return sum(standardize(factors[name], method) * (w / total) for name, w in weights.items() if w)
