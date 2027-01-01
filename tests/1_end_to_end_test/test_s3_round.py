"""
test_s3_round.py - End-to-end tests of the data update and a trading round with
every file in S3 and an empty disk at the start of each task, like ECS.
"""

# %%
# Imports
import json
import shutil

import pytest

pytest.importorskip("ib_async")
pytest.importorskip("matplotlib")

from oxs.etl import paths
from oxs.etl.workflow import workflow_md
from oxs.live import __main__ as cli
from oxs.runtime import storage
from tests.schema_check import schema_errors
from .test_trading_round import round_env  # noqa: F401 (fixture)

# %%
# Helpers

# A fresh container
def _new_container(folder):
    """
    Empty the disk except for the strategy's code, and forget what the
    process knows about S3.
    """

    shutil.rmtree(paths.DATA_DIR, ignore_errors=True)
    shutil.rmtree(folder / "records", ignore_errors=True)
    storage._store.cache_clear()

# JSON objects under a prefix
def _objects(prefix, suffix=".json"):
    """
    Parsed JSON per key.
    """

    store = storage.s3_store()

    return {k: json.loads(store.get(k)[0]) for k in store.list_etags(prefix) if k.endswith(suffix)}

# %%
# Rounds

def test_data_update_then_round(s3, round_env):  # noqa: F811
    """
    The data update fills bronze and gold in S3; the round in a new container
    reads them, uploads its record with the gold versions, and a second data
    update finds the earlier downloads.
    """

    update = ["--account", "demo", "--products", "MES:CME,MGC:COMEX", "--start", "2026-11-02"]
    assert workflow_md.main(update) == 0
    assert not paths.GOLD_DIR.exists()
    gold = storage.s3_store().list_etags("gold/")
    assert "gold/daily_bar/year=2026/daily_bar.parquet" in gold and "gold/_meta/lock" not in gold
    audit, = _objects("providers/ibkr/_meta/audit/").values()
    assert schema_errors("audit-log", audit) == [] and audit["exit_code"] == 0

    # Nothing new: the same gold objects
    _new_container(round_env["folder"])
    assert workflow_md.main(update) == 0
    assert storage.s3_store().list_etags("gold/") == gold

    # The round
    _new_container(round_env["folder"])
    round_env["set_config"](paper={"enabled": True})
    assert cli.main(["rebalance", "strategy_example", "--submit", "--force"]) == 0
    key, record = next(iter(_objects("strategy/strategy_example/records/", "-rebalance.json").items()))
    assert record["status"] == "submitted" and schema_errors("run-record", record) == []
    assert {i["key"] for i in record["gold_inputs"]} >= {"gold/instrument/instrument.parquet",
                                                         "gold/daily_bar/year=2026/daily_bar.parquet"}
    assert all(i["version_id"] for i in record["gold_inputs"])
    audit, = _objects("strategy/strategy_example/_meta/audit/").values()
    assert schema_errors("audit-log", audit) == []
    assert audit["run_record"] == key and audit["exit_code"] == 0
    assert "strategy/strategy_example/_meta/lock" not in storage.s3_store().list_etags("strategy/")

def test_restart_does_not_send_orders_twice(s3, round_env, monkeypatch):  # noqa: F811
    """
    The same slot run again in a new container, with a broker that remembers
    nothing but the ledger, sends no order.
    """

    from oxs.live import operations
    from oxs.live.workflow import workflow_pf, workflow_rb
    from oxs.live.brokers import ibkr
    from oxs.broker_interface.base import OrderRecord

    make, sent = workflow_rb.make_broker, []

    # Broker that only knows the orders in the ledger file
    def ledger_broker(strategy, command="rebalance"):
        broker, path = make(strategy, command), strategy.folder / "records" / ibkr.ORDERS_FILE

        # Write the order to the ledger as accepted
        def submit(intent, order_type):
            ledger = ibkr._load_orders(path)
            ledger[intent.client_order_id] = OrderRecord(
                intent.client_order_id, intent.symbol, intent.side, float(intent.qty), 0.0, None, "accepted",
                broker.now, "2026-12-14", intent.reason, broker.now, intent.instrument_id, float(intent.multiplier))
            ibkr._save_orders(path, ledger)
            sent.append(intent.client_order_id)
            return "accepted"

        broker.submit = submit
        broker.orders_with_prefix = lambda prefix, since: [
            r for c, r in ibkr._load_orders(path).items() if c.startswith(prefix)]
        return broker

    for module in (workflow_rb, workflow_pf, operations):
        monkeypatch.setattr(module, "make_broker", ledger_broker)
    round_env["set_config"](paper={"enabled": True})
    command = ["rebalance", "strategy_example", "--submit", "--force"]
    assert cli.main(command) == 0
    first = list(sent)
    _new_container(round_env["folder"])
    assert cli.main(command) == 0
    assert first and sent == first
