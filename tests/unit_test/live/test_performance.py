"""
test_performance.py - Unit tests of oxs.live.runner.performance: live results
with and without the returns saved by the last backtest.
"""

# %%
# Imports
from datetime import date, datetime
from types import SimpleNamespace

import pandas as pd
import pytest

pytest.importorskip("matplotlib")

from oxs.backtesting.backtest_returns import write_backtest_returns  # noqa: E402
from oxs.live import runner  # noqa: E402
from tests.fakes import CT, FakeBroker  # noqa: E402

# %%
# Constants

# First live trade; the three sessions after it have live returns
FIRST = date(2026, 12, 8)
EQUITY = pd.Series([100000.0, 101000.0, 100500.0, 102000.0],
                   index=pd.to_datetime(["2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11"]))

# %%
# Helpers

# performance() on a fake strategy and broker
@pytest.fixture
def perform(tmp_path, monkeypatch):
    """
    Function running performance("demo") with a saved backtest of the given
    sessions (None for no file) and paper.mode; returns (code, cmp, info)
    where cmp and info are what the live report received.
    """

    folder = tmp_path / "strategy" / "demo"
    (folder / "records").mkdir(parents=True)

    def run(saved=None, mode="paper", equity=EQUITY):
        # data and weights are missing on purpose: performance must not compute anything
        strategy = SimpleNamespace(
            name="demo", folder=folder, calendar="CMES", timezone="America/Chicago",
            config={"rebalance": {"days": "D", "times": ["14:45"]}, "params": {}},
            paper={"mode": mode, "enabled": False, "capital": 100000, "account": "demo"})
        broker = FakeBroker(datetime(2026, 12, 14, 14, 50, tzinfo=CT))
        broker.equity_history = lambda start: equity
        broker.daily_closes = lambda ids, start, end: pd.DataFrame()
        if saved is not None:
            index = pd.to_datetime(saved)
            write_backtest_returns(folder / "records",
                                   pd.DataFrame({"strategy": 0.01, "benchmark": 0.0, "turnover": 0.0}, index=index))
        seen = {}

        def write_live_report(path, s, info, cmp, ex):
            seen.update(cmp=cmp, info=info)
            path.write_bytes(b"%PDF-")
            return path

        monkeypatch.setattr(runner, "load_strategy", lambda name: strategy)
        monkeypatch.setattr(runner, "make_broker", lambda s: broker)
        monkeypatch.setattr("oxs.risk.post_trade.live_report.write_live_report", write_live_report)
        code = runner.performance("demo", start=FIRST)
        return code, seen.get("cmp"), seen.get("info")

    return run

# %%
# Performance

def test_compares_up_to_the_last_backtest(perform, capsys):
    """
    The comparison covers the sessions of the saved backtest; later live
    sessions stay in the report and the output says how to extend it.
    """

    code, cmp, info = perform(saved=["2026-12-08", "2026-12-09", "2026-12-10"])
    assert code == 0 and len(cmp) == 3 and len(cmp.dropna()) == 2
    assert "Backtest comparison: 2 sessions through 2026-12-10" in info
    out = capsys.readouterr().out
    assert "over 3 sessions" in out
    assert "the last backtest ends 2026-12-10; run python -m oxs.backtesting demo" in out

def test_without_backtest_reports_live_only(perform, capsys):
    """
    No saved backtest: the report is still written, from live returns and fills.
    """

    code, cmp, info = perform()
    assert code == 0 and cmp["backtest"].isna().all() and "No backtest comparison" in info
    assert "fills and live returns only" in capsys.readouterr().out

def test_real_account_ignores_saved_backtest(perform):
    """
    Outside paper mode the saved returns are not read.
    """

    code, cmp, _ = perform(saved=["2026-12-09", "2026-12-10", "2026-12-11"], mode="live")
    assert code == 0 and cmp["backtest"].isna().all()

def test_too_few_live_sessions(perform, capsys):
    """
    Fewer than 2 live returns: nothing is written.
    """

    code, cmp, _ = perform(equity=EQUITY.iloc[:2])
    assert code == 1 and cmp is None
    assert "nothing to report" in capsys.readouterr().out
