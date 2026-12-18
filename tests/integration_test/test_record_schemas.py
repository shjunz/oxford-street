"""
test_record_schemas.py - Check JSON records written by the code against their schemas.
"""

# Schemas in docs/D4_architecture/D3_physical/schemas/ and the code that writes
# the JSON files are kept by hand. These tests fail when the two drift apart,
# e.g. a field added in code but not in the schema.

# %%
# Imports
import json
from dataclasses import replace
from datetime import date, datetime

import pytest
from jsonschema import Draft202012Validator

from oxs.live.brokers.base import OrderRecord
from oxs.live.loader import load_strategy
from tests.fakes import CT
from tests.schema_check import ROOT, SCHEMA_DIR, schema_errors

# %%
# Constants

# Schema name -> glob of the repository files it describes
FILES = {
    "download-record": "**/bronze/**/*.json",
    "clean-record": "**/gold/**/*.json",
    "run-record": "strategy/*/records/*-rebalance.json",
    "order-ledger": "strategy/*/records/ibkr-orders.json",
}

# %%
# Schemas

@pytest.mark.parametrize("path", sorted(SCHEMA_DIR.glob("*.schema.json")), ids=lambda p: p.name)
def test_schema_is_valid(path):
    """
    Each schema file is a valid Draft 2020-12 JSON Schema.
    """

    Draft202012Validator.check_schema(json.loads(path.read_text()))

# %%
# Existing Files

# Schema name and path of every repository file that a schema describes
def _existing_files():
    """
    Test cases of the JSON files already in the repository (read only).

    Returns
    -------
    cases : list of pytest.param
        (schema name, file path) per file.
    """

    return [pytest.param(name, path, id=f"{name}:{path.relative_to(ROOT)}")
            for name, pattern in FILES.items()
            for path in sorted(ROOT.glob(pattern)) if ".venv" not in path.parts]

# Each file matches its schema
@pytest.mark.parametrize("name,path", _existing_files())
def test_existing_file_matches_schema(name, path):
    """
    A JSON file in the repository matches its schema.
    """

    assert schema_errors(name, json.loads(path.read_text())) == []

# %%
# Rebalance Runs

# Dry run
def test_dry_run_record(run):
    """
    A dry run's record matches run-record.schema.json.
    """

    record = run(asof=date(2026, 12, 10), force=True)
    assert record["status"] == "dry_run" and record["orders"]
    assert record["slot"] == "14:45" and record["exec_session"] == "2026-12-11"
    assert schema_errors("run-record", record) == []

# Blocked run: 50% per member breaks max_weight
def test_blocked_record(run):
    """
    A blocked run's record matches run-record.schema.json.
    """

    record = run(weight=0.5, asof=date(2026, 12, 10), force=True)
    assert record["status"] == "blocked" and record["failures"]
    assert schema_errors("run-record", record) == []

# Submitted run
def test_submitted_record(run):
    """
    A submitted run's record matches run-record.schema.json: whole contracts
    of the dated contract after the roll, with the slot in the order ids.
    """

    record = run(submit=True)
    assert record["status"] == "submitted" and record["submitted"]
    assert {(o["symbol"], o["qty"]) for o in record["orders"]} == {("MESH7", 10), ("MGCG7", 5)}
    assert record["orders"][0]["client_order_id"].startswith("demo-2026-12-14T1445-")
    assert record["margin"]["init_change"] == 15_000.0
    assert schema_errors("run-record", record) == []

# Intraday slots
def test_intraday_slots(run):
    """
    With several times a day, a scheduled run trades in the slot it started
    in.
    """

    record = run(submit=True, rebalance={"times": ["09:00", "12:00", "14:45"]}, at=(12, 3))
    assert record["slot"] == "12:00" and record["status"] == "submitted"
    assert record["orders"][0]["client_order_id"].startswith("demo-2026-12-14T1200-")

def test_no_slot_due(run):
    """
    A scheduled run outside every slot's window writes no record.
    """

    assert run(submit=True, at=(13, 0)) is None

