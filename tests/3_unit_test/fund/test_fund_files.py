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
from oxs.runtime import storage

# %%
# Settings

def test_example_fund(fund_root):
    """
    The example fund loads as a backtest fund with its two investors.
    """

    settings = load_fund("fund_example")
    assert (settings.mode, settings.manager_pays_fees) == ("backtest", False)
    assert read_investors("fund_example")["name"].tolist() == ["客户A", "客户B"]


@pytest.mark.parametrize("old, new, message", [
    ("mode: backtest", "mode: demo", "mode is 'demo'"),
    ("mode: backtest", "mode: live", "strategies is needed for mode backtest and only for it"),
    ("performance: 0.05", "performance: 5", "a fee rate is a share"),
    ("manager_pays_fees: false", "manager_pays_fees: maybe", "must be true or false"),
    ("manager_pays_fees: false", "", "missing manager_pays_fees"),
    ("signal: momentum", "signal: magic", "profile of strategy_example is missing or has a wrong signal"),
    ("    why:", "    reason:", "profile of strategy_example is missing or has a wrong why")])
def test_wrong_settings_are_refused(fund_root, old, new, message):
    """
    Each mistake in fund.yaml is refused with a message that names it.
    """

    path = fund_root / "fund_example" / "fund.yaml"
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))
    with pytest.raises(ValueError, match=message):
        load_fund("fund_example")


def test_investor_twice_is_refused(fund_root):
    """
    An investor id on two rows of investors.csv is refused.
    """

    path = fund_root / "fund_example" / "investors.csv"
    path.write_text(path.read_text() + "A,again,false\n")
    with pytest.raises(ValueError, match="one row per investor"):
        read_investors("fund_example")


# %%
# Flows

def test_flows_are_only_appended(fund_root):
    """
    A new flow and a void add rows and leave the old rows as they were; the voided
    flow is no longer read.
    """

    path = fund_root / "fund_example" / "flows.csv"
    before = path.read_text()
    assert add_flow("fund_example", date(2026, 4, 1), "B", "redemption", None) == "F0004"
    assert add_flow("fund_example", voids="F0003", note="typo") == "F0005"
    # The rows that were there keep their content
    old, new = [pd.read_csv(p, dtype=str) for p in (pd.io.common.StringIO(before), path)]
    assert new.iloc[:3].astype({"amount": float}).equals(old.astype({"amount": float}))
    flows = read_flows("fund_example")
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
    """
    A wrong flow is refused and flows.csv stays the same.
    """

    before = (fund_root / "fund_example" / "flows.csv").read_text()
    with pytest.raises(ValueError, match=message):
        add_flow("fund_example", **arguments)
    assert (fund_root / "fund_example" / "flows.csv").read_text() == before


# %%
# Results

def test_changed_history_is_reported(fund_root):
    """
    save_table returns None when rows are only added, and the first changed session
    when an old value differs.
    """

    table = pd.DataFrame({"session": ["2026-03-02", "2026-03-03"], "nav": [1.0, 2.0]})
    assert save_table("fund_example", fund_files.DAILY, table) is None
    longer = pd.concat([table, pd.DataFrame({"session": ["2026-03-04"], "nav": [3.0]})])
    assert save_table("fund_example", fund_files.DAILY, longer) is None
    assert save_table("fund_example", fund_files.DAILY, longer.assign(nav=[1.0, 2.5, 3.0])) == "2026-03-03"


def test_issued_report_is_never_replaced(fund_root):
    """
    A second report of the same name gets the suffix _2 and the first one keeps its
    content.
    """

    path = fund_root / "fund_example" / "records" / "2026-03-02-scorecard.pdf"
    first = issue_report("fund_example", path, b"one", {"report": "scorecard"}, "abc")
    second = issue_report("fund_example", path, b"two", {"report": "scorecard"}, "abc")
    assert (first.name, second.name) == ("2026-03-02-scorecard.pdf", "2026-03-02-scorecard_2.pdf")
    assert (first.read_bytes(), second.read_bytes()) == (b"one", b"two")
    assert json.loads(second.with_suffix(".json").read_text())["file"] == second.name


# %%
# S3

def test_s3_keys_do_not_follow_the_docs_folder(fund_root, monkeypatch):
    """
    With S3 the files are at fund_record/{fund}/, wherever FUND_ROOT is, and an issued report is never replaced.
    """

    class Store:
        # No objects at the start
        def __init__(self):
            self.objects = {"fund_record/fund_example/records/issued/a.pdf": b"first"}

        # Content of an object, None if missing
        def get(self, key):
            return self.objects.get(key), None

        # Keep the content of an object
        def put(self, key, body, producer):
            self.objects[key] = body

        # Keys under a prefix, with empty ETags
        def list_etags(self, prefix):
            return {key: "" for key in self.objects if key.startswith(prefix)}

    store = Store()
    monkeypatch.setattr(storage, "s3_store", lambda: store)
    flow = fund_files.add_flow("fund_example", date(2026, 1, 5), "A", "contribution", 1000.0)
    issued = fund_files.issue_report("fund_example", fund_root / "fund_example" / "records" / "a.pdf", b"second", {}, "sha")

    assert flow in store.objects["fund_record/fund_example/flows.csv"].decode()
    assert flow in set(fund_files.read_flows("fund_example")["flow_id"])
    assert issued.name == "a_2.pdf" and issued.read_bytes() == b"second"
    assert store.objects["fund_record/fund_example/records/issued/a.pdf"] == b"first"
    assert {key.split("/")[0] for key in store.objects} == {"fund_record"}
