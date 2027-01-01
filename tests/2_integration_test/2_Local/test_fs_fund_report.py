"""
test_fs_fund_report.py - Integration tests of oxs.fund.workflow_fs and the command line: reports from files to PDF.
"""

# %%
# Imports
import json
import shutil
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from matplotlib.axes import Axes
from matplotlib.figure import Figure

from oxs.fund import workflow_fs
from oxs.fund.__main__ import main
from oxs.fund.accounting import example_costs
from oxs.strategy_loader import loader

STRATEGY = Path(__file__).resolve().parents[3] / "strategy" / "strategy_example"
figure_text, axes_text = Figure.text, Axes.text

# %%
# Fixtures

# Benchmark without the gold
@pytest.fixture(autouse=True)
def bars(monkeypatch):
    """
    One close per calendar week for any instrument.
    """
    days = pd.date_range("2024-06-24", "2026-12-31", freq="W-MON", tz="UTC")
    table = pd.DataFrame({"timestamp": days, "close": range(100, 100 + len(days))})
    monkeypatch.setattr(workflow_fs, "read_daily_bars", lambda ids, start, end, asof: (table, None))

# %%
# Reports

def test_scorecard_and_statements(fund_root, capsys):
    """
    The commands write one PDF per report, named by the last session; --issue also
    keeps a record of the statement, and nothing warns.
    """

    assert main(["scorecard", "fund_example"]) == 0
    assert main(["statement", "fund_example", "A"]) == 0
    assert main(["statement", "fund_example", "B", "--issue"]) == 0
    records = fund_root / "fund_example" / "records"
    last = pd.read_csv(records / "fund-daily.csv")["session"].iloc[-1]
    assert {p.name for p in records.glob("*.pdf")} == {f"{last}-scorecard.pdf", f"{last}-statement-A.pdf",
                                                       f"{last}-statement-B.pdf"}
    record = json.loads((records / "issued" / f"{last}-statement-B.json").read_text())
    assert (record["investor"], record["asof"]) == ("B", last)
    assert "WARNING" not in capsys.readouterr().out


def test_past_day_does_not_know_what_came_later(fund_root):
    """
    The books of a past day equal the same days of the full books, without investors
    that joined later.
    """

    day = date(2025, 6, 30)
    past, now = workflow_fs.make_books("fund_example", day), workflow_fs.make_books("fund_example")
    pd.testing.assert_frame_equal(past.daily, now.daily[now.daily.index <= pd.Timestamp(day)])
    assert set(past.lots["investor"]) == {"A"} and past.notes == []


def test_past_day_does_not_write_the_saved_tables(fund_root):
    """
    The books of a past day write nothing to records/.
    """

    workflow_fs.make_books("fund_example", date(2025, 6, 30))
    assert not (fund_root / "fund_example" / "records").exists()


def test_statement_after_everything_was_redeemed(fund_root):
    """
    An investor who redeemed everything still gets a statement.
    """

    assert main(["flow", "fund_example", "--date", "2025-12-01", "--investor", "B", "--type", "redemption", "--amount", "all"]) == 0
    assert main(["statement", "fund_example", "B"]) == 0


def test_young_fund_and_no_benchmark(fund_root, monkeypatch):
    """
    Both reports are written for a fund of a few days without benchmark prices.
    """

    monkeypatch.setattr(workflow_fs, "read_daily_bars", lambda *a: (pd.DataFrame(), None))
    assert main(["scorecard", "fund_example", "--asof", "2024-07-03"]) == 0
    assert main(["statement", "fund_example", "A", "--asof", "2024-07-03"]) == 0


# Positions and a gold in which MCL, MYM and MES rose most
def test_statement_shows_what_is_held_and_why(fund_root, monkeypatch):
    """
    The statement shows the weights held on the last day and the signal of the day
    before the positions changed.
    """

    folder = loader.STRATEGY_ROOT / "strategy_example"
    shutil.copytree(STRATEGY, folder, ignore=shutil.ignore_patterns("records", "__pycache__"), dirs_exist_ok=True)
    last = pd.read_csv(folder / "records" / "backtest-returns.csv")["session"].iloc[-1]
    before = str((pd.Timestamp(last) - pd.offsets.BDay()).date())
    ids = {"MCL": "CONTFUT:MCL:NYMEX", "MYM": "CONTFUT:MYM:CBOT", "MES": "CONTFUT:MES:CME", "MNQ": "CONTFUT:MNQ:CME"}
    rows = [[f"{day}T22:00:00Z", ids[s], day, None, 90000.0] for day, names in
            [(before, ("MCL", "MNQ", "MES")), (last, ("MCL", "MYM", "MES"))] for s in names]
    pd.DataFrame(rows, columns=["taken_at", "instrument_id", "session", "slot", "market_value"]).to_csv(
        folder / "records" / "sim-positions.csv", index=False)
    asked = []

    # Rising closes of 200 days; remembers the last day asked for
    def gold(wanted, start, end, asof):
        asked.append(end)
        days = pd.date_range(pd.Timestamp(end) - pd.Timedelta(days=200), pd.Timestamp(end), tz="UTC")
        rise = {"CONTFUT:MCL:NYMEX": 3, "CONTFUT:MYM:CBOT": 2, "CONTFUT:MES:CME": 1}
        return pd.concat([pd.DataFrame({"timestamp": days, "instrument_id": i,
                                        "close": [1000.0 + rise.get(i, 0) * n for n in range(len(days))]}) for i in wanted]), None

    monkeypatch.setattr(workflow_fs, "read_daily_bars", gold)
    shown, write = {}, workflow_fs.write_statement
    monkeypatch.setattr(workflow_fs, "write_statement", lambda *a: shown.update(views=a[-1]) or write(*a))
    assert main(["statement", "fund_example", "B"]) == 0
    view = shown["views"][0]
    assert (view.name, view.profile["id"]) == ("期货动量", "S01") and 0 < view.share <= 1
    assert {s: v for s, v in view.held.iloc[-1].items() if v} == pytest.approx({"MCL": 0.3, "MYM": 0.3, "MES": 0.3})
    # Ranked on the day before the change, so it explains the products that are held
    assert list(view.signal.index[:3]) == ["MCL", "MYM", "MES"] and str(asked[-1]) < last


