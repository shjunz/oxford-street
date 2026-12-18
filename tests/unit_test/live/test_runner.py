"""
test_runner.py - Unit tests of the oxs.live.runner helpers: dates, run
records, session picking, the backtest gate and limit prices.
"""

# %%
# Imports
import json
from datetime import date, datetime
from types import SimpleNamespace

import pandas as pd
import pytest

from oxs.live import runner
from oxs.live.brokers.base import NY, MarketClock

# %%
# Constants

# CMES sessions around 2026-12-14
SESSIONS = [date(2026, 12, 9), date(2026, 12, 10), date(2026, 12, 11), date(2026, 12, 14), date(2026, 12, 15)]

# %%
# Helpers

# Strategy folder under tmp_path/strategy/demo
@pytest.fixture
def strategy(tmp_path):
    """
    SimpleNamespace strategy with its folder at tmp_path/strategy/demo, so
    printed paths are relative to tmp_path.
    """

    folder = tmp_path / "strategy" / "demo"
    folder.mkdir(parents=True)
    return SimpleNamespace(name="demo", folder=folder, config={"params": {}, "rebalance": {"days": "D"}}, paper={})

# Run record of one round
def _record(status="dry_run", mode="dry_run", exec_session="2026-12-14", slot="14:45"):
    """
    Minimal rebalance record.
    """

    return {"strategy": "demo", "mode": mode, "exec_session": exec_session, "slot": slot, "status": status}

# Market clock at a moment
def _clock(moment, is_open=True, session=None, next_open=None):
    """
    MarketClock at `moment`.
    """

    return MarketClock(moment, is_open, next_open or moment, moment, session)

# %%
# Dates And Records

def test_parse_date():
    """
    YYYY-MM-DD gives a date, None or "" gives None, anything else raises.
    """

    assert runner.parse_date("2026-12-14") == date(2026, 12, 14)
    assert runner.parse_date(None) is None and runner.parse_date("") is None
    with pytest.raises(ValueError):
        runner.parse_date("14/12/2026")

def test_round_key():
    """
    The round key joins the execution session and the slot without its colon.
    """

    assert runner._round_key(_record(slot="09:00")) == "2026-12-14T0900"

def test_write_record_names_file_by_round(strategy, capsys):
    """
    The record goes to records/{round}-rebalance.json and the printed path
    is relative to the repository root.
    """

    path = runner._write_record(strategy, _record())
    assert path == strategy.folder / "records" / "2026-12-14T1445-rebalance.json"
    assert json.loads(path.read_text())["status"] == "dry_run"
    assert "record: strategy/demo/records/2026-12-14T1445-rebalance.json" in capsys.readouterr().out

@pytest.mark.parametrize("old_status", ["submitted", "partial"])
def test_dry_run_never_overwrites_a_submitted_round(strategy, old_status):
    """
    A dry run or blocked record leaves a submitted round's record alone; a
    second submit run replaces it.
    """

    runner._write_record(strategy, _record(status=old_status, mode="submit"))
    assert runner._write_record(strategy, _record(status="blocked")) is None
    path = strategy.folder / "records" / "2026-12-14T1445-rebalance.json"
    assert json.loads(path.read_text())["status"] == old_status
    runner._write_record(strategy, _record(status="blocked", mode="submit"))
    assert json.loads(path.read_text())["status"] == "blocked"

def test_dry_run_overwrites_a_dry_run(strategy):
    """
    Re-running a dry run of the same round replaces its record.
    """

    runner._write_record(strategy, _record(status="dry_run"))
    assert runner._write_record(strategy, _record(status="blocked")) is not None

def test_first_exec_from_submitted_records(strategy):
    """
    The first live trade is the earliest submitted or partial round; dry
    runs and blocked runs do not count.
    """

    (strategy.folder / "records").mkdir()
    assert runner._first_exec(strategy) is None
    runner._write_record(strategy, _record(status="dry_run", exec_session="2026-12-01"))
    runner._write_record(strategy, _record(status="partial", mode="submit", exec_session="2026-12-10"))
    runner._write_record(strategy, _record(status="submitted", mode="submit", exec_session="2026-12-14"))
    assert runner._first_exec(strategy) == date(2026, 12, 10)

