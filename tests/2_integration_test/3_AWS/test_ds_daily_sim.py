"""
test_ds_daily_sim.py - Integration tests of oxs.simulation.workflow.workflow_ds.run_daily_sim: strategy_example on the
gold of a data update, simulated session by session after the strategy went live.
"""

# %%
# Imports
import json
from datetime import date, datetime

import pytest

pytest.importorskip("matplotlib")

from oxs.etl.extraction.market import extract_market
from oxs.etl.extraction.market.ibkr.extract_ibkr import IBKRMarket
from oxs.etl.transform.market import transform_market
from oxs.etl.transform.market.ibkr.transform_ibkr import IBKRTransform
from oxs.live.backtest_returns import read_backtest_returns
from oxs.live.simulation_results import read_simulation
from oxs.simulation.workflow import workflow_bt, workflow_ds
from tests.fakes import CATALOG, CT, FIRST_BAR, FakeIB

# %%
# Constants

# Live since Thursday 2026-12-10; the daily simulation runs after each close
SESSIONS = ("2026-12-10", "2026-12-11")

# paper.capital of strategy_example
CAPITAL = 300_000

# %%
# Helpers

# Daily simulation after the close of a session
def _simulate(session):
    """
    Run the daily simulation of strategy_example at 17:30 Chicago time on the day of the session.
    """

    return workflow_ds.run_daily_sim("strategy_example", now=datetime.fromisoformat(f"{session}T17:30").replace(tzinfo=CT))

# strategy_example with its first submitted round
@pytest.fixture
def live(example):
    """
    records/ folder of strategy_example, live since the first of SESSIONS.
    """

    records = example.folder / "records"
    (records / f"{SESSIONS[0]}T1445-rebalance.json").write_text(
        json.dumps({"status": "submitted", "exec_session": SESSIONS[0]}))
    return records

# %%
# Sessions

def test_each_session_is_added_after_its_close(live):
    """
    One P&L row per session since the strategy went live, and the top 3 members held at about 30% each.
    """

    assert [_simulate(s) for s in SESSIONS] == [0, 0]
    pnl, positions = read_simulation(live)
    held = positions[(positions["session"] == SESSIONS[1]) & (positions["qty"] != 0)]
    assert [str(d.date()) for d in pnl.index] == list(SESSIONS)
    assert held["market_value"].tolist() == pytest.approx([0.3 * CAPITAL] * 3, rel=0.1)

def test_same_return_as_the_backtest(live):
    """
    Same code and same gold: once the positions are built, a session earns what the backtest earns on it.
    """

    for session in SESSIONS:
        _simulate(session)
    workflow_bt.run_backtest("strategy_example", now=datetime(2026, 12, 11, 17, 30, tzinfo=CT))
    simulated = read_simulation(live)[0].loc[SESSIONS[1], "pnl"] / CAPITAL
    assert simulated == pytest.approx(read_backtest_returns(live).loc[SESSIONS[1], "strategy"], abs=1e-6)

def test_revised_prices_leave_written_sessions_alone(live, download_clock):
    """
    A later data update that revises the prices changes the gold, not the sessions already simulated.
    """

    _simulate(SESSIONS[1])
    before = {p.name: p.read_bytes() for p in live.glob("sim-*.csv")}
    revised = FakeIB()
    revised.scale = {("MES", "CME"): 1.05}
    download_clock(datetime(2026, 12, 14, 16, 45, tzinfo=CT))
    paths = extract_market.download(IBKRMarket(revised), list(CATALOG), FIRST_BAR, today=date(2026, 12, 14))
    counts = transform_market.build_gold(IBKRTransform(), paths)
    assert counts["daily_bar"] > 0 and len(before) == 2
    assert _simulate(SESSIONS[1]) == 0
    assert {p.name: p.read_bytes() for p in live.glob("sim-*.csv")} == before

def test_strategy_that_is_not_live_is_skipped(example, capsys):
    """
    Without a submitted rebalance nothing is simulated, and the run is not a failure.
    """

    assert _simulate(SESSIONS[1]) == 0
    assert "not live yet" in capsys.readouterr().out
    assert list((example.folder / "records").iterdir()) == []
