"""
test_workflow_pf.py - Unit tests of oxs.live.workflow.workflow_pf.performance: live
results with and without the returns saved by the last backtest.
"""

# %%
# Imports
import json
from datetime import date, datetime
from types import SimpleNamespace

import pandas as pd
import pytest

pytest.importorskip("matplotlib")

from oxs.broker_interface.base import OrderRecord  # noqa: E402
from oxs.live import operations, shared  # noqa: E402
from oxs.live.workflow import workflow_pf, workflow_rb  # noqa: E402
from oxs.simulation.backtest_returns import write_backtest_returns  # noqa: E402
from tests.fakes import CT, FakeBroker, deployed  # noqa: E402

# %%
# Constants

# First live trade: buy 2 MESH7 (multiplier 5) at 7000; four sessions up to 2026-12-11 have live returns
FIRST = date(2026, 12, 8)
ORDER = OrderRecord(client_order_id="demo-2026-12-08T1445-MESH7-open", symbol="MESH7", side="buy", qty=2.0,
                    filled_qty=2.0, filled_avg_price=7000.0, status="filled", submitted_at=None,
                    exec_session="2026-12-08", reason="open", instrument_id="1003", multiplier=5.0)
CLOSES = pd.DataFrame({"1003": [7010.0, 7020.0, 6990.0, 7050.0]},
                      index=pd.to_datetime(["2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11"]))

# Gold instrument table: the contract held and the next one
INSTRUMENTS = pd.DataFrame({
    "instrument_id": ["1003", "1004"], "sec_type": ["FUT", "FUT"], "symbol": ["MES", "MES"],
    "local_symbol": ["MESH7", "MESM7"], "exchange": ["CME", "CME"], "multiplier": [5.0, 5.0],
    "min_tick": [0.25, 0.25], "last_trade_date": [date(2027, 3, 19), date(2027, 6, 18)]})

# Monday 2026-12-14 before and after the 16:00 Chicago close, and that day's close
NOW = datetime(2026, 12, 14, 14, 50, tzinfo=CT)
AFTER_CLOSE = datetime(2026, 12, 14, 16, 5, tzinfo=CT)
MONDAY = pd.DataFrame({"1003": [7050.0, 7060.0]}, index=pd.to_datetime(["2026-12-11", "2026-12-14"]))

# %%
# Helpers

# performance() on a fake strategy and broker
@pytest.fixture
def perform(tmp_path, monkeypatch):
    """
    Function running performance("demo") with a saved backtest of the given
    sessions (None for no file) and paper.mode; returns (code, cmp, info)
    where cmp and info are what the live report received. run.broker is the
    FakeBroker of the last run.
    """

    folder = tmp_path / "strategy" / "demo"
    (folder / "records").mkdir(parents=True)

    # Run performance with these orders, positions and closes
    def run(saved=None, mode="paper", orders=(ORDER,), start=FIRST, positions=None, now=NOW, closes=CLOSES,
            status="active", settle=False, equity=None):
        # data and weights are missing on purpose: performance must not compute anything
        strategy = deployed(SimpleNamespace(
            name="demo", folder=folder, calendar="CMES", timezone="America/Chicago",
            config={"rebalance": {"days": "D", "times": ["14:45"]}, "params": {}, "universe": ["CONTFUT:MES:CME"]},
            paper={"roll_days": 5, "mode": mode, "enabled": False, "capital": 100000, "account": "demo"}),
            status=status)
        broker = FakeBroker(now, previous=orders,
                            positions={"1003": 2} if positions is None else positions)
        broker.daily_closes = lambda ids, start, end: closes
        if equity is not None:
            broker.equity_history = lambda since: equity
        run.broker = broker
        if saved is not None:
            index = pd.to_datetime(saved)
            write_backtest_returns(folder / "records",
                                   pd.DataFrame({"strategy": 0.01, "benchmark": 0.0, "turnover": 0.0}, index=index))
        seen = {}

        # Keep what the report would show and write a stub PDF
        def write_live_report(path, s, info, cmp, ex, attribution=None, positions=None, pnl=None, equity=None):
            seen.update(cmp=cmp, info=info, ex=ex, attribution=attribution, positions=positions, pnl=pnl,
                        equity=equity)
            path.write_bytes(b"%PDF-")
            return path

        run.seen = seen

        monkeypatch.setattr(shared, "load_strategy", lambda name: strategy)
        for module in (workflow_rb, workflow_pf, operations):
            monkeypatch.setattr(module, "make_broker", lambda s, command="rebalance": broker)
        monkeypatch.setattr(shared, "gold_instruments", lambda: (INSTRUMENTS, []))
        monkeypatch.setattr("oxs.risk.post_trade.live_report.write_live_report", write_live_report)
        code = workflow_pf.performance("demo", start=start, settle=settle)
        return code, seen.get("cmp"), seen.get("info")

    return run

