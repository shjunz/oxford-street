'''
gold.py - Public gold: write lock, versioned merge and point-in-time reads.

Step Ⅳ writes the public gold under gold_lock(); strategies read it with
read_daily_bars() as of data_as_of (step ⑫). Tables and their keys follow the
data dictionary (docs/D4_architecture/D2_logical/data-dictionary.md):
    instrument             one row per instrument, overwritten
    instrument_identifier  one row per code validity, overwritten
    daily_bar              versioned with known_from / known_to, one file per year
'''

# %%
# Imports
import json
import os
import socket
import time as clock_time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import pandas as pd

from oxs.etl.paths import DATA_DIR, GOLD_DIR, GOLD_LOCK, gold_path

# %%
# Constants

# Gold tables: primary key, versioned with known_from / known_to, partitioned by year
TABLES = {
    "instrument": {"key": ["instrument_id"], "versioned": False, "by_year": False},
    "instrument_identifier": {"key": ["id_type", "id_value", "valid_from"], "versioned": False,
                              "by_year": False},
    "daily_bar": {"key": ["instrument_id", "timestamp"], "versioned": True, "by_year": True},
}

# Write lock: a held lock expires after LOCK_TTL; a writer waits up to
# LOCK_WAIT_SECONDS for it, checking every LOCK_POLL_SECONDS
LOCK_TTL = timedelta(minutes=30)
LOCK_WAIT_SECONDS = 600
LOCK_POLL_SECONDS = 2.0

# Version columns of a versioned table
VERSION_COLUMNS = ["known_from", "known_to"]

# %%
# Write Lock

