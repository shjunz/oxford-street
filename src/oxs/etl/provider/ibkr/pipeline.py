'''
pipeline.py - IBKR data update (data_update_ibkr): steps ⑩, ⑪.1-⑪.5 for futures.

    ⑩, ⑪.1 download  contract details, dated contracts' daily bars and continuous
                   futures' daily bars into providers/ibkr/bronze/ (extract.py)
    ⑪.2 instruments   Instrument and InstrumentIdentifier from contract details
                   (instruments.py)
    ⑪.3 standardize   bronze bars to DailyBar rows (clean_bars)
    ⑪.4 public gold   merge into gold/ under the write lock (oxs.etl.gold)
    ⑪.5 features      shared features of every strategy's config.yaml into
                   feature/ (oxs.etl.feature), only in data_update_ibkr

The nightly data update downloads every dataset for the products in all
strategies' universes; a rebalance (steps ⑩-⑪) downloads only contract details
and continuous futures of its own universe.

Run (IB Gateway or TWS logged into the paper account of IBKR_{ACCOUNT}_*):
    python -m oxs.etl.provider.ibkr.pipeline --account STRATEGY_EXAMPLE
    python -m oxs.etl.provider.ibkr.pipeline --account STRATEGY_EXAMPLE --products ES:CME,GC:COMEX --start 2020-01-01
'''

# %%
# Imports
import argparse
import sys
from datetime import date, timedelta

import numpy as np
import pandas as pd
import yaml

from oxs.etl.feature import update_features
from oxs.etl.gold import as_of_rows, gold_lock, read_table, update_table
from oxs.etl.paths import PROVIDERS_DIR
from oxs.etl.provider.ibkr.extract import (PROVIDER, download_contfut_bars, download_contract_bars,
                                           download_contracts, first_download, last_download,
                                           read_bronze)
from oxs.etl.provider.ibkr.instruments import EXCHANGE_CALENDARS, build_instruments, contfut_id, contfut_product
from oxs.etl.unify import STANDARD_FIELDS, map_date_timestamps, rename_fields
from oxs.runtime import storage
from oxs.runtime.task import run_task

# %%
# Constants

# Strategy folders, whose config.yaml universes give the products to update
STRATEGY_ROOT = PROVIDERS_DIR.parents[1] / "strategy"

# Datasets of the nightly update, and of a rebalance's own update
ALL_DATASETS = ("CONTRACT_DETAILS", "TRADES", "ADJUSTED_LAST", "CONTFUT")
REBALANCE_DATASETS = ("CONTRACT_DETAILS", "CONTFUT")

# Datasets with daily bars
BAR_DATASETS = ("TRADES", "ADJUSTED_LAST", "CONTFUT")

# First date downloaded for a product never downloaded before
DEFAULT_START = date(2018, 1, 1)

# Days before the last download from which bars are downloaded again, so rows
# IBKR revised soon after the last download are not missed
OVERLAP_DAYS = 3

# Expired contracts IBKR still serves: last trade date within this many days
EXPIRED_DAYS = 730

# Columns from the trade-price bars, and from the adjusted closes
TRADE_COLUMNS = ["open", "high", "low", "close", "close_raw", "volume"]
ADJUSTED_COLUMNS = ["close_adj"]

# %%
# Products

# Products in the strategies' universes
def strategy_products():
    """
    Products (symbol, exchange) of every continuous future in any strategy's
    config.yaml universe.

    Returns
    -------
    products : list of tuple
        (symbol, exchange), sorted.
    """

    products = set()
    for path in sorted(STRATEGY_ROOT.glob("*/config.yaml")):
        config = yaml.safe_load(path.read_text()) or {}
        for member in config.get("universe") or []:
            member_id = member["instrument_id"] if isinstance(member, dict) else str(member)
            if member_id.startswith("CONTFUT:"):
                products.add(contfut_product(member_id))

    return sorted(products)

# %%
# ⑩, ⑪.1 Download

