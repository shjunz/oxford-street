"""
test_task.py - Unit tests of oxs.runtime.task: lock, records, uploads and audit log
around a command.
"""

# %%
# Imports
import json
import os
import signal
import time
from datetime import timedelta

import pytest

from oxs.etl import paths
from oxs.runtime import storage, task
from oxs.runtime.timing import timed
from tests.schema_check import schema_errors

# %%
# Constants

LEDGER = "strategy/demo/records/ibkr-orders.json"
LOCK = "strategy/demo/_meta/lock"

# %%
# Helpers

# Strategy folder "demo" with a config and a saved ledger
@pytest.fixture
def demo(s3):
    """
    Local strategy/demo with config.yaml, and a ledger already in S3.

    Returns
    -------
    folder : Path
        The strategy folder.
    """

    folder = paths.DATA_DIR.parent / "strategy" / "demo"
    folder.mkdir(parents=True)
    (folder / "config.yaml").write_text("new: 1")
    storage.S3Store(s3.bucket).put(LEDGER, b'{"saved": 1}', "earlier")

    return folder

# The only audit log in the bucket
def _audit(store, root="strategy/demo"):
    """
    Parsed audit log under `root`, checked against its schema.
    """

    key, = store.list_etags(f"{root}/_meta/audit/")
    audit = json.loads(store.get(key)[0])
    assert schema_errors("audit-log", audit) == []

    return audit

# %%
# Local Backend

def test_local_backend_only_runs_the_command(data_dir):
    """
    Without a bucket there is no lock, no audit log and no exception handling.
    """

    folder = paths.DATA_DIR.parent / "strategy" / "demo"
    folder.mkdir(parents=True)
    assert task.run_task(lambda: None, "cmd", strategy="demo") == 0
    assert list(folder.iterdir()) == []
    with pytest.raises(ZeroDivisionError, match="division by zero"):
        task.run_task(lambda: 1 / 0, "cmd", strategy="demo")

# %%
# Strategy Task

def test_task_restores_saves_and_audits(s3, demo):
    """
    The command sees the saved ledger and holds the lock; afterwards its
    files are in S3, listed in the audit log, and the lock is gone.
    """

    # Command that changes the ledger and writes three files
    def run():
        assert json.loads((demo / "records" / "ibkr-orders.json").read_text()) == {"saved": 1}
        assert LOCK in s3.list_etags("strategy/")
        storage.save(demo / "records" / "ibkr-orders.json", '{"saved": 2}', "oxs.live.brokers.ibkr")
        assert s3.get(LEDGER)[0] == b'{"saved": 2}'
        storage.save(demo / "records" / "2026-12-14T1445-rebalance.json", "{}", "oxs.live.workflow.workflow_rb")
        (demo / "records" / "report.pdf").write_bytes(b"pdf")
        (demo / "records" / "x.part").write_bytes(b"half")
        return 1

    assert task.run_task(run, "cmd", strategy="demo") == 1
    audit = _audit(s3)
    assert audit["exit_code"] == 1 and audit["command"] == "cmd" and audit["git_sha"] == "3eaab8d"
    assert audit["run_record"] == "strategy/demo/records/2026-12-14T1445-rebalance.json"
    assert [o["key"] for o in audit["objects"]] == [
        "strategy/demo/config.yaml", "strategy/demo/records/2026-12-14T1445-rebalance.json", LEDGER,
        "strategy/demo/records/report.pdf"]
    keys = s3.list_etags("strategy/")
    assert LOCK not in keys and not any(k.endswith(".part") for k in keys)

def test_audit_log_has_step_timings(s3, demo):
    """
    The audit log keeps the time of the record download, of each step the
    command timed and of the upload, in that order.
    """

    # Command with one timed step
    def run():
        with timed("RB1–RB2 clock and calendar"):
            pass

    assert task.run_task(run, "cmd", strategy="demo") == 0
    steps = _audit(s3)["steps"]
    assert [(x["step"], x["depth"]) for x in steps] == [
        ("TK5 download records", 0), ("RB1–RB2 clock and calendar", 0), ("TK6 save files", 0)]
    assert all(x["seconds"] >= 0 and x["offset"] >= 0 for x in steps)

def test_code_is_never_taken_from_s3(s3, demo):
    """
    An older config.yaml in S3 does not replace the one from git; the task
    uploads the new one.
    """

    storage.S3Store(s3.bucket).put("strategy/demo/config.yaml", b"old: 1", "earlier")
    assert task.run_task(lambda: int((demo / "config.yaml").read_text() != "new: 1"), "cmd", strategy="demo") == 0
    assert s3.get("strategy/demo/config.yaml")[0] == b"new: 1"

