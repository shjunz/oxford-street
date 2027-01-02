"""
task.py - Run one command as a task on S3 files: steps TK5 (start) and TK6 (end).
"""

# With the local backend the command just runs. With S3 (OXS_S3_BUCKET):
#
#     TK5  take strategy/{name}/_meta/lock, download strategy/{name}/records/
#        (code and config.yaml come from git, never from S3)
#     TK6  upload the changed files of strategy/{name}/, write
#        _meta/audit/{run_id}.json with the time of each step
#        (oxs.runtime.timing), remove the lock; also after an error
#
# A live command runs for one deployment (oxs.live.deployments): it takes the
# account lock accounts/{ACCOUNT}/_meta/lock instead, so one account runs one
# task at a time whatever strategy it trades, and saves only the deployment's
# folder. A data update has no task lock (the public gold has its own). A
# research task (oxs.agent_hypothesis) has no lock either and saves nothing
# at TK6 but its audit log research/_meta/audit/{run_id}.json, which also lists
# every LLM call of the run (record_llm_call).
# Commands that must always work (status, halt, flatten) use run_read_only: no
# lock, no upload.
#
# Every S3 task also prints one JSON log line per timed step ({"oxs_step": ...})
# and one for the run ({"oxs_run": ...}), with the C4 component of each step
# (oxs.runtime.timing.step_component), for the Logs Insights widgets of the
# dashboards OXS-Infra and OXS-Strategy; high-cardinality ids (run, account,
# deployment) stay in these lines and never become metric dimensions.

# %%
# Imports
import json
import shutil
import signal
import sys
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    import resource
except ImportError:      # Windows
    resource = None

from oxs.runtime import storage
from oxs.runtime.timing import start_timing, step_component, timed, timing_steps

# %%
# Constants

# Provider folders in the code (src/oxs/etl/extraction/{kind}/{provider}/metadata/ is copied to S3 at the end
# of a data update): a path inside the oxs package, so that oxs.runtime does not import oxs.etl
PROVIDER_CODE_DIR = Path(__file__).resolve().parents[1] / "etl" / "extraction"

# A strategy task stops itself after TASK_TIMEOUT, so a lock older than
# LOCK_TTL always belongs to a task that is gone
TASK_TIMEOUT = timedelta(minutes=50)
LOCK_TTL = timedelta(minutes=60)

# Exit codes besides the command's own 0 and 1
ERROR_CODE = 2
INTERRUPTED_CODE = 130
STOPPED_CODE = 143

# Start of the last log line of an S3 task: "task finished: {command} exit_code={code}"
TASK_FINISHED = "task finished:"

# Strategy metric log lines {"oxs_metric": name, "strategy": ..., "deployment": ..., "account": ...,
# "value": ...}, which CloudWatch metric filters turn into metrics with the dimension Deployment
# (AD-54, AD-59): name -> what the value is
METRIC_KEY = "oxs_metric"
STRATEGY_METRICS = {
    "RebalanceFailed": "1 if a --submit round was blocked or partly rejected, 0 if it was sent",
    "DailyPnl": "the strategy's P&L of the last session in USD, after commissions",
    "CumulativeReturn": "sum of the daily P&L over paper.capital since the first trade",
    "Drawdown": "fall of 1 + CumulativeReturn from its peak, the starting capital included",
}

# Data provider metric log lines {"oxs_metric": name, "provider": ..., "value": ...}, turned into
# metrics with the dimension Provider (AD-62): name -> what the value is
PROVIDER_METRICS = {
    "NewsBytes": "UTF-8 bytes of article text downloaded on the day, at most the daily limit",
    "NewsCapped": "1 if the day's downloads stopped at the daily limit, 0 if every new article fitted",
}

# Research metric log lines {"oxs_metric": name, "research": ..., "value": ...}, turned into metrics
# with the dimension Research (AD-61): name -> what the value is
RESEARCH_METRICS = {
    "LlmCost": "USD of the day's LLM calls, earlier runs of the same trading day included",
    "LlmCapped": "1 if the day's LLM calls stopped at the daily cost limit, 0 if every call fitted",
}