# First date to download for one contract or product
def _download_start(start, last, covered_from):
    """
    First date to download: `start` if never downloaded or if `start` is
    before everything downloaded so far (backfill), otherwise OVERLAP_DAYS
    before the last download, but not before `start`. A `start` after the
    last download does not skip the days in between.

    Parameters
    ----------
    start : datetime.date
        Earliest date wanted.
    last : datetime.date or None
        Date of the last download.
    covered_from : datetime.date or None
        Earliest start date of the downloads so far (extract.first_download).

    Returns
    -------
    first : datetime.date
        First date to download.

    Examples
    --------
    >>> d = date(2018, 1, 1)
    >>> _download_start(d, None, None), _download_start(d, date(2026, 12, 11), d)
    (datetime.date(2018, 1, 1), datetime.date(2026, 12, 8))

    A later run asking for earlier history downloads it from `start`:

    >>> _download_start(d, date(2026, 12, 11), date(2026, 5, 1))
    datetime.date(2018, 1, 1)
    """

    if last is None or covered_from is None or start < covered_from:
        return start
    overlap = last - timedelta(days=OVERLAP_DAYS)

    return overlap if start > last else max(start, overlap)

# Download of the products' missing data
def download(ib, products, start, datasets=ALL_DATASETS, today=None):
    """
    Steps ⑩, ⑪.1: download what bronze lacks for each product: its contract details,
    daily bars of its dated contracts (live ones and those expired within
    EXPIRED_DAYS and after `start`, an expired one only until a download after
    its last trade date), and its continuous future's daily bars. Each series
    continues from its last download, or from `start` again when `start` is
    before everything downloaded so far.

    Parameters
    ----------
    ib : ib_async.IB
        Connected client.
    products : list of tuple
        (symbol, exchange) per product.
    start : datetime.date
        Earliest date wanted.
    datasets : tuple of str
        Datasets to download; CONTRACT_DETAILS is always downloaded.
    today : datetime.date
        Today. date.today() if None.

    Returns
    -------
    paths : list of Path
        Bronze CSV files written.
    """

    today = today or date.today()
    paths = []
    for symbol, exchange in products:

        # Contract details: every contract of the product
        details_path = download_contracts(ib, symbol, exchange, today)
        paths.append(details_path)
        contracts, _ = read_bronze(details_path)

        # Dated contracts' bars, from where the last download ended
        for _, c in contracts.iterrows():
            last_trade = pd.Timestamp(c["lastTradeDateOrContractMonth"]).date()
            if last_trade < max(start, today - timedelta(days=EXPIRED_DAYS)):
                continue
            for dataset in ("TRADES", "ADJUSTED_LAST"):
                if dataset not in datasets or (dataset == "ADJUSTED_LAST" and last_trade < today):
                    continue
                last = last_download(dataset, conId=c["conId"])
                covered = first_download(dataset, conId=c["conId"])
                if last is not None and last > last_trade and covered is not None and covered <= start:
                    continue
                first = _download_start(start, last, covered)
                path = download_contract_bars(ib, dataset, c, first, today)
                if path is not None:
                    paths.append(path)

        # Continuous future's bars
        if "CONTFUT" in datasets:
            last = last_download("CONTFUT", symbol=symbol, exchange=exchange)
            covered = first_download("CONTFUT", symbol=symbol, exchange=exchange)
            path = download_contfut_bars(ib, symbol, exchange, _download_start(start, last, covered), today)
            if path is not None:
                paths.append(path)
        print(f"⑩, ⑪.1 {symbol} {exchange}: {len(contracts)} contracts")

    return paths

# %%
# ⑪.3 Standardize

# Close timestamps of session dates on each exchange
def _timestamps(dates, exchanges):
    """
    UTC close timestamp of each session date on its exchange's calendar; a
    date the calendar lacks gets its usual close time.

    Parameters
    ----------
    dates : pd.Series
        Session date per row.
    exchanges : pd.Series
        IBKR exchange code per row.

    Returns
    -------
    timestamps : pd.Series
        UTC close timestamp per row.

    Raises
    ------
    KeyError
        If an exchange has no calendar in EXCHANGE_CALENDARS.
    """

    timestamps = pd.Series(pd.NaT, index=dates.index, dtype="datetime64[ns, UTC]")
    for exchange, rows in dates.groupby(exchanges):
        if exchange not in EXCHANGE_CALENDARS:
            raise KeyError(f"no exchange calendar for {exchange}; add it to EXCHANGE_CALENDARS")
        timestamps[rows.index] = map_date_timestamps(rows, EXCHANGE_CALENDARS[exchange], strict=False)

    return timestamps

