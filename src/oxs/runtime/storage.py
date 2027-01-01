"""
storage.py - Read, write and lock the project's files, locally or in S3.
"""

# The backend is S3 when the environment variable OXS_S3_BUCKET is set as the
# process starts, the local disk otherwise. Callers always name a file by its
# local path; its S3 key is the path relative to data/ (providers/, gold/) or
# to the repository root (strategy/).
#
#     gold/       S3: read and written in memory, never on the local disk
#     providers/  S3: bronze files are downloaded once per process
#     strategy/   S3: the local folder is the working copy. It is uploaded only
#                 while oxs.runtime.task holds the strategy's lock
#
# gold/ and strategy/ objects are written only if the stored object is still
# the one this process last read or wrote (If-Match / If-None-Match), so a
# writer that lost its lock cannot overwrite newer files.

# %%
# Imports
import hashlib
import json
import mimetypes
import os
import subprocess
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from fnmatch import fnmatchcase
from functools import lru_cache
from pathlib import Path

try:
    import fcntl
except ImportError:   # Windows
    fcntl = None

# %%
# Constants

# Root of the local data folder: <repo>/data, with the same layout as the S3 bucket. Defined here, not in
# oxs.etl.paths, so that oxs.runtime does not import oxs.etl (oxs.etl.paths reads it from here)
DATA_DIR = Path(__file__).resolve().parents[3] / "data"

# S3 storage class by key prefix; every other object is Standard. The news index and summaries are written
# straight to Glacier Instant Retrieval: they are small, and S3 lifecycle rules do not move objects under
# 128 KB (AD-62)
STORAGE_CLASSES = {"research/news/": "GLACIER_IR"}

# Bucket of the S3 backend, None for local files. Read once, so the backend
# cannot change in the middle of a run
BUCKET = os.getenv("OXS_S3_BUCKET", "").strip() or None

# Parallel S3 downloads
DOWNLOAD_WORKERS = 16

# S3 error codes of a missing object, and of a failed If-Match / If-None-Match
MISSING_CODES = ("NoSuchKey", "404", "NotFound")
CONFLICT_CODES = ("PreconditionFailed", "ConditionalRequestConflict", "412", "409")

# Broker ledgers under strategy/{name}/records/
LEDGER_FILES = ("ibkr-orders.json", "ibkr-fills.json", "ibkr-equity.csv", "ibkr-positions.csv")

# %%
# Errors

# S3 request failure
class StorageError(RuntimeError):
    """
    An S3 request failed.
    """

# Object changed by someone else
class StorageConflict(StorageError):
    """
    The stored object is not the one this process last read or wrote.
    """

# Lock of someone else
class LockHeld(Exception):
    """
    Someone else holds the lock; `holder` is its content, None if unreadable.
    """

    def __init__(self, holder):
        self.holder = holder
        held = holder or {"owner": "unknown", "expires": "unknown"}
        super().__init__(f"held by {held['owner']} until {held['expires']}")

# %%
# Keys

# S3 key of a local path
def storage_key(path):
    """
    S3 key of a file: its path relative to data/, or to the repository root
    for strategy/.

    Parameters
    ----------
    path : Path
        Local path.

    Returns
    -------
    key : str
        S3 key.

    Raises
    ------
    ValueError
        If `path` is in neither folder.

    Examples
    --------
    >>> storage_key(DATA_DIR / "gold" / "instrument" / "instrument.parquet")
    'gold/instrument/instrument.parquet'
    >>> storage_key(DATA_DIR.parent / "strategy" / "demo" / "config.yaml")
    'strategy/demo/config.yaml'
    """

    path = Path(path)
    root = DATA_DIR if path.is_relative_to(DATA_DIR) else DATA_DIR.parent

    return path.relative_to(root).as_posix()

