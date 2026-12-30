'''
gold.py - Public gold: write lock, versioned merge and point-in-time reads.

Step MD6 writes the public gold under gold_lock(); strategies read it with
read_daily_bars() and read_intraday_bars() as of data_as_of (step RB4.2). Tables
and their keys follow the data dictionary
(docs/2_Core_Entity/Data_Entity/data-dictionary.csv):
    instrument             one row per instrument, overwritten
    instrument_identifier  one row per code validity, overwritten
    daily_bar              versioned with known_from / known_to, one file per year
    trading_session        versioned with known_from / known_to, one file per year
    roll_schedule          one row per dated contract, overwritten
    intraday_bar           versioned with known_from / known_to, one file per UTC
                           date of the bar's end, so an update rewrites only the
                           days it touched
'''

# %%
# Imports
import io
import json
import os
import socket
import time as clock_time
from contextlib import contextmanager
from datetime import date, timedelta

import pandas as pd

from oxs.etl.paths import DATA_DIR, GOLD_DIR, GOLD_LOCK, gold_path
from oxs.runtime import storage

# %%
# Constants

# Gold tables: primary key, versioned with known_from / known_to, partition of the
# timestamp (year, day: the UTC date, or None for one file). complete_per: the new rows
# hold every row of each value of this column, so stored rows of that value with
# another key are deleted. time: column the partition comes from, timestamp if not given
TABLES = {
    "instrument": {"key": ["instrument_id"], "versioned": False, "partition": None},
    "instrument_identifier": {"key": ["id_type", "id_value", "valid_from"], "versioned": False,
                              "partition": None, "complete_per": "instrument_id"},
    "daily_bar": {"key": ["instrument_id", "timestamp"], "versioned": True, "partition": "year"},
    "intraday_bar": {"key": ["instrument_id", "bar_minutes", "timestamp"], "versioned": True,
                     "partition": "day"},
    "trading_session": {"key": ["instrument_id", "session", "kind", "segment"], "versioned": True,
                        "partition": "year", "time": "session"},
    "roll_schedule": {"key": ["instrument_id"], "versioned": False, "partition": None},
}

# Folder prefix of each partition kind
PARTITION_FOLDERS = {"year": "year=", "day": "date="}

# Write lock: a held lock expires after LOCK_TTL; a writer waits up to
# LOCK_WAIT_SECONDS for it, checking every LOCK_POLL_SECONDS
LOCK_TTL = timedelta(minutes=30)
LOCK_WAIT_SECONDS = 600
LOCK_POLL_SECONDS = 2.0

# Version columns of a versioned table
VERSION_COLUMNS = ["known_from", "known_to"]

