"""
test_rb_rebalance.py - Integration tests of oxs.live.workflow.workflow_rb.rebalance:
the rebalance with the execution and risk packages, on a fake broker.
"""

# %%
# Imports
import json
from dataclasses import replace
from datetime import date, datetime

import pandas as pd
import pytest

from oxs.broker_interface.base import OrderRecord
from oxs.live.workflow import workflow_pf
from tests.fakes import CT
from tests.schema_check import schema_errors
from ..conftest import make_strategy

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
# Drawdown and Costs

RULE = {"threshold": 0.10, "scale": 0.5, "resume": 0.05}

# Live history of the fake strategy
def _history(tmp_path, returns, first="2026-12-10"):
    """
    A round sent on `first` and strategy-pnl.csv with one P&L per session
    from then on, given as a share of the 100,000 USD capital (-0.05, -0.07
    is 12% down); None for no file.
    """

    records = tmp_path / "strategy" / "demo" / "records"
    records.mkdir(parents=True, exist_ok=True)
    (records / f"{first}T1445-rebalance.json").write_text(
        json.dumps({"status": "submitted", "exec_session": first}))
    if returns is not None:
        days = [d.date() for d in pd.bdate_range(first, periods=len(returns))]
        pnl = [r * 100_000 for r in returns]
        pd.DataFrame({"session": days, "pnl": pnl}).to_csv(records / "strategy-pnl.csv", index=False)

def test_drawdown_scales_the_targets_and_the_orders(run, tmp_path):
    """
    12% down at the signal session's close: half the weights, in the record
    and in the orders.
    """

    _history(tmp_path, [-0.05, -0.07])
    record = run(weight=0.3, config={"drawdown": RULE})
    assert record["drawdown"] == {"drawdown": 0.12, "scale": 0.5}
    assert set(record["targets"].values()) == {0.15} and {o["target_weight"] for o in record["orders"]} == {0.15}
    assert schema_errors("run-record", record) == []

@pytest.mark.parametrize("reinvest, returns, capital", [
    (False, [0.0, 0.1], 100_000.0),
    (True, [0.0, 0.1], 110_000.0),
    (True, [0.1, -0.05], 105_000.0),
])
def test_reinvest_sizes_on_the_equity(run, tmp_path, reinvest, returns, capital):
    """
    With paper.reinvest the round is sized on capital plus the live P&L;
    without, on paper.capital.
    """

    _history(tmp_path, returns)
    record = run(paper={"reinvest": reinvest})
    assert record["capital"] == capital
    assert schema_errors("run-record", record) == []

def test_reinvest_doubles_the_contracts(run, tmp_path):
    """
    Equity twice the capital: twice the contracts.
    """

    _history(tmp_path, [0.0, 1.0])
    fixed = {o["instrument_id"]: o["qty"] for o in run(weight=0.3, paper={"reinvest": False})["orders"]}
    grown = {o["instrument_id"]: o["qty"] for o in run(weight=0.3, paper={"reinvest": True})["orders"]}
    assert grown == {k: 2 * q for k, q in fixed.items()}

def test_weights_are_checked_after_the_scale_down(run, tmp_path):
    """
    0.6 is above max_weight 0.35, half of it is not.
    """

    _history(tmp_path, [-0.05, -0.07])
    limits = {"paper": {"order_type": "market"}, "broker": {"margin_per_contract": 0.0}}
    assert "max_weight" in " ".join(run(weight=0.6, **limits)["failures"])
    assert not [f for f in run(weight=0.6, config={"drawdown": RULE}, **limits)["failures"] if "weight" in f]

def test_scale_zero_closes_every_position(run, tmp_path):
    """
    No target is left; the contracts held are sold.
    """

    _history(tmp_path, [-0.05, -0.07])
    record = run(config={"drawdown": {**RULE, "scale": 0}}, broker={"positions": {"102": 3}})
    assert record["status"] == "dry_run" and record["targets"] == {}
    assert [(o["side"], o["symbol"], o["qty"], o["reason"]) for o in record["orders"]] == [
        ("sell", "MESH7", 3, "close")]

def test_unknown_drawdown_blocks(run, tmp_path):
    """
    strategy-pnl.csv one session short: no orders until performance has run.
    """

    _history(tmp_path, [-0.05])
    record = run(config={"drawdown": RULE})
    assert run.code == 1 and record["orders"] == []
    assert record["failures"] == [
        "drawdown: records/strategy-pnl.csv ends 2026-12-10, expected 2026-12-11; run performance first"]