# %%
# Performance

def test_compares_up_to_the_last_backtest(perform, capsys):
    """
    The comparison covers the sessions of the saved backtest; later live
    sessions stay in the report and the output says how to extend it.
    """

    code, cmp, info = perform(saved=["2026-12-08", "2026-12-09", "2026-12-10"])
    assert code == 0 and len(cmp) == 4 and len(cmp.dropna()) == 3
    assert "Backtest comparison: 3 sessions through 2026-12-10" in info
    out = capsys.readouterr().out
    assert "over 4 sessions" in out
    assert "the last backtest ends 2026-12-10; run python -m oxs.simulation backtest demo" in out

def test_without_backtest_reports_live_only(perform, capsys):
    """
    No saved backtest: the report is still written, from live returns and fills.
    """

    code, cmp, info = perform()
    assert code == 0 and cmp["backtest"].isna().all() and "No backtest comparison" in info
    assert "fills and live returns only" in capsys.readouterr().out

def test_real_account_ignores_saved_backtest(perform):
    """
    Outside paper mode the saved returns are not read.
    """

    code, cmp, _ = perform(saved=["2026-12-09", "2026-12-10", "2026-12-11"], mode="live")
    assert code == 0 and cmp["backtest"].isna().all()

def test_too_few_live_sessions(perform, capsys):
    """
    No filled order: nothing is written.
    """

    code, cmp, _ = perform(orders=())
    assert code == 0 and cmp is None
    assert "nothing to report" in capsys.readouterr().out

def test_returns_come_from_fills_and_positions(perform):
    """
    Live returns are the strategy's P&L after the 1 USD commission over the
    equity before the session (99, 100, -300, 600 USD on 100,000), from the
    first trade's own session on.
    """

    _, cmp, info = perform()
    assert cmp["live"].round(6).tolist() == [0.00099, 0.000999, -0.002994, 0.006006]
    assert "P&L 499 USD = positions 400 + trades 100 - commissions 1.00" in info
    assert not [line for line in info if line.startswith("WARNING")]

def test_later_start_keeps_earlier_positions(perform):
    """
    With a later --start the contracts bought before it still earn.
    """

    _, cmp, _ = perform(start=date(2026, 12, 10))
    assert cmp["live"].round(6).tolist() == [-0.002994, 0.006006]

def test_report_gets_positions_and_commissions(perform):
    """
    The live report receives what the strategy holds (2 MESH7 bought at 7000,
    valued at the last close 7050), the equity after all P&L, the daily P&L
    with its returns, and each order's commission.
    """

    _, cmp, _ = perform()
    seen = perform.seen
    p = seen["positions"].iloc[0]
    assert (p["symbol"], p["qty"], p["avg_price"], p["close"], p["commission"]) == ("MESH7", 2.0, 7000.0, 7050.0, 1.0)
    assert p["open_pnl"] == pytest.approx(500.0)
    assert seen["equity"] == pytest.approx(100499.0)
    assert p["weight"] == pytest.approx(70500.0 / 100499.0)
    assert seen["pnl"]["return"].tolist() == pytest.approx(cmp["live"].tolist())
    assert seen["ex"]["commission"].tolist() == [1.0]

def test_rebalance_schedule_has_its_own_header_line(perform):
    """
    The rebalance schedule is a header line of its own, so the account line
    stays within the page width.
    """

    _, _, info = perform()
    account = next(line for line in info if line.startswith("Deployment "))
    assert "Rebalance" not in account
    assert any(line.startswith("Rebalance ") for line in info)

def test_later_start_keeps_the_equity_of_earlier_sessions(perform):
    """
    With a later --start the equity on the positions page still includes the
    P&L before it.
    """

    perform(start=date(2026, 12, 10))
    assert perform.seen["equity"] == pytest.approx(100499.0)
    assert len(perform.seen["pnl"]) == 2

def test_warns_when_the_account_holds_something_else(perform, capsys):
    """
    After flatten or a manual trade the fills no longer match the account.
    """

    code, _, info = perform(positions={})
    assert code == 0 and "WARNING position from fills differs from the account: MESH7 2 vs 0" in info
    assert "demo: WARNING position from fills" in capsys.readouterr().out