# Rows of several downloads
def _downloads(frames, columns):
    """
    Rows of several downloads, oldest first, one per (instrument_id,
    timestamp, known_from).

    Parameters
    ----------
    frames : list of pd.DataFrame
        Rows per download. Columns = instrument_id, timestamp, columns,
        known_from.
    columns : list of str
        Value columns.

    Returns
    -------
    rows : pd.DataFrame
        Index = row number, Columns = instrument_id, timestamp, columns,
        known_from.
    """

    if not frames:
        return pd.DataFrame(columns=["instrument_id", "timestamp", *columns, "known_from"])
    rows = pd.concat(frames, ignore_index=True).sort_values("known_from", kind="stable")

    return rows.drop_duplicates(["instrument_id", "timestamp", "known_from"], keep="last").reset_index(drop=True)

# Standard rows of the bronze bar files
def clean_bars(paths, exchanges):
    """
    Step ⑪.3: bronze bar files to DailyBar rows, split into the columns from
    trade prices and the adjusted closes. A row downloaded again is kept once
    per download, so that a rebuild from bronze gives the same versions.

    Parameters
    ----------
    paths : list of Path
        Bronze CSV files of TRADES, ADJUSTED_LAST and CONTFUT.
    exchanges : pd.Series
        Index = instrument_id of dated contracts, values = exchange.

    Returns
    -------
    trades : pd.DataFrame
        Index = row number, Columns = instrument_id, timestamp, TRADE_COLUMNS,
        known_from.
    adjusted : pd.DataFrame
        Index = row number, Columns = instrument_id, timestamp,
        ADJUSTED_COLUMNS, known_from.
    """

    trades, adjusted = [], []
    for path in paths:
        dataset = path.parent.name
        rows, downloaded_at = read_bronze(path)
        if rows.empty:
            continue
        bars = rename_fields(rows, PROVIDER, dataset)

        # Continuous futures: instrument_id from the product; dated contracts: conId
        if dataset == "CONTFUT":
            exchange = bars["exchange"]
            bars["instrument_id"] = [contfut_id(s, e) for s, e in zip(bars["symbol"], exchange)]
        else:
            bars["instrument_id"] = bars["instrument_id"].astype("string")
            exchange = bars["instrument_id"].map(exchanges)
        bars["timestamp"] = _timestamps(pd.to_datetime(bars["timestamp"]), exchange)
        bars["known_from"] = downloaded_at

        # Trade prices give OHLC, close_raw and volume; ADJUSTED_LAST gives close_adj
        if dataset == "ADJUSTED_LAST":
            adjusted.append(bars[["instrument_id", "timestamp", *ADJUSTED_COLUMNS, "known_from"]])
        else:
            bars["close_raw"] = bars["close"]
            trades.append(bars[["instrument_id", "timestamp", *TRADE_COLUMNS, "known_from"]])

    return _downloads(trades, TRADE_COLUMNS), _downloads(adjusted, ADJUSTED_COLUMNS)