def test_missing_pnl_blocks_only_after_a_fill(run, tmp_path):
    """
    Without the file: nothing filled means no drawdown, a fill means
    performance has not run.
    """

    _history(tmp_path, None)
    assert run(config={"drawdown": RULE})["drawdown"] == {"drawdown": 0.0, "scale": 1.0}
    filled = OrderRecord(client_order_id="demo-2026-12-10T1445-MESH7-open", symbol="MESH7", side="buy", qty=1.0,
                         filled_qty=1.0, filled_avg_price=100.0, status="filled", submitted_at=None,
                         exec_session="2026-12-10", reason="open", instrument_id="102", multiplier=5.0)
    assert "run performance first" in run(config={"drawdown": RULE}, previous=[filled])["failures"][0]

def test_submit_runs_performance_when_pnl_is_behind(run, tmp_path, monkeypatch):
    """
    strategy-pnl.csv one session short on a --submit run: performance runs
    once, writes the signal session, and the round trades on the drawdown.
    """

    _history(tmp_path, [-0.05])
    calls = []

    # Performance run that writes two days of losses
    def performance(name, start=None, deployment=None):
        calls.append(name)
        _history(tmp_path, [-0.05, -0.07])
        return 0

    monkeypatch.setattr(workflow_pf, "performance", performance)
    record = run(weight=0.3, config={"drawdown": RULE}, submit=True, broker={"margin_per_contract": 0.0})
    assert calls == ["demo"]
    assert record["drawdown"] == {"drawdown": 0.12, "scale": 0.5} and record["failures"] == []
    assert run.broker.submitted

def test_failed_catch_up_performance_blocks(run, tmp_path, monkeypatch):
    """
    performance raises (e.g. IBKR has no close): no orders, the reason is in
    the record.
    """

    _history(tmp_path, [-0.05])

    # Performance run that fails
    def performance(name, start=None, deployment=None):
        raise RuntimeError("IBKR returned no daily close for MESH7 (102) from 2026-12-11 to 2026-12-11")

    monkeypatch.setattr(workflow_pf, "performance", performance)
    record = run(config={"drawdown": RULE}, submit=True)
    assert run.code == 1 and record["orders"] == [] and run.broker.submitted == []
    assert record["failures"] == [
        "drawdown: records/strategy-pnl.csv ends 2026-12-10, expected 2026-12-11; performance failed: "
        "RuntimeError: IBKR returned no daily close for MESH7 (102) from 2026-12-11 to 2026-12-11"]

def test_catch_up_performance_still_behind_blocks(run, tmp_path, monkeypatch):
    """
    performance runs but the file still ends before the signal session: no
    orders.
    """

    _history(tmp_path, [-0.05])
    monkeypatch.setattr(workflow_pf, "performance", lambda name, start=None, deployment=None: 0)
    record = run(config={"drawdown": RULE}, submit=True)
    assert run.code == 1 and run.broker.submitted == []
    assert record["failures"] == [
        "drawdown: records/strategy-pnl.csv ends 2026-12-10, expected 2026-12-11 after running performance"]

def test_dry_run_does_not_run_performance(run, tmp_path, monkeypatch):
    """
    A dry run changes nothing: it is blocked without running performance,
    which would cancel open orders.
    """

    _history(tmp_path, [-0.05])
    calls = []
    monkeypatch.setattr(workflow_pf, "performance", lambda name, start=None, deployment=None: calls.append(name))
    assert "run performance first" in run(config={"drawdown": RULE})["failures"][0]
    assert calls == []

def test_first_round_has_no_drawdown(run):
    """
    Nothing sent yet: the initial build uses the full weights.
    """

    record = run(config={"drawdown": RULE})
    assert record["drawdown"]["scale"] == 1 and record["failures"] == []

@pytest.mark.parametrize("order_type, ticks", [("market", 2), ("limit", 0)])
def test_costs_are_recorded(run, order_type, ticks):
    """
    Commission per contract; slippage only when the order is not a limit.
    """

    costs = {"commission_per_contract": 0.6, "slippage_ticks": 2}
    record = run(paper={"order_type": order_type}, config={"costs": costs})
    qty = {o["symbol"]: o["qty"] for o in record["orders"]}
    estimate = record["cost_estimate"]
    assert qty["MESH7"] and qty["MGCG7"]
    assert estimate["commission"] == pytest.approx(0.6 * sum(qty.values()), abs=0.01)
    assert estimate["slippage"] == pytest.approx(ticks * (qty["MESH7"] * 0.25 * 5 + qty["MGCG7"] * 0.1 * 10), abs=0.01)
    assert set(estimate["orders"]) == {o["client_order_id"] for o in record["orders"]}
    assert schema_errors("run-record", record) == []

def test_blank_blocks_record_nothing(run):
    """
    The record of a strategy without these blocks is the same as before.
    """

    assert not {"drawdown", "cost_estimate", "feature_inputs"} & set(run())

# %%
# Running a Slot Again