def test_replaced_local_records_are_kept(s3, demo):
    """
    A local ledger that differs from S3 is replaced, with a .bak copy that is
    not uploaded.
    """

    storage.write_local(demo / "records" / "ibkr-orders.json", b"{}")
    assert task.run_task(lambda: 0, "cmd", strategy="demo") == 0
    assert (demo / "records" / "ibkr-orders.json").read_bytes() == b'{"saved": 1}'
    assert (demo / "records" / "ibkr-orders.json.bak").read_bytes() == b"{}"
    assert LEDGER + ".bak" not in s3.list_etags("strategy/")

def test_unchanged_local_records_are_not_downloaded(s3, demo, monkeypatch):
    """
    A local record with the stored content is kept as it is, without a
    download; a missing one is downloaded.
    """

    storage.S3Store(s3.bucket).put("strategy/demo/records/ibkr-fills.json", b"[]", "earlier")
    storage.write_local(demo / "records" / "ibkr-orders.json", b'{"saved": 1}')
    got = []
    real_get = storage.S3Store.get
    monkeypatch.setattr(storage.S3Store, "get", lambda self, key: got.append(key) or real_get(self, key))
    assert task.run_task(lambda: 0, "cmd", strategy="demo") == 0
    assert LEDGER not in got and "strategy/demo/records/ibkr-fills.json" in got
    assert (demo / "records" / "ibkr-fills.json").read_bytes() == b"[]"
    assert not (demo / "records" / "ibkr-orders.json.bak").exists()

def test_second_task_does_not_run(s3, demo, capsys):
    """
    While another task holds the lock the command does not run and the lock
    stays.
    """

    storage.acquire_lock(demo / "_meta" / "lock", "other", timedelta(hours=1))
    assert task.run_task(lambda: pytest.fail("ran"), "cmd", strategy="demo") == 1
    assert "held by other" in capsys.readouterr().out
    assert LOCK in s3.list_etags("strategy/") and s3.list_etags("strategy/demo/_meta/audit/") == {}

def test_no_command_without_the_records(s3, demo, monkeypatch):
    """
    If the ledger cannot be downloaded the command does not run; the lock is
    removed.
    """

    # S3 that does not answer
    def broken(store, folder):
        raise storage.StorageError("no answer")

    monkeypatch.setattr(task, "_download_records", broken)
    assert task.run_task(lambda: pytest.fail("ran"), "cmd", strategy="demo") == task.ERROR_CODE
    assert LOCK not in s3.list_etags("strategy/")

def test_failed_command_is_saved_and_audited(s3, demo):
    """
    After an exception the files are still uploaded and the audit log says 2.
    """

    # Command that writes a file and then fails
    def run():
        (demo / "records" / "note.txt").write_text("x")
        raise ValueError("boom")

    assert task.run_task(run, "cmd", strategy="demo") == task.ERROR_CODE
    assert _audit(s3)["exit_code"] == 2 and "strategy/demo/records/note.txt" in s3.list_etags("strategy/")

def test_last_line_gives_the_exit_code(s3, demo, capsys):
    """
    The last log line names the command and its exit code, which the
    CloudWatch metric filters count.
    """

    assert task.run_task(lambda: 0, "python -m oxs.live rebalance demo --submit", strategy="demo") == 0
    last = capsys.readouterr().out.splitlines()[-1]
    assert last == "task finished: python -m oxs.live rebalance demo --submit exit_code=0"

@pytest.mark.parametrize("stop", ["sigterm", "time limit"])
def test_stopped_task_still_finishes(s3, demo, monkeypatch, stop):
    """
    SIGTERM and the time limit end the command, not TK6: the audit log is
    written and the lock removed. The old signal handlers come back.
    """

    before = signal.getsignal(signal.SIGTERM)
    if stop == "time limit":
        monkeypatch.setattr(task, "TASK_TIMEOUT", timedelta(seconds=0.5))

    # Command that runs until it is stopped
    def run():
        if stop == "sigterm":
            os.kill(os.getpid(), signal.SIGTERM)
        time.sleep(10)
        pytest.fail("not stopped")

    assert task.run_task(run, "cmd", strategy="demo") == task.STOPPED_CODE
    assert _audit(s3)["exit_code"] == task.STOPPED_CODE and LOCK not in s3.list_etags("strategy/")
    assert signal.getsignal(signal.SIGTERM) is before

def test_taken_over_task_cannot_overwrite(s3, demo, capsys):
    """
    A task whose lock and ledger were taken over saves nothing over them and
    reports an error.
    """

    # Command during which another task takes the lock and the ledger
    def run():
        other = storage.S3Store(s3.bucket)
        other.get(LEDGER)
        other.put(LEDGER, b'{"newer": 1}', "other")
        other.call("put_object", LOCK, Body=b'{"owner": "other"}')
        (demo / "records" / "ibkr-orders.json").write_text('{"stale": 1}')

    assert task.run_task(run, "cmd", strategy="demo") == task.ERROR_CODE
    assert s3.get(LEDGER)[0] == b'{"newer": 1}' and s3.get(LOCK)[0] == b'{"owner": "other"}'
    err = capsys.readouterr().err
    assert "NOT SAVED" in err and "taken over" in err

