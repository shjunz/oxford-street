"""
test_paths.py - Unit tests of oxs.etl.paths: bronze and gold file names.
"""

# %%
# Imports
import tomllib
from datetime import date
from pathlib import Path

import pytest

from oxs.etl import paths
from oxs.etl.paths import _filter_token, bronze_path, gold_path

# %%
# Filter Tokens

# One filter value per case and the file-name text it gives
@pytest.mark.parametrize("value,token", [
    ({"lte": "2024-12-31"}, "-20241231"),
    ({"gte": date(2024, 1, 2), "lte": date(2024, 1, 3)}, "20240102-20240103"),
    ({"gt": 5, "lt": 9}, "gt5,lt9"),
    ([date(2024, 1, 3), "2024-01-02"], "20240102,20240103"),
    (("NQ", "ES", "CL"), "CL,ES,NQ"),
    ("a b\\c/d", "a-b-c-d"),
    (515416632, "515416632"),
    ("2024-1-2", "2024-1-2"),
])
def test_filter_token(value, token):
    """
    Ranges, other operators, lists and single values give stable file-name
    text: dates as YYYYMMDD, lists sorted, no separators or whitespace.
    """

    assert _filter_token(value) == token

# %%
# Bronze Path

def test_bronze_path_sorts_filters_and_lowers_provider(data_dir):
    """
    Filters are written sorted by column, whatever their order in the dict,
    and the provider folder is lower case.
    """

    a = bronze_path("IBKR", "CONTFUT", date(2026, 12, 11), {"symbol": "MES", "exchange": "CME"})
    b = bronze_path("ibkr", "CONTFUT", date(2026, 12, 11), {"exchange": "CME", "symbol": "MES"})
    assert a == b
    assert a.relative_to(data_dir).as_posix() == "providers/ibkr/bronze/CONTFUT/20261211_exchange=CME_symbol=MES.csv"

def test_bronze_path_suffix_and_no_filters(data_dir):
    """
    A download without filters is named ALL, and the suffix is kept.
    """

    path = bronze_path("ibkr", "CONTRACT_DETAILS", date(2026, 1, 5), {}, suffix=".json")
    assert path.name == "20260105_ALL.json"
    assert path.parent == data_dir / "providers" / "ibkr" / "bronze" / "CONTRACT_DETAILS"

def test_bronze_paths_sort_by_download_date(data_dir):
    """
    Files of one dataset sort by download date as plain strings.
    """

    days = [date(2026, 12, 11), date(2025, 1, 2), date(2026, 2, 1)]
    names = [bronze_path("ibkr", "TRADES", d, {"conId": "1"}).name for d in days]
    assert sorted(names) == [bronze_path("ibkr", "TRADES", d, {"conId": "1"}).name for d in sorted(days)]

# %%
# Gold Path

def test_gold_path_follows_gold_dir(data_dir):
    """
    gold_path builds on the module's GOLD_DIR, so the data_dir fixture moves it.
    """

    assert paths.GOLD_DIR == data_dir / "gold"
    assert gold_path("daily_bar", 2024) == data_dir / "gold" / "daily_bar" / "year=2024" / "daily_bar.parquet"
    assert gold_path("instrument") == data_dir / "gold" / "instrument" / "instrument.parquet"
    assert gold_path("intraday_bar", date(2026, 12, 24)) == (data_dir / "gold" / "intraday_bar" / "date=2026-12-24"
                                                             / "intraday_bar.parquet")

# %%
# Package

def test_provider_metadata_is_shipped_with_the_package():
    """
    The package-data patterns of pyproject.toml match every provider metadata
    file, so an installed wheel has them.
    """

    root = Path(__file__).resolve().parents[3]
    config = tomllib.loads((root / "pyproject.toml").read_text())
    folder = root / "src" / "oxs" / "etl"
    shipped = {p for pattern in config["tool"]["setuptools"]["package-data"]["oxs.etl"] for p in folder.glob(pattern)}
    metadata = {p for p in folder.glob("extraction/*/*/metadata/*") if p.suffix in (".csv", ".yaml")}
    assert metadata and metadata <= shipped


def test_every_provider_has_provider_yaml():
    """
    Every provider folder under extraction/ has metadata/provider.yaml, which
    run_task copies to S3 at the end of the provider's task (TK6).
    """

    folder = Path(__file__).resolve().parents[3] / "src" / "oxs" / "etl" / "extraction"
    providers = [p for p in folder.glob("*/*") if p.is_dir() and not p.name.startswith("__")]
    assert {p.name for p in providers} >= {"ibkr", "fed"}
    assert [p.name for p in providers if not (p / "metadata" / "provider.yaml").is_file()] == []
