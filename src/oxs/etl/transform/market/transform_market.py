'''
transform_market.py - Market data transform for futures (steps MD4–MD6):
bronze files to gold rows through the MarketTransform of one data provider
(ibkr/transform_ibkr.py IBKRTransform), merged into the public gold.

    MD4 instruments   Instrument and InstrumentIdentifier from the contract
                      details (MarketTransform.instruments), then
                      TradingSession (trading_sessions) and RollSchedule
                      (roll_schedule)
    MD5 standardize   bronze bars to DailyBar and IntradayBar rows
                      (MarketTransform.clean_bars, clean_intraday_bars)
    MD6 public gold   merge into gold/ under the write lock (oxs.etl.gold)

The nightly data update and a rebalance's own update (step RB3) both run it
from oxs.etl.workflow.workflow_md, after the downloads of
oxs.etl.extraction.market.extract_market.
'''

# %%
# Imports
from pathlib import Path
from typing import Protocol

import numpy as np
import pandas as pd

from oxs.etl.extraction.market.extract_market import BAR_DATASETS, INTRADAY_DATASET
from oxs.etl.gold import as_of_rows, gold_lock, loaded_sources, read_table, update_table
from oxs.etl.paths import PROVIDERS_DIR
from oxs.etl.unify import STANDARD_FIELDS
from oxs.runtime import storage

# %%
# Constants

# DailyBar columns from the trade-price bars, and from the adjusted closes
TRADE_COLUMNS = ["open", "high", "low", "close", "close_raw", "volume"]
ADJUSTED_COLUMNS = ["close_adj"]

# %%
# Market Transform

# What the gold steps need from one market data provider
class MarketTransform(Protocol):
    """
    Bronze files of one market data provider to standard rows. IBKRTransform
    implements it; see it for the full docstrings.
    """

    provider: str

    def instruments(self, detail_paths: list[Path]) -> tuple[pd.DataFrame, pd.DataFrame]:
        """
        Instrument and InstrumentIdentifier rows of some contract details files.
        """

    def trading_sessions(self, detail_paths: list[Path]) -> pd.DataFrame:
        """
        TradingSession rows of some contract details files, one version per download.
        """

    def roll_schedule(self, instruments: pd.DataFrame, computed_at: pd.Timestamp) -> pd.DataFrame:
        """
        RollSchedule rows of every dated contract in the instrument table.
        """

    def clean_bars(self, paths: list[Path], exchanges: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame]:
        """
        DailyBar rows of some daily bar files: the trade-price and adjusted halves.
        """

    def clean_intraday_bars(self, paths: list[Path]) -> pd.DataFrame:
        """
        IntradayBar rows of some intraday bar files.
        """

# %%
# MD4 Calendars

# Sessions with the segments an exchange took away
def with_dropped_segments(sessions, stored):
    """
    TradingSession rows plus one closed row for every segment a download no
    longer lists though an earlier download or the gold had it, e.g. when a
    holiday turns two segments into one: a versioned table keeps a key that
    is not in the new rows, so the old segment would stay open.

    Parameters
    ----------
    sessions : pd.DataFrame
        Output of MarketTransform.trading_sessions.
    stored : pd.DataFrame
        Stored trading_session rows of the years of `sessions`; may be empty.

    Returns
    -------
    sessions : pd.DataFrame
        `sessions` and the added rows. Index = row number, Columns as `sessions`.

    Examples
    --------
    >>> from datetime import date
    >>> t0, t1 = pd.Timestamp("2026-12-01", tz="UTC"), pd.Timestamp("2026-12-02", tz="UTC")
    >>> rows = pd.DataFrame({"instrument_id": "CONTFUT:ES:CME", "session": date(2026, 12, 28), "kind": "trading",
    ...     "segment": [1, 2, 1], "known_from": [t0, t0, t1], "closed": False, "open_at": t0, "close_at": t1,
    ...     "time_zone": "US/Central"})
    >>> with_dropped_segments(rows, pd.DataFrame())[["segment", "known_from", "closed"]].tail(1).to_string(header=False)
    '3  2 2026-12-02 00:00:00+00:00  True'
    """

    key = ["instrument_id", "session", "kind"]
    if sessions.empty:
        return sessions

    # Segments per download, and the most any download before it had
    counts = sessions.groupby([*key, "known_from"], as_index=False).agg(
        segments=("segment", "max"), time_zone=("time_zone", "first")).sort_values([*key, "known_from"])
    before = counts.groupby(key)["segments"].transform(lambda s: s.cummax().shift()).fillna(0)
    if len(stored):
        had = stored.groupby(key, as_index=False)["segment"].max().rename(columns={"segment": "had"})
        before = np.maximum(before.to_numpy(), counts.merge(had, on=key, how="left")["had"].fillna(0).to_numpy())
    counts["before"] = np.asarray(before, dtype="int64")

    # One closed row per segment taken away
    dropped = [{**{k: row[k] for k in key}, "segment": n, "known_from": row["known_from"], "closed": True,
                "open_at": pd.NaT, "close_at": pd.NaT, "time_zone": row["time_zone"]}
               for row in counts[counts["before"] > counts["segments"]].to_dict("records")
               for n in range(row["segments"] + 1, row["before"] + 1)]
    if not dropped:
        return sessions
    added = pd.DataFrame(dropped)
    for col in ("known_from", "open_at", "close_at"):
        added[col] = pd.to_datetime(added[col], utc=True)

    return pd.concat([sessions, added[sessions.columns]], ignore_index=True)

