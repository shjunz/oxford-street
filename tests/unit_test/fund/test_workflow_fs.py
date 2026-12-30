"""
test_workflow_fs.py - Unit tests of oxs.fund.workflow_fs and the command line: reports from files to PDF.
"""

# %%
# Imports
import json
from datetime import date

import pandas as pd
import pytest

from oxs.fund import workflow_fs
from oxs.fund.__main__ import main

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
    assert main(["scorecard", "example"]) == 0
    assert main(["statement", "example", "A"]) == 0
    assert main(["statement", "example", "B", "--issue"]) == 0
    records = fund_root / "example" / "records"
    last = pd.read_csv(records / "fund-daily.csv")["session"].iloc[-1]
    assert {p.name for p in records.glob("*.pdf")} == {f"{last}-scorecard.pdf", f"{last}-statement-A.pdf",
                                                       f"{last}-statement-B.pdf"}
    record = json.loads((records / "issued" / f"{last}-statement-B.json").read_text())
    assert (record["investor"], record["asof"]) == ("B", last)
    assert "WARNING" not in capsys.readouterr().out


def test_past_day_does_not_know_what_came_later(fund_root):
    day = date(2025, 6, 30)
    past, now = workflow_fs.make_books("example", day), workflow_fs.make_books("example")
    pd.testing.assert_frame_equal(past.daily, now.daily[now.daily.index <= pd.Timestamp(day)])
    assert set(past.lots["investor"]) == {"A"} and past.notes == []


def test_past_day_does_not_write_the_saved_tables(fund_root):
    workflow_fs.make_books("example", date(2025, 6, 30))
    assert not (fund_root / "example" / "records").exists()


def test_statement_after_everything_was_redeemed(fund_root):
    assert main(["flow", "example", "--date", "2025-12-01", "--investor", "B", "--type", "redemption", "--amount", "all"]) == 0
    assert main(["statement", "example", "B"]) == 0


def test_young_fund_and_no_benchmark(fund_root, monkeypatch):
    monkeypatch.setattr(workflow_fs, "read_daily_bars", lambda *a: (pd.DataFrame(), None))
    assert main(["scorecard", "example", "--asof", "2024-07-03"]) == 0
    assert main(["statement", "example", "A", "--asof", "2024-07-03"]) == 0


# %%
# Errors

@pytest.mark.parametrize("command, message", [
    (["statement", "example", "Z"], "investor Z is not in"),
    (["statement", "example", "B", "--asof", "2025-01-31"], "no contribution of investor B yet"),
    (["scorecard", "example", "--asof", "2024-06-28"], "no backtest strategy has P&L after 2024-06-28")])
def test_errors_are_printed(fund_root, capsys, command, message):
    assert main(command) == 1
    assert message in capsys.readouterr().out


def test_flow_needs_all_its_values(fund_root):
    with pytest.raises(SystemExit):
        main(["flow", "example", "--investor", "A"])
