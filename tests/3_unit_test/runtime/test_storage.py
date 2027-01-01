"""
test_storage.py - Unit tests of oxs.runtime.storage: keys, conditional uploads, bronze
downloads and locks, locally and on an in-memory S3.
"""

# %%
# Imports
import json
import threading
from datetime import timedelta

import pytest

from oxs.etl import gold, paths
from oxs.runtime import storage
from tests.schema_check import schema_errors

# %%
# Constants

HOUR = timedelta(hours=1)
PAST = timedelta(seconds=-5)

# %%
# Helpers

# A second process on the same bucket
def _other(s3):
    """
    Another S3Store of the bucket, with its own knowledge of the objects.
    """

    return storage.S3Store(s3.bucket)

# %%
# Metadata

@pytest.mark.parametrize("key, layer, schema", [
    ("gold/daily_bar/year=2026/daily_bar.parquet", "gold", None),
    ("gold/daily_bar/year=2026/daily_bar.json", "gold", "clean-record"),
    ("feature/basic/v1/year=2026/feature.parquet", "feature", None),
    ("feature/basic/v1/year=2026/feature.json", "feature", "feature-record"),
    ("providers/ibkr/bronze/TRADES/20261211_conId=1.csv", "bronze", None),
    ("providers/ibkr/bronze/TRADES/20261211_conId=1.json", "bronze", "download-record"),
    ("providers/ibkr/metadata/provider.yaml", "metadata", None),
    ("strategy/demo/config.yaml", "config", None),
    ("strategy/demo/records/ibkr-orders.json", "state", "order-ledger"),
    ("strategy/demo/records/ibkr-positions.csv", "state", None),
    ("strategy/demo/records/2026-12-14T1445-rebalance.json", "records", "run-record"),
    ("strategy/demo/_meta/audit/20260102T200012Z.json", "meta", "audit-log")])
def test_metadata_matches_schema(key, layer, schema):
    """
    Every kind of object gets metadata that s3-object-metadata allows.
    """

    metadata = storage.object_metadata(key, b"x", "oxs.test", "20260102T200012Z", "3eaab8d")
    assert schema_errors("s3-object-metadata", metadata) == []
    assert metadata["layer"] == layer
    assert metadata.get("schema") == (f"urn:oxs:schema:{schema}:1" if schema else None)

# %%
# Uploads

def test_gold_goes_to_s3_only(s3):
    """
    A gold file is uploaded with its metadata and read back with its version,
    without a local copy.
    """

    path = paths.GOLD_DIR / "instrument" / "instrument.json"
    storage.save(path, "{}", "oxs.test")
    body, version = storage.read(path)
    assert body == b"{}" and version == s3.objects["gold/instrument/instrument.json"]["version_id"]
    assert not path.exists()
    head = s3.call("head_object", "gold/instrument/instrument.json")
    assert schema_errors("s3-object-metadata", head["Metadata"]) == []

def test_stale_writer_cannot_overwrite(s3):
    """
    A writer that read an older version fails instead of overwriting.
    """

    key = "gold/instrument/instrument.json"
    s3.put(key, b"1", "a")
    late = _other(s3)
    late.get(key)
    s3.put(key, b"2", "a")
    with pytest.raises(storage.StorageConflict, match="changed by someone else"):
        late.put(key, b"3", "b")
    assert s3.get(key)[0] == b"2"

def test_writer_that_never_read_cannot_overwrite(s3):
    """
    A writer that believes the object does not exist fails instead of overwriting.
    """

    key = "gold/instrument/instrument.json"
    s3.put(key, b"1", "a")
    with pytest.raises(storage.StorageConflict, match="changed by someone else"):
        _other(s3).put(key, b"2", "b")
    assert s3.get(key)[0] == b"1"