# %%
# Step 1: Sessions

def test_asof_picks_next_session():
    """
    --asof is the signal session and the next session executes.
    """

    clock = _clock(datetime(2026, 12, 15, 10, 0, tzinfo=NY))
    assert runner._pick_sessions(clock, SESSIONS, date(2026, 12, 11), False) == (date(2026, 12, 11),
                                                                                  date(2026, 12, 14))

@pytest.mark.parametrize("asof, submit, match", [
    (date(2026, 12, 11), True, "dry runs only"),
    (date(2026, 12, 12), False, "not a trading session"),
])
def test_asof_errors(asof, submit, match):
    """
    --asof with --submit, or on a non-session, raises ValueError.
    """

    with pytest.raises(ValueError, match=match):
        runner._pick_sessions(_clock(datetime(2026, 12, 15, 10, 0, tzinfo=NY)), SESSIONS, asof, submit)

def test_clock_session_executes():
    """
    The clock's session executes and the session before it is the signal,
    across a weekend.
    """

    clock = _clock(datetime(2026, 12, 13, 18, 30, tzinfo=NY), session=date(2026, 12, 14))
    assert runner._pick_sessions(clock, SESSIONS, None, True) == (date(2026, 12, 11), date(2026, 12, 14))

def test_without_clock_session_closed_market_uses_next_open():
    """
    A broker clock without a session uses today if open, else the next open.
    """

    saturday = datetime(2026, 12, 12, 12, 0, tzinfo=NY)
    clock = _clock(saturday, is_open=False, next_open=datetime(2026, 12, 14, 9, 30, tzinfo=NY))
    assert runner._pick_sessions(clock, SESSIONS, None, False) == (date(2026, 12, 11), date(2026, 12, 14))
    clock = _clock(datetime(2026, 12, 15, 10, 0, tzinfo=NY), is_open=True)
    assert runner._pick_sessions(clock, SESSIONS, None, False) == (date(2026, 12, 14), date(2026, 12, 15))

# %%
# Step 3: Weights

def test_strategy_weights_reads_lookback_sessions(strategy):
    """
    data.fetch starts lookback_sessions sessions back (the signal session
    included), clipped at the first known session; no data gives no weights.
    """

    calls = []
    strategy.data = SimpleNamespace(fetch=lambda config, start, end: calls.append((start, end)) or None)
    strategy.config["lookback_sessions"] = 3
    assert runner._strategy_weights(strategy, SESSIONS, date(2026, 12, 14), date(2026, 12, 15)) == (None, None)
    strategy.config["lookback_sessions"] = 50
    runner._strategy_weights(strategy, SESSIONS, date(2026, 12, 14), date(2026, 12, 15))
    assert calls == [(date(2026, 12, 10), date(2026, 12, 15)), (date(2026, 12, 9), date(2026, 12, 15))]

# %%
# Step 4: Backtest Gate

def test_backtest_gate_without_weights(strategy):
    """
    No weights blocks the run.
    """

    assert runner._backtest_gate(strategy, _record(), date(2026, 12, 11), None, None) == \
        ["backtest: no weights to backtest"]

def test_backtest_gate_reports_errors_as_failures(strategy, monkeypatch):
    """
    An exception in the backtest becomes one failure line; a backtest
    shorter than 2 sessions blocks too.
    """

    data = pd.DataFrame({"x": [1.0]}, index=pd.to_datetime(["2026-12-11"]))

    def boom(*args):
        raise KeyError("close")

    monkeypatch.setattr(runner, "_backtest", boom)
    assert runner._backtest_gate(strategy, _record(), date(2026, 12, 11), data, data) == \
        ["backtest: KeyError: 'close'"]
    monkeypatch.setattr(runner, "_backtest", lambda *args: data)
    assert runner._backtest_gate(strategy, _record(), date(2026, 12, 11), data, data) == \
        ["backtest: fewer than 2 sessions with positions"]

