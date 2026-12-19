"""
test_rebalance.py - Integration tests of oxs.live.runner.rebalance: the
runner with the execution and risk packages, on a fake broker.
"""

# %%
# Imports
from datetime import date, datetime

import pytest

from oxs.live.brokers.base import OrderRecord
from tests.fakes import CT
from tests.schema_check import schema_errors

# %%
# Stop Early

def test_not_a_rebalance_session(run, capsys):
    """
    With days M the signal session 2026-12-11 is not a month end: nothing
    is done and no record is written.
    """

    assert run(submit=True, rebalance={"days": "M"}) is None
    assert run.code == 0 and "not a rebalance session" in capsys.readouterr().out
    assert run.broker.submitted == []

def test_force_ignores_rebalance_days(run):
    """
    --force runs on a session that is not a rebalance session.
    """

    record = run(rebalance={"days": "M"}, force=True)
    assert record["status"] == "dry_run" and run.code == 0

def test_dry_run_without_slot_fails(run):
    """
    A dry run whose execution session has no rebalance time (every slot in
    the CME daily break) exits 1.
    """

    window = {"times": None, "every_minutes": 10, "start": "16:10", "end": "16:40"}
    assert run(rebalance=window) is None
    assert run.code == 1

# %%
# Submit Gate

def test_disabled_paper_trading_blocks_submit(run):
    """
    paper.enabled false blocks a --submit run after planning, and sends nothing.
    """

    record = run(submit=True, paper={"enabled": False})
    assert record["status"] == "blocked" and record["orders"] and record["submitted"] == []
    assert run.code == 1 and run.broker.submitted == []
    assert schema_errors("run-record", record) == []

def test_closed_market_blocks_submit(run):
    """
    A closed market blocks a --submit run.
    """

    record = run(submit=True, broker={"is_open": False})
    assert record["status"] == "blocked" and run.broker.submitted == []

def test_dry_run_does_not_cancel_previous_round(run):
    """
    A dry run only reports open earlier orders as a note.
    """

    earlier = OrderRecord("demo-2026-12-14T0900-MGCG7-open", "MGCG7", "buy", 10.0, 0.0, None, "new",
                          datetime(2026, 12, 14, 9, 0, tzinfo=CT))
    record = run(previous=[earlier])
    assert record["status"] == "dry_run"
    assert record["previous_round"]["cancelled"] == []
    assert any("previous round still open" in n for n in record["notes"])

# %%
# Submit

def test_submit_sends_market_orders_once_each(run):
    """
    A submitted run sends each planned order once as a market order.
    """

    record = run(submit=True)
    assert sorted(run.broker.submitted) == sorted((o["client_order_id"], "market") for o in record["orders"])
    assert run.code == 0

def test_partial_rejection(run):
    """
    A rejected order makes the run partial with exit code 1; the other
    orders are still sent.
    """

    rejected = "demo-2026-12-14T1445-MGCG7-open"
    record = run(submit=True, broker={"reject": [rejected]})
    assert record["status"] == "partial" and run.code == 1
    statuses = {x["client_order_id"]: x["status"] for x in record["submitted"]}
    assert statuses[rejected].startswith("rejected")
    assert [cid for cid, _ in run.broker.submitted] == ["demo-2026-12-14T1445-MESH7-open"]
    assert schema_errors("run-record", record) == []

def test_held_expiring_contract_is_rolled(run):
    """
    A position in MESZ6 (last trade 2026-12-18, within roll_days) is closed
    as a roll and the target goes into MESH7.
    """

    record = run(submit=True, broker={"positions": {"101": 10}})
    orders = {(o["symbol"], o["side"], o["reason"]) for o in record["orders"]}
    assert ("MESZ6", "sell", "roll") in orders and ("MESH7", "buy", "open") in orders
    assert schema_errors("run-record", record) == []

def test_dry_run_keeps_submitted_record(run):
    """
    A dry run of a round that was already submitted leaves the submitted
    record in place.
    """

    run(submit=True)
    assert run()["status"] == "submitted"

# %%
# Position Snapshot

def test_submit_records_positions_before_the_orders(run):
    """
    A submitted run records the positions once, before the first order, with
    the contract held and the contract each member trades.
    """

    run(submit=True, broker={"positions": {"101": 10}})
    snapshot, = run.broker.snapshots
    assert snapshot["sent"] == 0 and run.broker.submitted
    assert (snapshot["session"], snapshot["slot"]) == (date(2026, 12, 14), "14:45")
    assert snapshot["positions"] == {"101": 10}
    assert snapshot["multipliers"] == {"101": 5.0, "102": 5.0, "201": 10.0}
    assert snapshot["prices"] == {"101": 100.0, "102": 100.0, "201": 100.0}

def test_members_without_a_target_are_recorded(run):
    """
    With every weight zero the members' contracts are still priced and recorded.
    """

    run(submit=True, weight=0.0)
    snapshot, = run.broker.snapshots
    assert set(snapshot["multipliers"]) == set(snapshot["prices"]) == {"102", "201"}

def test_dry_run_records_no_positions(run):
    """
    A dry run writes no position snapshot.
    """

    assert run()["status"] == "dry_run" and run.broker.snapshots == []

def test_contract_without_price_is_noted(run):
    """
    A contract the snapshot leaves out is named in the run record.
    """

    record = run(submit=True, broker={"price": {"102": 100.0}})
    assert any(n.startswith("conId 201: not in the position snapshot") for n in record["notes"])

# %%
# No Backtest

def test_rebalance_runs_no_backtest(run):
    """
    A round writes only its run record: no backtest report, no backtest
    returns, and no backtest_report key in the record.
    """

    record = run()
    assert record["status"] == "dry_run" and "backtest_report" not in record
    assert [p.name for p in (run.folder / "records").iterdir()] == ["2026-12-14T1445-rebalance.json"]
