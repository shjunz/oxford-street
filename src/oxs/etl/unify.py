'''
unify.py - Unify raw data into the standard format.
'''

# %%
# Imports
from pathlib import Path

import exchange_calendars as xcals
import pandas as pd
from exchange_calendars.errors import NoSessionsError

# %%
# Standard fields of each gold table (data dictionary: DailyBar, IntradayBar)
STANDARD_FIELDS = {
    "daily_bar": ["instrument_id", "timestamp", "provider", "open", "high", "low", "close",
                  "close_raw", "close_adj", "volume"],
    "intraday_bar": ["instrument_id", "bar_minutes", "timestamp", "provider", "open", "high", "low", "close",
                     "volume"],
}

# %%
# Field Names

# Field renaming
def rename_fields(raw, provider, dataset):
    """
    Rename raw fields to standard field names.

    Parameters
    ----------
    raw : pd.DataFrame
        Raw data of one dataset from one data provider. Index = row number,
        Columns = source field names.
    provider : str
        Data provider of `raw`, e.g. 'ibkr' (case-insensitive).
    dataset : str
        Dataset name of `raw`.

    Returns
    -------
    renamed : pd.DataFrame
        Raw data with standard field names. Index = row number, Columns =
        standard names for mapped fields, source names for the rest.

    Examples
    --------
    >>> raw = pd.DataFrame({"conId": ["515416632"], "date": ["2026-12-11"],
    ...                     "close": [6012.25], "barCount": [1]})
    >>> rename_fields(raw, "IBKR", "ADJUSTED_LAST").columns.tolist()
    ['instrument_id', 'timestamp', 'close_adj', 'barCount']
    """

    # Look up the standard names of this dataset's fields in the provider's
    # field map, src/oxs/etl/provider/{provider}/metadata/field_map.csv
    field_map = pd.read_csv(Path(__file__).parent / "provider" / provider.lower() / "metadata" / "field_map.csv")
    rows = (field_map["provider"] == provider.lower()) & (field_map["dataset"] == dataset)
    mapping = field_map.loc[rows].set_index("source_field")["field"]

    # Rename the mapped fields
    renamed = raw.rename(columns=mapping)

    return renamed

# %%
# Close timestamps of dates
def map_date_timestamps(dates, calendar, strict=True):
    """
    Map dates to UTC close timestamps. Futures can trade on days the exchange
    calendar has no session; with strict=False such a date gets the
    calendar's most common close time on that date.

    Parameters
    ----------
    dates : pd.Series
        Date per row.
    calendar : str
        Exchange calendar code in exchange_calendars.
    strict : bool
        True to raise on a date that is not a session.

    Returns
    -------
    timestamps : pd.Series
        UTC close timestamp per row.

    Raises
    ------
    ValueError
        If a date is not a session of the calendar.

    Examples
    --------
    >>> dates = pd.Series(pd.to_datetime(["2024-01-02", "2024-07-03", "2024-11-29"]))
    >>> map_date_timestamps(dates, "XNYS")
    0   2024-01-02 21:00:00+00:00
    1   2024-07-03 17:00:00+00:00
    2   2024-11-29 18:00:00+00:00
    dtype: datetime64[ns, UTC]
    >>> map_date_timestamps(pd.Series(pd.to_datetime(["2024-01-05", "2024-01-06"])),
    ...                     "XNYS")
    Traceback (most recent call last):
    ...
    ValueError: dates not XNYS sessions: ['2024-01-06']
    >>> map_date_timestamps(pd.Series(pd.to_datetime(["2024-01-06", "2024-01-07"])),
    ...                     "XNYS")
    Traceback (most recent call last):
    ...
    ValueError: dates not XNYS sessions: ['2024-01-06', '2024-01-07']
    >>> map_date_timestamps(pd.Series(pd.to_datetime(["2024-01-05", "2024-01-06"])),
    ...                     "CMES", strict=False)
    0   2024-01-05 22:00:00+00:00
    1   2024-01-06 22:00:00+00:00
    dtype: datetime64[ns, UTC]
    """

    # Get close timestamps of all sessions from the first date to one day after
    # the last, since the calendar needs its start before its end, and map each
    # date to its close timestamp
    try:
        cal = xcals.get_calendar(calendar, start=dates.min(),
                                 end=dates.max() + pd.Timedelta(days=1))
        timestamps = dates.map(cal.closes)

    # No session in the range at all (e.g. only weekend dates), so no date is a
    # session and every date is reported below
    except NoSessionsError:
        timestamps = pd.Series(pd.NaT, index=dates.index, dtype="datetime64[ns, UTC]")

    # Check every date is a session, or give non-sessions the usual close time
    missing = timestamps.isna() & dates.notna()
    if missing.any() and not strict:
        cal = xcals.get_calendar(calendar)
        usual = cal.closes.dt.tz_convert(cal.tz).dt.time.mode()[0]
        local = (dates[missing].dt.normalize() + pd.Timedelta(hours=usual.hour, minutes=usual.minute))
        timestamps = timestamps.copy()
        timestamps[missing] = local.dt.tz_localize(cal.tz).dt.tz_convert("UTC")
        return timestamps
    if missing.any():
        raise ValueError(f"dates not {calendar} sessions: {dates[missing].dt.strftime('%Y-%m-%d').unique().tolist()}")

    return timestamps
