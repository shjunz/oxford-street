'''
paths.py - Directories and file paths of the data layers.

The local data folder <repo>/data/ has the same layout as the S3 bucket, so a
local path relative to it is the S3 key:
    providers/{provider}/bronze/{dataset}/{download_date}_{filters}.csv
    gold/{table}/{table}.parquet, gold/{table}/year={YYYY}/{table}.parquet, or
    gold/{table}/date={YYYY-MM-DD}/{table}.parquet
    feature/{feature_set}/v{version}/year={YYYY}/feature.parquet
    research/news/date={YYYY-MM-DD}/index.jsonl and summary.jsonl
    research/hypothesis/date={YYYY-MM-DD}/{run_id}.json
    research/hypothesis_review/{hypothesis_id}/{reviewed_at}.json
'''

# %%
# Imports
import re
from datetime import date
from pathlib import Path

from oxs.runtime.storage import DATA_DIR

# %%
# Data Directory

# Root of the local data folder: <repo>/data (DATA_DIR, defined in oxs.runtime.storage so that the
# two packages do not import each other)

# Provider folders (bronze), the public gold, the shared features and the research data (news, hypotheses)
PROVIDERS_DIR = DATA_DIR / "providers"
GOLD_DIR = DATA_DIR / "gold"
FEATURE_DIR = DATA_DIR / "feature"
RESEARCH_DIR = DATA_DIR / "research"

# News index and summaries, one folder per download date (AD-62)
NEWS_DIR = RESEARCH_DIR / "news"

# Economic hypotheses, one folder per trading day, and their reviews, one folder per hypothesis
HYPOTHESIS_DIR = RESEARCH_DIR / "hypothesis"
HYPOTHESIS_REVIEW_DIR = RESEARCH_DIR / "hypothesis_review"

# Write lock of the public gold
GOLD_LOCK = GOLD_DIR / "_meta" / "lock"

# Provider folders in the code: extraction/{market,news}/{provider}/, each with its metadata/
EXTRACTION_DIR = Path(__file__).parent / "extraction"

# %%
# Provider Metadata

# Metadata folder of one provider's code
def provider_metadata_dir(provider):
    """
    The metadata/ folder of one data provider's extraction code (field map,
    datasets, codes, provider.yaml), copied to S3 at the end of its data
    update.

    Parameters
    ----------
    provider : str
        Data provider, any case, e.g. "ibkr".

    Returns
    -------
    folder : Path
        src/oxs/etl/extraction/{kind}/{provider}/metadata, kind market or news.

    Examples
    --------
    >>> provider_metadata_dir("IBKR").relative_to(EXTRACTION_DIR).as_posix()
    'market/ibkr/metadata'
    """

    name = provider.lower()

    return next(EXTRACTION_DIR.glob(f"*/{name}"), EXTRACTION_DIR / name) / "metadata"

# %%
# Bronze Path

# File-name text of a filter: a range as start-end, a list joined by commas,
# dates as YYYYMMDD
def _filter_token(value):
    """
    File-name text of one filter: a {"gte", "lte"} range as start-end (either
    side may be empty), other operators as {op}{value} joined by commas, a list
    sorted and joined by commas, and a single value with dates as YYYYMMDD and
    path separators and whitespace replaced by "-".

    Parameters
    ----------
    value : dict, list, tuple, datetime.date, str or scalar
        Filter value of one column.

    Returns
    -------
    token : str
        File-name text of `value`.

    Examples
    --------
    >>> _filter_token({"gte": "2024-01-01", "lte": date(2024, 12, 31)})
    '20240101-20241231'
    >>> _filter_token({"gte": "2024-01-01"}), _filter_token(["NQ", "ES"])
    ('20240101-', 'ES,NQ')
    >>> _filter_token("OSE.JPN/X")
    'OSE.JPN-X'
    """

    # Range or other operators: each value as a single value
    if isinstance(value, dict):
        if set(value) <= {"gte", "lte"}:
            return f"{_filter_token(value.get('gte', ''))}-{_filter_token(value.get('lte', ''))}"
        return ",".join(f"{op}{_filter_token(v)}" for op, v in sorted(value.items()))

    # List: each value as a single value, sorted
    if isinstance(value, (list, tuple)):
        return ",".join(sorted(_filter_token(v) for v in value))

    # Single value: dates as YYYYMMDD, no path separators or whitespace
    if isinstance(value, date):
        return f"{value:%Y%m%d}"
    text = str(value)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return text.replace("-", "")
    return re.sub(r"[/\\\s]+", "-", text)

# Bronze file path
def bronze_path(provider, dataset, download_date, filters, suffix=".csv"):
    """
    Raw data file of one download, at
    providers/{provider}/bronze/{dataset}/{download_date}_{filters}{suffix}, so
    a dataset's files sort by download date.

    Filters are written as column=value joined by _, sorted by column, with
    dates as YYYYMMDD, a range as start-end (either side may be empty) and a
    list joined by commas. A download without filters is named ALL.

    Parameters
    ----------
    provider : str
        Data provider, lower case.
    dataset : str
        Dataset name of `provider`.
    download_date : datetime.date
        Download date.
    filters : dict
        Row filters of the download. Empty for the whole dataset.
    suffix : str
        File extension of the downloaded file.

    Returns
    -------
    path : Path
        Path of the raw data file.

    Examples
    --------
    >>> bronze_path("ibkr", "TRADES", date(2026, 12, 11),
    ...             {"conId": 515416632, "date": {"gte": "2025-12-15"}}).relative_to(DATA_DIR).as_posix()
    'providers/ibkr/bronze/TRADES/20261211_conId=515416632_date=20251215-.csv'
    >>> bronze_path("ibkr", "CONTRACT_DETAILS", date(2026, 12, 11), {}).name
    '20261211_ALL.csv'
    """

    # Name the file by its filters under providers/{provider}/bronze/{dataset}/
    tokens = [f"{col}={_filter_token(filters[col])}" for col in sorted(filters)]
    name = f"{download_date:%Y%m%d}_{'_'.join(tokens) or 'ALL'}{suffix}"
    path = PROVIDERS_DIR / provider.lower() / "bronze" / dataset / name

    return path

