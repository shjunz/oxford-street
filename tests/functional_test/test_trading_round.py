"""
test_trading_round.py - Functional tests of a whole trading round through the
command line: data update into gold, strategy weights, backtest report,
pre-trade checks, orders and the run record, with IB Gateway and the broker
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
from oxs.etl.provider.ibkr import pipeline
from oxs.live import __main__ as cli
from oxs.live import loader, runner
from tests.fakes import CATALOG, CT, FIRST_BAR, FakeBroker, FakeIB
from tests.schema_check import schema_errors

# %%
# Constants

# Strategy files copied into the temporary strategy folder
STRATEGY_FILES = ("config.yaml", "data.py", "weights.py")

# Clock of the run: Monday 2026-12-14, five minutes after the 14:45 slot
NOW = datetime(2026, 12, 14, 14, 50, tzinfo=CT)

# %%
# Helpers

# strategy_example copied into tmp_path, with IB Gateway and the broker faked
@pytest.fixture
def round_env(tmp_path, data_dir, monkeypatch):
    """
    Copy strategy_example (without its records) to tmp_path/strategy, point
    the loader at it, let data.py download from FakeIB into the temporary
    gold, and give the runner a FakeBroker at NOW.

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
    monkeypatch.setattr(loader, "STRATEGY_ROOT", tmp_path / "strategy")
    monkeypatch.setattr(loader, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(ibkr, "settings", lambda account: {"account": account})
    monkeypatch.setattr(ibkr, "connect", lambda s: FakeIB())
    brokers = []
    monkeypatch.setattr(runner, "make_broker",
                        lambda s: brokers.append(FakeBroker(NOW, margin_per_contract=10.0)) or brokers[-1])

    def config():
        return yaml.safe_load((folder / "config.yaml").read_text())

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

    pipeline.update(FakeIB(), list(CATALOG), FIRST_BAR)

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
    gold, backtests from backtest_start, writes the PDF and a dry-run record
    with whole-contract orders for top_n members and no order sent.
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
    assert record["gold_inputs"] and record["data_as_of"]
    name = record["backtest_report"]
    assert name.startswith("2026-12-14T1445-backtest_IS-20240701-20250630_OOS-202507")
    assert name.endswith("-20261211.pdf")
    assert (folder / "records" / record["backtest_report"]).stat().st_size > 0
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

def test_first_round_on_empty_gold_backtests_from_backtest_start(round_env):
    """
    A round on an empty gold (no nightly update yet) still backtests from
    config backtest_start.
    """

    cli.main(["rebalance", "strategy_example", "--force"])
    record = _record(round_env["folder"])
    assert "_IS-" in record["backtest_report"]
    assert schema_errors("run-record", record) == []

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
    strategy_example ships with paper.enabled false: --submit is blocked.
    """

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
    assert "strategy_example · ibkr account STRATEGY_EXAMPLE · equity 1,000,000.00" in out
    assert "positions (0)" in out

# %%
# Data Update Command

def test_data_update_command(data_dir, monkeypatch):
    """
    The data update command line downloads the given products from IB
    Gateway and builds gold, reconciling every bronze file.
    """

    from oxs.live.brokers import ibkr
    monkeypatch.setattr(ibkr, "settings", lambda account: {"account": account})
    monkeypatch.setattr(ibkr, "connect", lambda s: FakeIB())
    pipeline.main(["--account", "demo", "--products", "MES:CME,MGC:COMEX", "--start", "2026-11-02"])
    ids = set(read_table("instrument")[0]["instrument_id"].astype(str))
    assert {"CONTFUT:MES:CME", "CONTFUT:MGC:COMEX"} <= ids
    bars, _ = read_table("daily_bar", [2026])
    assert bars["timestamp"].min().date() >= date(2026, 11, 2)