# %%
# Position Snapshot

@pytest.mark.parametrize("orders, start", [((), None), ((), FIRST)])
def test_positions_recorded_before_the_early_returns(perform, orders, start):
    """
    A strategy that is not live yet, or has too few returns to report, still
    gets its closing snapshot, at today's close and without a slot.
    """

    code, _, _ = perform(orders=orders, start=start, positions={}, now=AFTER_CLOSE, closes=MONDAY)
    snapshot, = perform.broker.snapshots
    assert code == 0
    assert (snapshot["session"], snapshot["slot"]) == (date(2026, 12, 14), None)
    assert snapshot["positions"] == {} and snapshot["multipliers"] == {"1003": 5.0}
    assert snapshot["prices"] == {"1003": 7060.0}

@pytest.mark.parametrize("now", [NOW, datetime(2026, 12, 12, 12, 0, tzinfo=CT)])
def test_no_closing_snapshot_without_a_close(perform, now):
    """
    Nothing is recorded before today's close or on a Saturday.
    """

    perform(now=now, closes=MONDAY)
    assert perform.broker.snapshots == []

def test_missing_close_is_not_replaced_by_an_older_one(perform, capsys):
    """
    Without a bar for today no price is made up, and the output says so.
    """

    perform(now=AFTER_CLOSE)
    assert perform.broker.snapshots[0]["prices"] == {}
    assert "WARNING not in the position snapshot: conId 1003" in capsys.readouterr().out

# %%
# Last Session

@pytest.mark.parametrize("now, last", [
    (NOW, "2026-12-11"),
    (AFTER_CLOSE, "2026-12-14"),
    (datetime(2026, 12, 14, 18, 0, tzinfo=CT), "2026-12-14")])
def test_report_includes_today_once_closed(perform, now, last):
    """
    On a Monday the live period ends on Friday before the close, and on
    Monday after it, also when CME has reopened for Tuesday.
    """

    closes = pd.concat([CLOSES, MONDAY.loc["2026-12-14":]])
    code, cmp, _ = perform(now=now, closes=closes)
    assert code == 0 and cmp.index[-1] == pd.Timestamp(last)

# %%
# Strategy P&L and Attribution

# Daily simulation of the fake strategy
def _save_simulation(records, sessions):
    """
    sim-pnl.csv and sim-positions.csv holding 2 contracts at every close.
    """

    prices = [6000.0 + 10 * i for i in range(len(sessions))]
    pd.DataFrame({"session": sessions, "position_pnl": [0.0] + [100.0] * (len(sessions) - 1), "trade_pnl": 0.0,
                  "commission": 0.0, "return": [0.0] + [0.001] * (len(sessions) - 1)}).to_csv(
        records / "sim-pnl.csv", index=False)
    pd.DataFrame({"session": sessions, "instrument_id": "CONTFUT:MES:CME", "slot": None, "qty": 2.0,
                  "price": prices, "multiplier": 5.0}).to_csv(records / "sim-positions.csv", index=False)

def test_saves_the_strategy_pnl(perform, tmp_path):
    """
    Every session since the first trade, also with a later --start; without
    a daily simulation there is no attribution.
    """

    perform(start=date(2026, 12, 10))
    records = tmp_path / "strategy" / "demo" / "records"
    saved = pd.read_csv(records / "strategy-pnl.csv")
    assert list(saved) == ["session", "position_pnl", "trade_pnl", "commission", "pnl", "return"]
    assert saved["session"].tolist() == ["2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11"]
    assert saved["return"].round(6).tolist() == [0.00099, 0.000999, -0.002994, 0.006006]
    assert not (records / "performance-attribution.csv").exists()

@pytest.mark.parametrize("start, expected", [
    # 300 USD over the 100,199 USD equity before the 10th, 400 over the 100,099 before the 9th
    (date(2026, 12, 10), {"DailyPnl": 600.0, "CumulativeReturn": round(300 / 100_199, 6), "Drawdown": 0.0}),
    (date(2026, 12, 9), {"DailyPnl": 600.0, "CumulativeReturn": round(400 / 100_099, 6), "Drawdown": 0.0}),
])
def test_gives_the_strategy_metrics(perform, monkeypatch, start, expected):
    """
    DailyPnl, CumulativeReturn and Drawdown of the live period, with
    equity = the compounded returns (AD-54).
    """

    seen = {}
    monkeypatch.setattr(workflow_pf, "print_metric", lambda strategy, name, value, *ids: seen.update({(strategy, name): value}))
    perform(start=start)
    assert {name: round(value, 6) for (strategy, name), value in seen.items() if strategy == "demo"} == expected