# Current holder of the gold lock
def _lock_holder():
    """
    The gold lock file's content, or None if there is no lock or it cannot be
    read (a lock being written or removed).

    Returns
    -------
    holder : dict or None
        {"owner": str, "expires": ISO datetime}.
    """

    try:
        return json.loads(GOLD_LOCK.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None

# Write lock of the public gold
@contextmanager
def gold_lock(owner=None, wait_seconds=LOCK_WAIT_SECONDS, ttl=LOCK_TTL):
    """
    Hold gold/_meta/lock while writing the public gold. The lock is created
    only if it does not exist; a lock past its expiry time is taken over.

    Parameters
    ----------
    owner : str
        Who holds the lock, written into it. Host and process id if None.
    wait_seconds : float
        How long to wait for a lock held by someone else.
    ttl : timedelta
        How long the lock is valid.

    Raises
    ------
    TimeoutError
        If someone else still holds the lock after `wait_seconds`.

    Examples
    --------
    >>> with gold_lock("doctest", wait_seconds=0):
    ...     GOLD_LOCK.exists()
    True
    >>> GOLD_LOCK.exists()
    False
    """

    owner = owner or f"{socket.gethostname()}:{os.getpid()}"
    deadline = clock_time.monotonic() + wait_seconds
    GOLD_LOCK.parent.mkdir(parents=True, exist_ok=True)

    # Create the lock file only if it doesn't exist; take over an expired lock;
    # otherwise wait
    while True:
        now = datetime.now(timezone.utc)
        body = {"owner": owner, "expires": (now + ttl).isoformat(timespec="seconds")}
        try:
            with GOLD_LOCK.open("x") as f:
                json.dump(body, f)
            break
        except FileExistsError:
            holder = _lock_holder()
            if holder is not None and datetime.fromisoformat(holder["expires"]) < now:
                GOLD_LOCK.unlink(missing_ok=True)
                continue
            if clock_time.monotonic() >= deadline:
                held = holder or {"owner": "unknown", "expires": "unknown"}
                raise TimeoutError(f"gold lock held by {held['owner']} until {held['expires']}")
            clock_time.sleep(LOCK_POLL_SECONDS)

    # Remove the lock when done, also after an error
    try:
        yield
    finally:
        GOLD_LOCK.unlink(missing_ok=True)

# %%
# Merge

# Key tuple of each row
def _keys(frame, key):
    """
    Key of each row as a tuple, also for a one-column key.

    Parameters
    ----------
    frame : pd.DataFrame
        Rows with the key columns.
    key : list of str
        Key columns.

    Returns
    -------
    keys : pd.Series
        Key tuple per row.
    """

    return pd.Series(list(zip(*(frame[k] for k in key))), index=frame.index, dtype="object")

# Rows of `fresh` that are new or differ from `current`
def _changed(current, fresh, key, values):
    """
    Keys of `fresh` that `current` lacks, and keys whose values differ (two
    missing values count as equal).

    Parameters
    ----------
    current : pd.DataFrame
        Stored current rows, one per key. Index = row number, Columns = key,
        values.
    fresh : pd.DataFrame
        New rows, one per key. Index = row number, Columns = key, values.
    key : list of str
        Key columns.
    values : list of str
        Columns compared.

    Returns
    -------
    added : set of tuple
        Keys only in `fresh`.
    changed : set of tuple
        Keys in both with a different value.
    """

    old = current.reindex(columns=key + values)
    joined = fresh[key + values].merge(old, on=key, how="left", suffixes=("", "_old"),
                                       indicator=True)
    new_key = joined["_merge"] == "left_only"
    same = pd.Series(True, index=joined.index)
    for col in values:
        a, b = joined[col], joined[f"{col}_old"]
        same &= (a == b) | (a.isna() & b.isna())
    keys = _keys(joined, key)

    return set(keys[new_key]), set(keys[~new_key & ~same])

# Versioned merge
def merge_versions(stored, fresh, key):
    """
    Merge new rows into a versioned table: a row equal to the current version
    of its key is dropped; a changed row closes the current version
    (known_to = the new row's known_from) and is added as the new version; a
    row of a new key is added.

    Parameters
    ----------
    stored : pd.DataFrame
        Stored rows. Index = row number, Columns = key, values, known_from,
        known_to.
    fresh : pd.DataFrame
        New rows. Index = row number, Columns = key, values, known_from. The
        last row of a repeated key wins.
    key : list of str
        Key columns.

    Returns
    -------
    merged : pd.DataFrame
        Stored rows with closed versions, then the added rows. Index = row
        number, Columns = key, values, known_from, known_to.
    added_rows : int
        Number of rows added.

    Examples
    --------
    >>> t0, t1 = pd.Timestamp("2026-01-02", tz="UTC"), pd.Timestamp("2026-01-03", tz="UTC")
    >>> stored = pd.DataFrame({"id": ["a", "b"], "close": [1.0, 2.0],
    ...                        "known_from": [t0, t0], "known_to": pd.to_datetime([None, None], utc=True)})
    >>> fresh = pd.DataFrame({"id": ["a", "b", "c"], "close": [1.0, 2.5, 3.0],
    ...                       "known_from": [t1, t1, t1]})
    >>> merged, added = merge_versions(stored, fresh, ["id"])
    >>> added
    2
    >>> merged[["id", "close", "known_to"]]
      id  close                  known_to
    0  a    1.0                       NaT
    1  b    2.0 2026-01-03 00:00:00+00:00
    2  b    2.5                       NaT
    3  c    3.0                       NaT
    """

    fresh = fresh.drop_duplicates(key, keep="last").assign(known_to=pd.NaT)
    fresh["known_to"] = pd.to_datetime(fresh["known_to"], utc=True)
    values = [c for c in fresh.columns if c not in key and c not in VERSION_COLUMNS]

    # Nothing stored: every row is new
    if stored.empty:
        return fresh.reset_index(drop=True), len(fresh)

    # Compare with the current version of each key
    current_rows = stored["known_to"].isna().to_numpy()
    added, changed = _changed(stored.loc[current_rows], fresh, key, values)

    # Close the current version of each changed key
    stored = stored.copy()
    stored_keys = _keys(stored, key)
    closing = current_rows & stored_keys.isin(changed).to_numpy()
    fresh_keys = _keys(fresh, key)
    new_from = dict(zip(fresh_keys, fresh["known_from"]))
    stored.loc[closing, "known_to"] = stored_keys[closing].map(new_from).to_numpy()

    # Add the changed and new rows as current versions
    taken = fresh.loc[fresh_keys.isin(added | changed)]
    merged = pd.concat([stored, taken], ignore_index=True)

    return merged, len(taken)

# Overwriting merge
def merge_overwrite(stored, fresh, key):
    """
    Merge new rows into an overwritten table: a row equal to the stored row of
    its key (known_from aside) keeps the stored row; a changed or new row
    replaces it.

    Parameters
    ----------
    stored : pd.DataFrame
        Stored rows. Index = row number, Columns = key, values.
    fresh : pd.DataFrame
        New rows. Index = row number, Columns = key, values. The last row of a
        repeated key wins.
    key : list of str
        Key columns.

    Returns
    -------
    merged : pd.DataFrame
        Stored rows, changed ones replaced, then new rows. Index = row number.
    added_rows : int
        Number of rows changed or added.

    Examples
    --------
    >>> stored = pd.DataFrame({"id": ["a", "b"], "name": ["A", "B"]})
    >>> fresh = pd.DataFrame({"id": ["a", "b"], "name": ["A", "B2"]})
    >>> merged, n = merge_overwrite(stored, fresh, ["id"])
    >>> merged.to_dict("list"), n
    ({'id': ['a', 'b'], 'name': ['A', 'B2']}, 1)
    """

    fresh = fresh.drop_duplicates(key, keep="last")
    if stored.empty:
        return fresh.reset_index(drop=True), len(fresh)

    # Keep the stored row where nothing but known_from changed
    values = [c for c in fresh.columns if c not in key and c not in VERSION_COLUMNS]
    added, changed = _changed(stored, fresh, key, values)
    taken = fresh.loc[_keys(fresh, key).isin(added | changed)]
    kept = stored.loc[~_keys(stored, key).isin(changed)]
    merged = pd.concat([kept, taken], ignore_index=True)

    return merged, len(taken)

# %%
# Files

# Gold Parquet files of one table
def _table_files(table):
    """
    Existing Parquet files of a gold table, oldest year first.

    Parameters
    ----------
    table : str
        Gold table name.

    Returns
    -------
    files : list of Path
        Parquet files of `table`.
    """

    folder = GOLD_DIR / table
    pattern = "year=*/*.parquet" if TABLES[table]["by_year"] else "*.parquet"

    return sorted(folder.glob(pattern))

# Whole gold table read
def read_table(table, years=None):
    """
    All rows of a gold table, or of some year partitions of it.

    Parameters
    ----------
    table : str
        Gold table name.
    years : iterable of int
        Year partitions to read. All if None.

    Returns
    -------
    rows : pd.DataFrame
        Stored rows; empty without columns if nothing is stored.
    files : list of Path
        Files read.
    """

    files = _table_files(table)
    if years is not None:
        wanted = set(years)
        files = [f for f in files if int(f.parent.name.removeprefix("year=")) in wanted]
    if not files:
        return pd.DataFrame(), []
    rows = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)

    return rows, files

