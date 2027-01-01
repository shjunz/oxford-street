"""
test_trading_round.py - End-to-end tests of a whole trading round through the
command line: data update into gold, strategy weights, pre-trade checks,
orders and the run record, plus the separate backtest command, with IB Gateway and the broker
replaced by fakes and every file in a temporary folder.
"""

# %%
# Imports
import json
import shutil
from datetime import date, datetime

import pytest
import yaml

pytest.importorskip("ib_async")
pytest.importorskip("matplotlib")

from oxs.etl.gold import read_table
from oxs.etl.workflow import workflow_md
from oxs.live import __main__ as cli
from oxs.live import operations
from oxs.live.backtest_returns import read_backtest_returns
from oxs.live.workflow import workflow_pf, workflow_rb
from oxs.simulation import __main__ as backtest_cli
from oxs.strategy_loader import loader
from tests.fakes import CATALOG, CT, FIRST_BAR, FakeBroker, FakeIB
from tests.schema_check import schema_errors

# %%
# Constants

# Strategy files copied into the temporary strategy folder
STRATEGY_FILES = ("config.yaml", "data.py", "weights.py")

# Clock of the run: Monday 2026-12-14, five minutes after the 14:45 slot
NOW = datetime(2026, 12, 14, 14, 50, tzinfo=CT)

# Rebalance rule of these rounds, whatever strategy_example ships with: the first session of the month at 14:45
REBALANCE = {"days": "M", "times": ["14:45"], "timezone": "America/Chicago", "window_minutes": 10}

# %%
# Helpers