# User metadata of one object
def object_metadata(key, body, producer, run_id, git_sha):
    """
    x-amz-meta-* values of one object (s3-object-metadata.schema.json).

    Parameters
    ----------
    key : str
        S3 key.
    body : bytes
        File content.
    producer : str
        Module that wrote the file.
    run_id : str
        Run that uploads it.
    git_sha : str
        Code version.

    Returns
    -------
    metadata : dict of str to str
        Metadata without the x-amz-meta- prefix.

    Examples
    --------
    >>> m = object_metadata("strategy/demo/records/ibkr-orders.json", b"{}", "oxs.live", "20260102T200012Z", "3eaab8d")
    >>> m["layer"], m["schema"]
    ('state', 'urn:oxs:schema:order-ledger:1')
    """

    parts = key.split("/")
    name, schema, sidecar = parts[-1], None, None
    if "_meta" in parts:
        layer = "meta"
        schema = "audit-log" if "audit" in parts else None
    elif parts[0] == "gold":
        layer = "gold"
        schema = "clean-record" if name.endswith(".json") else None
        sidecar = None if schema else key.rsplit(".", 1)[0] + ".json"
    elif parts[0] == "feature":
        layer = "feature"
        schema = "feature-record" if name.endswith(".json") else None
        sidecar = None if schema else key.rsplit(".", 1)[0] + ".json"
    elif parts[0] == "providers":
        layer = parts[2]
        if layer == "bronze":
            schema = "download-record" if name.endswith(".json") else None
            sidecar = None if schema else key.rsplit(".", 1)[0] + ".json"
    elif "records" in parts:
        layer = "state" if name in LEDGER_FILES else "records"
        schema = ("order-ledger" if name == "ibkr-orders.json"
                  else "run-record" if name.endswith("-rebalance.json") else None)
    else:
        layer = "config"

    metadata = {"sha256": hashlib.sha256(body).hexdigest(), "producer": producer,
                "run-id": run_id, "git-sha": git_sha, "layer": layer}
    if schema:
        metadata["schema"] = f"urn:oxs:schema:{schema}:1"
    if sidecar:
        metadata["sidecar"] = sidecar

    return metadata

# Code version of this run
def code_version():
    """
    Git commit of the running code: OXS_GIT_SHA (set in the image), otherwise
    the repository's HEAD.

    Returns
    -------
    git_sha : str
        Commit hash.

    Raises
    ------
    StorageError
        If neither is available.
    """

    git_sha = os.getenv("OXS_GIT_SHA", "").strip()
    if git_sha:
        return git_sha
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=Path(__file__).parent, check=True,
                              capture_output=True, text=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise StorageError("code version unknown: set OXS_GIT_SHA") from exc

# ETag of an object uploaded with one PUT and SSE-S3
def content_etag(body):
    """
    Quoted MD5 of the content, the ETag S3 gives it.

    Parameters
    ----------
    body : bytes
        File content.

    Returns
    -------
    etag : str
        ETag.

    Examples
    --------
    >>> content_etag(b"1")
    '"c4ca4238a0b923820dcc509a6f75849b"'
    """

    return f'"{hashlib.md5(body, usedforsecurity=False).hexdigest()}"'

