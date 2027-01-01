"""
test_deployments.py - Unit tests of oxs.live.deployments: the registry rules, the lifecycle, the flat switch of one account and the account fence.
"""

# %%
# Imports
import json
import shutil
from datetime import datetime, timezone

import pandas as pd
import pytest

from oxs.live import deployments, operations, shared
from oxs.live.brokers import make_broker
from oxs.live.deployments import (Deployment, bind_deployment, change_status, check_registry, claim_account,
                                  create_deployment, fence_failures, find_deployment, load_registry, read_fence,
                                  release_account, trading_failures)
from oxs.strategy_loader import loader

# %%
# Helpers

# Times of the tests
JAN = datetime(2026, 1, 5, tzinfo=timezone.utc)
MAR = datetime(2026, 3, 2, tzinfo=timezone.utc)
MAY = datetime(2026, 5, 4, tzinfo=timezone.utc)

# Strategy root with two strategies and an empty registry
@pytest.fixture
def root(tmp_path, monkeypatch):
    """
    strategy/ with alpha and beta (copies of strategy_example without its records) and an
    empty deployments.yaml; loader.STRATEGY_ROOT points at it.

    Returns
    -------
    registry : Path
        The registry file.
    """

    folder = tmp_path / "strategy"
    for name in ("alpha", "beta"):
        shutil.copytree(loader.STRATEGY_ROOT / "strategy_example", folder / name,
                        ignore=shutil.ignore_patterns("records", "deployments", "_meta", "__pycache__", "*.pdf"))
    registry = folder / deployments.REGISTRY
    registry.write_text("deployments: []\n")
    monkeypatch.setattr(loader, "STRATEGY_ROOT", folder)

    return registry

# One registry entry, without the parsing of load_registry
def _deployment(id, account="ACCT", status="active", start=None, end=None, strategy="alpha", mode="paper"):
    """
    Deployment made directly, not read from a registry.
    """

    return Deployment(id=id, strategy=strategy, account=account, mode=mode, status=status, start=start, end=end,
                      capital=None, config_version="UNKNOWN", folder=f"/tmp/{id}")

# Settle a stopped deployment as performance --settle does when the account is flat
def _settle(registry, deployment_id, at):
    """
    Write a settlement that succeeded and release the account.
    """

    d = next(x for x in load_registry(registry) if x.id == deployment_id)
    records = d.folder / "records"
    records.mkdir(parents=True, exist_ok=True)
    (records / deployments.SETTLEMENT).write_text(json.dumps({"ok": True, "settled_at": at.isoformat(),
                                                              "failures": []}))
    release_account(d)

# %%
# Registry Rules

def test_one_account_holds_one_deployment():
    """
    Two deployments in a holding state on one account are refused; on two accounts they may run at once.
    """

    with pytest.raises(ValueError, match="ACCT"):
        check_registry([_deployment("a1"), _deployment("b1", status="paused", strategy="beta")])
    assert len(check_registry([_deployment("a1"), _deployment("b1", account="OTHER", strategy="beta")])) == 2

def test_periods_on_one_account_never_overlap():
    """
    A closed deployment's period may not overlap the next one's on the same account; back to back is allowed.
    """

    first = _deployment("a1", status="closed", start=JAN, end=MAR)
    with pytest.raises(ValueError, match="overlap"):
        check_registry([first, _deployment("b1", start=datetime(2026, 2, 2, tzinfo=timezone.utc), strategy="beta")])
    assert len(check_registry([first, _deployment("b1", start=MAR, strategy="beta")])) == 2

@pytest.mark.parametrize("entries, message", [
    ([_deployment("a1"), _deployment("a1", account="OTHER")], "a1"),
    ([_deployment("a1", status="closed", start=JAN)], "end"),
    ([_deployment("a1", status="closed", start=MAR, end=JAN)], "end"),
    ([_deployment("a1", status="closed", start=JAN, end=MAR), _deployment("b1", start=MAR, mode="live")],
     "either paper or live"),
])
def test_broken_registry_is_refused(entries, message):
    """
    A duplicate id, a closed deployment without an end, or an end before its start stop the load.
    """

    with pytest.raises(ValueError, match=message):
        check_registry(entries)