# Log lines that are only read by Logs Insights, never turned into metrics: an event of a run, each
# timed step, and the run itself
EVENT_KEY = "oxs_event"
STEP_KEY = "oxs_step"
RUN_KEY = "oxs_run"

# Files of a strategy folder that stay on the local disk; deployments/ holds the other
# deployments' folders, each saved by its own runs
SKIPPED_FOLDERS = ("data", "_meta", "__pycache__", "deployments")
SKIPPED_SUFFIXES = (".part", ".tmp", ".pyc", ".bak")

# %%
# Signals

# Signals that stop a task: ECS sends SIGTERM, the time limit SIGALRM (not on Windows)
STOP_SIGNALS = [getattr(signal, name) for name in ("SIGTERM", "SIGALRM") if hasattr(signal, name)]

# LLM calls of the running research task, for its audit log
_LLM_CALLS = []

# Task stop as an exception
@contextmanager
def _stop_signals(seconds):
    """
    Turn the stop signals into SystemExit, so the end of the task still runs.
    Does nothing outside the main thread.

    Parameters
    ----------
    seconds : float
        Time limit. 0 for none.

    Yields
    ------
    ignore : callable
        Call it to ignore the stop signals from then on.
    """

    if threading.current_thread() is not threading.main_thread():
        yield lambda: None
        return

    # Signal handler that ends the command
    def stop(signum, frame):
        print(f"task stopped by {signal.Signals(signum).name}", file=sys.stderr)
        raise SystemExit(STOPPED_CODE)

    # Ignore further stop signals, so that saving is not interrupted
    def ignore():
        for s in STOP_SIGNALS:
            signal.signal(s, signal.SIG_IGN)

    previous = {s: signal.signal(s, stop) for s in STOP_SIGNALS}
    if hasattr(signal, "setitimer"):
        signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield ignore
    finally:
        if hasattr(signal, "setitimer"):
            signal.setitimer(signal.ITIMER_REAL, 0)
        for s, handler in previous.items():
            signal.signal(s, handler)

# %%
# Task Files

# Strategy folder on the local disk
def _strategy_folder(name):
    """
    Folder of one strategy.

    Parameters
    ----------
    name : str
        Strategy name.

    Returns
    -------
    folder : Path
        strategy/{name}.
    """

    return storage.DATA_DIR.parent / "strategy" / name

# Account folder on the local disk
def account_folder(account):
    """
    Folder of one account's lock and fence (oxs.live.deployments).

    Parameters
    ----------
    account : str
        Account name, e.g. STRATEGY_EXAMPLE.

    Returns
    -------
    folder : Path
        accounts/{ACCOUNT}.
    """

    return storage.DATA_DIR.parent / "accounts" / account

# TK5 Saved records onto the local disk
def _download_records(store, folder):
    """
    Download strategy/{name}/records/ over the local files. A local file with
    other content is kept next to it as {file}.bak.

    Parameters
    ----------
    store : storage.S3Store
        S3 store.
    folder : Path
        Strategy folder.

    Raises
    ------
    storage.StorageError
        If a file cannot be downloaded.
    """

    prefix = storage.storage_key(folder) + "/"
    etags = store.list_etags(prefix)
    store.etags.update(etags)

    # A local file with the stored content is not downloaded again
    def download(key):
        path = folder / key[len(prefix):]
        local = path.read_bytes() if path.exists() else None
        if local is not None and storage.content_etag(local) == etags[key]:
            return
        body, _ = store.get(key)
        if body is None:
            raise storage.StorageConflict(f"s3://{store.bucket}/{key} was deleted while the task started")
        if local is not None and local != body:
            shutil.copy2(path, path.with_name(path.name + ".bak"))
            print(f"{key}: replaced by the S3 version, local file kept as {path.name}.bak")
        storage.write_local(path, body)

    keys = sorted(k for k in etags if k.startswith(prefix + "records/"))
    with ThreadPoolExecutor(storage.DOWNLOAD_WORKERS) as pool:
        list(pool.map(download, keys))