def test_backtest_gate_cuts_at_signal_session(strategy, monkeypatch):
    """
    Rows after the signal session (the execution session's bar so far)
    are not backtested.
    """

    seen = []
    index = pd.to_datetime(["2026-12-10", "2026-12-11", "2026-12-14"])
    data = pd.DataFrame({"x": [1.0, 2.0, 3.0]}, index=index)
    monkeypatch.setattr(runner, "_backtest",
                        lambda s, d, f: seen.append((d.index.max(), f.index.max())) or d.iloc[:1])
    runner._backtest_gate(strategy, _record(), date(2026, 12, 11), data, data)
    assert seen == [(pd.Timestamp("2026-12-11"), pd.Timestamp("2026-12-11"))]

# %%
# Step 6: Limit Prices

def test_limit_prices_scale_to_contract_prices(strategy):
    """
    Each contract's limit is its price times the strategy's limit / close
    ratio of its product; held contracts are included and contracts
    without a price or a ratio are left out.
    """

    index = pd.to_datetime(["2026-12-11"])
    data = pd.concat({"close": pd.DataFrame({"MES": [100.0], "MGC": [200.0]}, index=index)}, axis=1)
    strategy.weights = SimpleNamespace(limit_prices=lambda d, p: pd.DataFrame({"MES": [99.0], "MGC": [None]},
                                                                              index=index))
    snapshot = {"contracts": {"CONTFUT:MES:CME": {"instrument_id": "1003", "product": "MES"},
                              "CONTFUT:MGC:COMEX": {"instrument_id": "1402", "product": "MGC"}},
                "held": {"1002": {"instrument_id": "1002", "product": "MES"},
                         "1100": {"instrument_id": "1100", "product": "MES"}},
                "prices": {"1003": 6000.0, "1402": 2000.0, "1002": 5990.0}}
    assert runner._limit_prices(strategy, data, snapshot) == {"1003": 5940.0, "1002": 5930.1}

def test_limit_prices_without_last_row(strategy):
    """
    No limit row for the last data session gives no limits.
    """

    data = pd.concat({"close": pd.DataFrame({"MES": [100.0]}, index=pd.to_datetime(["2026-12-11"]))}, axis=1)
    strategy.weights = SimpleNamespace(limit_prices=lambda d, p: pd.DataFrame({"MES": [99.0]},
                                                                              index=pd.to_datetime(["2026-12-10"])))
    assert runner._limit_prices(strategy, data, {"contracts": {}, "held": {}, "prices": {}}) == {}

# %%
# Halt

@pytest.mark.parametrize("flatten, call", [(False, "cancel_all"), (True, "close_all_positions")])
def test_halt_calls_broker(strategy, monkeypatch, flatten, call):
    """
    halt cancels open orders; flatten closes every position.
    """

    calls = []
    broker = SimpleNamespace(cancel_all=lambda: calls.append("cancel_all"),
                             close_all_positions=lambda: calls.append("close_all_positions"))
    monkeypatch.setattr(runner, "load_strategy", lambda name: strategy)
    monkeypatch.setattr(runner, "make_broker", lambda s: broker)
    assert runner.halt("demo", flatten=flatten) == 0
    assert calls == [call]

# %%
# Status

def test_status_lists_only_this_strategys_orders(strategy, monkeypatch, capsys):
    """
    status leaves out the orders of a strategy whose name only starts with
    this one's (demo-x for demo).
    """

    from oxs.live.brokers.base import AccountState, OrderRecord

    orders = [OrderRecord(cid, "MESH7", "buy", 1.0, 1.0, 100.0, "filled", None)
              for cid in ("demo-2026-12-14T1445-MESH7-open", "demo-x-2026-12-14T1445-MESH7-open")]
    broker = SimpleNamespace(account=lambda: AccountState(1.0, 1.0, True, False, False, "ok"),
                             positions=lambda: {},
                             clock=lambda: _clock(datetime(2026, 12, 14, 15, 0, tzinfo=NY)),
                             orders_with_prefix=lambda prefix, since: [o for o in orders
                                                                       if o.client_order_id.startswith(prefix)])
    strategy.paper = {"account": "DEMO"}
    monkeypatch.setattr(runner, "load_strategy", lambda name: strategy)
    monkeypatch.setattr(runner, "make_broker", lambda s: broker)
    assert runner.status("demo") == 0
    out = capsys.readouterr().out
    assert "demo-2026-12-14T1445-MESH7-open" in out and "demo-x-" not in out