# Margin over the limit
def test_margin_blocks(run):
    """
    A what-if margin above max_margin * capital blocks the run.
    """

    record = run(submit=True, paper={"limits": {**load_strategy("strategy_example").paper["limits"],
                                                "max_margin": 0.1}})
    assert record["status"] == "blocked"
    assert any(f.startswith("initial margin after orders 15,000") for f in record["failures"])
    assert schema_errors("run-record", record) == []

# Limit orders
def test_limit_orders(run):
    """
    Limit orders carry the strategy's limit price on the contract's tick grid.
    """

    record = run(submit=True, paper={"order_type": "limit"})
    assert record["status"] == "submitted"
    assert {(o["symbol"], o["limit_price"]) for o in record["orders"]} == {("MESH7", 99.0), ("MGCG7", 99.0)}
    assert schema_errors("run-record", record) == []

# Market-on-close orders on CME
def test_moc_refused(run):
    """
    CME futures take no MOC orders: the what-if refuses them and the run is
    blocked before anything is sent.
    """

    record = run(submit=True, paper={"order_type": "moc"})
    assert record["status"] == "blocked" and "387" in record["failures"][0]
    assert record["submitted"] == []
    assert schema_errors("run-record", record) == []

# %%
# Previous Round

# An earlier order of strategy "demo"
def _earlier(symbol, status, filled):
    """
    One 10-contract buy of the 2026-12-14 09:00 round.

    Parameters
    ----------
    symbol : str
        Contract localSymbol.
    status : str
        Order status.
    filled : float
        Filled contracts.

    Returns
    -------
    order : OrderRecord
        The order.
    """

    return OrderRecord(f"demo-2026-12-14T0900-{symbol}-open", symbol, "buy", 10.0, filled,
                       100.0 if filled else None, status, datetime(2026, 12, 14, 9, 0, tzinfo=CT))

# Submitted run cancels the open earlier order
def test_previous_round_cancelled(run):
    """
    A --submit run cancels the open order of an earlier slot of the same
    session and trades.
    """

    record = run(submit=True, previous=[_earlier("MESH7", "filled", 10.0), _earlier("MGCG7", "new", 8.0)])
    assert record["previous_round"]["round"] == "2026-12-14T0900"
    assert record["previous_round"]["cancelled"] == ["demo-2026-12-14T0900-MGCG7-open"]
    assert record["previous_round"]["open"] == [] and record["status"] == "submitted"
    assert schema_errors("run-record", record) == []

# Unfilled previous round is only recorded
def test_previous_round_unfilled_recorded(run):
    """
    An earlier round that did not fill is recorded with its unfilled ratio
    and does not block the run.
    """

    record = run(submit=True, previous=[_earlier("MESH7", "canceled", 0.0)])
    assert record["previous_round"]["unfilled_ratio"] == 1.0
    assert record["status"] == "submitted" and record["failures"] == []
    assert schema_errors("run-record", record) == []

# %%
# IBKR Ledgers

# Order ledger written by the IBKR adapter
def test_order_ledger_matches_schema(tmp_path):
    """
    records/ibkr-orders.json written by the IBKR adapter, including a record
    from before exec_session / reason / updated_at, matches
    order-ledger.schema.json.
    """

    from oxs.live.brokers.ibkr import _load_orders, _save_orders

    path = tmp_path / "ibkr-orders.json"
    old = {"demo-2024-12-30-SPY-open": {
        "client_order_id": "demo-2024-12-30-SPY-open", "symbol": "SPY", "side": "buy", "qty": 10.0,
        "filled_qty": 10.0, "filled_avg_price": 100.0, "status": "filled",
        "submitted_at": "2024-12-30T15:00:00-05:00"}}
    path.write_text(json.dumps(old))
    ledger = _load_orders(path)
    new = replace(_earlier("MGCG7", "accepted", 0.0), exec_session="2026-12-14", reason="open",
                  updated_at=datetime(2026, 12, 14, 9, 1, tzinfo=CT), instrument_id="201", multiplier=10.0)
    _save_orders(path, {**ledger, new.client_order_id: new})
    document = json.loads(path.read_text())
    assert document["demo-2024-12-30-SPY-open"]["exec_session"] == "2024-12-30"
    assert schema_errors("order-ledger", document) == []