# An order the first run of the slot sent
def _sent(symbol, instrument_id, qty, status, filled=0.0):
    """
    OrderRecord of the round the Runner trades.
    """

    return OrderRecord(f"demo-2026-12-14T1445-{symbol}-open", symbol, "buy", float(qty), filled, 100.0, status,
                       datetime(2026, 12, 14, 14, 46, tzinfo=CT), instrument_id=instrument_id)

def test_blocked_run_keeps_the_submitted_record(run):
    """
    A second --submit run of the slot that is blocked leaves the submitted
    record in place.
    """

    run(submit=True)
    assert run(submit=True, broker={"is_open": False})["status"] == "submitted" and run.code == 1

def test_partly_filled_round_is_not_sent_twice(run):
    """
    Run again while the first order is partly filled and still open: the
    rest is not sent a second time.
    """

    first = {o["symbol"]: o["qty"] for o in run(submit=True)["orders"]}
    orders = [_sent("MESH7", "102", first["MESH7"], "partially_filled", 2.0),
              _sent("MGCG7", "201", first["MGCG7"], "filled", float(first["MGCG7"]))]
    record = run(submit=True, previous=orders, broker={"positions": {"102": 2, "201": first["MGCG7"]}})
    assert run.broker.submitted == [] and record["status"] == "submitted"
    assert [x["status"] for x in record["submitted"]] == ["already_present: demo-2026-12-14T1445-MESH7-open"]
    assert schema_errors("run-record", record) == []

def test_rejected_order_is_sent_by_the_next_run(run):
    """
    Run again after a rejection: only the rejected order is sent.
    """

    first = {o["symbol"]: o["qty"] for o in run(submit=True)["orders"]}
    orders = [_sent("MESH7", "102", first["MESH7"], "rejected"),
              _sent("MGCG7", "201", first["MGCG7"], "filled", float(first["MGCG7"]))]
    run(submit=True, previous=orders, broker={"positions": {"201": first["MGCG7"]}})
    assert [cid for cid, _ in run.broker.submitted] == ["demo-2026-12-14T1445-MESH7-open"]

def test_evening_orders_are_cancelled_in_the_morning(run):
    """
    The 09:00 run cancels what the 18:00 run of the same session, the
    evening before, left open.
    """

    evening = OrderRecord("demo-2026-12-14T1800-MESH7-open", "MESH7", "buy", 5.0, 0.0, None, "new",
                          datetime(2026, 12, 13, 18, 0, tzinfo=CT), instrument_id="102")
    record = run(submit=True, previous=[evening], at=(9, 1), rebalance={"times": ["18:00", "09:00"]})
    assert record["slot"] == "09:00" and record["previous_round"]["cancelled"] == [evening.client_order_id]

def test_position_without_price_blocks_the_round(run):
    """
    Closing a position that has no price blocks the run: the size of the
    order cannot be checked.
    """

    record = run(submit=True, weight=0.0, broker={"positions": {"101": 500}, "price": {}})
    assert record["status"] == "blocked" and run.broker.submitted == []
    assert any("no price" in f for f in record["failures"])

# %%
# Deployments

def test_paused_deployment_does_not_connect(run, capsys):
    """
    A --submit run of a paused deployment stops before the broker is reached, with exit code 0, and
    writes no record (AD-59).
    """

    assert run(submit=True, deployment={"status": "paused"}) is None
    assert run.code == 0 and run.broker.submitted == [] and "paused" in capsys.readouterr().out

def test_stale_deployment_sends_nothing(run):
    """
    When the account fence names another deployment (the account was switched after this task's code
    was built), the round is blocked and nothing is sent or cancelled.
    """

    from oxs.live import deployments

    other = replace(make_strategy(run.tmp_path, 0.05).deployment, id="other", strategy="other")
    deployments._write_fence(other, "active")
    record = run(submit=True)
    assert record["status"] == "blocked" and run.code == 1 and run.broker.submitted == []
    assert any("held by deployment other" in f for f in record["failures"])
    assert record["deployment_id"] == "demo" and record["account"] == "DEMO"

def test_two_accounts_keep_their_own_orders_and_records(run, tmp_path):
    """
    The same strategy on a second account: its orders carry its deployment id, its records and ledger
    are in its own folder, and the first deployment's records are untouched.
    """

    first = run(submit=True)
    folder = tmp_path / "strategy" / "demo" / "deployments" / "demo-b"
    second = run(submit=True, deployment={"id": "demo-b", "account": "SECOND", "folder": folder})
    assert {o["client_order_id"].split("-2026")[0] for o in first["orders"]} == {"demo"}
    assert {o["client_order_id"].split("-2026")[0] for o in second["orders"]} == {"demo-b"}
    assert second["account"] == "SECOND" and (folder / "records" / "2026-12-14T1445-rebalance.json").exists()
    assert json.loads((tmp_path / "strategy" / "demo" / "records" / "2026-12-14T1445-rebalance.json").read_text()
                      )["deployment_id"] == "demo"
    assert schema_errors("run-record", second) == []