def test_lock_outlives_the_task():
    """
    A task stops itself before its lock expires.
    """

    assert task.TASK_TIMEOUT < task.LOCK_TTL

# %%
# Data Update Task

def test_provider_task_saves_the_metadata(s3):
    """
    A data update uploads the provider's metadata files and an audit log,
    without a task lock.
    """

    assert task.run_task(lambda: None, "cmd", provider="ibkr") == 0
    audit = _audit(s3, "providers/ibkr")
    assert audit["provider"] == "ibkr" and audit["run_record"] is None
    assert "providers/ibkr/metadata/field_map.csv" in [o["key"] for o in audit["objects"]]
    assert "research" not in audit and "llm_calls" not in audit

# %%
# Research Task

def test_research_task_audits_its_llm_calls(s3):
    """
    A research task has no lock, saves nothing at TK6 but its audit log under
    research/, which lists the LLM calls of this run only.
    """

    call = {"step": "HY2 filter and summarise", "trading_day": "2026-12-28", "model": "amazon.nova-micro-v1:0",
            "started_at": "2026-12-28T23:15:01Z", "seconds": 1.2, "input": {"system": "s", "messages": []},
            "output": {"summaries": []}, "stop_reason": "tool_use", "input_tokens": 1000, "output_tokens": 100,
            "cost_usd": 0.0001}
    task._LLM_CALLS.append(dict(call, step="left from an earlier run"))
    assert task.run_task(lambda: task.record_llm_call(call), "python -m oxs.agent_hypothesis run",
                         research="hypothesis") == 0
    audit = _audit(s3, "research")
    assert audit["research"] == "hypothesis" and audit["llm_calls"] == [call] and audit["objects"] == []

def test_strategy_audit_has_no_llm_calls(s3, demo):
    """
    The audit log of a strategy task keeps its fields: no research, no llm_calls.
    """

    task.run_task(lambda: task.record_llm_call({"step": "x"}), "cmd", strategy="demo")
    audit = _audit(s3)
    assert "research" not in audit and "llm_calls" not in audit

# %%
# Read-only Commands

def test_read_only_works_beside_a_task(s3, demo):
    """
    A read-only command sees the saved records while another task holds the
    lock, and uploads nothing.
    """

    storage.acquire_lock(demo / "_meta" / "lock", "other", timedelta(hours=1))
    before = s3.list_etags("strategy/")

    # Command that changes the ledger
    def run():
        assert (demo / "records" / "ibkr-orders.json").read_bytes() == b'{"saved": 1}'
        storage.save(demo / "records" / "ibkr-orders.json", "{}", "oxs.live.brokers.ibkr")

    assert task.run_read_only(run, "demo") == 0
    assert s3.list_etags("strategy/") == before

def test_read_only_works_without_s3(s3, demo, monkeypatch, capsys):
    """
    halt still runs when S3 does not answer.
    """

    # S3 that does not answer
    def broken(*args):
        raise storage.StorageError("no answer")

    monkeypatch.setattr(s3, "list_etags", broken)
    assert task.run_read_only(lambda: 0, "demo") == 0
    assert "using the local ones" in capsys.readouterr().err

def test_metric_lines_only_on_s3(monkeypatch, capsys):
    """
    A strategy metric is a JSON log line on S3, nothing locally; an unknown name fails.
    """

    monkeypatch.setattr(storage, "BUCKET", None)
    task.print_metric("demo", "Drawdown", 0.05)
    assert capsys.readouterr().out == ""
    monkeypatch.setattr(storage, "BUCKET", "demo-bucket")
    task.print_metric("demo", "Drawdown", 0.05, "demo_d1", "DEMO")
    assert json.loads(capsys.readouterr().out) == {"oxs_metric": "Drawdown", "strategy": "demo", "deployment": "demo_d1",
                                                   "account": "DEMO", "value": 0.05}
    with pytest.raises(KeyError, match="drawdown"):
        task.print_metric("demo", "drawdown", 0.05)

# %%
# Deployments

# Deployment d1 of demo on account DEMO, with its own folder
@pytest.fixture
def d1(demo):
    """
    A deployment of strategy demo whose records/ and _meta/ are under demo/deployments/d1.
    """

    from oxs.live.deployments import Deployment

    folder = demo / "deployments" / "d1"
    (folder / "records").mkdir(parents=True)

    return Deployment(id="d1", strategy="demo", account="DEMO", mode="paper", status="active", start=None, end=None,
                      capital=None, config_version="UNKNOWN", folder=folder)

