"""
task.py - Run one command as a task on S3 files: steps ㉘ (start) and ㉙ (end).
"""

# With the local backend the command just runs. With S3 (OXS_S3_BUCKET):
#
#     ㉘  take strategy/{name}/_meta/lock, download strategy/{name}/records/
#        (code and config.yaml come from git, never from S3)
#     ㉙  upload the changed files of strategy/{name}/, write
#        _meta/audit/{run_id}.json with the time of each step
#        (oxs.runtime.timing), remove the lock; also after an error
#
# A data update has no task lock (the public gold has its own). Commands that
# must always work (status, halt, flatten) use run_read_only: no lock, no
# upload.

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

from oxs.etl import paths
from oxs.runtime import storage
from oxs.runtime.timing import start_timing, timed, timing_steps

# %%
# Constants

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

# Strategy metric log lines {"oxs_metric": name, "strategy": ..., "value": ...}, which CloudWatch
# metric filters turn into metrics with the dimension Strategy (AD-54): name -> what the value is
METRIC_KEY = "oxs_metric"
STRATEGY_METRICS = {
    "RebalanceFailed": "1 if a --submit round was blocked or partly rejected, 0 if it was sent",
    "DailyPnl": "the strategy's P&L of the last session in USD, after commissions",
    "CumulativeReturn": "sum of the daily P&L over paper.capital since the first trade",
    "Drawdown": "fall of 1 + CumulativeReturn from its peak, the starting capital included",
}

# Files of a strategy folder that stay on the local disk
SKIPPED_FOLDERS = ("data", "_meta", "__pycache__")
SKIPPED_SUFFIXES = (".part", ".tmp", ".pyc", ".bak")

# %%
# Signals

# Signals that stop a task: ECS sends SIGTERM, the time limit SIGALRM (not on Windows)
STOP_SIGNALS = [getattr(signal, name) for name in ("SIGTERM", "SIGALRM") if hasattr(signal, name)]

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

    def stop(signum, frame):
        print(f"task stopped by {signal.Signals(signum).name}", file=sys.stderr)
        raise SystemExit(STOPPED_CODE)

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

    return paths.DATA_DIR.parent / "strategy" / name

# ㉘ Saved records onto the local disk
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