# %%
# S3 Store
class S3Store:
    """
    One S3 bucket and what this process knows about its objects.

    Parameters
    ----------
    bucket : str
        Bucket name.
    """

    def __init__(self, bucket):
        import boto3
        from botocore.config import Config

        self.bucket = bucket
        self._client = boto3.client("s3", config=Config(retries={"mode": "standard", "max_attempts": 5},
                                                        max_pool_connections=DOWNLOAD_WORKERS))
        self.etags = {}       # key -> ETag last read or written
        self.attempted = {}   # key -> ETags of uploads whose answer may have been lost
        self.bronze = {}      # bronze folder key -> keys in it
        self.fetched = set()  # bronze keys already on the local disk
        self.start_run()

    # New run
    def start_run(self, scope=None):
        """
        Start recording a run's uploads.

        Parameters
        ----------
        scope : str or None
            Key prefix of the folder whose lock this run holds, e.g. strategy/demo/ or
            strategy/demo/deployments/d1/; only strategy/ files under it are uploaded.
        """

        self.started_at = datetime.now(timezone.utc)
        self.run_id = f"{self.started_at:%Y%m%dT%H%M%SZ}"
        self.git_sha = code_version()
        self.scope = scope
        self.objects = {}
        self.run_record = None

    # S3 request with the project's exceptions
    def call(self, operation, key, **kwargs):
        """
        Send one S3 request.

        Parameters
        ----------
        operation : str
            boto3 client method.
        key : str
            S3 key.
        **kwargs
            Request parameters.

        Returns
        -------
        response : dict or None
            boto3 response. None if the object does not exist.

        Raises
        ------
        StorageConflict
            If an If-Match or If-None-Match condition failed.
        StorageError
            If the request failed otherwise.
        """

        from botocore.exceptions import BotoCoreError, ClientError

        try:
            return getattr(self._client, operation)(Bucket=self.bucket, Key=key, **kwargs)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in MISSING_CODES:
                return None
            if code in CONFLICT_CODES:
                raise StorageConflict(f"s3://{self.bucket}/{key} was changed by someone else") from exc
            raise StorageError(f"{operation} s3://{self.bucket}/{key}: {exc}") from exc
        except BotoCoreError as exc:
            raise StorageError(f"{operation} s3://{self.bucket}/{key}: {exc}") from exc

    # Objects under a prefix
    def list_etags(self, prefix):
        """
        Keys and ETags under a prefix.

        Parameters
        ----------
        prefix : str
            Key prefix.

        Returns
        -------
        etags : dict of str to str
            ETag per key.

        Raises
        ------
        StorageError
            If the request failed.
        """

        from botocore.exceptions import BotoCoreError, ClientError

        try:
            pages = self._client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=prefix)
            return {o["Key"]: o["ETag"] for page in pages for o in page.get("Contents", [])}
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"list s3://{self.bucket}/{prefix}: {exc}") from exc

    # Object content
    def get(self, key):
        """
        Content and version of one object, remembering its ETag.

        Parameters
        ----------
        key : str
            S3 key.

        Returns
        -------
        body : bytes or None
            Content. None if the object does not exist.
        version_id : str or None
            S3 version.

        Raises
        ------
        StorageError
            If the request failed.
        """

        from botocore.exceptions import BotoCoreError

        response = self.call("get_object", key)
        self.attempted.pop(key, None)
        if response is None:
            self.etags.pop(key, None)
            return None, None
        try:
            body = response["Body"].read()
        except (BotoCoreError, OSError) as exc:
            raise StorageError(f"read s3://{self.bucket}/{key}: {exc}") from exc
        self.etags[key] = response["ETag"]

        return body, response.get("VersionId")

    # Object upload
    def put(self, key, body, producer):
        """
        Upload one file with its metadata and record it for the audit log.
        gold/ and strategy/ objects are replaced only if unchanged since this
        process last read or wrote them.

        Parameters
        ----------
        key : str
            S3 key.
        body : bytes
            File content.
        producer : str
            Module that wrote the file.

        Raises
        ------
        StorageConflict
            If someone else changed the object.
        StorageError
            If the upload failed.
        """

        kwargs = {"Body": body, "Metadata": object_metadata(key, body, producer, self.run_id, self.git_sha)}
        content_type = mimetypes.guess_type(key)[0]
        if content_type:
            kwargs["ContentType"] = content_type
        storage_class = next((c for prefix, c in STORAGE_CLASSES.items() if key.startswith(prefix)), None)
        if storage_class:
            kwargs["StorageClass"] = storage_class
        condition = {}
        if key.startswith(("gold/", "strategy/")):
            known = self.etags.get(key)
            condition = {"IfMatch": known} if known else {"IfNoneMatch": "*"}

        attempts = self.attempted.setdefault(key, set())
        attempts.add(content_etag(body))
        try:
            response = self.call("put_object", key, **kwargs, **condition)
            if response is None:
                raise StorageConflict(f"s3://{self.bucket}/{key} was deleted by someone else")
        except StorageConflict:
            # An earlier attempt of this process may have arrived although its answer was lost
            response = self.call("head_object", key)
            if response is None or response["ETag"] not in attempts:
                raise
            if response["ETag"] != content_etag(body):
                response = self.call("put_object", key, **kwargs, IfMatch=response["ETag"])
                if response is None:
                    raise
        self.attempted.pop(key, None)
        self.etags[key] = response["ETag"]

        # ObjectEntry: the last version of each object this run uploaded
        entry = {"key": key, "sha256": kwargs["Metadata"]["sha256"], "size": len(body),
                 "version_id": response.get("VersionId") or "null"}
        if content_type:
            entry["content_type"] = content_type
        self.objects[key] = entry
        if key.endswith("-rebalance.json") and producer == "oxs.live.workflow.workflow_rb":
            self.run_record = key

# %%
# Store in Use

# Store of one bucket
@lru_cache(maxsize=None)
def _store(bucket):
    """
    The process's S3Store of one bucket.

    Parameters
    ----------
    bucket : str
        Bucket name.

    Returns
    -------
    store : S3Store
        Store.
    """

    return S3Store(bucket)

# Store of OXS_S3_BUCKET
def s3_store():
    """
    The S3 store in use.

    Returns
    -------
    store : S3Store or None
        None if files are kept on the local disk.
    """

    return _store(BUCKET) if BUCKET else None

# %%
# Files

