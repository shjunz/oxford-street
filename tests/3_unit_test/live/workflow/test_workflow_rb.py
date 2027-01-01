"""
test_workflow_rb.py - Unit tests of the rebalance steps of
oxs.live.workflow.workflow_rb (run records, session picking, weights, limit
prices), the date and round helpers of oxs.live.shared and the status command
of oxs.live.operations.
"""

# %%
# Imports
import json
from datetime import date, datetime
from types import SimpleNamespace

import pandas as pd
import pytest

from oxs.broker_interface.base import NY, MarketClock
from oxs.live import operations, shared
from oxs.live.workflow import workflow_pf, workflow_rb
from tests.fakes import deployed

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
    return deployed(SimpleNamespace(name="demo", folder=folder, config={"params": {}, "rebalance": {"days": "D"}},
                                    paper={"account": "DEMO"}))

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

    assert shared.parse_date("2026-12-14") == date(2026, 12, 14)
    assert shared.parse_date(None) is None and shared.parse_date("") is None
    with pytest.raises(ValueError, match="14/12/2026"):
        shared.parse_date("14/12/2026")

def test_round_key():
    """
    The round key joins the execution session and the slot without its colon.
    """

    assert workflow_rb._round_key(_record(slot="09:00")) == "2026-12-14T0900"

def test_write_record_names_file_by_round(strategy, capsys):
    """
    The record goes to records/{round}-rebalance.json and the printed path
    is relative to the repository root.
    """

    path = workflow_rb._write_record(strategy, _record())
    assert path == strategy.folder / "records" / "2026-12-14T1445-rebalance.json"
    assert json.loads(path.read_text())["status"] == "dry_run"
    assert "record: strategy/demo/records/2026-12-14T1445-rebalance.json" in capsys.readouterr().out

@pytest.mark.parametrize("old_status", ["submitted", "partial"])
def test_only_a_sent_round_overwrites_a_sent_round(strategy, old_status):
    """
    A dry run and a blocked --submit run leave a submitted round's record
    alone, so the go-live session stays known; a second run that sent orders
    replaces it.
    """

    workflow_rb._write_record(strategy, _record(status=old_status, mode="submit"))
    assert workflow_rb._write_record(strategy, _record(status="blocked")) is None
    path = strategy.folder / "records" / "2026-12-14T1445-rebalance.json"
    assert json.loads(path.read_text())["status"] == old_status
    assert workflow_rb._write_record(strategy, _record(status="blocked", mode="submit")) is None
    assert json.loads(path.read_text())["status"] == old_status
    assert workflow_pf._first_exec(strategy) == date(2026, 12, 14)
    new_status = "partial" if old_status == "submitted" else "submitted"
    workflow_rb._write_record(strategy, _record(status=new_status, mode="submit"))
    assert json.loads(path.read_text())["status"] == new_status

@pytest.mark.parametrize("mode, status, printed", [
    ("submit", "submitted", 0.0), ("submit", "partial", 1.0), ("submit", "blocked", 1.0), ("dry_run", "blocked", None),
])
def test_submit_record_prints_the_rebalance_metric(strategy, capsys, monkeypatch, mode, status, printed):
    """
    On S3 a --submit round prints RebalanceFailed: 1 if blocked or partly
    rejected, 0 if sent; a dry run prints none (AD-54).
    """

    monkeypatch.setattr(workflow_rb.storage, "BUCKET", "demo-bucket")
    monkeypatch.setattr(workflow_rb.storage, "save", lambda path, body, producer: None)
    workflow_rb._write_record(strategy, _record(status=status, mode=mode))
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    expected = [] if printed is None else [{"oxs_metric": "RebalanceFailed", "strategy": "demo", "deployment": "demo",
                                            "account": "DEMO", "value": printed}]
    assert [x for x in lines if "oxs_metric" in x] == expected
    event, = [x for x in lines if x.get("oxs_event") == "rebalance"]
    assert (event["deployment"], event["account"], event["status"]) == ("demo", "DEMO", status)

def test_dry_run_overwrites_a_dry_run(strategy):
    """
    Re-running a dry run of the same round replaces its record.
    """

    workflow_rb._write_record(strategy, _record(status="dry_run"))
    assert workflow_rb._write_record(strategy, _record(status="blocked")) is not None

def test_first_exec_from_submitted_records(strategy):
    """
    The first live trade is the earliest submitted or partial round; dry
    runs and blocked runs do not count.
    """

    (strategy.folder / "records").mkdir()
    assert workflow_pf._first_exec(strategy) is None
    workflow_rb._write_record(strategy, _record(status="dry_run", exec_session="2026-12-01"))
    workflow_rb._write_record(strategy, _record(status="partial", mode="submit", exec_session="2026-12-10"))
    workflow_rb._write_record(strategy, _record(status="submitted", mode="submit", exec_session="2026-12-14"))
    assert workflow_pf._first_exec(strategy) == date(2026, 12, 10)