# The example with 100,000 USD follows the same fees as the ledger
def test_example_is_the_model_investor(fund_root):
    """
    The 100,000 USD example in the report pays the same fees as the ledger and ends
    at the fund's net index.
    """

    books = workflow_fs.make_books("fund_example")
    costs = example_costs(books.daily, books.settings.fees, 100000)
    assert costs["closing"] == pytest.approx(100000 * books.daily["net_index"].iloc[-1], abs=0.01)
    assert 100000 + costs["pnl"] - costs["management_fee"] - costs["performance_fee"] == pytest.approx(costs["closing"], abs=0.01)


def test_scorecard_splits_a_backtest_and_names_no_investor(fund_root, monkeypatch):
    """
    The scorecard splits a backtest into IS and OOS with the embargo between them,
    and names no investor and no strategy folder.
    """

    folder = loader.STRATEGY_ROOT / "strategy_example"
    shutil.copytree(STRATEGY, folder, ignore=shutil.ignore_patterns("records", "__pycache__"), dirs_exist_ok=True)
    texts, write = [], workflow_fs.write_scorecard
    monkeypatch.setattr(Figure, "text", lambda self, x, y, s, **k: texts.append(s) or figure_text(self, x, y, s, **k))
    monkeypatch.setattr(Axes, "text", lambda self, x, y, s, **k: texts.append(s) or axes_text(self, x, y, s, **k))
    shown = {}
    monkeypatch.setattr(workflow_fs, "write_scorecard", lambda *a: shown.update(views=a[-2]) or write(*a))
    assert main(["scorecard", "fund_example"]) == 0
    first, second = shown["views"][0].segments
    # 21 sessions of embargo lie between the two
    assert (first[0], str(first[2]), second[0]) == ("IS", "2025-06-30", "OOS") and (second[1] - first[2]).days > 21
    page = "\n".join(texts)
    assert "基金介绍" in page and "我们为什么这么操作：期货动量" in page
    assert not [word for word in ("客户", "strategy_example", "没有数据") if word in page.replace("这一天的持仓没有数据。", "")]


def test_scorecard_with_two_strategies(fund_root):
    """
    Both reports are written for a fund with two strategies.
    """

    records = loader.STRATEGY_ROOT / "second" / "records"
    records.mkdir(parents=True)
    saved = pd.read_csv(loader.STRATEGY_ROOT / "strategy_example" / "records" / "backtest-returns.csv")
    saved.assign(strategy=-saved["strategy"]).to_csv(records / "backtest-returns.csv", index=False)
    path = fund_root / "fund_example" / "fund.yaml"
    path.write_text(path.read_text().replace("strategies:\n", "strategies:\n  - strategy: second\n    capital:\n"
                                             "      - {from: 2024-06-28, amount: 30000}\n", 1))
    assert main(["scorecard", "fund_example"]) == 0
    assert main(["statement", "fund_example", "A"]) == 0


# %%
# Errors

@pytest.mark.parametrize("command, message", [
    (["statement", "fund_example", "Z"], "investor Z is not in"),
    (["statement", "fund_example", "B", "--asof", "2025-01-31"], "no contribution of investor B yet"),
    (["scorecard", "fund_example", "--asof", "2024-06-28"], "no backtest strategy has P&L after 2024-06-28")])
def test_errors_are_printed(fund_root, capsys, command, message):
    """
    A command that cannot run prints the reason and exits with 1.
    """

    assert main(command) == 1
    assert message in capsys.readouterr().out


def test_flow_needs_all_its_values(fund_root):
    """
    flow without its date, type and amount exits with a usage error.
    """

    with pytest.raises(SystemExit, match="2"):
        main(["flow", "fund_example", "--investor", "A"])