# %%
# Write Lock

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

    # Take the lock, or wait for its holder
    while True:
        try:
            lock = storage.acquire_lock(GOLD_LOCK, owner, ttl)
            break
        except storage.LockHeld as exc:
            if clock_time.monotonic() >= deadline:
                raise TimeoutError(f"gold lock {exc}") from None
            clock_time.sleep(LOCK_POLL_SECONDS)

    # Remove the lock when done, also after an error
    try:
        yield
    finally:
        if not storage.release_lock(GOLD_LOCK, lock):
            print(f"gold lock of {owner} expired and was taken over")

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
    Merge new rows into a versioned table, in known_from order: a row equal
    to the version before it is dropped; a changed row closes that version
    (known_to = the new row's known_from) and is added as the new version; a
    row of a new key is added. A row not newer than the stored current
    version of its key is dropped: an older download never replaces a newer
    one.

    Parameters
    ----------
    stored : pd.DataFrame
        Stored rows. Index = row number, Columns = key, values, known_from,
        known_to.
    fresh : pd.DataFrame
        New rows, one or more versions per key. Index = row number, Columns =
        key, values, known_from. The last row of a repeated (key, known_from)
        wins.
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

    fresh = fresh.drop_duplicates([*key, "known_from"], keep="last").assign(known_to=pd.NaT)
    fresh["known_to"] = pd.to_datetime(fresh["known_to"], utc=True)
    values = [c for c in fresh.columns if c not in key and c not in VERSION_COLUMNS]

    # Current version of each stored key; new rows not newer than it are dropped
    current = fresh.iloc[:0]
    if not stored.empty:
        current = stored.loc[stored["known_to"].isna()]
        since = fresh[key].merge(current[[*key, "known_from"]], on=key, how="left")["known_from"].to_numpy()
        since = pd.Series(pd.to_datetime(since, utc=True), index=fresh.index)
        fresh = fresh.loc[since.isna() | (fresh["known_from"] > since)]

    # Versions of each key in time order, the stored one first
    columns = [*key, *values, "known_from"]
    both = [f.reindex(columns=columns).assign(row=f.index, is_new=new)
            for f, new in ((current, False), (fresh, True)) if len(f)]
    if not both:
        return stored, 0
    rows = pd.concat(both, ignore_index=True).sort_values([*key, "known_from"], ignore_index=True)

    # Drop new rows equal to the version before them (two missing values count as equal)
    same = (rows[key] == rows[key].shift()).all(axis=1)
    for col in values:
        before = rows[col].shift()
        same &= (rows[col] == before).fillna(False).astype(bool) | (rows[col].isna() & before.isna())
    rows = rows.loc[~(same & rows["is_new"])].reset_index(drop=True)

    # Each version ends where the next one of its key starts
    has_next = (rows[key] == rows[key].shift(-1)).all(axis=1)
    rows["known_to"] = rows["known_from"].shift(-1).where(has_next)

    # Close the stored versions that changed and add the new ones
    closed = rows.loc[~rows["is_new"] & has_next]
    stored = stored.copy()
    if len(closed):
        stored.loc[closed["row"], "known_to"] = closed["known_to"].to_numpy()
    new = rows.loc[rows["is_new"]]
    taken = fresh.loc[new["row"]].assign(known_to=new["known_to"].array)
    merged = pd.concat([stored, taken], ignore_index=True) if len(stored) else taken.reset_index(drop=True)

    return merged, len(taken)

# Overwriting merge
def merge_overwrite(stored, fresh, key, complete_per=None):
    """
    Merge new rows into an overwritten table: a row equal to the stored row of
    its key (known_from aside) keeps the stored row; a changed or new row
    replaces it. With `complete_per`, stored rows whose key changed are
    deleted.

    Parameters
    ----------
    stored : pd.DataFrame
        Stored rows. Index = row number, Columns = key, values.
    fresh : pd.DataFrame
        New rows. Index = row number, Columns = key, values. The last row of a
        repeated key wins.
    key : list of str
        Key columns.
    complete_per : str or None
        Column of which `fresh` holds every row per value, e.g. instrument_id:
        a stored row of such a value whose key is not in `fresh` is deleted.

    Returns
    -------
    merged : pd.DataFrame
        Stored rows, changed ones replaced, then new rows. Index = row number.
    added_rows : int
        Number of rows changed, added or deleted.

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
    stored_keys = _keys(stored, key)
    gone = pd.Series(False, index=stored.index)
    if complete_per is not None:
        gone = stored[complete_per].isin(fresh[complete_per]) & ~stored_keys.isin(_keys(fresh, key))
    kept = stored.loc[~stored_keys.isin(changed) & ~gone]
    merged = pd.concat([kept, taken], ignore_index=True)

    return merged, len(taken) + int(gone.sum())

# %%
# Files

# Partition of each row of a partitioned table
def _partitions(table, timestamps):
    """
    Partition of each timestamp: its year, or its UTC date for a table by day.

    Parameters
    ----------
    table : str
        Gold table name with a partition.
    timestamps : pd.Series
        UTC timestamp per row, or a date per row for a table by year.

    Returns
    -------
    partitions : pd.Series
        Year (int) or date per row.

    Examples
    --------
    >>> ts = pd.Series(pd.to_datetime(["2026-12-24 14:30", "2026-12-24 23:59"], utc=True))
    >>> _partitions("daily_bar", ts).tolist(), _partitions("intraday_bar", ts).nunique()
    ([2026, 2026], 1)
    """

    if TABLES[table]["partition"] == "day":
        return timestamps.dt.tz_convert("UTC").dt.date

    return pd.to_datetime(timestamps).dt.year

# Partition of one gold file, from its folder name
def _file_partition(path):
    """
    Partition of a gold file of a partitioned table, from its folder name.

    Parameters
    ----------
    path : Path
        Parquet file under year={YYYY}/ or date={YYYY-MM-DD}/.

    Returns
    -------
    partition : int or datetime.date
        Year or day.

    Examples
    --------
    >>> from pathlib import Path
    >>> _file_partition(Path("gold/daily_bar/year=2026/daily_bar.parquet"))
    2026
    >>> _file_partition(Path("gold/intraday_bar/date=2026-12-24/intraday_bar.parquet"))
    datetime.date(2026, 12, 24)
    """

    name = path.parent.name
    if name.startswith(PARTITION_FOLDERS["day"]):
        return date.fromisoformat(name.removeprefix(PARTITION_FOLDERS["day"]))

    return int(name.removeprefix(PARTITION_FOLDERS["year"]))

# Gold Parquet files of one table
def _table_files(table):
    """
    Existing Parquet files of a gold table, oldest partition first.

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
    partition = TABLES[table]["partition"]
    pattern = f"{PARTITION_FOLDERS[partition]}*/*.parquet" if partition else "*.parquet"

    return storage.list_files(folder, pattern)

# Gold rows with the version of each file
def _read_versions(table, partitions=None):
    """
    Rows of a gold table, the files read and their S3 versions.

    Parameters
    ----------
    table : str
        Gold table name.
    partitions : iterable of int or datetime.date
        Year or day partitions to read. All if None.

    Returns
    -------
    rows : pd.DataFrame
        Stored rows; empty without columns if nothing is stored.
    files : list of Path
        Files read.
    versions : list of str or None
        S3 version per file. None for a local file.
    """

    files = _table_files(table)
    if partitions is not None:
        wanted = set(partitions)
        files = [f for f in files if _file_partition(f) in wanted]
    if not files:
        return pd.DataFrame(), [], []
    contents = storage.read_many(files)
    rows = pd.concat([pd.read_parquet(io.BytesIO(body)) for body, _ in contents], ignore_index=True)

    return rows, files, [version for _, version in contents]

# Whole gold table read
def read_table(table, partitions=None):
    """
    All rows of a gold table, or of some year or day partitions of it.

    Parameters
    ----------
    table : str
        Gold table name.
    partitions : iterable of int or datetime.date
        Year or day partitions to read. All if None.

    Returns
    -------
    rows : pd.DataFrame
        Stored rows; empty without columns if nothing is stored.
    files : list of Path
        Files read.
    """

    rows, files, _ = _read_versions(table, partitions)

    return rows, files

# Files read, as a run record lists them
def _gold_inputs(files, versions):
    """
    gold_inputs entries of some gold files.

    Parameters
    ----------
    files : list of Path
        Files read.
    versions : list of str or None
        S3 version per file. None for a local file.

    Returns
    -------
    gold_inputs : list of dict
        {"key": path relative to data/, "version_id": S3 version} per file.
    """

    return [{"key": f.relative_to(DATA_DIR).as_posix(), "version_id": v} for f, v in zip(files, versions)]

# Instrument table with the file it came from
def read_instruments():
    """
    The gold instrument table. It keeps no old values, so only the S3 version
    in gold_inputs tells later which multipliers and dates a run used.

    Parameters
    ----------
    None

    Returns
    -------
    instruments : pd.DataFrame
        Columns as oxs.etl.transform.market.ibkr.instruments.INSTRUMENT_COLUMNS; empty
        without columns if nothing is stored.
    gold_inputs : list of dict
        Files read, as in read_daily_bars.
    """

    instruments, files, versions = _read_versions("instrument")

    return instruments, _gold_inputs(files, versions)

# Bronze files a gold table was built from
def loaded_sources(table):
    """
    Bronze files listed in the CleanRecords of a gold table: every file
    loaded into it.

    Parameters
    ----------
    table : str
        Gold table name.

    Returns
    -------
    sources : set of str
        Bronze file paths relative to data/. Empty if nothing is stored.
    """

    records = storage.read_many(f.with_suffix(".json") for f in _table_files(table))

    return {s for body, _ in records if body is not None for s in json.loads(body)["sources"]}

# CleanRecord write
def _write_record(path, sources, rows=None):
    """
    Write the CleanRecord .json next to a gold file, unless it would not
    change. Its sources add to those already recorded, so a load that changed
    no row is recorded too.

    Parameters
    ----------
    path : Path
        Parquet file.
    sources : list of Path
        Bronze files used in this write.
    rows : pd.DataFrame or None
        Rows of the file, for the date range. None to keep the recorded one;
        nothing is written then if the file has no record yet.
    """

    record_path = path.with_suffix(".json")
    stored, _ = storage.read(record_path)
    old = json.loads(stored) if stored is not None else None
    if old is None and rows is None:
        return
    used = sorted(set(old["sources"] if old else []) | {p.relative_to(DATA_DIR).as_posix() for p in sources})
    if rows is None:
        record = {**old, "sources": used}
    else:
        date_column = next((c for c in ("timestamp", "session", "valid_from") if c in rows), None)
        dates = pd.to_datetime(rows[date_column].dropna(), utc=True) if date_column else pd.Series()
        record = {"start": f"{dates.min():%Y-%m-%d}" if len(dates) else None,
                  "end": f"{dates.max():%Y-%m-%d}" if len(dates) else None,
                  "sources": used}
    if record != old:
        storage.save(record_path, json.dumps(record, indent=2), "oxs.etl.gold")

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

    rows = rows.sort_values(sort_by, ignore_index=True)
    storage.save(path, rows.to_parquet(index=False), "oxs.etl.gold")
    _write_record(path, sources, rows)

# Gold table update
def update_table(table, fresh, sources, stored=None):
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
        Bronze files `fresh` was built from; recorded even if no row
        changed, so loaded_sources lists them.
    stored : pd.DataFrame or None
        Rows already read with read_table: the whole table, or for a
        partitioned table every partition of `fresh`. Read here if None.

    Returns
    -------
    added_rows : int
        Number of rows added, changed or deleted.
    """

    spec = TABLES[table]
    key = spec["key"]
    sort_by = key + (["known_from"] if spec["versioned"] else [])

    # No rows: only the sources are recorded, in the newest file's record
    if fresh.empty:
        files = _table_files(table)
        if sources and files:
            _write_record(files[-1], sources)
        return 0

    # Unpartitioned: one file
    if not spec["partition"]:
        stored = read_table(table)[0] if stored is None else stored
        merged, added = merge_overwrite(stored, fresh, key, spec.get("complete_per"))
        if added:
            _write_file(merged, gold_path(table), sources, sort_by)
        elif len(stored):
            _write_record(gold_path(table), sources)
        return added

    # By year or day of the time column: only the partitions of the new rows are read (one listing) and rewritten
    time_column = spec.get("time", "timestamp")
    parts = _partitions(table, fresh[time_column])
    if stored is None:
        stored, _ = read_table(table, parts.unique())
    stored_parts = _partitions(table, stored[time_column]) if len(stored) else pd.Series(dtype=object)
    total = 0
    for part in sorted(parts.unique()):
        rows = stored.loc[stored_parts == part].reset_index(drop=True) if len(stored) else pd.DataFrame()
        merged, added = merge_versions(rows, fresh.loc[parts == part], key)
        if added:
            _write_file(merged, gold_path(table, part), sources, sort_by)
        elif len(rows):
            _write_record(gold_path(table, part), sources)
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
        Files read: {"key": path relative to data/, "version_id": S3
        version, None for a local file}.
    """

    rows, files, versions = _read_versions("daily_bar", range(start.year, end.year + 1))
    inputs = _gold_inputs(files, versions)
    if rows.empty:
        return rows, inputs

    # Rows of the instruments and dates asked for, then the version known at as_of
    dates = rows["timestamp"].dt.date
    rows = rows.loc[rows["instrument_id"].isin(instrument_ids) & (dates >= start) & (dates <= end)]
    bars = as_of_rows(rows, as_of)

    return bars.sort_values(["instrument_id", "timestamp"], ignore_index=True), inputs

# Intraday bars of some instruments as of a time
def read_intraday_bars(instrument_ids, bar_minutes, start, end, as_of=None):
    """
    IntradayBar rows of some instruments and one bar length whose bar ends
    between two times, as known at `as_of`. Only the day partitions from
    start to end are read.

    Parameters
    ----------
    instrument_ids : list of str
        Instruments to read.
    bar_minutes : int
        Bar length in minutes.
    start, end : pd.Timestamp
        First and last bar end time (UTC), inclusive.
    as_of : pd.Timestamp
        UTC time of the read (data_as_of). Current versions if None.

    Returns
    -------
    bars : pd.DataFrame
        IntradayBar rows. Index = row number, Columns = instrument_id,
        bar_minutes, timestamp, provider, open, high, low, close, volume.
    gold_inputs : list of dict
        Files read, as in read_daily_bars.
    """

    start, end = pd.Timestamp(start).tz_convert("UTC"), pd.Timestamp(end).tz_convert("UTC")
    days = [d.date() for d in pd.date_range(start.normalize(), end.normalize(), freq="D")]
    rows, files, versions = _read_versions("intraday_bar", days)
    inputs = _gold_inputs(files, versions)
    if rows.empty:
        return rows, inputs

    # Rows of the instruments, bar length and times asked for, then the version known at as_of
    rows = rows.loc[rows["instrument_id"].isin(instrument_ids) & (rows["bar_minutes"] == bar_minutes)
                    & (rows["timestamp"] >= start) & (rows["timestamp"] <= end)]
    bars = as_of_rows(rows, as_of)

    return bars.sort_values(["instrument_id", "timestamp"], ignore_index=True), inputs