# %%
# Step 1: Sessions

def test_asof_picks_next_session():
    """
    --asof is the signal session and the next session executes.
    """

    clock = _clock(datetime(2026, 12, 15, 10, 0, tzinfo=NY))
    assert workflow_rb._pick_sessions(clock, SESSIONS, date(2026, 12, 11), False) == (date(2026, 12, 11),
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
        workflow_rb._pick_sessions(_clock(datetime(2026, 12, 15, 10, 0, tzinfo=NY)), SESSIONS, asof, submit)

def test_clock_session_executes():
    """
    The clock's session executes and the session before it is the signal,
    across a weekend.
    """

    clock = _clock(datetime(2026, 12, 13, 18, 30, tzinfo=NY), session=date(2026, 12, 14))
    assert workflow_rb._pick_sessions(clock, SESSIONS, None, True) == (date(2026, 12, 11), date(2026, 12, 14))

def test_without_clock_session_closed_market_uses_next_open():
    """
    A broker clock without a session uses today if open, else the next open.
    """

    saturday = datetime(2026, 12, 12, 12, 0, tzinfo=NY)
    clock = _clock(saturday, is_open=False, next_open=datetime(2026, 12, 14, 9, 30, tzinfo=NY))
    assert workflow_rb._pick_sessions(clock, SESSIONS, None, False) == (date(2026, 12, 11), date(2026, 12, 14))
    clock = _clock(datetime(2026, 12, 15, 10, 0, tzinfo=NY), is_open=True)
    assert workflow_rb._pick_sessions(clock, SESSIONS, None, False) == (date(2026, 12, 14), date(2026, 12, 15))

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
    assert workflow_rb._strategy_weights(strategy, SESSIONS, date(2026, 12, 14), date(2026, 12, 15)) == (None, None)
    strategy.config["lookback_sessions"] = 50
    workflow_rb._strategy_weights(strategy, SESSIONS, date(2026, 12, 14), date(2026, 12, 15))
    assert calls == [(date(2026, 12, 10), date(2026, 12, 15)), (date(2026, 12, 9), date(2026, 12, 15))]

# %%
# Step 4: Pre-Trade

def test_no_data_blocks_the_run(strategy):
    """
    data.fetch returning None is a failure line, not an exception.
    """

    weights, failures = workflow_rb._signal_weights(strategy, None, None, date(2026, 12, 11))
    assert failures == ["data is empty"] and len(weights) == 0

# %%
# Step 5: Limit Prices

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
    assert workflow_rb._limit_prices(strategy, data, snapshot) == {"1003": 5940.0, "1002": 5930.1}

def test_limit_prices_without_last_row(strategy):
    """
    No limit row for the last data session gives no limits.
    """

    data = pd.concat({"close": pd.DataFrame({"MES": [100.0]}, index=pd.to_datetime(["2026-12-11"]))}, axis=1)
    strategy.weights = SimpleNamespace(limit_prices=lambda d, p: pd.DataFrame({"MES": [99.0]},
                                                                              index=pd.to_datetime(["2026-12-10"])))
    assert workflow_rb._limit_prices(strategy, data, {"contracts": {}, "held": {}, "prices": {}}) == {}

# %%
# Status

def test_status_lists_only_this_strategys_orders(strategy, monkeypatch, capsys):
    """
    status leaves out the orders of a strategy whose name only starts with
    this one's (demo-x for demo).
    """

    from oxs.broker_interface.base import AccountState, OrderRecord

    orders = [OrderRecord(cid, "MESH7", "buy", 1.0, 1.0, 100.0, "filled", None)
              for cid in ("demo-2026-12-14T1445-MESH7-open", "demo-x-2026-12-14T1445-MESH7-open")]
    broker = SimpleNamespace(account=lambda: AccountState(1.0, 1.0, True, False, False, "ok"),
                             positions=lambda: {},
                             clock=lambda: _clock(datetime(2026, 12, 14, 15, 0, tzinfo=NY)),
                             orders_with_prefix=lambda prefix, since: [o for o in orders
                                                                       if o.client_order_id.startswith(prefix)])
    strategy.paper = {"account": "DEMO"}
    monkeypatch.setattr(shared, "load_strategy", lambda name: strategy)
    for module in (workflow_rb, workflow_pf, operations):
        monkeypatch.setattr(module, "make_broker", lambda s, command="rebalance": broker)
    assert operations.status("demo") == 0
    out = capsys.readouterr().out
    assert "demo-2026-12-14T1445-MESH7-open" in out and "demo-x-" not in out
