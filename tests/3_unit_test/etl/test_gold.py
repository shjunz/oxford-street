"""
test_gold.py - Unit tests of oxs.etl.gold: write lock, merges, table files and
point-in-time reads.
"""

# %%
# Imports
import json
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from oxs.etl import gold
from oxs.etl.gold import (as_of_rows, gold_lock, merge_overwrite, merge_versions, read_daily_bars,
                          read_instruments, read_intraday_bars, read_table, update_table)

# %%
# Constants

# Download times of two versions
T0 = pd.Timestamp("2026-01-02 12:00", tz="UTC")
T1 = pd.Timestamp("2026-01-05 12:00", tz="UTC")

# %%
# Helpers

# DailyBar rows of one download
def _bars(rows, known_from):
    """
    DailyBar rows with only the columns the tests need.

    Parameters
    ----------
    rows : list of tuple
        (instrument_id, session date "YYYY-MM-DD", close) per row.
    known_from : pd.Timestamp
        Download time of every row.

    Returns
    -------
    bars : pd.DataFrame
        Index = row number, Columns = instrument_id, timestamp, close,
        known_from.
    """

    frame = pd.DataFrame(rows, columns=["instrument_id", "day", "close"])
    frame["timestamp"] = pd.to_datetime(frame.pop("day")).dt.tz_localize("UTC") + pd.Timedelta(hours=22)

    return frame[["instrument_id", "timestamp", "close"]].assign(known_from=known_from)

# %%
# Write Lock

def test_lock_is_removed_after_an_error(data_dir):
    """
    The lock file goes away even when the body raises.
    """

    with pytest.raises(RuntimeError, match="boom"):
        with gold_lock("test", wait_seconds=0):
            assert gold.GOLD_LOCK.exists()
            raise RuntimeError("boom")
    assert not gold.GOLD_LOCK.exists()

def test_lock_held_by_someone_else_times_out(data_dir):
    """
    A live lock of another writer makes a writer give up after wait_seconds.
    """

    gold.GOLD_LOCK.parent.mkdir(parents=True)
    expires = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(timespec="seconds")
    gold.GOLD_LOCK.write_text(json.dumps({"owner": "other:1", "expires": expires}))
    with pytest.raises(TimeoutError, match="other:1"):
        with gold_lock("test", wait_seconds=0):
            pass
    assert json.loads(gold.GOLD_LOCK.read_text())["owner"] == "other:1"

def test_expired_lock_is_taken_over(data_dir):
    """
    A lock past its expiry time is replaced by the new writer's lock.
    """

    gold.GOLD_LOCK.parent.mkdir(parents=True)
    gold.GOLD_LOCK.write_text(json.dumps({"owner": "crashed:1", "expires": "2020-01-01T00:00:00+00:00"}))
    with gold_lock("test", wait_seconds=0):
        assert json.loads(gold.GOLD_LOCK.read_text())["owner"] == "test"
    assert not gold.GOLD_LOCK.exists()

def test_unreadable_lock_counts_as_held(data_dir, monkeypatch):
    """
    A lock file being written (not yet JSON) is waited for, not taken over.
    """

    monkeypatch.setattr(gold, "LOCK_POLL_SECONDS", 0.0)
    gold.GOLD_LOCK.parent.mkdir(parents=True)
    gold.GOLD_LOCK.write_text("{")
    with pytest.raises(TimeoutError, match="unknown"):
        with gold_lock("test", wait_seconds=0.05):
            pass

# %%
# Versioned Merge

def test_merge_versions_unchanged_rows_add_nothing():
    """
    Merging the stored rows again adds no version and closes none.
    """

    stored, _ = merge_versions(pd.DataFrame(), _bars([("1", "2026-01-02", 1.0)], T0), ["instrument_id", "timestamp"])
    merged, added = merge_versions(stored, _bars([("1", "2026-01-02", 1.0)], T1), ["instrument_id", "timestamp"])
    assert added == 0 and len(merged) == 1 and merged["known_to"].isna().all()

def test_merge_versions_last_repeated_key_wins():
    """
    A key repeated in the new rows keeps its last row.
    """

    fresh = _bars([("1", "2026-01-02", 1.0), ("1", "2026-01-02", 2.0)], T0)
    merged, added = merge_versions(pd.DataFrame(), fresh, ["instrument_id", "timestamp"])
    assert added == 1 and merged["close"].tolist() == [2.0]

def test_merge_versions_missing_values_are_equal():
    """
    Two missing values do not count as a change.
    """

    key = ["instrument_id", "timestamp"]
    stored, _ = merge_versions(pd.DataFrame(), _bars([("1", "2026-01-02", np.nan)], T0), key)
    merged, added = merge_versions(stored, _bars([("1", "2026-01-02", np.nan)], T1), key)
    assert added == 0 and len(merged) == 1

