'''
extract_market.py - Market data extraction for futures (steps MD1–MD3): which
products to update, what bronze still lacks, and the downloads, through a
MarketSource of one data provider (ibkr/extract_ibkr.py IBKRMarket).

    MD1 plan      the download records in bronze say what was downloaded and
                  when; each series continues from its last download, or from
                  `start` again when `start` is before everything downloaded
    MD2 download  contract details (once a day), dated contracts' daily bars,
                  continuous futures' daily bars and, for strategies with
                  data.bar_minutes, continuous futures' intraday bars
    MD3 store     each download as one bronze file with its DownloadRecord
                  (written by the source)

The nightly data update downloads every dataset for the products in all
strategies' universes; a rebalance (step RB3) downloads only contract details
and continuous futures of its own universe, intraday bars at its own
data.bar_minutes. Both run from oxs.etl.workflow.workflow_md.
'''

# %%
# Imports
from datetime import date, timedelta
from pathlib import Path
from typing import Protocol

import pandas as pd
import yaml

from oxs.etl.paths import PROVIDERS_DIR
from oxs.etl.transform.market.ibkr.instruments import contfut_product

# %%
# Constants

# Strategy folders, whose config.yaml universes give the products to update
STRATEGY_ROOT = PROVIDERS_DIR.parents[1] / "strategy"

# Datasets of the nightly update, and of a rebalance's own update
ALL_DATASETS = ("CONTRACT_DETAILS", "TRADES", "ADJUSTED_LAST", "CONTFUT")
REBALANCE_DATASETS = ("CONTRACT_DETAILS", "CONTFUT")

# Datasets with daily bars
BAR_DATASETS = ("TRADES", "ADJUSTED_LAST", "CONTFUT")

# Dataset with intraday bars, downloaded for the strategies with data.bar_minutes
INTRADAY_DATASET = "CONTFUT_INTRADAY"

# First date downloaded for a product never downloaded before
DEFAULT_START = date(2018, 1, 1)

# Days before the last download from which bars are downloaded again, so rows
# the provider revised soon after the last download are not missed
OVERLAP_DAYS = 3

# %%
# Market Source

# What the download steps need from one market data provider
class MarketSource(Protocol):
    """
    Downloads of one market data provider into bronze. IBKRMarket implements
    it; see it for the full docstrings.
    """

    provider: str
    expired_days: int

    def last_download(self, dataset: str, **identity: object) -> date | None:
        """
        Download date of the latest bronze file of one series.
        """

    def first_download(self, dataset: str, **identity: object) -> date | None:
        """
        Earliest start date among the bronze files of one series.
        """

    def details_file(self, symbol: str, exchange: str, download_date: date) -> Path:
        """
        Bronze file of one product's contract details downloaded on one date.
        """

    def download_contracts(self, symbol: str, exchange: str, download_date: date) -> Path:
        """
        Download every contract of one product.
        """

    def read_contracts(self, path: Path) -> pd.DataFrame:
        """
        Contracts of one contract details file, one row per contract.
        """

    def last_trade_date(self, contract: pd.Series) -> date:
        """
        Last trade date of one contract row.
        """

    def contract_filter(self, contract: pd.Series) -> dict[str, object]:
        """
        Bronze file-name filter of one contract's bar files.
        """

    def download_contract_bars(self, dataset: str, contract: pd.Series, start: date,
                               download_date: date) -> Path | None:
        """
        Download the daily bars of one dated contract.
        """

    def download_contfut_bars(self, symbol: str, exchange: str, start: date, download_date: date) -> Path | None:
        """
        Download the daily bars of one product's continuous future.
        """

    def download_contfut_intraday_bars(self, symbol: str, exchange: str, bar_minutes: int,
                                       start: date) -> Path | None:
        """
        Download the intraday bars of one product's continuous future.
        """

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

# Intraday bar lengths the strategies' universes need
def strategy_intraday():
    """
    Bar lengths (config.yaml data.bar_minutes) wanted for each continuous
    future, from every strategy that sets one.

    Returns
    -------
    intraday : dict
        (symbol, exchange) -> sorted list of bar minutes.
    """

    wanted = {}
    for path in sorted(STRATEGY_ROOT.glob("*/config.yaml")):
        config = yaml.safe_load(path.read_text()) or {}
        minutes = (config.get("data") or {}).get("bar_minutes")
        if not minutes:
            continue
        for member in config.get("universe") or []:
            member_id = member["instrument_id"] if isinstance(member, dict) else str(member)
            if member_id.startswith("CONTFUT:"):
                wanted.setdefault(contfut_product(member_id), set()).add(int(minutes))

    return {product: sorted(minutes) for product, minutes in sorted(wanted.items())}