# %%
# Gold file path
def gold_path(table, partition=None):
    """
    Public gold file of one table: gold/{table}/year={year}/{table}.parquet for
    a table partitioned by year, gold/{table}/date={YYYY-MM-DD}/{table}.parquet
    for one partitioned by day, gold/{table}/{table}.parquet otherwise.

    Parameters
    ----------
    table : str
        Gold table name, e.g. 'daily_bar'.
    partition : int, datetime.date or None
        Year (int) or day (date) partition. None for an unpartitioned table.

    Returns
    -------
    path : Path
        Path of the gold Parquet file.

    Examples
    --------
    >>> gold_path("daily_bar", 2026).relative_to(DATA_DIR).as_posix()
    'gold/daily_bar/year=2026/daily_bar.parquet'
    >>> gold_path("intraday_bar", date(2026, 12, 24)).relative_to(DATA_DIR).as_posix()
    'gold/intraday_bar/date=2026-12-24/intraday_bar.parquet'
    >>> gold_path("instrument").relative_to(DATA_DIR).as_posix()
    'gold/instrument/instrument.parquet'
    """

    # Year and day partitions get their own folder
    if partition is None:
        folder = GOLD_DIR / table
    elif isinstance(partition, date):
        folder = GOLD_DIR / table / f"date={partition:%Y-%m-%d}"
    else:
        folder = GOLD_DIR / table / f"year={partition}"
    path = folder / f"{table}.parquet"

    return path

# %%
# Feature file path
def feature_path(feature_set, version, year):
    """
    File of one year of a shared feature set:
    feature/{feature_set}/v{version}/year={year}/feature.parquet.

    Parameters
    ----------
    feature_set : str
        Feature set name.
    version : int
        Version of the set's definition.
    year : int
        Year partition.

    Returns
    -------
    path : Path
        Path of the feature Parquet file.

    Examples
    --------
    >>> feature_path("price_basic", 1, 2026).relative_to(DATA_DIR).as_posix()
    'feature/price_basic/v1/year=2026/feature.parquet'
    """

    path = FEATURE_DIR / feature_set / f"v{version}" / f"year={year}" / "feature.parquet"

    return path

# %%
# News Path

# News index of one download date
def news_index_path(download_date):
    """
    News index of the articles downloaded on one date (Chicago time):
    research/news/date={YYYY-MM-DD}/index.jsonl.

    Parameters
    ----------
    download_date : datetime.date
        Download date.

    Returns
    -------
    path : Path
        Path of the JSON Lines file.

    Examples
    --------
    >>> news_index_path(date(2026, 12, 28)).relative_to(DATA_DIR).as_posix()
    'research/news/date=2026-12-28/index.jsonl'
    """

    return NEWS_DIR / f"date={download_date:%Y-%m-%d}" / "index.jsonl"

# News summaries of one download date
def news_summary_path(download_date):
    """
    News summaries of the articles downloaded on one date (Chicago time):
    research/news/date={YYYY-MM-DD}/summary.jsonl.

    Parameters
    ----------
    download_date : datetime.date
        Download date.

    Returns
    -------
    path : Path
        Path of the JSON Lines file.

    Examples
    --------
    >>> news_summary_path(date(2026, 12, 28)).relative_to(DATA_DIR).as_posix()
    'research/news/date=2026-12-28/summary.jsonl'
    """

    return NEWS_DIR / f"date={download_date:%Y-%m-%d}" / "summary.jsonl"

# %%
# Hypothesis Path

# Economic hypotheses of one run
def hypothesis_path(trading_day, run_id):
    """
    Economic hypotheses one run proposed from one trading day's news:
    research/hypothesis/date={YYYY-MM-DD}/{run_id}.json.

    Parameters
    ----------
    trading_day : datetime.date
        Trading day of the news (Chicago time).
    run_id : str
        Run id, YYYYMMDDTHHMMSSZ.

    Returns
    -------
    path : Path
        Path of the JSON file.

    Examples
    --------
    >>> hypothesis_path(date(2026, 12, 28), "20261228T231500Z").relative_to(DATA_DIR).as_posix()
    'research/hypothesis/date=2026-12-28/20261228T231500Z.json'
    """

    return HYPOTHESIS_DIR / f"date={trading_day:%Y-%m-%d}" / f"{run_id}.json"

# One review of one hypothesis
def hypothesis_review_path(hypothesis_id, reviewed_at):
    """
    One review of one economic hypothesis:
    research/hypothesis_review/{hypothesis_id}/{reviewed_at}.json.

    Parameters
    ----------
    hypothesis_id : str
        Hypothesis id, {trading_day}-{NN}.
    reviewed_at : str
        Review time, UTC, YYYY-MM-DDTHH:MM:SSZ.

    Returns
    -------
    path : Path
        Path of the JSON file.

    Examples
    --------
    >>> hypothesis_review_path("2026-12-28-01", "2026-12-29T09:00:00Z").relative_to(DATA_DIR).as_posix()
    'research/hypothesis_review/2026-12-28-01/2026-12-29T09:00:00Z.json'
    """

    return HYPOTHESIS_REVIEW_DIR / hypothesis_id / f"{reviewed_at}.json"
