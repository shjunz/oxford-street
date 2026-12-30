'''
transform_ibkr.py - IBKR bronze files to standard rows (steps MD4, MD5).
IBKRTransform is the MarketTransform that
oxs.etl.transform.market.transform_market builds the gold through.

    MD4 instruments   Instrument and InstrumentIdentifier from contract
                      details (instruments.py), TradingSession and
                      RollSchedule (calendars.py)
    MD5 standardize   bronze bars to DailyBar rows (clean_bars) and
                      IntradayBar rows (clean_intraday_bars), IBKR field
                      names mapped by metadata/field_map.csv
'''

# %%
# Imports
import pandas as pd

from oxs.etl.extraction.market.extract_market import INTRADAY_DATASET
from oxs.etl.extraction.market.ibkr.extract_ibkr import PROVIDER, read_bronze
from oxs.etl.transform.market.ibkr.calendars import build_roll_schedule, build_trading_sessions
from oxs.etl.transform.market.ibkr.instruments import EXCHANGE_CALENDARS, build_instruments, contfut_id
from oxs.etl.transform.market.transform_market import ADJUSTED_COLUMNS, TRADE_COLUMNS
from oxs.etl.unify import STANDARD_FIELDS, map_date_timestamps, rename_fields

# %%
# MD4 Instruments

# Instruments of some contract details files
def instruments(detail_paths):
    """
    Step MD4: Instrument and InstrumentIdentifier rows of some
    CONTRACT_DETAILS files.

    Parameters
    ----------
    detail_paths : list of Path
        CONTRACT_DETAILS files, oldest first.

    Returns
    -------
    instruments, identifiers : pd.DataFrame
        As build_instruments.
    """

    return build_instruments([read_bronze(p) for p in detail_paths])

# Trading calendar of some contract details files
def trading_sessions(detail_paths):
    """
    Step MD4: TradingSession rows of some CONTRACT_DETAILS files.

    Parameters
    ----------
    detail_paths : list of Path
        CONTRACT_DETAILS files, oldest first.

    Returns
    -------
    sessions : pd.DataFrame
        As build_trading_sessions.
    """

    return build_trading_sessions([read_bronze(p) for p in detail_paths])

# %%
# MD5 Standardize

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
    Step MD5: bronze bar files to DailyBar rows, split into the columns from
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
        Index = row number, Columns = instrument_id, timestamp, TRADE_COLUMNS
        (transform_market), known_from.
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

# Standard rows of the bronze intraday bar files
def clean_intraday_bars(paths):
    """
    Step MD5: bronze CONTFUT_INTRADAY files to IntradayBar rows. The
    timestamp is the bar's end (start + bar_minutes), UTC. A row downloaded
    again is kept once per download, so that a rebuild from bronze gives the
    same versions.

    Parameters
    ----------
    paths : list of Path
        Bronze CSV files of CONTFUT_INTRADAY.

    Returns
    -------
    bars : pd.DataFrame
        Index = row number, Columns = STANDARD_FIELDS["intraday_bar"],
        known_from.
    """

    columns = [*STANDARD_FIELDS["intraday_bar"], "known_from"]
    frames = []
    for path in paths:
        rows, downloaded_at = read_bronze(path)
        if rows.empty:
            continue
        bars = rename_fields(rows, PROVIDER, INTRADAY_DATASET)
        bars["instrument_id"] = [contfut_id(s, e) for s, e in zip(bars["symbol"], bars["exchange"])]
        bars["bar_minutes"] = bars["bar_minutes"].astype("int64")
        bars["timestamp"] = (pd.to_datetime(bars["bar_start"], utc=True)
                             + pd.to_timedelta(bars["bar_minutes"], unit="min"))
        bars["provider"] = PROVIDER
        bars["known_from"] = downloaded_at
        frames.append(bars[columns])
    if not frames:
        return pd.DataFrame(columns=columns)

    # Oldest download first, one row per (instrument, bar length, bar end, download)
    rows = pd.concat(frames, ignore_index=True).sort_values("known_from", kind="stable")
    rows[["open", "high", "low", "close", "volume"]] = rows[["open", "high", "low", "close", "volume"]].astype("float64")

    return rows.drop_duplicates(["instrument_id", "bar_minutes", "timestamp", "known_from"],
                                keep="last").reset_index(drop=True)

# %%
# Market Transform

# IBKR as the market data provider of the gold steps
class IBKRTransform:
    """
    MarketTransform of IBKR: the gold steps of
    oxs.etl.transform.market.transform_market call these methods, which
    call the functions of this module.
    """

    provider = PROVIDER

    def instruments(self, detail_paths):
        """
        Instrument and InstrumentIdentifier rows (instruments).
        """

        return instruments(detail_paths)

    def trading_sessions(self, detail_paths):
        """
        TradingSession rows (trading_sessions).
        """

        return trading_sessions(detail_paths)

    def roll_schedule(self, instruments, computed_at):
        """
        RollSchedule rows of the whole instrument table (build_roll_schedule).
        """

        return build_roll_schedule(instruments, computed_at)

    def clean_bars(self, paths, exchanges):
        """
        DailyBar rows split into trade prices and adjusted closes (clean_bars).
        """

        return clean_bars(paths, exchanges)

    def clean_intraday_bars(self, paths):
        """
        IntradayBar rows (clean_intraday_bars).
        """

        return clean_intraday_bars(paths)