def test_drawdown_from_the_peak(perform, monkeypatch):
    """
    Live period ending in a loss: the drawdown is the fall from the peak.
    """

    seen = {}
    monkeypatch.setattr(workflow_pf, "print_metric", lambda strategy, name, value, *ids: seen.update({name: value}))
    perform(start=date(2026, 12, 9), now=datetime(2026, 12, 11, 12, 0, tzinfo=CT))
    assert round(seen["Drawdown"], 6) == round(300 / 100_199, 6)

def test_attribution_covers_the_simulated_sessions(perform, tmp_path, capsys):
    """
    Saved with every column of the data dictionary; the missing price before
    the order is a warning.
    """

    records = tmp_path / "strategy" / "demo" / "records"
    _save_simulation(records, ["2026-12-08", "2026-12-09"])
    code, _, _ = perform()
    table = pd.read_csv(records / "performance-attribution.csv", index_col="session")
    assert code == 0 and list(table.index) == ["2026-12-08", "2026-12-09"]
    assert list(table) == ["live_return", "sim_return", "diff", "fill_price", "commission", "unfilled", "rounding",
                           "roll_basis", "residual", "rolling_diff", "within_threshold"]
    assert table["commission"].tolist() == pytest.approx([-0.00001, 0])
    # Only the two equities differ: the simulated 100 USD is over 100,000, the live one over 100,099
    assert table["residual"].iloc[1] == pytest.approx(100 / 100_099 - 100 / 100_000)
    out = capsys.readouterr().out
    assert "against the daily simulation over 2 sessions" in out
    assert "WARNING attribution 2026-12-08: MESH7: no price from before the order" in out

def test_live_is_logged_beside_the_simulation(perform, tmp_path, monkeypatch):
    """
    One line with both returns of the last session both have and one per product held, with the mode of the
    account; the tracking error is against the daily simulation.
    """

    seen = []
    monkeypatch.setattr(workflow_pf, "print_event", lambda kind, fields: seen.append((kind, fields)))
    records = tmp_path / "strategy" / "demo" / "records"
    _save_simulation(records, ["2026-12-08", "2026-12-09"])
    pd.DataFrame({"taken_at": "2026-12-09T22:05:00Z", "instrument_id": ["1003"], "session": ["2026-12-09"], "slot": [None],
                  "qty": [3.0], "price": [7000.0]}).to_csv(records / "ibkr-positions.csv", index=False)
    perform(mode="live")
    events = dict(seen)
    line = events["comparison"]
    assert str(line["session"]) == "2026-12-09" and line["sessions"] == 2 and line["trading_mode"] == "live"
    assert line["diff"] == pytest.approx(line["live_return"] - line["sim_return"])
    assert line["tracking_error"] == events["performance"]["tracking_error"] > 0
    gap = events["position_gap"]
    assert (gap["product"], gap["live_qty"], gap["sim_qty"], gap["qty_gap"]) == ("CONTFUT:MES:CME", 3.0, 2.0, 1.0)

# %%
# Kept Closes

# Broker that records each closes request
class _ClosesBroker:
    """
    daily_closes answers from a fixed table and records (ids, start, end).
    """

    def __init__(self, closes):
        self.closes, self.asked = closes, []

    def daily_closes(self, instrument_ids, start, end):
        """
        Closes of the days asked for; remembers each request.
        """

        self.asked.append((list(instrument_ids), start, end))
        rows = self.closes.loc[(self.closes.index >= pd.Timestamp(start)) & (self.closes.index <= pd.Timestamp(end)),
                               [i for i in instrument_ids if i in self.closes]]
        return rows