def test_merge_versions_change_closes_old_version():
    """
    A changed value closes the current version at the new known_from and
    adds the new version; an older closed version is left as it was.
    """

    key = ["instrument_id", "timestamp"]
    stored, _ = merge_versions(pd.DataFrame(), _bars([("1", "2026-01-02", 1.0)], T0), key)
    stored, _ = merge_versions(stored, _bars([("1", "2026-01-02", 1.5)], T1), key)
    t2 = T1 + pd.Timedelta(days=1)
    merged, added = merge_versions(stored, _bars([("1", "2026-01-02", 2.0)], t2), key)
    assert added == 1
    assert merged["close"].tolist() == [1.0, 1.5, 2.0]
    assert merged["known_to"].tolist()[:2] == [T1, t2] and pd.isna(merged["known_to"].iloc[2])

def test_merge_versions_several_downloads_at_once():
    """
    Several versions of a key in one merge give the same table as merging
    them one by one; a value that did not change adds no version.
    """

    key, t2, t3 = ["instrument_id", "timestamp"], T1 + pd.Timedelta(days=1), T1 + pd.Timedelta(days=2)
    downloads = [_bars([("1", "2026-01-02", c), ("2", "2026-01-02", 5.0)], t)
                 for c, t in ((1.0, T0), (2.0, T1), (2.0, t2), (1.0, t3))]
    one_by_one = pd.DataFrame()
    for fresh in downloads:
        one_by_one, _ = merge_versions(one_by_one, fresh, key)
    at_once, added = merge_versions(pd.DataFrame(), pd.concat(downloads, ignore_index=True), key)
    assert added == 4
    order = [*key, "known_from"]
    pd.testing.assert_frame_equal(at_once.sort_values(order, ignore_index=True),
                                  one_by_one.sort_values(order, ignore_index=True))

def test_merge_versions_older_download_is_ignored():
    """
    A download older than the stored current version changes nothing, so
    known_to is never before known_from; its new keys are still added.
    """

    key = ["instrument_id", "timestamp"]
    stored, _ = merge_versions(pd.DataFrame(), _bars([("1", "2026-01-02", 2.0)], T1), key)
    merged, added = merge_versions(stored, _bars([("1", "2026-01-02", 1.0), ("2", "2026-01-02", 3.0)], T0), key)
    assert added == 1 and merged["close"].tolist() == [2.0, 3.0] and merged["known_to"].isna().all()

# %%
# Overwriting Merge

def test_merge_overwrite_deletes_rows_whose_key_changed():
    """
    With complete_per, a row whose key changed is replaced; rows of an
    instrument not in the new rows stay.
    """

    stored = pd.DataFrame({"valid_from": [1, 5], "instrument_id": ["1", "2"], "known_from": [T0, T0]})
    fresh = pd.DataFrame({"valid_from": [2], "instrument_id": ["1"], "known_from": [T1]})
    merged, changed = merge_overwrite(stored, fresh, ["valid_from"], "instrument_id")
    assert changed == 2
    assert sorted(zip(merged["instrument_id"], merged["valid_from"])) == [("1", 2), ("2", 5)]

def test_merge_overwrite_replaces_changed_and_appends_new():
    """
    A changed row replaces the stored one; a new key is added; an unchanged
    row keeps its stored known_from.
    """

    stored = pd.DataFrame({"instrument_id": ["1", "2"], "name": ["A", "B"], "known_from": [T0, T0]})
    fresh = pd.DataFrame({"instrument_id": ["1", "2", "3"], "name": ["A", "B2", "C"], "known_from": [T1] * 3})
    merged, added = merge_overwrite(stored, fresh, ["instrument_id"])
    assert added == 2
    assert merged.set_index("instrument_id")["name"].to_dict() == {"1": "A", "2": "B2", "3": "C"}
    assert merged.set_index("instrument_id").loc["1", "known_from"] == T0

# %%
# Point-in-time Rows

def test_as_of_rows_excludes_version_at_its_known_to():
    """
    A version is valid up to, not including, its known_to; before the first
    known_from nothing is known.
    """

    rows = pd.DataFrame({"id": ["a", "a"], "close": [1.0, 2.0], "known_from": [T0, T1], "known_to": [T1, pd.NaT]})
    assert as_of_rows(rows, T1)["close"].tolist() == [2.0]
    assert as_of_rows(rows, T1 - pd.Timedelta(seconds=1))["close"].tolist() == [1.0]
    assert as_of_rows(rows, T0 - pd.Timedelta(seconds=1)).empty
    assert "known_from" not in as_of_rows(rows, None).columns

