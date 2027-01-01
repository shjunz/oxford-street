"""
test_figures.py - Unit tests of oxs.fund.figures: when a figure is shown and how it is computed.
"""

# %%
# Imports
from datetime import date

import numpy as np
import pandas as pd
import pytest

from oxs.fund.figures import (drawdowns, money_weighted_return, monthly_returns, performance_figures, period_return,
                              relative_figures)

# %%
# Helpers

# Index of invented daily returns
def _index(start, periods, seed=1):
    """
    Index value per business day, starting at 1.
    """

    r = np.random.default_rng(seed).normal(0.0005, 0.01, periods)
    r[0] = 0
    return pd.Series((1 + r).cumprod(), index=pd.bdate_range(start, periods=periods))

# %%
# Tests

def test_nothing_is_annualised_below_one_year():
    """
    Below one year only the cumulative return and the drawdown are given; the
    annualised figures are None.
    """

    f = performance_figures(_index("2026-01-01", 200))
    assert f["cumulative"] is not None and f["max_drawdown"] < 0
    assert [f[k] for k in ("annual", "volatility", "sharpe", "sortino", "calmar", "var", "one_year")] == [None] * 7


def test_figures_of_more_than_three_years():
    """
    With more than three years every figure is given; volatility is annualised from
    daily returns, the 3-year one from monthly returns.
    """

    index = _index("2023-01-02", 900)
    f, daily = performance_figures(index), index.pct_change().iloc[1:]
    assert None not in f.values()
    assert f["volatility"] == pytest.approx(daily.std() * np.sqrt(252))
    assert f["volatility_3y"] == pytest.approx(monthly_returns(index).iloc[-36:].std() * np.sqrt(12))
    assert f["shortfall"] >= f["var"] > 0


def test_months_multiply_to_the_whole_return():
    """
    The monthly returns compound to the return of the whole index.
    """

    index = _index("2025-01-31", 300)
    assert (1 + monthly_returns(index)).prod() == pytest.approx(index.iloc[-1] / index.iloc[0])


def test_period_return_needs_a_value_on_or_before_the_start():
    """
    A period that starts before the index gives None; a start on a weekend uses the
    last value before it.
    """

    index = _index("2026-01-05", 50)
    assert period_return(index, pd.Timestamp("2026-01-04")) is None
    assert period_return(index, pd.Timestamp("2026-01-10")) == pytest.approx(index.iloc[-1] / index["2026-01-09"] - 1)


def test_deepest_drawdown_is_the_maximum_drawdown():
    """
    The drawdown table starts with the maximum drawdown, is sorted by depth and has
    at most 5 rows.
    """

    index = _index("2024-01-02", 500)
    table = drawdowns(index)
    assert table["depth"].iloc[0] == performance_figures(index)["max_drawdown"]
    assert table["depth"].is_monotonic_increasing and len(table) <= 5


def test_an_index_against_itself():
    """
    Against itself an index has correlation, beta and captures of 1; 100 sessions
    are too few and give None.
    """

    index = _index("2025-01-02", 400)
    assert relative_figures(index, index) == pytest.approx({"correlation": 1, "beta": 1, "up_capture": 1, "down_capture": 1})
    assert set(relative_figures(index.iloc[:100], index.iloc[:100]).values()) == {None}


def test_money_weighted_return_depends_on_the_timing():
    """
    Money that arrives after the gain lowers the money-weighted return; no time
    between the flow and the value gives None.
    """

    # 100 doubles in the first year, then 1,000 more arrive and nothing happens
    flows = [(date(2024, 1, 1), 100.0), (date(2025, 1, 1), 1000.0)]
    assert 0 < money_weighted_return(flows, 1200.0, date(2026, 1, 1)) < 0.10
    assert money_weighted_return([(date(2026, 1, 1), 100.0)], 100.0, date(2026, 1, 1)) is None