def test_deployment_task_holds_the_account_lock(s3, d1, capsys):
    """
    A deployment's task locks its account, not its strategy: while another task of the account runs,
    it does not run; the strategy lock of another deployment does not stop it.
    """

    account_lock = task.account_folder("DEMO") / "_meta" / "lock"
    body = storage.acquire_lock(account_lock, "other", timedelta(hours=1))
    assert task.run_task(lambda: pytest.fail("ran"), "cmd", strategy="demo", deployment=d1) == 1
    assert "held by other" in capsys.readouterr().out
    storage.release_lock(account_lock, body)

    storage.acquire_lock(paths.DATA_DIR.parent / "strategy" / "demo" / "_meta" / "lock", "other", timedelta(hours=1))
    assert task.run_task(lambda: 0, "cmd", strategy="demo", deployment=d1) == 0
    assert "accounts/DEMO/_meta/lock" not in s3.list_etags("accounts/")

def test_deployment_task_saves_its_folder_and_audit(s3, d1):
    """
    The deployment's records are saved under its folder and the audit log names the strategy,
    the deployment and the account.
    """

    # Command that writes one file
    def run():
        storage.save(d1.folder / "records" / "note.txt", "x", "test")

    assert task.run_task(run, "cmd", strategy="demo", deployment=d1) == 0
    audit = _audit(s3, "strategy/demo/deployments/d1")
    assert (audit["strategy"], audit["deployment"], audit["account"]) == ("demo", "d1", "DEMO")
    assert "strategy/demo/deployments/d1/records/note.txt" in s3.list_etags("strategy/")

def test_step_and_run_lines(s3, d1, capsys):
    """
    On S3 each timed step becomes one JSON line with its C4 component, and the run one line whose
    steps_seconds only adds up the top-level steps, so nested steps are not counted twice.
    """

    # Command with nested and unnumbered steps
    def run():
        with timed("RB7 pre-trade checks"):
            with timed("RB8 margin"):
                pass
        with timed("unnumbered"):
            pass

    assert task.run_task(run, "python -m oxs.live rebalance demo --submit", strategy="demo", deployment=d1) == 0
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines() if x.startswith("{")]
    steps = {x[task.STEP_KEY]: x for x in lines if task.STEP_KEY in x}
    assert steps["RB7 pre-trade checks"]["component"] == steps["RB8 margin"]["component"] == "Pre-trade Risk"
    assert steps["RB8 margin"]["depth"] == 1 and steps["unnumbered"]["component"] == "N/A"
    assert {x["deployment"] for x in steps.values()} == {"d1"} and {x["command"] for x in steps.values()} == {
        "rebalance"}
    run_line, = [x for x in lines if task.RUN_KEY in x]
    top = sum(x["seconds"] for x in steps.values() if x["depth"] == 0)
    assert run_line["steps_seconds"] == pytest.approx(top, abs=0.002) and run_line["exit_code"] == 0
    assert run_line["seconds"] >= run_line["steps_seconds"] and run_line["account"] == "DEMO"
    assert run_line["peak_memory_mb"] is None or run_line["peak_memory_mb"] > 1

def test_event_lines_keep_missing_values_as_null(monkeypatch, capsys):
    """
    A missing or non-finite value of an event stays null (N/A on the dashboard), never zero; locally
    nothing is printed.
    """

    monkeypatch.setattr(storage, "BUCKET", None)
    task.print_event("performance", {"sharpe": 1.0})
    assert capsys.readouterr().out == ""
    monkeypatch.setattr(storage, "BUCKET", "demo-bucket")
    task.print_event("performance", {"sharpe": float("nan"), "nav": float("inf"), "pnl": None, "orders": 0})
    assert json.loads(capsys.readouterr().out) == {"oxs_event": "performance", "sharpe": None, "nav": None,
                                                   "pnl": None, "orders": 0}

# %%
# Image

def test_image_lets_the_task_write_its_folders():
    """
    Every top-level folder a task writes on the local disk (data/, strategy/{name}, accounts/{account})
    is made and given to the non-root user oxs in the Dockerfile; otherwise the task stops with
    PermissionError on AWS (2026-12-25: accounts/ for the account fence).
    """

    folders = {paths.DATA_DIR.name, task._strategy_folder("demo").parent.name, task.account_folder("DEMO").parent.name}
    dockerfile = (paths.DATA_DIR.parent / "Dockerfile").read_text().replace("\\\n", " ")
    user = next(line for line in dockerfile.splitlines() if line.startswith("RUN useradd"))
    made = set(user.split("mkdir -p ")[1].split("&&")[0].split())
    owned = set(user.split("chown -R oxs:oxs ")[1].split("&&")[0].split())
    assert folders == {"data", "strategy", "accounts"}
    assert folders <= owned and folders - {"strategy"} <= made