def test_closes_are_kept_and_only_recent_sessions_asked(tmp_path):
    """
    A contract still held is asked from CLOSE_OVERLAP_DAYS before its last
    kept close, and a revised close replaces the kept one; a flat contract
    whose last order has a kept close is not asked at all.
    """

    from dataclasses import replace

    records = tmp_path / "records"
    records.mkdir()
    pd.DataFrame({"session": ["2026-12-01", "2026-12-04", "2026-12-10", "2026-12-11"],
                  "instrument_id": ["1001", "1001", "1003", "1003"],
                  "close": [6900.0, 6950.0, 6990.0, 7050.0]}).to_csv(records / workflow_pf.CLOSES, index=False)
    orders = [replace(ORDER, client_order_id="demo-2026-12-01T1445-MESU6-open", instrument_id="1001"),
              replace(ORDER, client_order_id="demo-2026-12-04T1445-MESU6-close", instrument_id="1001", side="sell"),
              ORDER]
    broker = _ClosesBroker(pd.DataFrame({"1003": [7055.0, 7060.0]},
                                        index=pd.to_datetime(["2026-12-11", "2026-12-14"])))
    strategy = SimpleNamespace(folder=tmp_path, records=tmp_path / "records")
    closes = workflow_pf._live_closes(strategy, broker, orders, date(2026, 12, 1), date(2026, 12, 14))
    assert broker.asked == [(["1003"], date(2026, 12, 6), date(2026, 12, 14))]
    assert closes.loc["2026-12-11", "1003"] == 7055.0 and closes.loc["2026-12-14", "1003"] == 7060.0
    assert closes.loc["2026-12-04", "1001"] == 6950.0
    saved = pd.read_csv(records / workflow_pf.CLOSES, dtype={"instrument_id": str})
    assert len(saved) == 5 and saved["close"].tolist()[-2:] == [7055.0, 7060.0]

def test_closes_without_kept_file_start_at_the_first_order(tmp_path):
    """
    Without kept closes each contract is asked from its first order session.
    """

    (tmp_path / "records").mkdir()
    broker = _ClosesBroker(CLOSES)
    strategy = SimpleNamespace(folder=tmp_path, records=tmp_path / "records")
    closes = workflow_pf._live_closes(strategy, broker, [ORDER], date(2026, 12, 1), date(2026, 12, 11))
    assert broker.asked == [(["1003"], FIRST, date(2026, 12, 11))]
    assert closes["1003"].tolist() == CLOSES["1003"].tolist()
    assert (tmp_path / "records" / workflow_pf.CLOSES).exists()

# %%
# Deployments

def test_reconciliation_keeps_oxs_and_ibkr_apart(perform, tmp_path):
    """
    The OXS P&L and the IBKR equity are set side by side; a session without IBKR equity is N/A, and the
    OXS P&L is the same with or without IBKR data (IBKR never overwrites it).
    """

    records = tmp_path / "strategy" / "demo" / "records"
    perform()
    alone = pd.read_csv(records / "strategy-pnl.csv")
    equity = pd.Series([1_000_000.0, 1_000_500.0], index=pd.to_datetime(["2026-12-08", "2026-12-09"]))
    perform(equity=equity)
    table = pd.read_csv(records / workflow_pf.RECONCILIATION, keep_default_na=False)
    assert list(table) == ["session", "oxs_pnl", "ibkr_equity", "ibkr_change", "difference"]
    assert table["oxs_pnl"].tolist() == alone["pnl"].tolist() == pd.read_csv(records / "strategy-pnl.csv")["pnl"].tolist()
    assert table["ibkr_equity"].tolist()[2:] == ["N/A", "N/A"] and table["ibkr_change"].tolist()[0] == "N/A"
    assert float(table["ibkr_change"][1]) == 500.0

def test_settlement_needs_a_flat_account(perform, tmp_path, capsys):
    """
    performance --settle of a stopped deployment that still holds a position is refused: settlement.json
    says why and the account stays with the deployment.
    """

    from oxs.live.deployments import read_fence

    code, _, _ = perform(status="stopped", settle=True, now=AFTER_CLOSE, closes=MONDAY)
    settlement = json.loads((tmp_path / "strategy" / "demo" / "records" / "settlement.json").read_text())
    assert code == 1 and not settlement["ok"] and any("flatten first" in f for f in settlement["failures"])
    assert read_fence("DEMO")["status"] == "active" and "NOT SETTLED" in capsys.readouterr().out

def test_flat_stopped_deployment_is_settled(perform, tmp_path):
    """
    Flat, closed session, nothing open and every commission in: settled, and the account fence is released
    so the next deployment can take the account.
    """

    from oxs.live.deployments import read_fence

    code, _, _ = perform(status="stopped", settle=True, now=AFTER_CLOSE, closes=MONDAY, positions={})
    settlement = json.loads((tmp_path / "strategy" / "demo" / "records" / "settlement.json").read_text())
    assert code == 0 and settlement["ok"] and settlement["failures"] == []
    assert read_fence("DEMO")["status"] == "closed"

def test_active_deployment_is_not_settled(perform):
    """
    An active deployment is never settled: it must be stopped first.
    """

    code, _, _ = perform(settle=True, now=AFTER_CLOSE, closes=MONDAY, positions={})
    assert code == 1