# DailyBar rows from both halves and the stored gold
def _daily_bar_rows(trades, adjusted):
    """
    Full DailyBar rows, one per download of (instrument_id, timestamp): the
    trade-price and adjusted halves known at that time. A half not downloaded
    yet is taken from the current gold version, so it does not read as a
    change.

    Parameters
    ----------
    trades, adjusted : pd.DataFrame
        Output of clean_bars.

    Returns
    -------
    bars : pd.DataFrame
        Index = row number, Columns = STANDARD_FIELDS["daily_bar"], known_from.
    """

    key = ["instrument_id", "timestamp"]
    halves = [(trades, TRADE_COLUMNS, "has_trades"), (adjusted, ADJUSTED_COLUMNS, "has_adjusted")]
    downloads = [half[[*key, "known_from"]].assign(**{has: True}) for half, _, has in halves if len(half)]
    if not downloads:
        return pd.DataFrame(columns=[*STANDARD_FIELDS["daily_bar"], "known_from"])

    # Every download of each row. Adjusted closes follow the trade prices in one update: trade
    # prices alone are no version of their own when the adjusted close came next on the same day
    bars = pd.concat(downloads, ignore_index=True).sort_values([*key, "known_from"], ignore_index=True)
    if len(downloads) == 2:
        later = bars.shift(-1)
        paired = ((bars[key] == later[key]).all(axis=1) & bars["has_adjusted"].isna() & later["has_trades"].isna()
                  & (bars["known_from"].dt.date == later["known_from"].dt.date))
        bars = bars.loc[~paired]
    bars = bars[[*key, "known_from"]].drop_duplicates().sort_values("known_from", kind="stable", ignore_index=True)

    # Both halves as of each download
    for half, columns, has in halves:
        if len(half):
            bars = pd.merge_asof(bars, half.assign(**{has: True}), on="known_from", by=key)
        else:
            bars = bars.assign(**dict.fromkeys(columns, np.nan), **{has: False})
        bars[has] = bars[has].eq(True)
    bars["provider"] = PROVIDER

    # A half with no rows gives columns without a type; store them as numbers
    numbers = [*TRADE_COLUMNS, *ADJUSTED_COLUMNS]
    bars[numbers] = bars[numbers].astype("float64")

    # Fill a half not downloaded yet from the current stored version
    stored, _ = read_table("daily_bar", bars["timestamp"].dt.year.unique())
    if not stored.empty:
        # An all-empty column of older gold files is read back as None, not NaN
        current = as_of_rows(stored, None).set_index(key)[numbers].astype("float64")
        at = pd.MultiIndex.from_frame(bars[key])
        for _, columns, has in halves:
            fill = ~bars[has].to_numpy() & at.isin(current.index)
            bars.loc[fill, columns] = current.loc[at[fill], columns].to_numpy()

    return bars[[*STANDARD_FIELDS["daily_bar"], "known_from"]]

# %%
# ⑪.2-⑪.4 Gold

# Complete downloads of some datasets
def _bronze_files(datasets):
    """
    Bronze CSV files that have their DownloadRecord; a CSV without one is an
    interrupted download.

    Parameters
    ----------
    datasets : iterable of str
        Dataset names.

    Returns
    -------
    files : list of Path
        CSV files, sorted.
    """

    bronze = PROVIDERS_DIR / PROVIDER / "bronze"

    return sorted(p.with_suffix(".csv") for d in datasets for p in storage.list_files(bronze / d, "*.json"))

# Instruments and daily bars into the public gold
def build_gold(paths=None):
    """
    Steps ⑪.2-⑪.4: instruments from every CONTRACT_DETAILS download, DailyBar
    rows from the bar files in `paths`, merged into the public gold under its
    write lock. The bronze files are listed and read under the lock too, so a
    writer that waited for it does not merge an old view of bronze.

    Parameters
    ----------
    paths : list of Path or None
        Bronze CSV files to load; CONTRACT_DETAILS among them are ignored, as
        all contract details are always used. Every bronze bar file if None.

    Returns
    -------
    counts : dict
        Rows added or changed per gold table.
    """

    # Bronze files to load, and their local copies (S3)
    def files():
        details = _bronze_files(["CONTRACT_DETAILS"])
        bars = _bronze_files(BAR_DATASETS) if paths is None else [p for p in paths
                                                                 if p.parent.name != "CONTRACT_DETAILS"]
        storage.fetch(f for p in [*details, *bars] for f in (p, p.with_suffix(".json")))
        return details, bars

    # Most of the copying happens before the lock, to hold it for less time
    files()
    with gold_lock(f"data_update_{PROVIDER}"):
        detail_paths, bar_paths = files()

        # ⑪.2 Instruments from every contract details download
        instruments, identifiers = build_instruments([read_bronze(p) for p in detail_paths])
        exchanges = instruments.set_index("instrument_id")["exchange"]

        # ⑪.3 Standard daily bars from the bar files
        trades, adjusted = clean_bars(bar_paths, exchanges)

        # ⑪.4 Merge into the public gold
        counts = {"instrument": update_table("instrument", instruments, detail_paths),
                  "instrument_identifier": update_table("instrument_identifier", identifiers, detail_paths)}
        counts["daily_bar"] = update_table("daily_bar", _daily_bar_rows(trades, adjusted), bar_paths)

    return counts

