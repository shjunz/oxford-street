"""
test_copy_local.py - Unit tests of oxs.etl.copy_local: which files of a
bucket are copied to the local data folder.
"""

# %%
# Imports
import pytest

from oxs.etl import copy_local, paths
from oxs.runtime import storage

# %%
# Helpers

# Put files in the bucket only
def _put(s3, *files):
    """
    Write each path's own key as its content into the bucket, as another process would.
    """

    for path in files:
        key = storage.storage_key(path)
        storage.S3Store(s3.bucket).put(key, key.encode(), "test")

# %%
# Copy

def test_gold_years(s3):
    """
    Only the years asked for are copied, for a table by year and one by day.
    """

    daily = [paths.GOLD_DIR / "daily_bar" / f"year={y}" / "daily_bar.parquet" for y in (2025, 2026)]
    intraday = [paths.GOLD_DIR / "intraday_bar" / f"date={d}" / "intraday_bar.parquet"
                for d in ("2025-12-31", "2026-01-02")]
    _put(s3, *daily, *intraday)
    assert copy_local.main(["gold", "daily_bar", "--years", "2026"]) == 0
    assert copy_local.main(["gold", "intraday_bar", "--years", "2026"]) == 0
    assert [p.exists() for p in daily + intraday] == [False, True, False, True]
    assert daily[1].read_text() == "gold/daily_bar/year=2026/daily_bar.parquet"

def test_one_file_table(s3):
    """
    A table without partitions is copied whole and takes no years.
    """

    path = paths.GOLD_DIR / "roll_schedule" / "roll_schedule.parquet"
    _put(s3, path)
    assert copy_local.main(["gold", "roll_schedule"]) == 0 and path.exists()
    with pytest.raises(SystemExit, match="2"):
        copy_local.main(["gold", "roll_schedule", "--years", "2026"])

def test_bronze_since(s3):
    """
    Bronze downloads before --since are left out.
    """

    folder = paths.PROVIDERS_DIR / "ibkr" / "bronze" / "CONTFUT"
    old, new = folder / "20261211_symbol=MES.csv", folder / "20261214_symbol=MES.csv"
    _put(s3, old, new)
    assert copy_local.main(["bronze", "ibkr", "CONTFUT", "--since", "2026-12-14"]) == 0
    assert new.exists() and not old.exists()

def test_nothing_to_copy(s3, capsys):
    """
    A dataset the bucket does not have is reported, with exit code 1.
    """

    assert copy_local.main(["bronze", "ibkr", "NOTHING"]) == 1
    assert "no file in the bucket matches" in capsys.readouterr().out

def test_needs_a_bucket(capsys):
    """
    Without OXS_S3_BUCKET there is nothing to copy from.
    """

    assert copy_local.main(["gold", "instrument"]) == 1
    assert "OXS_S3_BUCKET is not set" in capsys.readouterr().out
