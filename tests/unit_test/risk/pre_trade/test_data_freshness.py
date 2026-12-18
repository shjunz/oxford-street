"""
test_data_freshness.py - Unit tests of oxs.risk.pre_trade.data_freshness.
"""

# %%
# Imports
from datetime import date

import pandas as pd

from oxs.risk import risk_input_data

# %%
# Constants

# Two sessions of bars, two column levels as data.fetch returns them
DATA = pd.concat({"close": pd.DataFrame({"CONTFUT:MES:CME": [6000.0, 6010.0]},
                                        index=pd.to_datetime(["2026-12-10", "2026-12-11"]))}, axis=1)

# %%
# Data

def test_empty_data():
    """
    No rows at all is a failure on its own.
    """

    assert risk_input_data(DATA.iloc[0:0], date(2026, 12, 11)) == ["data is empty"]

def test_last_row_must_be_signal_or_exec_session():
    """
    The last row may be the signal session or, intraday, the execution
    session; anything else is stale.
    """

    assert risk_input_data(DATA, date(2026, 12, 11)) == []
    assert risk_input_data(DATA, date(2026, 12, 10), date(2026, 12, 11)) == []
    assert risk_input_data(DATA, date(2026, 12, 10)) == ["stale data: last session 2026-12-11, expected 2026-12-10"]
    assert risk_input_data(DATA, date(2026, 12, 14), date(2026, 12, 15)) == \
        ["stale data: last session 2026-12-11, expected 2026-12-14"]

def test_unsorted_index_uses_latest_date():
    """
    The latest date counts, whatever the row order.
    """

    assert risk_input_data(DATA.iloc[::-1], date(2026, 12, 11)) == []