# %%
# MD1 Plan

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
        Earliest start date of the downloads so far (MarketSource.first_download).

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

# First date to download of one intraday series
def _intraday_start(start, last, today):
    """
    First date of an intraday download: `start` if never downloaded, today
    if already downloaded today (a rebalance runs every slot), otherwise
    OVERLAP_DAYS before the last download. Providers keep only recent
    intraday bars, so there is no backfill.

    Parameters
    ----------
    start : datetime.date
        Earliest date wanted.
    last : datetime.date or None
        Date of the last download.
    today : datetime.date
        Today.

    Returns
    -------
    first : datetime.date
        First date to download.

    Examples
    --------
    >>> d = date(2026, 12, 24)
    >>> _intraday_start(date(2018, 1, 1), None, d), _intraday_start(date(2018, 1, 1), d, d)
    (datetime.date(2018, 1, 1), datetime.date(2026, 12, 24))
    >>> _intraday_start(date(2018, 1, 1), date(2026, 12, 22), d)
    datetime.date(2026, 12, 19)
    """

    if last is None:
        return start
    if last >= today:
        return max(start, today)

    return max(start, last - timedelta(days=OVERLAP_DAYS))

# %%
# MD2, MD3 Download

# Download of the products' missing data
def download(source, products, start, datasets=ALL_DATASETS, today=None, intraday=None):
    """
    Steps MD1–MD3: download what bronze lacks for each product: its contract
    details (once per day), daily bars of its dated contracts (live ones and
    those expired within source.expired_days and after `start`, an expired
    one only until a download two days after its last trade date), its
    continuous future's daily bars, and its continuous future's intraday bars
    at each bar length in `intraday`. Each daily series continues from its
    last download, or from `start` again when `start` is before everything
    downloaded so far; intraday series as _intraday_start.

    Parameters
    ----------
    source : MarketSource
        Data provider, e.g. IBKRMarket.
    products : list of tuple
        (symbol, exchange) per product.
    start : datetime.date
        Earliest date wanted.
    datasets : tuple of str
        Datasets to download; CONTRACT_DETAILS always, unless already
        downloaded `today`.
    today : datetime.date
        Today. date.today() if None.
    intraday : dict or None
        (symbol, exchange) -> bar minutes to download. None for no intraday
        bars.

    Returns
    -------
    paths : list of Path
        Bronze CSV files written.
    """

    today = today or date.today()
    intraday = intraday or {}
    paths = []
    for symbol, exchange in products:

        # Contract details: every contract of the product, once per day
        if source.last_download("CONTRACT_DETAILS", symbol=symbol, exchange=exchange) == today:
            details_path = source.details_file(symbol, exchange, today)
        else:
            details_path = source.download_contracts(symbol, exchange, today)
            paths.append(details_path)
        contracts = source.read_contracts(details_path)

        # Dated contracts' bars, from where the last download ended
        for _, c in contracts.iterrows():
            last_trade = source.last_trade_date(c)
            if last_trade < max(start, today - timedelta(days=source.expired_days)):
                continue
            for dataset in ("TRADES", "ADJUSTED_LAST"):
                if dataset not in datasets or (dataset == "ADJUSTED_LAST" and last_trade < today):
                    continue
                last = source.last_download(dataset, **source.contract_filter(c))
                covered = source.first_download(dataset, **source.contract_filter(c))
                # Done once downloaded two days after the last trade: the date in the file name is the
                # downloading clock's, which may run a day ahead of the exchange's
                done = last is not None and last > last_trade + timedelta(days=1)
                if done and covered is not None and covered <= start:
                    continue
                first = _download_start(start, last, covered)
                path = source.download_contract_bars(dataset, c, first, today)
                if path is not None:
                    paths.append(path)

        # Continuous future's bars
        if "CONTFUT" in datasets:
            last = source.last_download("CONTFUT", symbol=symbol, exchange=exchange)
            covered = source.first_download("CONTFUT", symbol=symbol, exchange=exchange)
            path = source.download_contfut_bars(symbol, exchange, _download_start(start, last, covered), today)
            if path is not None:
                paths.append(path)

        # Continuous future's intraday bars, one series per bar length
        for minutes in intraday.get((symbol, exchange), []):
            last = source.last_download(INTRADAY_DATASET, symbol=symbol, exchange=exchange, bar=minutes)
            path = source.download_contfut_intraday_bars(symbol, exchange, minutes,
                                                         _intraday_start(start, last, today))
            if path is not None:
                paths.append(path)
        print(f"MD2, MD3 {symbol} {exchange}: {len(contracts)} contracts")

    return paths
