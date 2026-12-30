'''
extract_ibkr.py - Download IBKR futures contract details and bars into the
bronze layer (steps MD2, MD3), and read them back. IBKRMarket is the
MarketSource that oxs.etl.extraction.market.extract_market downloads through.

Each download is one CSV under providers/ibkr/bronze/{dataset}/ with a
DownloadRecord .json of the same name. Only data an account gets without
market data subscriptions is downloaded (measured in
docs/3_architecture/Data_architecture/provider/IBKR/). The datasets are the rows of
metadata/datasets.csv:
    CONTRACT_DETAILS  every contract of one product, expired ones included
    TRADES            daily trade bars of one dated contract
    ADJUSTED_LAST     daily adjusted closes of one live dated contract
    CONTFUT           daily bars of one product's continuous future
    CONTFUT_INTRADAY  intraday bars of one product's continuous future, one
                      bar length (a strategy's data.bar_minutes) per file
'''

# %%
# Imports
import json
import math
import re
from datetime import date, datetime, timedelta, timezone

import pandas as pd

from oxs.etl.paths import PROVIDERS_DIR, _filter_token, bronze_path
from oxs.runtime import storage

# %%
# Constants

# This provider
PROVIDER = "ibkr"

# Module that writes the bronze files
PRODUCER = "oxs.etl.extraction.market.ibkr.extract_ibkr"

# Expired contracts IBKR still serves: last trade date within this many days
EXPIRED_DAYS = 730

# Contract attributes kept from each ContractDetails.contract, then attributes of
# the ContractDetails itself
CONTRACT_FIELDS = ["conId", "secType", "symbol", "localSymbol", "tradingClass", "exchange",
                   "currency", "multiplier", "lastTradeDateOrContractMonth"]
DETAIL_FIELDS = ["longName", "minTick", "contractMonth", "timeZoneId", "lastTradeTime"]

# ContractDetails attributes of the trading calendar: the hours of the next days, as IBKR writes them
HOURS_FIELDS = ["tradingHours", "liquidHours"]

# Bar attributes kept from each BarData
BAR_FIELDS = ["date", "open", "high", "low", "close", "volume"]

# One column=value filter of a bronze file name; a value runs to the next
# "_{column}=" (column names are letters only)
FILTER_TOKEN = re.compile(r"([A-Za-z]+)=(.*?)(?=_[A-Za-z]+=|$)")

# Seconds to wait for one historical data request
REQUEST_TIMEOUT = 60

# Intraday bar lengths IBKR serves: minutes -> (barSizeSetting, most days one request
# may cover). IBKR limits the duration per bar size, and a continuous future takes no
# endDateTime, so a request reaches back at most that many days from now
INTRADAY_BAR_SIZES = {5: ("5 mins", 7), 10: ("10 mins", 7), 15: ("15 mins", 7), 20: ("20 mins", 7),
                      30: ("30 mins", 30), 60: ("1 hour", 30), 120: ("2 hours", 30), 240: ("4 hours", 30)}

# Intraday bar attributes kept from each BarData; date is the bar's start in UTC
INTRADAY_FIELDS = ["date", "open", "high", "low", "close", "volume"]

# %%
# Bronze Files