def test_lost_answer_is_not_a_conflict(s3, monkeypatch):
    """
    An upload that arrived although its answer was lost counts as this
    process's own version: the next upload succeeds.
    """

    key, call = "strategy/demo/records/ibkr-orders.json", s3.call
    s3.put(key, b"1", "a")

    # The call arrives, but its answer is lost
    def lost(operation, key, **kwargs):
        call(operation, key, **kwargs)
        raise storage.StorageError("connection lost")

    monkeypatch.setattr(s3, "call", lost)
    with pytest.raises(storage.StorageError, match="connection lost"):
        s3.put(key, b"2", "a")
    monkeypatch.setattr(s3, "call", call)
    s3.put(key, b"3", "a")
    assert s3.get(key)[0] == b"3"

def test_strategy_files_need_the_lock(s3):
    """
    Without the strategy's lock a strategy file is only written locally.
    """

    path = paths.DATA_DIR.parent / "strategy" / "demo" / "records" / "ibkr-orders.json"
    storage.save(path, "{}", "oxs.test")
    assert path.read_text() == "{}" and s3.list_etags("strategy/") == {}
    s3.scope = "strategy/demo/"
    storage.save(path, "{}", "oxs.test")
    assert list(s3.list_etags("strategy/")) == ["strategy/demo/records/ibkr-orders.json"]

# %%
# Bronze

def test_bronze_comes_from_the_bucket(s3):
    """
    Bronze files are listed from the bucket, not the local disk, and
    downloaded once; a file saved later joins the listing.
    """

    folder = paths.PROVIDERS_DIR / "ibkr" / "bronze" / "TRADES"
    _other(s3).put("providers/ibkr/bronze/TRADES/a.json", b"a", "x")
    storage.write_local(folder / "local.json", b"local only")
    assert storage.list_files(folder, "*.json") == [folder / "a.json"]
    storage.fetch([folder / "a.json"])
    assert (folder / "a.json").read_bytes() == b"a"
    storage.save(folder / "b.json", "b", "x")
    assert storage.list_files(folder, "*.json") == [folder / "a.json", folder / "b.json"]
    with pytest.raises(FileNotFoundError, match="missing.json"):
        storage.fetch([folder / "missing.json"])

# %%
# Locks

# The same lock behaviour on both backends
@pytest.fixture(params=["local", "s3"])
def lock(request):
    """
    Path of the gold lock on the local disk or in S3.
    """

    request.getfixturevalue("data_dir" if request.param == "local" else "s3")

    return gold.GOLD_LOCK

def test_lock_is_exclusive(lock):
    """
    A held lock cannot be taken; after its release it can.
    """

    mine = storage.acquire_lock(lock, "a", HOUR)
    with pytest.raises(storage.LockHeld, match="held by a"):
        storage.acquire_lock(lock, "b", HOUR)
    assert storage.release_lock(lock, mine)
    assert storage.release_lock(lock, storage.acquire_lock(lock, "b", HOUR))

def test_old_holder_does_not_remove_the_new_lock(lock):
    """
    After a takeover the old holder's release leaves the new lock alone.
    """

    old = storage.acquire_lock(lock, "a", PAST)
    new = storage.acquire_lock(lock, "a", HOUR)
    assert not storage.release_lock(lock, old)
    with pytest.raises(storage.LockHeld, match="held by a"):
        storage.acquire_lock(lock, "c", HOUR)
    assert storage.release_lock(lock, new)

def test_one_of_many_takes_over_an_expired_lock(lock):
    """
    Of several writers that find the same expired lock, exactly one gets it.
    """

    storage.acquire_lock(lock, "crashed", PAST)
    start, won, held = threading.Barrier(8), [], []

    # One writer that tries to take the lock
    def take(i):
        start.wait()
        try:
            won.append(storage.acquire_lock(lock, f"w{i}", HOUR))
        except storage.LockHeld:
            held.append(i)

    threads = [threading.Thread(target=take, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(won) == 1 and len(held) == 7
    assert storage.read(lock)[0] == won[0]

def test_lock_content(lock):
    """
    The lock names its owner, start and expiry.
    """

    holder = json.loads(storage.acquire_lock(lock, "a", HOUR))
    assert holder["owner"] == "a" and holder["started_at"] < holder["expires"]