# Gold file and its CleanRecord write
def _write_file(rows, path, sources, sort_by):
    """
    Write one gold Parquet file and its CleanRecord .json next to it, each
    through a .part file. The record's sources add to those already recorded.

    Parameters
    ----------
    rows : pd.DataFrame
        Rows of the file.
    path : Path
        Parquet file.
    sources : list of Path
        Bronze files used in this write.
    sort_by : list of str
        Row order.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    rows = rows.sort_values(sort_by, ignore_index=True)
    tmp = path.with_name(path.name + ".part")
    rows.to_parquet(tmp, index=False)
    tmp.replace(path)

    # CleanRecord: date range of the rows and every bronze file used so far
    record_path = path.with_suffix(".json")
    used = json.loads(record_path.read_text())["sources"] if record_path.exists() else []
    used = sorted(set(used) | {p.relative_to(DATA_DIR).as_posix() for p in sources})
    date_column = "timestamp" if "timestamp" in rows else "valid_from" if "valid_from" in rows else None
    dates = pd.to_datetime(rows[date_column].dropna(), utc=True) if date_column else pd.Series()
    record = {"start": f"{dates.min():%Y-%m-%d}" if len(dates) else None,
              "end": f"{dates.max():%Y-%m-%d}" if len(dates) else None,
              "sources": used}
    tmp = record_path.with_name(record_path.name + ".part")
    tmp.write_text(json.dumps(record, indent=2))
    tmp.replace(record_path)

# Gold table update
def update_table(table, fresh, sources):
    """
    Merge new rows into a gold table and rewrite the files that changed. The
    caller holds gold_lock().

    Parameters
    ----------
    table : str
        Gold table name in TABLES.
    fresh : pd.DataFrame
        New rows. Index = row number, Columns = the table's columns; known_from
        (UTC) for a versioned table.
    sources : list of Path
        Bronze files `fresh` was built from.

    Returns
    -------
    added_rows : int
        Number of rows added or changed.
    """

    spec = TABLES[table]
    key = spec["key"]
    if fresh.empty:
        return 0
    merge = merge_versions if spec["versioned"] else merge_overwrite
    sort_by = key + (["known_from"] if spec["versioned"] else [])

    # Unpartitioned: one file
    if not spec["by_year"]:
        stored, _ = read_table(table)
        merged, added = merge(stored, fresh, key)
        if added:
            _write_file(merged, gold_path(table), sources, sort_by)
        return added

    # By year of timestamp: only the years of the new rows are read and rewritten
    years = fresh["timestamp"].dt.year
    total = 0
    for year in sorted(years.unique()):
        stored, _ = read_table(table, [year])
        merged, added = merge(stored, fresh.loc[years == year], key)
        if added:
            _write_file(merged, gold_path(table, year), sources, sort_by)
        total += added

    return total

# %%
# Point-in-time Read

# Rows of a versioned table valid at a time
def as_of_rows(rows, as_of):
    """
    The version of each row known at `as_of`: known_from <= as_of and
    (known_to is empty or as_of < known_to).

    Parameters
    ----------
    rows : pd.DataFrame
        Versioned rows. Index = row number, Columns = key, values, known_from,
        known_to.
    as_of : pd.Timestamp
        UTC time of the read. Current versions if None.

    Returns
    -------
    rows : pd.DataFrame
        Rows valid at `as_of`, without the version columns.

    Examples
    --------
    >>> t0, t1 = pd.Timestamp("2026-01-02", tz="UTC"), pd.Timestamp("2026-01-03", tz="UTC")
    >>> rows = pd.DataFrame({"id": ["b", "b"], "close": [2.0, 2.5], "known_from": [t0, t1],
    ...                      "known_to": [t1, pd.NaT]})
    >>> as_of_rows(rows, t0)["close"].tolist(), as_of_rows(rows, None)["close"].tolist()
    ([2.0], [2.5])
    """

    if as_of is None:
        valid = rows["known_to"].isna()
    else:
        valid = (rows["known_from"] <= as_of) & (rows["known_to"].isna() | (as_of < rows["known_to"]))

    return rows.loc[valid].drop(columns=VERSION_COLUMNS).reset_index(drop=True)

# Daily bars of some instruments as of a time
def read_daily_bars(instrument_ids, start, end, as_of=None):
    """
    DailyBar rows of some instruments between two dates, as known at `as_of`.

    Parameters
    ----------
    instrument_ids : list of str
        Instruments to read.
    start, end : datetime.date
        First and last session date (UTC date of the close timestamp), inclusive.
    as_of : pd.Timestamp
        UTC time of the read (data_as_of). Current versions if None.

    Returns
    -------
    bars : pd.DataFrame
        DailyBar rows. Index = row number, Columns = instrument_id, timestamp,
        provider, open, high, low, close, close_raw, close_adj, volume.
    gold_inputs : list of dict
        Files read: {"key": path relative to data/, "version_id": None}; the
        version id is filled when the files come from S3.
    """

    rows, files = read_table("daily_bar", range(start.year, end.year + 1))
    inputs = [{"key": f.relative_to(DATA_DIR).as_posix(), "version_id": None} for f in files]
    if rows.empty:
        return rows, inputs

    # Rows of the instruments and dates asked for, then the version known at as_of
    dates = rows["timestamp"].dt.date
    rows = rows.loc[rows["instrument_id"].isin(instrument_ids) & (dates >= start) & (dates <= end)]
    bars = as_of_rows(rows, as_of)

    return bars.sort_values(["instrument_id", "timestamp"], ignore_index=True), inputs