# Trading and roll calendars into the public gold
def _update_calendars(transform, detail_paths):
    """
    Step MD4: merge the trading sessions of some contract details files into
    the gold, and recompute the roll schedule of every stored contract. The
    caller holds gold_lock() and has written the instrument table.

    Parameters
    ----------
    transform : MarketTransform
        Data provider's transform.
    detail_paths : list of Path
        CONTRACT_DETAILS files, oldest first.

    Returns
    -------
    counts : dict
        Rows added or changed in trading_session and roll_schedule.
    """

    # Trading sessions, only the years of the new rows
    sessions = transform.trading_sessions(detail_paths)
    stored, _ = read_table("trading_session", pd.to_datetime(sessions["session"]).dt.year.unique())
    counts = {"trading_session": update_table("trading_session", with_dropped_segments(sessions, stored),
                                              detail_paths, stored)}

    # Roll schedule; a row whose dates did not change keeps the time it was first computed at
    instruments, _ = read_table("instrument")
    schedule = transform.roll_schedule(instruments, pd.Timestamp.now(tz="UTC").floor("s"))
    old, _ = read_table("roll_schedule")
    if len(old):
        values = [c for c in schedule.columns if c != "computed_at"]
        same = schedule[values].astype("string").fillna("").merge(
            old[values].astype("string").fillna("").assign(computed_before=old["computed_at"]), on=values, how="left")
        kept = pd.to_datetime(same["computed_before"], utc=True)
        schedule["computed_at"] = kept.where(kept.notna(), schedule["computed_at"])
    counts["roll_schedule"] = update_table("roll_schedule", schedule, detail_paths, old)

    return counts

# %%
# MD6 Daily Bars

# DailyBar rows from both halves and the stored gold
def _daily_bar_rows(trades, adjusted, provider):
    """
    Full DailyBar rows, one per download of (instrument_id, timestamp): the
    trade-price and adjusted halves known at that time. A half not downloaded
    yet is taken from the current gold version, so it does not read as a
    change.

    Parameters
    ----------
    trades, adjusted : pd.DataFrame
        Output of MarketTransform.clean_bars.
    provider : str
        Data provider written in each row.

    Returns
    -------
    bars : pd.DataFrame
        Index = row number, Columns = STANDARD_FIELDS["daily_bar"], known_from.
    stored : pd.DataFrame
        Stored gold rows of the years of `bars`, as read_table gives them,
        for update_table.
    """

    key = ["instrument_id", "timestamp"]
    halves = [(trades, TRADE_COLUMNS, "has_trades"), (adjusted, ADJUSTED_COLUMNS, "has_adjusted")]
    downloads = [half[[*key, "known_from"]].assign(**{has: True}) for half, _, has in halves if len(half)]
    if not downloads:
        return pd.DataFrame(columns=[*STANDARD_FIELDS["daily_bar"], "known_from"]), pd.DataFrame()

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
    bars["provider"] = provider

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

    return bars[[*STANDARD_FIELDS["daily_bar"], "known_from"]], stored

# %%
# MD4–MD6 Gold

# Complete downloads of some datasets
def _bronze_files(provider, datasets):
    """
    Bronze CSV files that have their DownloadRecord; a CSV without one is an
    interrupted download.

    Parameters
    ----------
    provider : str
        Data provider.
    datasets : iterable of str
        Dataset names.

    Returns
    -------
    files : list of Path
        CSV files, sorted.
    """

    bronze = PROVIDERS_DIR / provider / "bronze"

    return sorted(p.with_suffix(".csv") for d in datasets for p in storage.list_files(bronze / d, "*.json"))

# Bronze files not loaded into a gold table yet
def _unloaded(provider, datasets, table):
    """
    Bronze files of some datasets that no CleanRecord of a gold table lists:
    all of them while the table is empty, later the downloads of a run that
    stopped before its gold write.

    Parameters
    ----------
    provider : str
        Data provider.
    datasets : iterable of str
        Dataset names.
    table : str
        Gold table built from them.

    Returns
    -------
    files : list of Path
        CSV files, sorted.
    """

    loaded = loaded_sources(table)

    return [p for p in _bronze_files(provider, datasets) if storage.storage_key(p) not in loaded]