def test_no_default_deployment(root):
    """
    A strategy with two running deployments needs --deployment; an id of another strategy is refused.
    """

    create_deployment("a1", "alpha", "acct", "paper", path=root)
    create_deployment("a2", "alpha", "other", "paper", path=root)
    change_status("a1", "activate", JAN, root)
    change_status("a2", "activate", JAN, root)
    with pytest.raises(ValueError, match="pass --deployment"):
        find_deployment("alpha")
    assert find_deployment("alpha", "a2").account == "OTHER"
    with pytest.raises(ValueError, match="belongs to strategy alpha"):
        find_deployment("beta", "a1")

def test_bind_uses_the_deployment_account_capital_and_folder(root):
    """
    The bound strategy trades the deployment's account with its capital, and keeps its records and
    order ids in the deployment's own folder.
    """

    create_deployment("a1", "alpha", "acct", "paper", capital=250000, path=root)
    change_status("a1", "activate", JAN, root)
    s = bind_deployment(loader.load_strategy("alpha"))
    assert (s.paper["account"], s.paper["capital"], s.config["paper"]["account"]) == ("ACCT", 250000, "ACCT")
    assert s.owner == "a1" and s.records == root.parent / "alpha" / "deployments" / "a1" / "records"
    assert bind_deployment(s) is s

def test_deployment_mode_is_given_and_reaches_the_broker(root):
    """
    Every deployment says whether its account is paper or live: there is no default, an unknown
    mode is refused, and the bound strategy carries the mode the broker checks (it accepts only paper).
    """

    with pytest.raises(TypeError, match="mode"):
        create_deployment("a1", "alpha", "acct", path=root)
    with pytest.raises(ValueError, match="mode"):
        create_deployment("a1", "alpha", "acct", "demo", path=root)
    create_deployment("l1", "alpha", "real", "live", path=root)
    change_status("l1", "activate", JAN, root)
    s = bind_deployment(loader.load_strategy("alpha"), "l1")
    assert s.paper["mode"] == s.config["paper"]["mode"] == "live"
    with pytest.raises(ValueError, match="only supports mode='paper'"):
        make_broker(s)

# %%
# Lifecycle

def test_strategy_a_then_b_then_a_on_one_account(root):
    """
    Flat switch A -> B -> A on one account: B cannot start while A holds the account, A cannot close
    before it is settled, and each deployment keeps its own period.
    """

    create_deployment("a1", "alpha", "acct", "paper", path=root)
    create_deployment("b1", "beta", "acct", "paper", path=root)
    change_status("a1", "activate", JAN, root)
    with pytest.raises(ValueError, match="held by"):
        change_status("b1", "activate", JAN, root)
    change_status("a1", "stop", MAR, root)
    with pytest.raises(ValueError, match="settle"):
        change_status("a1", "close", MAR, root)
    _settle(root, "a1", MAR)
    change_status("a1", "close", MAR, root)
    change_status("b1", "activate", MAR, root)
    change_status("b1", "stop", MAY, root)
    _settle(root, "b1", MAY)
    change_status("b1", "close", MAY, root)
    create_deployment("a2", "alpha", "acct", "paper", path=root)
    change_status("a2", "activate", MAY, root)

    periods = {d.id: (d.status, d.start, d.end) for d in load_registry(root)}
    assert periods == {"a1": ("closed", JAN, MAR), "b1": ("closed", MAR, MAY), "a2": ("active", MAY, None)}

def test_pause_and_resume(root):
    """
    A paused deployment keeps the account but may not trade; resume makes it active again.
    """

    create_deployment("a1", "alpha", "acct", "paper", path=root)
    create_deployment("b1", "beta", "acct", "paper", path=root)
    change_status("a1", "activate", JAN, root)
    paused = change_status("a1", "pause", MAR, root)
    assert trading_failures(paused, MAR) == ["deployment a1 is paused, not active"]
    with pytest.raises(ValueError, match="held by"):
        change_status("b1", "activate", MAR, root)
    assert trading_failures(change_status("a1", "resume", MAR, root), MAR) == []