# strategy_example copied into tmp_path, with IB Gateway and the broker faked
@pytest.fixture
def round_env(tmp_path, data_dir, monkeypatch):
    """
    Copy strategy_example (without its records) to tmp_path/strategy, point
    the loader at it, let data.py download from FakeIB into the temporary
    gold, and give the runner a FakeBroker at NOW. The copy has no shared
    features.

    Returns
    -------
    env : dict
        folder (the copied strategy folder), brokers (every FakeBroker
        made, in order), config() to read config.yaml and
        set_config(**changes) to merge changes into its top-level blocks.
    """

    from oxs.live.brokers import ibkr

    source = loader.STRATEGY_ROOT / "strategy_example"
    folder = tmp_path / "strategy" / "strategy_example"
    folder.mkdir(parents=True)
    for name in STRATEGY_FILES:
        shutil.copy(source / name, folder / name)
    # The registry as shipped: one deployment strategy_example in the strategy folder itself
    shutil.copy(loader.STRATEGY_ROOT / "deployments.yaml", tmp_path / "strategy" / "deployments.yaml")
    # No shared features: these rounds run without the nightly data_update that computes them; the rebalance rule is fixed
    content = yaml.safe_load((folder / "config.yaml").read_text())
    data = {k: v for k, v in content["data"].items() if k != "bar_minutes"}  # daily bars: 14:45 is off a 30-minute bar
    (folder / "config.yaml").write_text(yaml.safe_dump({**content, "features": None, "rebalance": REBALANCE,
                                                        "data": data}))
    monkeypatch.setattr(loader, "STRATEGY_ROOT", tmp_path / "strategy")
    monkeypatch.setattr(loader, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(ibkr, "settings", lambda account, command="rebalance": {"account": account, "command": command})
    monkeypatch.setattr(ibkr, "connect", lambda s: FakeIB())
    brokers = []
    for module in (workflow_rb, workflow_pf, operations):
        monkeypatch.setattr(module, "make_broker",
                            lambda s, command="rebalance": brokers.append(FakeBroker(NOW, margin_per_contract=10.0)) or brokers[-1])

    # Settings of the strategy copy
    def config():
        return yaml.safe_load((folder / "config.yaml").read_text())

    # Change some settings of the strategy copy
    def set_config(**changes):
        current = config()
        for key, value in changes.items():
            current[key] = {**current[key], **value} if isinstance(value, dict) else value
        (folder / "config.yaml").write_text(yaml.safe_dump(current))

    return {"folder": folder, "brokers": brokers, "config": config, "set_config": set_config}

# Nightly data update before the round
@pytest.fixture
def nightly(round_env):
    """
    Run the nightly IBKR data update for every CATALOG product from
    FIRST_BAR, as the scheduled data_update does before trading rounds.
    """

    workflow_md.update(FakeIB(), list(CATALOG), FIRST_BAR)

# The newest run record of the copied strategy
def _record(folder):
    """
    Parsed newest records/*-rebalance.json.
    """

    return json.loads(sorted((folder / "records").glob("*-rebalance.json"))[-1].read_text())

# %%
# Dry Run

def test_dry_run_round(round_env, nightly):
    """
    rebalance --force on a non-month-end session downloads the universe into
    gold and writes a dry-run record with whole-contract orders for top_n
    members; no order is sent and no backtest runs.
    """

    folder = round_env["folder"]
    assert cli.main(["rebalance", "strategy_example", "--force"]) == 0
    record = _record(folder)
    assert record["status"] == "dry_run" and record["failures"] == []
    assert (record["signal_session"], record["exec_session"], record["slot"]) == ("2026-12-11", "2026-12-14",
                                                                                    "14:45")
    assert len(record["targets"]) == 3 and len(record["orders"]) == 3
    assert all(o["side"] == "buy" and o["reason"] == "open" and o["qty"] > 0 for o in record["orders"])
    assert all(o["client_order_id"].startswith("strategy_example-2026-12-14T1445-") for o in record["orders"])
    assert {i["key"] for i in record["gold_inputs"]} >= {"gold/instrument/instrument.parquet",
                                                         "gold/daily_bar/year=2026/daily_bar.parquet"}
    assert record["data_as_of"]
    assert "backtest_report" not in record and list((folder / "records").glob("*backtest*")) == []
    assert schema_errors("run-record", record) == []
    assert round_env["brokers"][0].submitted == []
    ids = set(read_table("instrument")[0]["instrument_id"].astype(str))
    assert "CONTFUT:MES:CME" in ids and "1003" in ids

def test_month_rule_skips_without_force(round_env, capsys):
    """
    Without --force a dry run on a non-month-end signal session does nothing.
    """

    assert cli.main(["rebalance", "strategy_example"]) == 0
    assert "not a rebalance session" in capsys.readouterr().out
    assert not (round_env["folder"] / "records").exists()

def test_asof_dry_run(round_env):
    """
    --asof runs the round for a past signal session on data up to it.
    """

    assert cli.main(["rebalance", "strategy_example", "--asof", "2026-11-30", "--force"]) == 0
    record = _record(round_env["folder"])
    assert (record["signal_session"], record["exec_session"]) == ("2026-11-30", "2026-12-01")
    assert record["status"] == "dry_run"

# %%
# Backtest Command

def test_backtest_command_reads_gold_only(round_env, nightly, monkeypatch, capsys):
    """
    python -m oxs.simulation backtest writes the report PDF and the daily returns
    from backtest_start to the last completed session, without IB Gateway.
    """

    from oxs.live.brokers import ibkr

    # Connection that fails the test
    def no_gateway(settings):
        raise AssertionError("the backtest connected to IB Gateway")

    monkeypatch.setattr(ibkr, "connect", no_gateway)
    run = backtest_cli.workflow_bt.run_backtest
    monkeypatch.setattr(backtest_cli.workflow_bt, "run_backtest", lambda name: run(name, now=NOW))
    assert backtest_cli.main(["backtest", "strategy_example"]) == 0
    records = round_env["folder"] / "records"
    report = next(records.glob("*.pdf"))
    assert report.name.startswith("2026-12-11-backtest_IS-20240701-20250630_OOS-202507")
    assert report.name.endswith("-20261211.pdf")
    saved = read_backtest_returns(records)
    assert list(saved.columns) == ["strategy", "benchmark", "turnover"]
    assert saved.index[-1].date() == date(2026, 12, 11)
    assert "WARNING" not in capsys.readouterr().out
    assert round_env["brokers"] == []

# %%
# Submitted Round

def test_submitted_round(round_env, nightly):
    """
    With paper.enabled true, rebalance --submit --force sends every planned
    order once as a market order and records them.
    """

    round_env["set_config"](paper={"enabled": True})
    assert cli.main(["rebalance", "strategy_example", "--submit", "--force"]) == 0
    record = _record(round_env["folder"])
    assert record["status"] == "submitted" and record["mode"] == "submit"
    sent = round_env["brokers"][-1].submitted
    assert sorted(cid for cid, _ in sent) == sorted(o["client_order_id"] for o in record["orders"])
    assert {t for _, t in sent} == {"market"}
    assert schema_errors("run-record", record) == []

def test_disabled_strategy_is_not_submitted(round_env):
    """
    With paper.enabled false, --submit is blocked.
    """

    round_env["set_config"](paper={"enabled": False})
    assert cli.main(["rebalance", "strategy_example", "--submit", "--force"]) == 1
    record = _record(round_env["folder"])
    assert record["status"] == "blocked" and round_env["brokers"][-1].submitted == []

def test_risk_limit_blocks_round(round_env):
    """
    A max_weight below gross / top_n blocks the round with a weight failure
    and plans no orders.
    """

    limits = round_env["config"]()["paper"]["limits"]
    round_env["set_config"](paper={"limits": {**limits, "max_weight": 0.2}})
    assert cli.main(["rebalance", "strategy_example", "--force"]) == 1
    record = _record(round_env["folder"])
    assert record["status"] == "blocked" and record["orders"] == []
    assert any("weight" in f for f in record["failures"])

# %%
# Other Commands

def test_halt_and_flatten(round_env):
    """
    halt cancels open orders; flatten --yes closes every position.
    """

    assert cli.main(["halt", "strategy_example"]) == 0
    assert cli.main(["flatten", "strategy_example", "--yes"]) == 0
    assert [b.calls for b in round_env["brokers"]] == [["cancel_all"], ["close_all_positions"]]

def test_status_prints_account(round_env, capsys):
    """
    status prints the account, positions and recent orders.
    """

    assert cli.main(["status", "strategy_example"]) == 0
    out = capsys.readouterr().out
    assert "strategy_example · deployment strategy_example (active) · ibkr account STRATEGY_EXAMPLE · equity 1,000,000.00" in out
    assert "positions (0)" in out

# %%
# Data Update Command

def test_data_update_command(data_dir, monkeypatch):
    """
    The data update command line downloads the given products from IB
    Gateway and builds gold, reconciling every bronze file.
    """

    from oxs.live.brokers import ibkr
    monkeypatch.setattr(ibkr, "settings", lambda account, command="rebalance": {"account": account, "command": command})
    monkeypatch.setattr(ibkr, "connect", lambda s: FakeIB())
    workflow_md.main(["--account", "demo", "--products", "MES:CME,MGC:COMEX", "--start", "2026-11-02"])
    ids = set(read_table("instrument")[0]["instrument_id"].astype(str))
    assert {"CONTFUT:MES:CME", "CONTFUT:MGC:COMEX"} <= ids
    bars, _ = read_table("daily_bar", [2026])
    assert bars["timestamp"].min().date() >= date(2026, 11, 2)