# Contract details to load incrementally
def _new_details(provider, paths):
    """
    CONTRACT_DETAILS files to load: those in `paths` and those not loaded
    yet, with every file downloaded on or after the earliest of them, so the
    latest download of a contract still wins.

    Parameters
    ----------
    provider : str
        Data provider.
    paths : list of Path
        Bronze CSV files of this run.

    Returns
    -------
    files : list of Path
        CSV files, oldest download date first.
    """

    new = {p for p in paths if p.parent.name == "CONTRACT_DETAILS"} | set(_unloaded(provider, ["CONTRACT_DETAILS"], "instrument"))
    if not new:
        return []
    first = min(p.name[:8] for p in new)

    return sorted(set(p for p in _bronze_files(provider, ["CONTRACT_DETAILS"]) if p.name[:8] >= first) | new)

# Instruments of some contract details, merged with the stored ones
def _instrument_rows(transform, detail_paths, incremental):
    """
    Step MD4: Instrument and InstrumentIdentifier rows. Incrementally, a
    contract seen before keeps the known_from of its first sighting, read
    from the stored identifiers.

    Parameters
    ----------
    transform : MarketTransform
        Data provider's transform.
    detail_paths : list of Path
        CONTRACT_DETAILS files, oldest first.
    incremental : bool
        True if `detail_paths` are only the new downloads.

    Returns
    -------
    instruments, identifiers : pd.DataFrame
        As MarketTransform.instruments; empty if `detail_paths` is empty.
    exchanges : pd.Series
        Exchange per instrument_id, stored ones included.
    """

    stored, _ = read_table("instrument") if incremental else (pd.DataFrame(), None)
    if not detail_paths:
        instruments, identifiers = pd.DataFrame(), pd.DataFrame()
    else:
        instruments, identifiers = transform.instruments(detail_paths)
    if incremental and len(identifiers):
        seen, _ = read_table("instrument_identifier")
        if len(seen):
            first = pd.to_datetime(seen.groupby("instrument_id")["known_from"].min(), utc=True)
            earlier = pd.to_datetime(identifiers["instrument_id"].map(first), utc=True)
            identifiers["known_from"] = earlier.where(earlier < identifiers["known_from"], identifiers["known_from"])
    known = pd.concat([f[["instrument_id", "exchange"]] for f in (stored, instruments) if len(f)], ignore_index=True)
    exchanges = (known.drop_duplicates("instrument_id", keep="last").set_index("instrument_id")["exchange"]
                 if len(known) else pd.Series(dtype=object))

    return instruments, identifiers, exchanges

# Instruments and daily bars into the public gold
def build_gold(transform, paths=None, catch_up=False):
    """
    Steps MD4–MD6: instruments from the CONTRACT_DETAILS downloads, DailyBar
    rows from the daily bar files and IntradayBar rows from the intraday bar
    files in `paths`, merged into the public gold under its write lock. The
    bronze files are listed and read under the lock too, so a writer that
    waited for it does not merge an old view of bronze.

    Parameters
    ----------
    transform : MarketTransform
        Data provider's transform, e.g. IBKRTransform.
    paths : list of Path or None
        Bronze CSV files to load; the contract details not loaded yet are
        added (_new_details). Every bronze file if None (a full rebuild).
    catch_up : bool
        True to also load the bronze bar files (daily and intraday) the gold
        has not loaded yet: every file on the first update.

    Returns
    -------
    counts : dict
        Rows added or changed per gold table.
    """

    # Bronze files to load, and their local copies (S3)
    def files():
        if paths is None:
            details, bars = _bronze_files(provider, ["CONTRACT_DETAILS"]), _bronze_files(provider, BAR_DATASETS)
            intraday = _bronze_files(provider, [INTRADAY_DATASET])
        else:
            details = _new_details(provider, paths)
            bars = [p for p in paths if p.parent.name in BAR_DATASETS]
            intraday = [p for p in paths if p.parent.name == INTRADAY_DATASET]
            if catch_up:
                given = set(bars) | set(intraday)
                bars += [p for p in _unloaded(provider, BAR_DATASETS, "daily_bar") if p not in given]
                intraday += [p for p in _unloaded(provider, [INTRADAY_DATASET], "intraday_bar") if p not in given]
        storage.fetch(f for p in [*details, *bars, *intraday] for f in (p, p.with_suffix(".json")))
        return details, bars, intraday

    provider = transform.provider

    # Most of the copying happens before the lock, to hold it for less time
    files()
    with gold_lock(f"data_update_{provider}"):
        detail_paths, bar_paths, intraday_paths = files()

        # MD4 Instruments from the contract details downloads
        instruments, identifiers, exchanges = _instrument_rows(transform, detail_paths, paths is not None)

        # MD5 Standard daily bars from the bar files
        trades, adjusted = transform.clean_bars(bar_paths, exchanges)

        # MD6 Merge into the public gold
        counts = {"instrument": update_table("instrument", instruments, detail_paths),
                  "instrument_identifier": update_table("instrument_identifier", identifiers, detail_paths)}
        if detail_paths:
            counts.update(_update_calendars(transform, detail_paths))
        bars, stored = _daily_bar_rows(trades, adjusted, provider)
        counts["daily_bar"] = update_table("daily_bar", bars, bar_paths, stored)
        if intraday_paths:
            counts["intraday_bar"] = update_table("intraday_bar", transform.clean_intraday_bars(intraday_paths),
                                                  intraday_paths)

    return counts