# %%
# Table Files

def test_update_table_empty_rows_write_nothing(data_dir):
    """
    No new rows: nothing is written.
    """

    assert update_table("daily_bar", pd.DataFrame(), []) == 0
    assert not (data_dir / "gold").exists()

def test_update_table_partitions_daily_bars_by_year(data_dir):
    """
    daily_bar rows go to one file per year, each with a CleanRecord of its
    date range and the bronze files used.
    """

    source = data_dir / "providers" / "ibkr" / "bronze" / "TRADES" / "20260105_conId=1.csv"
    fresh = _bars([("1", "2025-12-31", 1.0), ("1", "2026-01-02", 2.0), ("1", "2026-01-05", 3.0)], T0)
    assert update_table("daily_bar", fresh, [source]) == 3
    files = sorted(p.relative_to(data_dir).as_posix() for p in (data_dir / "gold").rglob("*.parquet"))
    assert files == ["gold/daily_bar/year=2025/daily_bar.parquet", "gold/daily_bar/year=2026/daily_bar.parquet"]
    record = json.loads((data_dir / "gold/daily_bar/year=2026/daily_bar.json").read_text())
    assert record == {"start": "2026-01-02", "end": "2026-01-05",
                      "sources": ["providers/ibkr/bronze/TRADES/20260105_conId=1.csv"]}

# IntradayBar rows of one download
def _intraday(rows, known_from, minutes=30):
    """
    IntradayBar rows with only the columns the tests need.

    Parameters
    ----------
    rows : list of tuple
        (instrument_id, bar end "YYYY-MM-DD HH:MM" UTC, close) per row.
    known_from : pd.Timestamp
        Download time of every row.
    minutes : int
        Bar length of every row.
    """

    return pd.DataFrame({"instrument_id": [r[0] for r in rows], "bar_minutes": minutes,
                         "timestamp": pd.to_datetime([r[1] for r in rows], utc=True),
                         "close": [r[2] for r in rows], "known_from": known_from})

def test_update_table_partitions_intraday_bars_by_utc_day(data_dir):
    """
    intraday_bar rows go to one file per UTC date of the bar end, so a later
    update of one day rewrites only that day's file.
    """

    source = data_dir / "providers" / "ibkr" / "bronze" / "CONTFUT_INTRADAY" / "a.csv"
    fresh = _intraday([("C", "2026-12-23 21:00", 1.0), ("C", "2026-12-24 00:00", 2.0),
                       ("C", "2026-12-24 15:00", 3.0)], T0)
    assert update_table("intraday_bar", fresh, [source]) == 3
    files = sorted(p.relative_to(data_dir).as_posix() for p in (data_dir / "gold").rglob("*.parquet"))
    assert files == ["gold/intraday_bar/date=2026-12-23/intraday_bar.parquet",
                     "gold/intraday_bar/date=2026-12-24/intraday_bar.parquet"]
    first_day = data_dir / "gold/intraday_bar/date=2026-12-23/intraday_bar.parquet"
    before = first_day.stat().st_mtime_ns
    later = _intraday([("C", "2026-12-24 15:30", 4.0)], T1)
    assert update_table("intraday_bar", later, [source]) == 1
    assert first_day.stat().st_mtime_ns == before
    assert len(read_table("intraday_bar", [date(2026, 12, 24)])[0]) == 3

def test_read_intraday_bars_filters_bar_length_time_and_version(data_dir):
    """
    Only the asked bar length and bar ends from start to end come back, as
    known at as_of; the day partitions outside the range are not read.
    """

    source = data_dir / "providers" / "a.csv"
    update_table("intraday_bar", _intraday([("C", "2026-12-22 15:00", 1.0), ("C", "2026-12-24 15:00", 2.0),
                                            ("C", "2026-12-24 15:30", 3.0), ("D", "2026-12-24 15:00", 9.0)], T0),
                 [source])
    update_table("intraday_bar", _intraday([("C", "2026-12-24 15:00", 5.0)], T0, minutes=60), [source])
    update_table("intraday_bar", _intraday([("C", "2026-12-24 15:30", 3.5)], T1), [source])
    start, end = pd.Timestamp("2026-12-24 14:00", tz="UTC"), pd.Timestamp("2026-12-24 15:30", tz="UTC")
    bars, inputs = read_intraday_bars(["C"], 30, start, end, as_of=T0)
    assert bars["close"].tolist() == [2.0, 3.0] and set(bars["bar_minutes"]) == {30}
    assert [i["key"] for i in inputs] == ["gold/intraday_bar/date=2026-12-24/intraday_bar.parquet"]
    assert read_intraday_bars(["C"], 30, start, end)[0]["close"].tolist() == [2.0, 3.5]

