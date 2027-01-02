"""
test_workflow_ds.py - Unit tests of oxs.simulation.workflow.workflow_ds on a fake strategy.
"""

# %%
# Imports
import json
from datetime import date, datetime
from types import SimpleNamespace

import exchange_calendars as xcals
import pandas as pd
import pytest

from oxs.live import simulation_results
from oxs.simulation import __main__ as cli
from oxs.simulation.workflow import workflow_ds
from oxs.strategy_loader import loader
from tests.fakes import CT

# %%
# Constants

# Tuesday 2026-12-15 after the close; the strategy went live on Monday, in the middle of the month
NOW = datetime(2026, 12, 15, 17, 30, tzinfo=CT)
GO_LIVE = "2026-12-14"
MEMBER = "CONTFUT:MES:CME"
CAPITAL = 100_000

# %%
# Helpers

# run_daily_sim on a fake strategy
@pytest.fixture
def run(tmp_path, monkeypatch):
    """
    Function running run_daily_sim("demo") on gold up to `last`; returns
    (exit code, records folder). Prices rise 1 point a session from 6000.
    """

    records = tmp_path / "strategy" / "demo" / "records"
    records.mkdir(parents=True)

    # Run the daily simulation after a rebalance with this status
    def call(status="submitted", last="2026-12-15", now=NOW, weight=0.5, session=None, costs=None, reinvest=False,
             deployment=None):
        (records / f"{GO_LIVE}T1445-rebalance.json").write_text(
            json.dumps({"status": status, "exec_session": GO_LIVE}))

        # Prices that rise by 1 a day, up to the last gold day
        def fetch(config, start, end):
            assert config["data"]["download"] is False
            index = pd.DatetimeIndex(xcals.get_calendar("CMES").sessions_in_range(start, min(str(end), last)))
            days = (index - pd.Timestamp("2026-12-14")).days
            close = pd.DataFrame({MEMBER: 6000.0 + days}, index=index)
            frame = pd.concat({"open": close - 0.5, "high": close + 1, "low": close - 1, "close": close}, axis=1)
            frame.attrs["data_as_of"] = "2026-12-15T23:30:00+00:00"
            return frame

        strategy = SimpleNamespace(
            name="demo", folder=records.parent, calendar="CMES", paper={"order_type": "market", "capital": CAPITAL,
                                                                    "reinvest": reinvest},
            config={"params": {}, "rebalance": {"days": "M"}, "lookback_sessions": 20, "data": {"download": True},
                    "universe": [MEMBER], "costs": costs},
            data=SimpleNamespace(fetch=fetch),
            weights=SimpleNamespace(compute=lambda data, params: pd.DataFrame(weight, index=data.index,
                                                                              columns=[MEMBER])))
        monkeypatch.setattr(workflow_ds, "load_strategy", lambda name: strategy)
        monkeypatch.setattr(workflow_ds, "read_table", lambda table: (
            pd.DataFrame({"instrument_id": [MEMBER], "multiplier": [5.0], "min_tick": [0.25]}), []))
        monkeypatch.setattr(workflow_ds.storage, "code_version", lambda: "abc123")
        return workflow_ds.run_daily_sim("demo", session=session, now=now, deployment=deployment), records

    return call

# %%
# Run

def test_first_session_trades_from_an_empty_account(run):
    """
    On the go-live session nothing is held overnight and the trade earns
    open to close, although the month's rebalance day is long past.
    """

    code, records = run(now=datetime(2026, 12, 14, 17, 30, tzinfo=CT))
    pnl, positions = simulation_results.read_simulation(records)
    row = pnl.loc[GO_LIVE]
    assert code == 0 and len(pnl) == 1
    assert row["position_pnl"] == 0
    assert row["trade_pnl"] == pytest.approx(0.5 * CAPITAL * (6000 / 5999.5 - 1), abs=1e-5)
    assert row["return"] == pytest.approx(row["pnl"] / CAPITAL)
    assert positions["qty"].tolist() == pytest.approx([0.5 * CAPITAL / (6000 * 5)])
    assert positions["taken_at"].tolist() == ["2026-12-14T22:00:00Z"] and positions["slot"].isna().all()

def test_next_session_is_appended_and_earns_overnight(run):
    """
    The second run adds one session; its P&L is yesterday's contracts x the
    close-to-close move, so the two files fit together.
    """

    run(now=datetime(2026, 12, 14, 17, 30, tzinfo=CT))
    code, records = run()
    pnl, positions = simulation_results.read_simulation(records)
    assert code == 0 and [str(d.date()) for d in pnl.index] == [GO_LIVE, "2026-12-15"]
    assert pnl["position_pnl"].iloc[1] == pytest.approx(positions["qty"].iloc[0] * 1.0 * 5, abs=1e-5)
    assert pnl["trade_pnl"].iloc[1] == pytest.approx(0, abs=1e-5)

@pytest.mark.parametrize("reinvest", [False, True])
def test_second_session_return_is_over_the_equity(run, reinvest):
    """
    The second session's return is its P&L over capital plus the first
    session's P&L; with paper.reinvest its contracts are sized on that equity.
    """

    run(now=datetime(2026, 12, 14, 17, 30, tzinfo=CT), reinvest=reinvest)
    _, records = run(reinvest=reinvest)
    pnl, positions = simulation_results.read_simulation(records)
    equity = CAPITAL + pnl["pnl"].iloc[0]
    assert pnl["return"].iloc[1] == pytest.approx(pnl["pnl"].iloc[1] / equity)
    sized = equity if reinvest else CAPITAL
    assert positions["qty"].iloc[1] == pytest.approx(0.5 * sized / (6001 * 5))

