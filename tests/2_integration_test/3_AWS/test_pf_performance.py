"""
test_pf_performance.py - Integration tests of oxs.live.workflow.workflow_pf.performance: the orders of a real rebalance
run are filled, evaluated after the close, and the result is used by the next rebalance.
"""

# %%
# Imports
from datetime import date, datetime

import pandas as pd
import pytest

pytest.importorskip("matplotlib")

from oxs.broker_interface.base import OrderRecord
from oxs.simulation.workflow import workflow_ds
from tests.fakes import CT

# %%
# Constants

# The round is sent on Thursday 2026-12-10 and evaluated on Friday; the next round is on Monday
THURSDAY, FRIDAY, MONDAY = date(2026, 12, 10), date(2026, 12, 11), date(2026, 12, 14)

# 60 MESH7 and 30 MGCG7 bought at 100 (30,000 USD each); both fall 25% on Friday
WEIGHT = 0.3
CLOSES = pd.DataFrame({"102": [100.0, 75.0], "201": [100.0, 75.0]}, index=pd.to_datetime([THURSDAY, FRIDAY]))

# Half the weights from a drawdown of 10% on
DRAWDOWN = {"threshold": 0.10, "scale": 0.5, "resume": 0.05}

# No margin, so that only the rule under test decides
FREE = {"margin_per_contract": 0.0}

# %%
# Helpers

# Orders of a run record, filled at one price
def _filled(record, price=100.0):
    """
    The planned orders of a rebalance record as the broker reports them after the fill.
    """

    return [OrderRecord(o["client_order_id"], o["symbol"], o["side"], o["qty"], o["qty"], price, "filled", None,
                        record["exec_session"], o["reason"], instrument_id=o["instrument_id"],
                        multiplier=o["multiplier"]) for o in record["orders"]]

# The round of Thursday, filled
@pytest.fixture
def orders(run):
    """
    Orders of a submitted rebalance on THURSDAY, all filled at 100.
    """

    return _filled(run(weight=WEIGHT, submit=True, day=THURSDAY, broker=FREE))

# %%
# After the Close

def test_filled_round_is_evaluated(run, orders):
    """
    The P&L of the filled round, less 1 USD commission per order, is saved with a report and a closing snapshot;
    performance sends no order.
    """

    held = {"102": 60, "201": 30}
    records = run.performance(FRIDAY, previous=orders, closes=CLOSES, broker={"positions": held})
    pnl = pd.read_csv(records / "strategy-pnl.csv")
    assert run.code == 0 and pnl["session"].tolist() == ["2026-12-10", "2026-12-11"]
    assert pnl["pnl"].tolist() == pytest.approx([-2.0, -15_000.0])
    assert (records / "2026-12-11-live-trading.pdf").read_bytes().startswith(b"%PDF")
    snapshot, = run.broker.snapshots
    assert snapshot["positions"] == held and snapshot["session"] == FRIDAY
    assert run.broker.submitted == []

def test_second_run_gives_the_same_pnl(run, orders):
    """
    The P&L is computed again from the fills, never added to the saved one.
    """

    first = (run.performance(FRIDAY, previous=orders, closes=CLOSES) / "strategy-pnl.csv").read_bytes()
    assert (run.performance(FRIDAY, previous=orders, closes=CLOSES) / "strategy-pnl.csv").read_bytes() == first

def test_open_orders_are_cancelled(run):
    """
    An order of the day that is still open after the close is cancelled, and is not counted as a position.
    """

    still_open = OrderRecord("demo-2026-12-11T1445-MESH7-open", "MESH7", "buy", 60.0, 0.0, None, "new",
                             datetime(2026, 12, 11, 14, 50, tzinfo=CT), "2026-12-11", "open", instrument_id="102",
                             multiplier=5.0)
    run(weight=WEIGHT, submit=True, day=FRIDAY, broker=FREE)
    records = run.performance(FRIDAY, previous=[still_open], closes=CLOSES)
    assert [o.status for o in run.broker.previous] == ["canceled"]
    assert not (records / "strategy-pnl.csv").exists()

# %%
# Next Rebalance

def test_loss_scales_the_next_round_down(run, orders):
    """
    The 15% loss performance saved on Friday halves the targets and the orders of Monday's rebalance.
    """

    run.performance(FRIDAY, previous=orders, closes=CLOSES)
    record = run(weight=WEIGHT, submit=True, day=MONDAY, previous=orders, config={"drawdown": DRAWDOWN}, broker=FREE)
    assert record["drawdown"]["drawdown"] == pytest.approx(0.15, abs=1e-4) and record["drawdown"]["scale"] == 0.5
    assert set(record["targets"].values()) == {0.15}
    assert run.broker.submitted

def test_rebalance_runs_a_missed_performance(run, orders):
    """
    Without Friday's performance, Monday's rebalance runs it first and trades on the same drawdown.
    """

    record = run(weight=WEIGHT, submit=True, day=MONDAY, previous=orders, closes=CLOSES, config={"drawdown": DRAWDOWN},
                 broker=FREE)
    assert record["failures"] == [] and record["drawdown"]["scale"] == 0.5
    assert pd.read_csv(run.folder / "records" / "strategy-pnl.csv")["pnl"].iloc[-1] == pytest.approx(-15_000.0)

# %%
# Daily Simulation

def test_difference_from_the_daily_simulation(run, orders, monkeypatch):
    """
    The daily simulation (DS) of both sessions is read back: its flat prices give 0, so the whole live return is the
    difference.
    """

    attribution = {"parts": ["fill_price", "commission"], "rolling_sessions": 20, "threshold": 0.01}
    settings = {"previous": orders, "closes": CLOSES, "config": {"attribution": attribution}}
    strategy = run.prepare(datetime(2026, 12, 11, 16, 15, tzinfo=CT), weight=WEIGHT, **settings)
    members = pd.DataFrame({"instrument_id": strategy.config["universe"], "multiplier": [5.0, 10.0], "min_tick": [0.25, 0.1]})
    monkeypatch.setattr(workflow_ds, "load_strategy", lambda name: strategy)
    monkeypatch.setattr(workflow_ds, "read_table", lambda table: (members, []))
    codes = [workflow_ds.run_daily_sim("demo", day, datetime(2026, 12, 11, 17, 30, tzinfo=CT)) for day in (THURSDAY, FRIDAY)]
    records = run.performance(FRIDAY, **settings)
    table = pd.read_csv(records / "performance-attribution.csv")
    assert codes == [0, 0] and table["session"].tolist() == ["2026-12-10", "2026-12-11"]
    assert table["sim_return"].tolist() == [0.0, 0.0]
    assert table["diff"].tolist() == pytest.approx(table["live_return"].tolist())
    assert table["live_return"].iloc[1] == pytest.approx(-15_000 / 99_998)