# TK6 Files a task saves at its end
def _task_files(store, folder, provider):
    """
    Files saved at the end of a task: the strategy or deployment folder, or
    the provider's metadata/ copied from the code.

    Parameters
    ----------
    store : storage.S3Store
        S3 store.
    folder : Path or None
        Strategy or deployment folder.
    provider : str or None
        Data provider; None with no folder for a research task, which saves nothing here.

    Returns
    -------
    files : dict of str to Path
        Local file per S3 key.
    """

    if folder is not None:
        return {storage.storage_key(p): p for p in folder.rglob("*")
                if p.is_file() and p.suffix not in SKIPPED_SUFFIXES and not p.name.startswith(".")
                and not set(p.relative_to(folder).parts[:-1]) & set(SKIPPED_FOLDERS)}
    if provider is None:
        return {}

    prefix = f"providers/{provider}/metadata/"
    store.etags.update(store.list_etags(prefix))
    folder = next(PROVIDER_CODE_DIR.glob(f"*/{provider}"), PROVIDER_CODE_DIR / provider) / "metadata"

    return {prefix + p.name: p for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")}

# Strategy metric as a log line
def print_metric(strategy, name, value, deployment=None, account=None):
    """
    Print one strategy metric as a JSON log line. Only with the S3 backend,
    where the task's output goes to CloudWatch Logs; locally nothing is printed.

    Parameters
    ----------
    strategy : str
        Strategy name.
    name : str
        A key of STRATEGY_METRICS.
    value : float
        Metric value.
    deployment : str or None
        Deployment id, the metric's Deployment dimension; None for the strategy name.
    account : str or None
        Account name, kept in the line only.

    Returns
    -------
    None

    Raises
    ------
    KeyError
        If `name` is not in STRATEGY_METRICS.

    Examples
    --------
    >>> from unittest import mock
    >>> with mock.patch.object(storage, "BUCKET", "demo-bucket"):
    ...     print_metric("strategy_example", "Drawdown", 0.0312345678, "strategy_example", "STRATEGY_EXAMPLE")
    {"oxs_metric": "Drawdown", "strategy": "strategy_example", "deployment": "strategy_example", "account": "STRATEGY_EXAMPLE", "value": 0.031235}
    """

    STRATEGY_METRICS[name]
    if storage.BUCKET is None:
        return
    print(json.dumps({METRIC_KEY: name, "strategy": strategy, "deployment": deployment or strategy,
                      "account": account, "value": round(float(value), 6)}))

# Provider metric line
def print_provider_metric(provider, name, value):
    """
    Print one data provider metric as a JSON log line. Only with the S3
    backend, where the task's output goes to CloudWatch Logs; locally nothing
    is printed.

    Parameters
    ----------
    provider : str
        Data provider, the metric's Provider dimension.
    name : str
        A key of PROVIDER_METRICS.
    value : float
        Metric value.

    Returns
    -------
    None

    Raises
    ------
    KeyError
        If `name` is not in PROVIDER_METRICS.

    Examples
    --------
    >>> from unittest import mock
    >>> with mock.patch.object(storage, "BUCKET", "demo-bucket"):
    ...     print_provider_metric("fed", "NewsCapped", 0)
    {"oxs_metric": "NewsCapped", "provider": "fed", "value": 0.0}
    """

    PROVIDER_METRICS[name]
    if storage.BUCKET is None:
        return
    print(json.dumps({METRIC_KEY: name, "provider": provider, "value": round(float(value), 6)}))


# Research metric as a log line
def print_research_metric(research, name, value):
    """
    Print one research metric as a JSON log line. Only with the S3 backend,
    where a CloudWatch metric filter turns it into a metric with the dimension
    Research; locally nothing is printed.

    Parameters
    ----------
    research : str
        Research task, the metric's Research dimension, e.g. hypothesis.
    name : str
        A key of RESEARCH_METRICS.
    value : float
        Metric value.

    Returns
    -------
    None

    Raises
    ------
    ValueError
        If `name` is not a research metric.

    Examples
    --------
    >>> from unittest import mock
    >>> with mock.patch.object(storage, "BUCKET", "demo-bucket"):
    ...     print_research_metric("hypothesis", "LlmCapped", 0)
    {"oxs_metric": "LlmCapped", "research": "hypothesis", "value": 0.0}
    """

    if name not in RESEARCH_METRICS:
        raise ValueError(f"unknown research metric {name!r}; one of {', '.join(RESEARCH_METRICS)}")
    if storage.BUCKET is None:
        return

    print(json.dumps({METRIC_KEY: name, "research": research, "value": round(float(value), 6)}))

# LLM call of a research task, for its audit log
def record_llm_call(call):
    """
    Keep one LLM call of the running research task for its audit log
    (llm_calls). Only with the S3 backend; locally nothing is kept.

    Parameters
    ----------
    call : dict
        One entry of the audit log's llm_calls: step, model, input, output,
        tokens, cost and time of the call.

    Returns
    -------
    None
    """

    if storage.BUCKET is not None:
        _LLM_CALLS.append(call)

# Event of a run as a log line
def print_event(kind, fields):
    """
    Print one event of a run as a JSON log line for the Logs Insights widgets.
    Only with the S3 backend; locally nothing is printed. Missing values stay
    null: a widget shows them as N/A, never as zero.

    Parameters
    ----------
    kind : str
        Event kind, e.g. rebalance, performance, deployment.
    fields : dict
        Values of the event; JSON-serializable, non-finite numbers become null.

    Returns
    -------
    None

    Examples
    --------
    >>> from unittest import mock
    >>> with mock.patch.object(storage, "BUCKET", "demo-bucket"):
    ...     print_event("performance", {"deployment": "d1", "sharpe": float("nan")})
    {"oxs_event": "performance", "deployment": "d1", "sharpe": null}
    """

    if storage.BUCKET is None:
        return

    # NaN and infinity as None, which JSON can hold
    def clean(value):
        if isinstance(value, float) and value != value or value in (float("inf"), float("-inf")):
            return None
        return value

    print(json.dumps({EVENT_KEY: kind, **{k: clean(v) for k, v in fields.items()}}, default=str))

# Kind of a command line
def _command_kind(command):
    """
    The command a log line is grouped by: the sub-command of oxs.live and
    oxs.simulation, data_update for a provider's data update, research_{task}
    for a research task.

    Parameters
    ----------
    command : str
        Command line.

    Returns
    -------
    kind : str
        e.g. rebalance, performance, daily_sim, data_update, research_hypothesis.

    Examples
    --------
    >>> _command_kind("python -m oxs.live rebalance strategy_example --deployment d1 --submit")
    'rebalance'
    >>> _command_kind("python -m oxs.etl.workflow.workflow_md --account STRATEGY_EXAMPLE")
    'data_update'
    >>> _command_kind("python -m oxs.agent_hypothesis run")
    'research_hypothesis'
    """

    words = command.split()
    if len(words) > 3 and words[2] in ("oxs.live", "oxs.simulation"):
        return words[3]
    if len(words) > 2 and words[2].startswith("oxs.agent_"):
        return "research_" + words[2].removeprefix("oxs.agent_")

    return "data_update" if len(words) > 2 and words[2].startswith("oxs.etl") else command

# Most memory this process has used
def _peak_memory_mb():
    """
    Peak resident memory of the process so far.

    Returns
    -------
    peak : float or None
        MiB; None on Windows, which does not report it.

    Examples
    --------
    >>> _peak_memory_mb() is None or _peak_memory_mb() > 1
    True
    """

    if resource is None:
        return None
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    # Bytes on macOS, KiB on Linux
    return round(peak / (1024 ** 2 if sys.platform == "darwin" else 1024), 1)

# Step and run log lines
def _print_steps(store, code, command, owner):
    """
    Print one JSON log line per timed step and one for the whole run.

    Parameters
    ----------
    store : storage.S3Store
        S3 store, for the run id and start time.
    code : int
        Exit code.
    command : str
        Command line.
    owner : dict
        strategy, deployment, account, provider or research task of the run.

    Returns
    -------
    None
    """

    kind = _command_kind(command)
    context = {"run_id": store.run_id, "command": kind, **owner}
    steps = timing_steps()
    for s in steps:
        print(json.dumps({STEP_KEY: s["step"], "component": step_component(s["step"]), "depth": s["depth"],
                          "offset": s["offset"], "seconds": s["seconds"], **context}))
    seconds = (datetime.now(timezone.utc) - store.started_at).total_seconds()
    print(json.dumps({RUN_KEY: kind, "exit_code": code, "seconds": round(seconds, 3),
                      "steps_seconds": round(sum(s["seconds"] for s in steps if s["depth"] == 0), 3),
                      "peak_memory_mb": _peak_memory_mb(),
                      "started_at": store.started_at.isoformat(timespec="seconds"), **context}))

# TK6 Saved files and audit log
def _finish(store, code, command, strategy, provider, deployment=None, research=None):
    """
    Upload the task's files that are not in the bucket yet, write its audit
    log and print the step log lines.

    Parameters
    ----------
    store : storage.S3Store
        S3 store.
    code : int
        Exit code of the command.
    command : str
        Command line, for the audit log.
    strategy : str or None
        Strategy name.
    provider : str or None
        Data provider.
    deployment : Deployment or None
        Deployment of a live command; its folder is saved and holds the audit log.
    research : str or None
        Research task; its audit log is under research/ and lists its LLM calls.

    Returns
    -------
    code : int
        `code`, or ERROR_CODE if something could not be saved.
    """

    # Upload every changed file, also after one of them failed
    errors, files = [], {}
    with timed("TK6 save files"):
        try:
            folder = deployment.folder if deployment is not None else (
                _strategy_folder(strategy) if strategy is not None else None)
            files = _task_files(store, folder, provider)
        except storage.StorageError as exc:
            errors.append(str(exc))
        for key, path in sorted(files.items()):
            try:
                body = path.read_bytes()
                if store.etags.get(key) != storage.content_etag(body):
                    store.put(key, body, "oxs.runtime.task")
            except (OSError, storage.StorageError) as exc:
                errors.append(str(exc))
    if errors:
        print("NOT SAVED: " + "; ".join(errors), file=sys.stderr)
        code = ERROR_CODE

    # Time of each step, also in the log
    steps = timing_steps()
    print("step timings: " + ", ".join(f"{s['step']} {s['seconds']:.1f}s" for s in steps if s["depth"] == 0))

    # Audit log of every object uploaded since the task started
    owner = {"strategy": strategy} if strategy is not None else {"provider": provider}
    if research is not None:
        owner = {"research": research}
    if deployment is not None:
        owner = {"strategy": deployment.strategy, "deployment": deployment.id, "account": deployment.account,
                 "trading_mode": deployment.mode}
    audit = {"schema": "urn:oxs:schema:audit-log:1", "run_id": store.run_id, **owner, "command": command,
             "started_at": store.started_at.isoformat(timespec="seconds"),
             "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "exit_code": code, "git_sha": store.git_sha, "run_record": store.run_record,
             "steps": steps, "objects": [store.objects[k] for k in sorted(store.objects)], "deleted": []}
    if research is not None:
        audit["llm_calls"] = list(_LLM_CALLS)
    root = f"strategy/{strategy}" if strategy is not None else f"providers/{provider}"
    if research is not None:
        root = "research"
    if deployment is not None:
        root = storage.storage_key(deployment.folder)
    try:
        store.put(f"{root}/_meta/audit/{store.run_id}.json", json.dumps(audit, indent=2).encode(), "oxs.runtime.task")
    except storage.StorageError as exc:
        print(f"audit log not written: {exc}", file=sys.stderr)
        code = ERROR_CODE
    _print_steps(store, code, command, owner)

    return code

# %%
# Tasks

# One command as a task
def run_task(run, command, strategy=None, provider=None, deployment=None, research=None):
    """
    Run a command between steps TK5 and TK6; give one of `deployment`,
    `strategy`, `provider` or `research`.

    Parameters
    ----------
    run : callable
        The command, without arguments. Returns its exit code (None for 0).
    command : str
        Command line, for the audit log.
    strategy : str or None
        Strategy whose folder the command writes (a daily simulation without a
        deployment); its lock is held while it runs.
    provider : str or None
        Data provider the command updates.
    deployment : Deployment or None
        Deployment a live command (oxs.live.deployments) or a daily simulation
        (oxs.simulation SimDeployment) runs for: its account's lock is held,
        only its folder is downloaded and saved.
    research : str or None
        Research task the command runs, e.g. hypothesis: no lock, nothing
        saved at TK6 but the audit log, which lists the LLM calls.

    Returns
    -------
    code : int
        The command's exit code; 1 if another task holds the lock;
        ERROR_CODE if the command raised or a file could not be saved.

    Raises
    ------
    storage.StorageError
        If S3 does not answer when the lock is taken; the command is not run.

    Examples
    --------
    With the local backend, the command alone:

    >>> run_task(lambda: 0, "demo", strategy="demo")
    0
    """

    # Folder the task saves and the lock it holds: a deployment's folder under its account's
    # lock, a strategy's folder under its own lock, or none for a data update
    if deployment is not None:
        strategy = deployment.strategy
        folder = Path(deployment.folder)
        lock_path, holder = account_folder(deployment.account) / "_meta" / "lock", deployment.account
    elif strategy is not None:
        folder = _strategy_folder(strategy)
        lock_path, holder = folder / "_meta" / "lock", strategy
    else:
        folder = lock_path = holder = None

    # Local backend, or a strategy without a folder, which the command reports
    store = storage.s3_store()
    if store is None or (strategy is not None and not _strategy_folder(strategy).is_dir()):
        return run() or 0

    with _stop_signals(TASK_TIMEOUT.total_seconds() if folder is not None else 0) as ignore_signals:
        # TK5 One task per strategy or account; the step clock starts with the audit log's started_at
        store.start_run(storage.storage_key(folder) + "/" if folder is not None else None)
        start_timing()
        _LLM_CALLS.clear()
        lock = None
        if lock_path is not None:
            try:
                lock = storage.acquire_lock(lock_path, store.run_id, LOCK_TTL)
            except storage.LockHeld as exc:
                store.scope = None
                print(f"{holder}: another task is running, lock {exc}")
                return 1

        # TK5 Saved records, then the command; whatever happens, go on to TK6
        started = False
        try:
            if folder is not None:
                with timed("TK5 download records"):
                    _download_records(store, folder)
            started = True
            code = run() or 0
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else ERROR_CODE
        except KeyboardInterrupt:
            code = INTERRUPTED_CODE
        except Exception:
            traceback.print_exc()
            code = ERROR_CODE
        ignore_signals()

        # TK6 Save what the command wrote, then remove the lock even if saving failed
        try:
            if started:
                code = _finish(store, code, command, None if deployment is not None else strategy, provider,
                               deployment, research)
        finally:
            store.scope = None
            if lock is not None:
                try:
                    if not storage.release_lock(lock_path, lock):
                        print(f"{holder}: the lock was taken over by another task", file=sys.stderr)
                        code = ERROR_CODE
                except storage.StorageError as exc:
                    print(f"{holder}: lock not removed, it expires by itself: {exc}", file=sys.stderr)
                    code = ERROR_CODE

    # Last log line; the CloudWatch metric filters of the oxs-ops alarms count "exit_code=0" (AD-46)
    print(f"{TASK_FINISHED} {command} exit_code={code}")

    return code

# One command that only reads the saved records
def run_read_only(run, strategy, folders=None):
    """
    Run a command on the saved records without a lock and without
    uploading, so it works while a task is running and when S3 does not
    answer.

    Parameters
    ----------
    run : callable
        The command, without arguments. Returns its exit code (None for 0).
    strategy : str
        Strategy name.
    folders : list of Path or None
        Deployment folders whose records the command reads; None for the strategy folder.

    Returns
    -------
    code : int
        The command's exit code.
    """

    try:
        store = storage.s3_store()
        if store is not None and _strategy_folder(strategy).is_dir():
            for folder in folders or [_strategy_folder(strategy)]:
                _download_records(store, Path(folder))
    except Exception as exc:
        print(f"records not downloaded, using the local ones: {exc}", file=sys.stderr)

    return run() or 0