# %%
# Data Update

# Download and load the products' data
def update(ib, products, start=DEFAULT_START, datasets=ALL_DATASETS, rebuild=False):
    """
    Steps ⑩, ⑪.1-⑪.4 for some products.

    Parameters
    ----------
    ib : ib_async.IB
        Connected client.
    products : list of tuple
        (symbol, exchange) per product.
    start : datetime.date
        Earliest date wanted; one before the first download backfills history.
    datasets : tuple of str
        Datasets to download.
    rebuild : bool
        True to load every bronze bar file into gold, not only this download's
        (the nightly full reconcile).

    Returns
    -------
    counts : dict
        Rows added or changed per gold table.
    """

    paths = download(ib, products, start, datasets)
    counts = build_gold(None if rebuild else paths)
    print(f"⑪.2-⑪.4 gold rows added or changed: {counts}")

    return counts

# Nightly data update entry point
def data_update_ibkr(account, products=None, start=DEFAULT_START, rebuild=True):
    """
    The nightly IBKR data update: every dataset for every product in the
    strategies' universes, then a full reconcile of gold and the shared
    features (step ⑪.5). An error in the features leaves the gold written.

    Parameters
    ----------
    account : str
        Account name whose IBKR_{ACCOUNT}_* settings reach IB Gateway.
    products : list of tuple
        (symbol, exchange) per product. strategy_products() if None.
    start : datetime.date
        Earliest date wanted; one before the first download backfills history.
    rebuild : bool
        True to load every bronze bar file into gold.

    Returns
    -------
    counts : dict
        Rows added or changed per gold table.

    Raises
    ------
    ValueError
        If no product is given and no strategy universe has one.
        If a strategy's features block is not allowed (oxs.etl.feature).
    """

    from oxs.live.brokers.ibkr import connect, settings

    products = products if products is not None else strategy_products()
    if not products:
        raise ValueError("no CONTFUT:{symbol}:{exchange} product in any strategy universe; pass --products")
    ib = connect(settings(account))

    counts = update(ib, products, start, ALL_DATASETS, rebuild)
    years = update_features(STRATEGY_ROOT)
    print(f"⑪.5 feature years written: {years}" if years else "⑪.5 no strategy has features")

    return counts

# Command line
def main(argv=None):
    """
    Run data_update_ibkr from the command line.

    Parameters
    ----------
    argv : list of str
        Arguments. sys.argv[1:] if None.

    Returns
    -------
    code : int
        Process exit code: 0 on success.
    """

    parser = argparse.ArgumentParser(description="IBKR futures data update (steps ⑩, ⑪.1-⑪.5)")
    parser.add_argument("--account", required=True, help="account name of the IBKR_{ACCOUNT}_* settings")
    parser.add_argument("--products", help="SYMBOL:EXCHANGE,... (default: every strategy universe)")
    parser.add_argument("--start", type=date.fromisoformat, default=DEFAULT_START,
                        help="earliest date wanted (YYYY-MM-DD); a date before the first download backfills history")
    parser.add_argument("--incremental", action="store_true",
                        help="load only this download into gold, no full reconcile")
    argv = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(argv)

    products = None
    if args.products:
        products = [tuple(p.split(":", 1)) for p in args.products.split(",")]

    def run():
        data_update_ibkr(args.account, products, args.start, rebuild=not args.incremental)

    return run_task(run, " ".join(["python -m oxs.etl.provider.ibkr.pipeline", *argv]), provider=PROVIDER)

if __name__ == "__main__":
    sys.exit(main())