def test_update_table_unchanged_rows_leave_files_alone(data_dir):
    """
    Writing the same rows again adds nothing and does not rewrite the file;
    its CleanRecord still lists the new bronze file, as loaded.
    """

    first = data_dir / "providers" / "a.csv"
    fresh = _bars([("1", "2026-01-02", 2.0)], T0)
    update_table("daily_bar", fresh, [first])
    path = data_dir / "gold/daily_bar/year=2026/daily_bar.parquet"
    before = path.stat().st_mtime_ns
    assert update_table("daily_bar", fresh.assign(known_from=T1), [data_dir / "providers" / "b.csv"]) == 0
    assert path.stat().st_mtime_ns == before
    assert json.loads(path.with_suffix(".json").read_text())["sources"] == ["providers/a.csv", "providers/b.csv"]

def test_update_table_sources_accumulate(data_dir):
    """
    A later write that changes rows adds its bronze files to those already recorded.
    """

    update_table("daily_bar", _bars([("1", "2026-01-02", 2.0)], T0), [data_dir / "providers" / "a.csv"])
    update_table("daily_bar", _bars([("1", "2026-01-02", 2.5)], T1), [data_dir / "providers" / "b.csv"])
    record = json.loads((data_dir / "gold/daily_bar/year=2026/daily_bar.json").read_text())
    assert record["sources"] == ["providers/a.csv", "providers/b.csv"]

def test_update_table_unpartitioned_overwrites(data_dir):
    """
    The instrument table is one file whose rows are overwritten, no versions.
    """

    row = {"instrument_id": "1", "local_symbol": "MESZ6", "multiplier": 5.0}
    update_table("instrument", pd.DataFrame([row]), [])
    update_table("instrument", pd.DataFrame([{**row, "multiplier": 50.0}]), [])
    rows, files = read_table("instrument")
    assert [f.name for f in files] == ["instrument.parquet"]
    assert rows["multiplier"].tolist() == [50.0] and "known_to" not in rows

def test_read_instruments_lists_its_file(data_dir):
    """
    read_instruments returns the table and its file as gold_inputs; nothing
    is listed without gold.
    """

    assert read_instruments()[1] == []
    update_table("instrument", pd.DataFrame([{"instrument_id": "1", "multiplier": 5.0}]), [])
    rows, inputs = read_instruments()
    assert rows["multiplier"].tolist() == [5.0]
    assert inputs == [{"key": "gold/instrument/instrument.parquet", "version_id": None}]

def test_read_table_years_and_empty(data_dir):
    """
    read_table reads only the year partitions asked for; a missing table is empty.
    """

    assert read_table("daily_bar")[0].empty
    update_table("daily_bar", _bars([("1", "2025-12-31", 1.0), ("1", "2026-01-02", 2.0)], T0), [])
    rows, files = read_table("daily_bar", [2025])
    assert len(files) == 1 and rows["close"].tolist() == [1.0]

# %%
# Daily Bar Read

def test_read_daily_bars_filters_and_reads_as_of(data_dir):
    """
    read_daily_bars returns the instruments and dates asked for, as known at
    as_of, sorted, with the files read as gold_inputs.
    """

    key = ["instrument_id", "timestamp"]
    rows = [("2", "2026-01-05", 20.0), ("1", "2026-01-05", 3.0), ("1", "2026-01-02", 2.0),
            ("1", "2025-12-31", 1.0), ("9", "2026-01-05", 9.0)]
    update_table("daily_bar", _bars(rows, T0), [])
    update_table("daily_bar", _bars([("1", "2026-01-05", 3.3)], T1), [])
    assert key == gold.TABLES["daily_bar"]["key"]

    bars, inputs = read_daily_bars(["1", "2"], date(2026, 1, 1), date(2026, 1, 5), as_of=T0)
    assert list(zip(bars["instrument_id"], bars["close"])) == [("1", 2.0), ("1", 3.0), ("2", 20.0)]
    assert inputs == [{"key": "gold/daily_bar/year=2026/daily_bar.parquet", "version_id": None}]

    bars, _ = read_daily_bars(["1"], date(2026, 1, 5), date(2026, 1, 5))
    assert bars["close"].tolist() == [3.3]

def test_read_daily_bars_without_gold(data_dir):
    """
    An empty gold gives no rows and no inputs.
    """

    bars, inputs = read_daily_bars(["1"], date(2026, 1, 1), date(2026, 1, 5))
    assert bars.empty and inputs == []