def test_rerun_never_changes_a_session(run, capsys):
    """
    Other weights on the same session leave both files byte for byte.
    """

    _, records = run()
    before = {p.name: p.read_bytes() for p in records.glob("sim-*.csv")}
    code, _ = run(weight=0.1)
    assert code == 0 and len(before) == 2
    assert {p.name: p.read_bytes() for p in records.glob("sim-*.csv")} == before
    assert "already simulated" in capsys.readouterr().out

def test_missed_session_can_be_caught_up(run):
    """
    --session adds an earlier session after a later one; the reader sorts.
    """

    run()
    code, records = run(session=date(2026, 12, 14))
    pnl, _ = simulation_results.read_simulation(records)
    assert code == 0 and pnl.index.is_monotonic_increasing and len(pnl) == 2

@pytest.mark.parametrize("kwargs, code, message", [
    ({"status": "dry_run"}, 0, "not live yet"),
    ({"last": "2026-12-14"}, 1, "no gold for 2026-12-15"),
    ({"session": date(2026, 12, 16)}, 1, "not a completed session"),
    ({"session": date(2026, 12, 11)}, 0, "before the go-live session")])
def test_nothing_is_written(run, capsys, kwargs, code, message):
    """
    Not live, stale gold, or a session outside the live period.
    """

    got, records = run(**kwargs)
    assert got == code and message in capsys.readouterr().out
    assert not list(records.glob("sim-*.csv"))

def test_live_reads_the_files_the_simulation_writes():
    """
    The file names are kept twice, since the packages never import each other.
    """

    assert (simulation_results.SIM_PNL, simulation_results.SIM_POSITIONS) == (workflow_ds.SIM_PNL,
                                                                              workflow_ds.SIM_POSITIONS)

def test_costs_of_the_config_are_charged(run):
    """
    16.6653 contracts bought at 5999.5: commission on its own, slippage
    inside trade_pnl, and the assumptions next to them.
    """

    costs = {"commission_per_contract": 0.6, "slippage_ticks": 2}
    _, records = run(now=datetime(2026, 12, 14, 17, 30, tzinfo=CT), costs=costs)
    row = simulation_results.read_simulation(records)[0].loc[GO_LIVE]
    contracts = 0.5 * CAPITAL / (5999.5 * 5)
    assert row["commission"] == pytest.approx(contracts * 0.6, abs=1e-5)
    assert row["slippage"] == pytest.approx(contracts * 2 * 0.25 * 5, abs=1e-5)
    assert row["trade_pnl"] == pytest.approx(contracts * 0.5 * 5 - row["slippage"], abs=1e-5)
    assert row["pnl"] == pytest.approx(row["trade_pnl"] - row["commission"], abs=1e-5)
    assert (row["commission_per_contract"], row["slippage_ticks"]) == (0.6, 2)

def test_paper_and_live_deployments_have_their_own_simulation(run, tmp_path, monkeypatch):
    """
    A deployment is simulated from its own first round with its own capital, into its own records/, and its
    log line says whether the account is paper or live.
    """

    seen = []
    monkeypatch.setattr(workflow_ds, "print_event", lambda kind, fields: seen.append((kind, fields)))
    found = {}
    for mode, capital in (("paper", None), ("live", 50_000.0)):
        folder = tmp_path / "strategy" / "demo" / "deployments" / mode
        (folder / "records").mkdir(parents=True)
        (folder / "records" / "2026-12-15T1445-rebalance.json").write_text(
            json.dumps({"status": "submitted", "exec_session": "2026-12-15"}))
        d = workflow_ds.SimDeployment(id=f"demo_{mode}", strategy="demo", account=mode.upper(), mode=mode, folder=folder,
                                      capital=capital)
        code, shared = run(deployment=d)
        found[mode] = simulation_results.read_simulation(folder / "records")[0]
        assert code == 0 and not list(shared.glob("sim-*.csv"))
    assert [len(x) for x in found.values()] == [1, 1]
    assert found["live"]["pnl"].iloc[0] == pytest.approx(found["paper"]["pnl"].iloc[0] / 2, abs=1e-5)
    assert [(k, f["deployment"], f["trading_mode"], f["capital"]) for k, f in seen] == [
        ("daily_sim", "demo_paper", "paper", 100_000), ("daily_sim", "demo_live", "live", 50_000)]

# %%
# Command Line

def test_command_line_builds_the_deployment(monkeypatch):
    """
    The command of the schedule runs under the deployment: its account's lock, its folder and its mode.
    """

    seen = {}
    monkeypatch.setattr(cli, "run_task", lambda run, line, **owner: seen.update(owner) or 0)
    assert cli.main(["daily-sim", "strategy_example", "--deployment", "d1", "--account", "A", "--mode", "live",
                     "--folder", ".", "--capital", "5000"]) == 0
    d = seen["deployment"]
    assert (d.id, d.strategy, d.account, d.mode, d.capital) == ("d1", "strategy_example", "A", "live", 5000)
    assert d.folder == (loader.STRATEGY_ROOT / "strategy_example").resolve()
    seen.clear()
    assert cli.main(["daily-sim", "strategy_example"]) == 0 and seen == {"strategy": "strategy_example"}

@pytest.mark.parametrize("options", [["--mode", "paper"], ["--deployment", "d1"], ["--deployment", "d1", "--mode", "paper"],
                                     ["--deployment", "d1", "--account", "A", "--mode", "paper", "--folder", "../x"]])
def test_incomplete_deployment_is_refused(options):
    """
    A deployment without account or mode, or a folder outside the strategy, stops before anything runs.
    """

    with pytest.raises(SystemExit):
        cli.main(["daily-sim", "strategy_example", *options])
