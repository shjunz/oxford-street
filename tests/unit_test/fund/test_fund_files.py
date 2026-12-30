"""
test_fund_files.py - Unit tests of oxs.fund.fund_files: settings, the append-only flows and the kept reports.
"""

# %%
# Imports
import json
from datetime import date

import pandas as pd
import pytest

from oxs.fund import fund_files
from oxs.fund.fund_files import add_flow, issue_report, load_fund, read_flows, read_investors, save_table

# %%
# Settings

def test_example_fund(fund_root):
    settings = load_fund("example")
    assert (settings.mode, settings.manager_pays_fees) == ("backtest", False)
    assert read_investors("example")["name"].tolist() == ["资金A", "资金B"]


@pytest.mark.parametrize("old, new, message", [
    ("mode: backtest", "mode: demo", "mode is 'demo'"),
    ("mode: backtest", "mode: live", "strategies is needed for mode backtest and only for it"),
    ("performance: 0.05", "performance: 5", "a fee rate is a share"),
    ("manager_pays_fees: false", "manager_pays_fees: maybe", "must be true or false"),
    ("manager_pays_fees: false", "", "missing manager_pays_fees")])
def test_wrong_settings_are_refused(fund_root, old, new, message):
    path = fund_root / "example" / "fund.yaml"
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))
    with pytest.raises(ValueError, match=message):
        load_fund("example")


def test_investor_twice_is_refused(fund_root):
    path = fund_root / "example" / "investors.csv"
    path.write_text(path.read_text() + "A,again,false\n")
    with pytest.raises(ValueError, match="one row per investor"):
        read_investors("example")


# %%
# Flows

def test_flows_are_only_appended(fund_root):
    path = fund_root / "example" / "flows.csv"
    before = path.read_text()
    assert add_flow("example", date(2026, 4, 1), "B", "redemption", None) == "F0004"
    assert add_flow("example", voids="F0003", note="typo") == "F0005"
    # The rows that were there keep their content
    old, new = [pd.read_csv(p, dtype=str) for p in (pd.io.common.StringIO(before), path)]
    assert new.iloc[:3].astype({"amount": float}).equals(old.astype({"amount": float}))
    flows = read_flows("example")
    assert flows["flow_id"].tolist() == ["F0001", "F0002", "F0004"]
    assert pd.isna(flows["amount"].iloc[-1])


@pytest.mark.parametrize("arguments, message", [
    ({"day": date(2026, 4, 1), "investor": "Z", "flow_type": "contribution", "amount": 1.0}, "investor Z"),
    ({"day": date(2026, 4, 1), "investor": "A", "flow_type": "gift", "amount": 1.0}, "type is 'gift'"),
    ({"day": date(2026, 4, 1), "investor": "A", "flow_type": "contribution", "amount": -1.0}, "must be positive"),
    ({"day": date(2026, 4, 1), "investor": "A", "flow_type": "contribution", "amount": float("nan")}, "must be positive"),
    ({"day": date(2026, 4, 1), "investor": "A", "flow_type": "contribution"}, "must be positive"),
    ({"voids": "F0099"}, "F0099 is not a flow")])
def test_wrong_flows_are_refused(fund_root, arguments, message):
    before = (fund_root / "example" / "flows.csv").read_text()
    with pytest.raises(ValueError, match=message):
        add_flow("example", **arguments)
    assert (fund_root / "example" / "flows.csv").read_text() == before


# %%
# Results

def test_changed_history_is_reported(fund_root):
    table = pd.DataFrame({"session": ["2026-03-02", "2026-03-03"], "nav": [1.0, 2.0]})
    assert save_table("example", fund_files.DAILY, table) is None
    longer = pd.concat([table, pd.DataFrame({"session": ["2026-03-04"], "nav": [3.0]})])
    assert save_table("example", fund_files.DAILY, longer) is None
    assert save_table("example", fund_files.DAILY, longer.assign(nav=[1.0, 2.5, 3.0])) == "2026-03-03"


def test_issued_report_is_never_replaced(fund_root):
    path = fund_root / "example" / "records" / "2026-03-02-scorecard.pdf"
    first = issue_report("example", path, b"one", {"report": "scorecard"}, "abc")
    second = issue_report("example", path, b"two", {"report": "scorecard"}, "abc")
    assert (first.name, second.name) == ("2026-03-02-scorecard.pdf", "2026-03-02-scorecard_2.pdf")
    assert (first.read_bytes(), second.read_bytes()) == (b"one", b"two")
    assert json.loads(second.with_suffix(".json").read_text())["file"] == second.name