# ㉙ Files a task saves at its end
def _task_files(store, strategy, provider):
    """
    Files saved at the end of a task: the strategy folder, or the provider's
    metadata/ copied from the code.

    Parameters
    ----------
    store : storage.S3Store
        S3 store.
    strategy : str or None
        Strategy name.
    provider : str or None
        Data provider.

    Returns
    -------
    files : dict of str to Path
        Local file per S3 key.
    """

    if strategy is not None:
        folder = _strategy_folder(strategy)
        return {storage.storage_key(p): p for p in folder.rglob("*")
                if p.is_file() and p.suffix not in SKIPPED_SUFFIXES and not p.name.startswith(".")
                and not set(p.relative_to(folder).parts[:-1]) & set(SKIPPED_FOLDERS)}

    prefix = f"providers/{provider}/metadata/"
    store.etags.update(store.list_etags(prefix))
    folder = Path(paths.__file__).parent / "provider" / provider / "metadata"

    return {prefix + p.name: p for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")}

# Strategy metric as a log line
def print_metric(strategy, name, value):
    """
    Print one strategy metric as a JSON log line. Only with the S3 backend,
    where the task's output goes to CloudWatch Logs; locally nothing is printed.

    Parameters
    ----------
    strategy : str
        Strategy name, the metric's Strategy dimension.
    name : str
        A key of STRATEGY_METRICS.
    value : float
        Metric value.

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
    ...     print_metric("strategy_example", "Drawdown", 0.0312345678)
    {"oxs_metric": "Drawdown", "strategy": "strategy_example", "value": 0.031235}
    """

    STRATEGY_METRICS[name]
    if storage.BUCKET is None:
        return
    print(json.dumps({METRIC_KEY: name, "strategy": strategy, "value": round(float(value), 6)}))

# ㉙ Saved files and audit log
def _finish(store, code, command, strategy, provider):
    """
    Upload the task's files that are not in the bucket yet and write its
    audit log.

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

    Returns
    -------
    code : int
        `code`, or ERROR_CODE if something could not be saved.
    """

    # Upload every changed file, also after one of them failed
    errors, files = [], {}
    with timed("㉙ save files"):
        try:
            files = _task_files(store, strategy, provider)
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
    audit = {"schema": "urn:oxs:schema:audit-log:1", "run_id": store.run_id, **owner, "command": command,
             "started_at": store.started_at.isoformat(timespec="seconds"),
             "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "exit_code": code, "git_sha": store.git_sha, "run_record": store.run_record,
             "steps": steps, "objects": [store.objects[k] for k in sorted(store.objects)], "deleted": []}
    root = f"strategy/{strategy}" if strategy is not None else f"providers/{provider}"
    try:
        store.put(f"{root}/_meta/audit/{store.run_id}.json", json.dumps(audit, indent=2).encode(), "oxs.runtime.task")
    except storage.StorageError as exc:
        print(f"audit log not written: {exc}", file=sys.stderr)
        code = ERROR_CODE

    return code

# %%
# Tasks

# One command as a task
def run_task(run, command, strategy=None, provider=None):
    """
    Run a command between steps ㉘ and ㉙; give either `strategy` or `provider`.

    Parameters
    ----------
    run : callable
        The command, without arguments. Returns its exit code (None for 0).
    command : str
        Command line, for the audit log.
    strategy : str or None
        Strategy the command trades; its lock is held while it runs.
    provider : str or None
        Data provider the command updates.

    Returns
    -------
    code : int
        The command's exit code; 1 if another task holds the strategy's lock;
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

    # Local backend, or a strategy without a folder, which the command reports
    store = storage.s3_store()
    if store is None or (strategy is not None and not _strategy_folder(strategy).is_dir()):
        return run() or 0

    with _stop_signals(TASK_TIMEOUT.total_seconds() if strategy is not None else 0) as ignore_signals:
        # ㉘ One task per strategy; the step clock starts with the audit log's started_at
        store.start_run(strategy)
        start_timing()
        lock = None
        if strategy is not None:
            lock_path = _strategy_folder(strategy) / "_meta" / "lock"
            try:
                lock = storage.acquire_lock(lock_path, store.run_id, LOCK_TTL)
            except storage.LockHeld as exc:
                store.strategy = None
                print(f"{strategy}: another task is running, lock {exc}")
                return 1

        # ㉘ Saved records, then the command; whatever happens, go on to ㉙
        started = False
        try:
            if strategy is not None:
                with timed("㉘.5 download records"):
                    _download_records(store, _strategy_folder(strategy))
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

        # ㉙ Save what the command wrote, then remove the lock even if saving failed
        try:
            if started:
                code = _finish(store, code, command, strategy, provider)
        finally:
            store.strategy = None
            if lock is not None:
                try:
                    if not storage.release_lock(lock_path, lock):
                        print(f"{strategy}: the lock was taken over by another task", file=sys.stderr)
                        code = ERROR_CODE
                except storage.StorageError as exc:
                    print(f"{strategy}: lock not removed, it expires by itself: {exc}", file=sys.stderr)
                    code = ERROR_CODE

    # Last log line; the CloudWatch metric filters of the oxs-ops alarms count "exit_code=0" (AD-46)
    print(f"{TASK_FINISHED} {command} exit_code={code}")

    return code

# One command that only reads the saved records
def run_read_only(run, strategy):
    """
    Run a command on the saved records without the strategy's lock and
    without uploading, so it works while a task is running and when S3 does
    not answer.

    Parameters
    ----------
    run : callable
        The command, without arguments. Returns its exit code (None for 0).
    strategy : str
        Strategy name.

    Returns
    -------
    code : int
        The command's exit code.
    """

    try:
        store = storage.s3_store()
        if store is not None and _strategy_folder(strategy).is_dir():
            _download_records(store, _strategy_folder(strategy))
    except Exception as exc:
        print(f"records not downloaded, using the local ones: {exc}", file=sys.stderr)

    return run() or 0
