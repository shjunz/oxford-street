"""
test_bt_backtest.py - Integration tests of oxs.simulation.workflow.workflow_bt.run_backtest: strategy_example on the
gold of a data update, through the simulation engine into the report and the saved returns.
"""

# %%
# Imports
import shutil
from datetime import datetime

import pandas as pd
import pytest

pytest.importorskip("matplotlib")

from oxs.live.backtest_returns import read_backtest_returns
from oxs.simulation.workflow import workflow_bt
from tests.fakes import CT

# %%
# Constants

# After the close of the last session of the gold, and of an earlier one
NOW = datetime(2026, 12, 11, 17, 30, tzinfo=CT)
EARLIER = datetime(2026, 11, 30, 17, 30, tzinfo=CT)

# %%
# Helpers

# Backtest of strategy_example
def _returns(example, now=NOW):
    """
    Run the backtest and read the saved returns the way the live package does.
    """

    assert workflow_bt.run_backtest("strategy_example", now=now) == 0
    return read_backtest_returns(example.folder / "records")

# %%
# Report and Returns

def test_report_and_returns_from_the_gold(example):
    """
    The backtest runs without IB Gateway up to the last session of the gold; it writes the PDF and returns the live
    package can read.
    """

    returns = _returns(example)
    report, = (example.folder / "records").glob("2026-12-11-backtest_*.pdf")
    assert report.read_bytes().startswith(b"%PDF")
    assert returns.index[-1] == pd.Timestamp("2026-12-11") and len(returns) > 500
    assert returns[["strategy", "benchmark"]].notna().all().all()

def test_costs_lower_the_return(example):
    """
    The costs of config.yaml lower the strategy's return and leave the benchmark alone.
    """

    with_costs = _returns(example)
    example.configure(costs=None)
    without = _returns(example)
    assert with_costs["strategy"].sum() < without["strategy"].sum()
    assert with_costs["benchmark"].tolist() == without["benchmark"].tolist()

def test_later_prices_do_not_change_earlier_returns(example):
    """
    No look-ahead: a backtest that ends earlier gives the same returns on the sessions both have.
    """

    short, full = _returns(example, EARLIER), _returns(example)
    assert short.index[-1] == pd.Timestamp("2026-11-30") and len(full) > len(short)
    pd.testing.assert_series_equal(short["strategy"], full["strategy"].loc[short.index])

def test_without_gold_nothing_is_written(example, data_dir):
    """
    Without public gold the backtest stops instead of downloading, also for a strategy that downloads.
    """

    example.configure(data={"download": True})
    shutil.move(data_dir / "gold", data_dir / "moved")
    with pytest.raises(ValueError, match="public gold has no daily bars"):
        workflow_bt.run_backtest("strategy_example", now=NOW)
    assert list((example.folder / "records").iterdir()) == []
