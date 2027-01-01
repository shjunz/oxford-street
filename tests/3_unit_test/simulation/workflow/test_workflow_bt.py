"""
test_workflow_bt.py - Unit tests of oxs.simulation.workflow.workflow_bt on a fake
strategy.
"""

# %%
# Imports
from datetime import datetime
from types import SimpleNamespace

import exchange_calendars as xcals
import pandas as pd
import pytest

pytest.importorskip("matplotlib")

from oxs.simulation.workflow import workflow_bt  # noqa: E402
from tests.fakes import CT  # noqa: E402

# %%
# Constants

# Monday 2026-12-14 during the session: the last completed session is Friday 2026-12-11
NOW = datetime(2026, 12, 14, 14, 50, tzinfo=CT)

# %%
# Helpers

# run_backtest on a fake strategy
@pytest.fixture
def run(tmp_path, monkeypatch):
    """
    Function running run_backtest("demo") on gold covering gold_start to
    gold_end; returns (exit code, data.fetch calls, records folder).
    """

    folder = tmp_path / "strategy" / "demo"
    folder.mkdir(parents=True)

    # Run the backtest of a strategy with these weights and gold days
    def call(weight=0.5, gold=("2026-09-01", "2026-12-11"), **config):
        calls = []

        # Prices of the gold days; remembers each request
        def fetch(cfg, start, end):
            calls.append((cfg["data"], start.isoformat(), end.isoformat()))
            if gold is None:
                return None
            index = pd.DatetimeIndex(xcals.get_calendar("CMES").sessions_in_range(*gold))
            close = pd.DataFrame({"A": range(100, 100 + len(index))}, index=index, dtype=float)
            return pd.concat({f: close for f in ("open", "high", "low", "close")}, axis=1)

        strategy = SimpleNamespace(
            name="demo", folder=folder, calendar="CMES", timezone="America/Chicago", paper={"order_type": "market"},
            config={"params": {}, "universe": ["A"], "rebalance": {"days": "D"}, "lookback_sessions": 20,
                    "data": {"download": True}, "backtest_start": "2026-09-01", **config},
            data=SimpleNamespace(fetch=fetch),
            weights=SimpleNamespace(compute=lambda data, params: pd.DataFrame(weight, index=data.index,
                                                                              columns=["A"])))
        monkeypatch.setattr(workflow_bt, "load_strategy", lambda name: strategy)
        return workflow_bt.run_backtest("demo", now=NOW), calls, folder / "records"

    return call

# %%
# Run

def test_writes_report_and_returns_without_download(run, capsys):
    """
    The run reads gold from backtest_start to the last completed session
    with download off, and writes the PDF and the returns.
    """

    code, calls, records = run()
    assert code == 0 and calls == [({"download": False}, "2026-09-01", "2026-12-11")]
    names = sorted(p.name for p in records.iterdir())
    assert len(names) == 2 and names[1] == "backtest-returns.csv"
    assert names[0].startswith("2026-12-11-backtest_FULL-") and names[0].endswith("-20261211.pdf")
    assert "WARNING" not in capsys.readouterr().out

def test_without_backtest_start_uses_lookback(run):
    """
    Without backtest_start the last lookback_sessions sessions are read.
    """

    _, calls, _ = run(backtest_start=None)
    sessions = xcals.get_calendar("CMES").sessions_in_range(*calls[0][1:])
    assert len(sessions) == 20

def test_warns_when_gold_is_short(run, capsys):
    """
    Gold starting after backtest_start or ending before the last session is
    reported; the PDF is named after the last bar.
    """

    code, _, records = run(gold=("2026-10-01", "2026-12-09"))
    out = capsys.readouterr().out
    assert code == 0 and "gold starts 2026-10-01" in out and "gold ends 2026-12-09" in out
    assert next(records.glob("*.pdf")).name.startswith("2026-12-09-backtest_")

@pytest.mark.parametrize("kwargs, message", [({"gold": None}, "no gold"), ({"weight": 0.0}, "fewer than 2 sessions")])
def test_nothing_to_backtest(run, capsys, kwargs, message):
    """
    No gold or no positions exits 1 and writes nothing.
    """

    code, _, records = run(**kwargs)
    assert code == 1 and not records.exists()
    assert message in capsys.readouterr().out