# Local file write
def write_local(path, body):
    """
    Write a local file through a .part file, so it is never half written.

    Parameters
    ----------
    path : Path
        File.
    body : bytes
        Content.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_bytes(body)
    tmp.replace(path)

# File write
def save(path, body, producer):
    """
    Write a file and, with the S3 backend, upload it at once. A file under
    strategy/ is uploaded only by the run that holds the lock of its folder
    (the strategy's, or the account's for a deployment folder).

    Parameters
    ----------
    path : Path
        File.
    body : bytes or str
        Content.
    producer : str
        Module that wrote the file.

    Raises
    ------
    StorageError
        If the upload failed; a strategy/ or providers/ file is still
        written locally.
    """

    body = body.encode() if isinstance(body, str) else body
    store = s3_store()
    if store is None:
        write_local(path, body)
        return

    key = storage_key(path)
    if not key.startswith("gold/"):
        write_local(path, body)
    if key.startswith("strategy/") and not (store.scope and key.startswith(store.scope)):
        return
    store.put(key, body, producer)
    folder = key.rsplit("/", 1)[0]
    if folder in store.bronze:
        store.bronze[folder].add(key)
    if "/bronze/" in key:
        store.fetched.add(key)

# File read
def read(path):
    """
    Content of a file from the backend.

    Parameters
    ----------
    path : Path
        File.

    Returns
    -------
    body : bytes or None
        Content. None if the file does not exist.
    version_id : str or None
        S3 version. None for a local file.
    """

    store = s3_store()
    if store is not None:
        return store.get(storage_key(path))

    return (path.read_bytes() if path.exists() else None), None

# Files read together
def read_many(files):
    """
    Content of several files from the backend, as read gives each; with S3
    the requests run in parallel.

    Parameters
    ----------
    files : iterable of Path
        Files.

    Returns
    -------
    contents : list of tuple
        (body, version_id) per file, in the order of `files`.

    Raises
    ------
    StorageError
        If a request failed.

    Examples
    --------
    >>> import tempfile
    >>> folder = Path(tempfile.mkdtemp())
    >>> _ = (folder / "a.txt").write_bytes(b"a")
    >>> read_many([folder / "a.txt", folder / "b.txt"])
    [(b'a', None), (None, None)]
    """

    files = list(files)
    if s3_store() is None or len(files) < 2:
        return [read(f) for f in files]
    with ThreadPoolExecutor(min(DOWNLOAD_WORKERS, len(files))) as pool:
        return list(pool.map(read, files))

# Files of a folder
def list_files(folder, pattern):
    """
    Files of a folder in the backend that match a glob pattern, sorted. With
    S3, local files that are not in the bucket are left out.

    Parameters
    ----------
    folder : Path
        Folder.
    pattern : str
        Glob pattern without **.

    Returns
    -------
    files : list of Path
        Local paths; with S3 the files may still have to be fetched.
    """

    store = s3_store()
    if store is None:
        return sorted(folder.glob(pattern))

    # A bronze folder is listed once: files are only ever added to it
    prefix = storage_key(folder)
    if "/bronze/" in prefix:
        if prefix not in store.bronze:
            store.bronze[prefix] = set(store.list_etags(prefix + "/"))
        keys = store.bronze[prefix]
    else:
        keys = store.list_etags(prefix + "/")
    wanted = pattern.split("/")
    names = [k[len(prefix) + 1:].split("/") for k in keys]

    return sorted(folder.joinpath(*n) for n in names
                  if len(n) == len(wanted) and all(map(fnmatchcase, n, wanted)))

# Content fingerprints of a folder's files
def file_etags(folder, pattern):
    """
    ETag (quoted MD5 of the content) of each file of a folder that matches a
    glob pattern, without downloading the files from S3.

    Parameters
    ----------
    folder : Path
        Folder.
    pattern : str
        Glob pattern without **.

    Returns
    -------
    etags : dict of Path to str
        ETag per local path, sorted by path.

    Raises
    ------
    StorageError
        If the listing failed.

    Examples
    --------
    >>> import tempfile
    >>> folder = Path(tempfile.mkdtemp())
    >>> _ = (folder / "a.txt").write_bytes(b"1")
    >>> list(file_etags(folder, "*.txt").values())
    ['"c4ca4238a0b923820dcc509a6f75849b"']
    """

    store = s3_store()
    if store is None:
        return {p: content_etag(p.read_bytes()) for p in sorted(folder.glob(pattern))}
    prefix = storage_key(folder)
    wanted = pattern.split("/")
    etags = {}
    for key, etag in store.list_etags(prefix + "/").items():
        name = key[len(prefix) + 1:].split("/")
        if len(name) == len(wanted) and all(map(fnmatchcase, name, wanted)):
            etags[folder.joinpath(*name)] = etag

    return dict(sorted(etags.items()))

# Bronze files onto the local disk
def fetch(files):
    """
    Download the bronze files this process has not downloaded yet. Does
    nothing with the local backend.

    Parameters
    ----------
    files : iterable of Path
        Bronze files.

    Raises
    ------
    FileNotFoundError
        If a file is not in the bucket.
    """

    store = s3_store()
    if store is None:
        return
    missing = {storage_key(p): p for p in files}
    missing = {k: p for k, p in missing.items() if k not in store.fetched}
    if not missing:
        return

    # Download one object to its local path
    def download(key):
        body, _ = store.get(key)
        if body is None:
            raise FileNotFoundError(f"s3://{store.bucket}/{key}")
        write_local(missing[key], body)
        store.fetched.add(key)

    with ThreadPoolExecutor(DOWNLOAD_WORKERS) as pool:
        list(pool.map(download, missing))

# %%
# Locks

# One process at a time changes a local lock file
@contextmanager
def _guard(folder):
    """
    Hold an OS lock on a folder (not on Windows).

    Parameters
    ----------
    folder : Path
        Folder of the lock file.
    """

    if fcntl is None:
        yield
        return
    fd = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)

# Lock content
def _holder(body):
    """
    Parsed content of a lock file.

    Parameters
    ----------
    body : bytes or None
        Lock file content.

    Returns
    -------
    holder : dict or None
        owner, token, started_at, expires. None if the content is missing or
        not complete.
    """

    try:
        return json.loads(body) if body else None
    except json.JSONDecodeError:
        return None

# Lock expiry
def _expired(body):
    """
    Whether a lock is past its expiry time.

    Parameters
    ----------
    body : bytes or None
        Lock file content.

    Returns
    -------
    expired : bool
        True if the content is complete and `expires` has passed.
    """

    holder = _holder(body)

    return holder is not None and datetime.fromisoformat(holder["expires"]) < datetime.now(timezone.utc)

# Lock creation or takeover
def acquire_lock(path, owner, ttl):
    """
    Create a lock file if there is none, or replace one past its expiry time.

    Parameters
    ----------
    path : Path
        Lock file.
    owner : str
        Who takes the lock.
    ttl : datetime.timedelta
        How long the lock is valid.

    Returns
    -------
    body : bytes
        Content of the lock, for release_lock.

    Raises
    ------
    LockHeld
        If someone else holds the lock.
    StorageError
        If an S3 request failed.
    """

    # The random token makes every lock's content, and so its ETag, unique
    now = datetime.now(timezone.utc)
    body = json.dumps({"owner": owner, "token": uuid.uuid4().hex,
                       "started_at": now.isoformat(timespec="seconds"),
                       "expires": (now + ttl).isoformat(timespec="seconds")}).encode()
    store = s3_store()

    # Local: create the file only if it doesn't exist; replace an expired one under the guard
    if store is None:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("xb") as f:
                f.write(body)
            return body
        except FileExistsError:
            pass
        with _guard(path.parent):
            current = path.read_bytes() if path.exists() else None
            if not _expired(current):
                raise LockHeld(_holder(current))
            write_local(path, body)
        return body

    # S3: If-None-Match creates; If-Match replaces exactly the expired lock that was read.
    # A retried request may fail although its first attempt arrived, so read the lock back
    key = storage_key(path)
    condition = {"IfNoneMatch": "*"}
    for _ in range(2):
        try:
            if store.call("put_object", key, Body=body, **condition) is not None:
                return body
        except StorageConflict:
            pass
        current, _ = store.get(key)
        if current == body:
            return body
        if current is None:
            condition = {"IfNoneMatch": "*"}
        elif _expired(current):
            condition = {"IfMatch": store.etags[key]}
        else:
            break

    raise LockHeld(_holder(current))

# Lock removal
def release_lock(path, body):
    """
    Remove a lock file if it is still the one acquired.

    Parameters
    ----------
    path : Path
        Lock file.
    body : bytes
        Return value of acquire_lock.

    Returns
    -------
    released : bool
        True if the lock was removed. False if it was not there or someone
        else took it over.

    Raises
    ------
    StorageError
        If an S3 request failed.
    """

    store = s3_store()
    if store is None:
        with _guard(path.parent):
            if not path.exists() or path.read_bytes() != body:
                return False
            path.unlink()
        return True

    try:
        return store.call("delete_object", storage_key(path), IfMatch=content_etag(body)) is not None
    except StorageConflict:
        return False
