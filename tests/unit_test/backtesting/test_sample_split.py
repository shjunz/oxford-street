"""
test_sample_split.py - Unit tests of oxs.backtesting.sample_split.
"""

# %%
# Imports
from datetime import date

import pandas as pd

from oxs.backtesting import split_segments

# %%
# Constants

# Six weekday sessions of a backtest
BT = pd.DataFrame({"strategy": 0.0}, index=pd.bdate_range("2024-01-01", periods=6))

# %%
# Segments

def test_no_embargo():
    """
    embargo_sessions 0 puts OOS right after IS.
    """

    assert split_segments(BT, {"is_end": "2024-01-03", "embargo_sessions": 0}).tolist() == \
        ["IS", "IS", "IS", "OOS", "OOS", "OOS"]

def test_is_end_as_date_and_on_a_holiday():
    """
    is_end may be a date from YAML, and need not be a session.
    """

    bt = BT.drop(pd.Timestamp("2024-01-03"))
    assert split_segments(bt, {"is_end": date(2024, 1, 3), "embargo_sessions": 1}).tolist() == \
        ["IS", "IS", "Embargo", "OOS", "OOS"]

def test_is_end_before_backtest():
    """
    An is_end before every session leaves no IS.
    """

    assert split_segments(BT, {"is_end": "2023-12-29", "embargo_sessions": 2}).tolist() == \
        ["Embargo", "Embargo", "OOS", "OOS", "OOS", "OOS"]

def test_empty_split_is_full():
    """
    An empty split block counts as no split.
    """

    assert set(split_segments(BT, {})) == {"Full"}