def test_trading_only_inside_the_period():
    """
    An active deployment does not trade before its start or after its end.
    """

    d = _deployment("a1", start=MAR, end=MAY)
    assert trading_failures(d, MAR) == []
    assert trading_failures(d, JAN) and trading_failures(d, MAY)

# %%
# Account Fence

def test_stale_deployment_cannot_trade(root):
    """
    After the switch the fence names the new deployment: a task of the old one, still running code of
    a registry where it was active, is refused at the claim and again just before submit.
    """

    create_deployment("a1", "alpha", "acct", "paper", path=root)
    a1 = change_status("a1", "activate", JAN, root)
    assert claim_account(a1, load_registry(root)) == [] and fence_failures(a1) == []
    change_status("a1", "stop", MAR, root)
    _settle(root, "a1", MAR)
    change_status("a1", "close", MAR, root)
    create_deployment("b1", "beta", "acct", "paper", path=root)
    b1 = change_status("b1", "activate", MAR, root)
    assert claim_account(b1, load_registry(root)) == []
    assert read_fence("ACCT")["deployment"] == "b1"

    assert claim_account(a1, [a1]) and fence_failures(a1)

def test_account_is_not_taken_over_before_the_old_deployment_closes():
    """
    While the fence names a deployment that is not closed, another one may not claim the account.
    """

    a1 = _deployment("a1")
    b1 = _deployment("b1", strategy="beta")
    assert claim_account(a1, [a1]) == []
    failures = claim_account(b1, [a1, b1])
    assert failures and "held by deployment a1" in failures[0]
    assert fence_failures(b1)

def test_paper_account_never_turns_live():
    """
    The account fence keeps the mode of the deployment that claimed it: a deployment of the other
    mode is refused even when the old one is closed.
    """

    paper = _deployment("a1", status="closed", start=JAN, end=MAR)
    live = _deployment("l1", start=MAR, mode="live")
    deployments._write_fence(paper, "closed")
    assert "paper account" in claim_account(live, [paper, live])[0]
    assert read_fence("ACCT")["deployment"] == "a1"

def test_closed_fence_refuses_its_own_deployment():
    """
    Once settled and released, the old deployment cannot claim the account back.
    """

    a1 = _deployment("a1")
    claim_account(a1, [a1])
    release_account(a1)
    assert claim_account(a1, [a1]) and fence_failures(a1)

# %%
# History

def test_history_uses_only_each_deployment_period(root, capsys):
    """
    alpha's lifetime P&L uses a1 (Jan-Mar) and a2 (from May) only: beta's sessions on the same account
    in between, and rows a deployment's file holds outside its period, are left out.
    """

    # Registry entry as deployments.yaml has it
    def entry(id, strategy, status, start, end=None):
        return {"id": id, "strategy": strategy, "account": "ACCT", "mode": "paper", "status": status, "start": start.isoformat(),
                **({"end": end.isoformat()} if end else {})}

    root.write_text(json.dumps({"deployments": [
        entry("a1", "alpha", "closed", JAN, MAR), entry("b1", "beta", "closed", MAR, MAY),
        entry("a2", "alpha", "active", MAY)]}))
    sessions = pd.bdate_range("2026-01-05", "2026-06-30")
    for d in load_registry(root):
        records = d.folder / "records"
        records.mkdir(parents=True)
        pd.DataFrame({"session": sessions, "pnl": 1000.0 if d.strategy == "alpha" else -5000.0}).to_csv(
            records / shared.STRATEGY_PNL, index=False, date_format="%Y-%m-%d")

    assert operations.history("alpha") == 0
    table = pd.read_csv(root.parent / "alpha" / "records" / operations.LIFETIME_PNL, parse_dates=["session"])
    assert set(table["deployment_id"]) == {"a1", "a2"} and (table["pnl"] > 0).all()
    a1 = table[table["deployment_id"] == "a1"]["session"]
    a2 = table[table["deployment_id"] == "a2"]["session"]
    assert a1.min() == pd.Timestamp("2026-01-05") and a1.max() == pd.Timestamp("2026-03-02")
    assert a2.min() == pd.Timestamp("2026-05-04")
    assert "2 deployments" in capsys.readouterr().out