# Bronze file and its DownloadRecord write
def _write(rows, dataset, filters, download_date):
    """
    Write one download as CSV and its DownloadRecord .json, each through a
    .part file.

    Parameters
    ----------
    rows : pd.DataFrame
        Downloaded rows.
    dataset : str
        Dataset name.
    filters : dict
        Download filters, dates as ISO strings.
    download_date : datetime.date
        Download date in the file name.

    Returns
    -------
    path : Path
        The CSV file.
    """

    path = bronze_path(PROVIDER, dataset, download_date, filters)
    storage.save(path, rows.to_csv(index=False), PRODUCER)

    # DownloadRecord: what was asked for and when it was downloaded
    record = {"provider": PROVIDER, "table": dataset, "filters": filters, "columns": None,
              "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    record_path = path.with_suffix(".json")
    storage.save(record_path, json.dumps(record, indent=2), PRODUCER)

    return path

# Bronze file read
def read_bronze(path):
    """
    One bronze CSV and the time it was downloaded.

    Parameters
    ----------
    path : Path
        Bronze CSV file.

    Returns
    -------
    rows : pd.DataFrame
        The downloaded rows, IBKR field names.
    downloaded_at : pd.Timestamp
        UTC download time from the DownloadRecord.
    """

    storage.fetch([path, path.with_suffix(".json")])
    rows = pd.read_csv(path, dtype={"conId": "string", "lastTradeDateOrContractMonth": "string",
                                    "contractMonth": "string", "timeZoneId": "string", "lastTradeTime": "string",
                                    "tradingHours": "string", "liquidHours": "string"})
    record = json.loads(path.with_suffix(".json").read_text())

    return rows, pd.Timestamp(record["downloaded_at"])

# Complete downloads of one dataset
def downloads(dataset):
    """
    Complete downloads of one dataset, read from the file names alone: a
    download is complete once its DownloadRecord .json exists. Nothing is
    downloaded from S3, so the cost stays one listing however many downloads
    bronze holds.

    Parameters
    ----------
    dataset : str
        Dataset name.

    Returns
    -------
    downloads : list of dict
        "path" (the CSV file), "download_date" (the date in the file name)
        and "filters" (file-name text per filter column), oldest download
        first.

    Examples
    --------
    >>> [d["filters"] for d in downloads("NO_SUCH_DATASET")]
    []
    """

    folder = PROVIDERS_DIR / PROVIDER / "bronze" / dataset
    found = []
    for json_path in storage.list_files(folder, "*.json"):
        day, _, rest = json_path.stem.partition("_")
        found.append({"path": json_path.with_suffix(".csv"),
                      "download_date": datetime.strptime(day, "%Y%m%d").date(),
                      "filters": {} if rest == "ALL" else dict(FILTER_TOKEN.findall(rest))})

    return found

# Downloads of one contract or product
def _matching(dataset, identity):
    """
    Complete downloads of a dataset whose file name carries every filter of
    `identity`.

    Parameters
    ----------
    dataset : str
        Dataset name.
    identity : dict
        Filter values that pick the contract or product.

    Returns
    -------
    downloads : list of dict
        As downloads gives them.
    """

    wanted = {k: _filter_token(v) for k, v in identity.items()}

    return [d for d in downloads(dataset) if all(d["filters"].get(k) == v for k, v in wanted.items())]

# Last download of one contract or product
def last_download(dataset, **identity):
    """
    Date in the file name of the latest download of a dataset whose filters
    match `identity` (step MD1 reads this to know what is missing). It is the
    date of the clock that downloaded, which may be a day off the UTC date
    of downloaded_at.

    Parameters
    ----------
    dataset : str
        Dataset name.
    **identity
        Filter values that pick the contract or product, e.g. conId="515416632"
        or symbol="ES", exchange="CME".

    Returns
    -------
    last : datetime.date or None
        Date of the latest matching download; None if never downloaded.
    """

    dates = [d["download_date"] for d in _matching(dataset, identity)]

    return max(dates) if dates else None

# Earliest date asked for of one contract or product
def first_download(dataset, **identity):
    """
    Earliest start date (filters date.gte, from the file name) among the
    downloads of a dataset whose filters match `identity`: bronze holds
    nothing before it, so an earlier start must be downloaded again from
    there.

    Parameters
    ----------
    dataset : str
        Dataset name.
    **identity
        Filter values that pick the contract or product, e.g. conId="515416632"
        or symbol="ES", exchange="CME".

    Returns
    -------
    first : datetime.date or None
        Earliest date.gte of the matching downloads; None if never downloaded
        or no download recorded a start.
    """

    starts = [datetime.strptime(d["filters"]["date"][:8], "%Y%m%d").date() for d in _matching(dataset, identity)
              if d["filters"].get("date", "")[:8].isdigit()]

    return min(starts) if starts else None

# %%
# Downloads

# Duration text of a historical data request
def _duration(start, end):
    """
    IBKR durationStr covering start to end: days up to a year, whole years
    beyond.

    Parameters
    ----------
    start, end : datetime.date
        First and last date asked for.

    Returns
    -------
    duration : str
        e.g. '30 D' or '3 Y'.

    Examples
    --------
    >>> _duration(date(2026, 12, 1), date(2026, 12, 11)), _duration(date(2024, 1, 1), date(2026, 12, 11))
    ('11 D', '3 Y')
    """

    days = (end - start).days + 1

    return f"{days} D" if days <= 365 else f"{math.ceil(days / 365)} Y"

# Daily bars of one contract
def _bars(ib, contract, what, start, end_date=None):
    """
    Daily bars of one contract from `start`, as a table.

    Parameters
    ----------
    ib : ib_async.IB
        Connected client.
    contract : ib_async.Contract
        Contract asked for.
    what : str
        whatToShow: 'TRADES' or 'ADJUSTED_LAST'.
    start : datetime.date
        First date wanted; earlier rows IBKR returns are dropped.
    end_date : datetime.date
        Last date asked for. None for now (required for ADJUSTED_LAST and
        continuous futures). Bars include trading outside regular hours.

    Returns
    -------
    bars : pd.DataFrame
        Index = row number, Columns = BAR_FIELDS, date as YYYY-MM-DD.
    """

    end = "" if end_date is None else f"{end_date:%Y%m%d} 23:59:59"
    bars = ib.reqHistoricalData(contract, endDateTime=end,
                                durationStr=_duration(start, end_date or date.today()),
                                barSizeSetting="1 day", whatToShow=what, useRTH=False,
                                formatDate=1, timeout=REQUEST_TIMEOUT)
    rows = pd.DataFrame([{f: getattr(b, f) for f in BAR_FIELDS} for b in bars], columns=BAR_FIELDS)
    rows["date"] = pd.to_datetime(rows["date"]).dt.strftime("%Y-%m-%d")

    return rows.loc[rows["date"] >= start.isoformat()].reset_index(drop=True)

# Contract details of one product
def download_contracts(ib, symbol, exchange, download_date=None):
    """
    Download every contract of one futures product, expired ones included
    (IBKR keeps them for about 2 years after expiry).

    Parameters
    ----------
    ib : ib_async.IB
        Connected client.
    symbol : str
        Product symbol, e.g. 'ES'.
    exchange : str
        IBKR exchange code, e.g. 'CME'.
    download_date : datetime.date
        Download date in the file name. Today if None.

    Returns
    -------
    path : Path
        Bronze CSV of CONTRACT_DETAILS. Columns = CONTRACT_FIELDS,
        DETAIL_FIELDS, HOURS_FIELDS; lastTradeDateOrContractMonth as YYYYMMDD.

    Raises
    ------
    ValueError
        If IBKR returns no contract.
    """

    from ib_async import Future

    details = ib.reqContractDetails(Future(symbol=symbol, exchange=exchange, includeExpired=True))
    if not details:
        raise ValueError(f"IBKR has no futures contract {symbol} on {exchange}")

    # One row per contract; the last trade date may carry a time, which is dropped
    rows = pd.DataFrame([{**{f: getattr(d.contract, f) for f in CONTRACT_FIELDS},
                          **{f: getattr(d, f) for f in DETAIL_FIELDS + HOURS_FIELDS}} for d in details])
    rows["lastTradeDateOrContractMonth"] = rows["lastTradeDateOrContractMonth"].str[:8]
    rows = rows.sort_values("lastTradeDateOrContractMonth", ignore_index=True)

    return _write(rows, "CONTRACT_DETAILS", {"exchange": exchange, "symbol": symbol},
                  download_date or date.today())

# Daily bars of one dated contract
def download_contract_bars(ib, dataset, contract_row, start, download_date=None):
    """
    Download daily bars of one dated contract from `start` to its last trade
    date or today, whichever is earlier.

    Parameters
    ----------
    ib : ib_async.IB
        Connected client.
    dataset : str
        'TRADES' or 'ADJUSTED_LAST' (only for contracts not yet expired).
    contract_row : pd.Series
        The contract's CONTRACT_DETAILS row (IBKR field names); an expired
        contract is only found with all its fields.
    start : datetime.date
        First date wanted.
    download_date : datetime.date
        Download date in the file name. Today if None.

    Returns
    -------
    path : Path or None
        Bronze CSV. Columns = conId, BAR_FIELDS. None if IBKR returned no
        bar (nothing is written).
    """

    from ib_async import Future

    today = download_date or date.today()
    c = contract_row
    last_trade_date = pd.Timestamp(c["lastTradeDateOrContractMonth"]).date()
    contract = Future(conId=int(c["conId"]), symbol=c["symbol"], exchange=c["exchange"],
                      currency=c["currency"], localSymbol=c["localSymbol"],
                      tradingClass=c["tradingClass"], multiplier=str(c["multiplier"]),
                      lastTradeDateOrContractMonth=c["lastTradeDateOrContractMonth"],
                      includeExpired=last_trade_date < today)
    end_date = None if dataset == "ADJUSTED_LAST" else min(last_trade_date, today)
    rows = _bars(ib, contract, dataset, start, end_date)
    if rows.empty:
        return None
    rows.insert(0, "conId", str(c["conId"]))
    filters = {"conId": str(c["conId"]), "date": {"gte": start.isoformat()}}

    return _write(rows, dataset, filters, today)

# Daily bars of one continuous future
def download_contfut_bars(ib, symbol, exchange, start, download_date=None):
    """
    Download daily bars of one product's continuous future from `start` to
    today.

    Parameters
    ----------
    ib : ib_async.IB
        Connected client.
    symbol : str
        Product symbol.
    exchange : str
        IBKR exchange code.
    start : datetime.date
        First date wanted.
    download_date : datetime.date
        Download date in the file name. Today if None.

    Returns
    -------
    path : Path or None
        Bronze CSV of CONTFUT. Columns = symbol, exchange, BAR_FIELDS. None
        if IBKR returned no bar (nothing is written).

    Raises
    ------
    ValueError
        If IBKR has no continuous future of the product.
    """

    from ib_async import ContFuture

    qualified = ib.qualifyContracts(ContFuture(symbol=symbol, exchange=exchange))
    if not qualified:
        raise ValueError(f"IBKR has no continuous future {symbol} on {exchange}")
    rows = _bars(ib, qualified[0], "TRADES", start)
    if rows.empty:
        return None
    rows.insert(0, "exchange", exchange)
    rows.insert(0, "symbol", symbol)
    filters = {"date": {"gte": start.isoformat()}, "exchange": exchange, "symbol": symbol}

    return _write(rows, "CONTFUT", filters, download_date or date.today())

# Intraday bars of one continuous future
def download_contfut_intraday_bars(ib, symbol, exchange, bar_minutes, start, now=None):
    """
    Download intraday bars of one product's continuous future from `start`
    to now, over all trading hours. IBKR serves at most the last
    INTRADAY_BAR_SIZES days for the bar length, so an earlier start is
    moved up to that; the bar still forming is left out.

    Parameters
    ----------
    ib : ib_async.IB
        Connected client.
    symbol : str
        Product symbol.
    exchange : str
        IBKR exchange code.
    bar_minutes : int
        Bar length in minutes, a key of INTRADAY_BAR_SIZES.
    start : datetime.date
        First date wanted.
    now : datetime or None
        Time of the download, UTC. datetime.now(timezone.utc) if None.

    Returns
    -------
    path : Path or None
        Bronze CSV of CONTFUT_INTRADAY. Columns = symbol, exchange, bar,
        INTRADAY_FIELDS; date as ISO UTC. None if IBKR returned no complete
        bar (nothing is written).

    Raises
    ------
    ValueError
        If IBKR does not serve the bar length.
        If IBKR has no continuous future of the product.
    """

    from ib_async import ContFuture

    if bar_minutes not in INTRADAY_BAR_SIZES:
        raise ValueError(f"IBKR intraday bars are {sorted(INTRADAY_BAR_SIZES)} minutes, not {bar_minutes}")
    bar_size, max_days = INTRADAY_BAR_SIZES[bar_minutes]
    now = now or datetime.now(timezone.utc)
    today = now.date()
    first = max(start, today - timedelta(days=max_days - 1))

    qualified = ib.qualifyContracts(ContFuture(symbol=symbol, exchange=exchange))
    if not qualified:
        raise ValueError(f"IBKR has no continuous future {symbol} on {exchange}")
    bars = ib.reqHistoricalData(qualified[0], endDateTime="", durationStr=f"{(today - first).days + 1} D",
                                barSizeSetting=bar_size, whatToShow="TRADES", useRTH=False, formatDate=2,
                                timeout=REQUEST_TIMEOUT)
    rows = pd.DataFrame([{f: getattr(b, f) for f in INTRADAY_FIELDS} for b in bars], columns=INTRADAY_FIELDS)

    # Complete bars from `first` only: a bar ending after now is still forming
    begins = pd.to_datetime(rows["date"], utc=True)
    keep = (begins + pd.Timedelta(minutes=bar_minutes) <= pd.Timestamp(now)) & (begins.dt.date >= first)
    rows = rows.loc[keep].assign(date=begins[keep].dt.strftime("%Y-%m-%dT%H:%M:%SZ")).reset_index(drop=True)
    if rows.empty:
        return None
    rows.insert(0, "bar", bar_minutes)
    rows.insert(0, "exchange", exchange)
    rows.insert(0, "symbol", symbol)
    filters = {"bar": bar_minutes, "date": {"gte": first.isoformat()}, "exchange": exchange, "symbol": symbol}

    return _write(rows, "CONTFUT_INTRADAY", filters, today)

# %%
# Market Source

# IBKR as the market data provider of the download steps
class IBKRMarket:
    """
    MarketSource of IBKR: the download steps of
    oxs.etl.extraction.market.extract_market call these methods, which call
    the functions of this module with one connected client.

    Parameters
    ----------
    ib : ib_async.IB
        Connected client.
    """

    provider = PROVIDER
    expired_days = EXPIRED_DAYS

    def __init__(self, ib):
        self.ib = ib

    def last_download(self, dataset, **identity):
        """
        Date in the file name of the latest download of one series; None if
        never downloaded (last_download).
        """

        return last_download(dataset, **identity)

    def first_download(self, dataset, **identity):
        """
        Earliest start date among the downloads of one series; None if never
        downloaded (first_download).
        """

        return first_download(dataset, **identity)

    def details_file(self, symbol, exchange, download_date):
        """
        Bronze CONTRACT_DETAILS file of one product downloaded on one date.
        """

        return bronze_path(PROVIDER, "CONTRACT_DETAILS", download_date, {"exchange": exchange, "symbol": symbol})

    def download_contracts(self, symbol, exchange, download_date):
        """
        Download every contract of one product (download_contracts).
        """

        return download_contracts(self.ib, symbol, exchange, download_date)

    def read_contracts(self, path):
        """
        Contracts of one CONTRACT_DETAILS file, IBKR field names (read_bronze).
        """

        contracts, _ = read_bronze(path)

        return contracts

    def last_trade_date(self, contract):
        """
        Last trade date of one contract row (lastTradeDateOrContractMonth).
        """

        return pd.Timestamp(contract["lastTradeDateOrContractMonth"]).date()

    def contract_filter(self, contract):
        """
        Bronze file-name filter of one contract's bar files: its conId.
        """

        return {"conId": contract["conId"]}

    def download_contract_bars(self, dataset, contract, start, download_date):
        """
        Download the daily bars of one dated contract (download_contract_bars).
        """

        return download_contract_bars(self.ib, dataset, contract, start, download_date)

    def download_contfut_bars(self, symbol, exchange, start, download_date):
        """
        Download the daily bars of one continuous future (download_contfut_bars).
        """

        return download_contfut_bars(self.ib, symbol, exchange, start, download_date)

    def download_contfut_intraday_bars(self, symbol, exchange, bar_minutes, start):
        """
        Download the intraday bars of one continuous future
        (download_contfut_intraday_bars).
        """

        return download_contfut_intraday_bars(self.ib, symbol, exchange, bar_minutes, start)
