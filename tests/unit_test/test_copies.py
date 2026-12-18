"""
test_copies.py - The files kept twice, so that oxs.live and oxs.backtesting
never import each other, and the backtest returns file they exchange.
"""

# %%
# Imports
import pandas as pd
import pytest

from oxs.backtesting.backtest_returns import write_backtest_returns
from oxs.live.backtest_returns import read_backtest_returns
from tests.schema_check import ROOT

# %%
# Copies

@pytest.mark.parametrize("first, second", [
    ("live/loader.py", "backtesting/loader.py"),
    ("backtesting/performance_metrics.py", "risk/post_trade/performance_metrics.py"),
    ("backtesting/report_table.py", "risk/post_trade/report_table.py")])
def test_copies_are_identical(first, second):
    """
    A change to one copy must be made in the other.
    """

    src = ROOT / "src" / "oxs"
    assert (src / first).read_text() == (src / second).read_text(), f"{first} and {second} differ: copy the change"

# %%
# Backtest Returns

def test_live_reads_what_the_last_backtest_wrote(tmp_path):
    """
    None before the first backtest; then the values and dates of the last
    one, exactly.
    """

    assert read_backtest_returns(tmp_path) is None
    first = pd.DataFrame({"strategy": [0.1], "benchmark": [0.2], "turnover": [0.3]},
                         index=pd.to_datetime(["2026-12-09"]))
    last = pd.DataFrame({"strategy": [1 / 3, -0.02], "benchmark": [0.0, 1e-9], "turnover": [0.5, 0.0]},
                        index=pd.to_datetime(["2026-12-10", "2026-12-11"]))
    write_backtest_returns(tmp_path, first)
    write_backtest_returns(tmp_path, last)
    pd.testing.assert_frame_equal(read_backtest_returns(tmp_path), last, check_freq=False, check_index_type=False)
