"""
test_unify.py - Unit tests of oxs.etl.unify: field renaming and close timestamps.
"""

# %%
# Imports
import exchange_calendars as xcals
import pandas as pd
import pytest

from oxs.etl.unify import STANDARD_FIELDS, map_date_timestamps, rename_fields

# %%
# Field Names

def test_rename_fields_keeps_unmapped_columns():
    """
    Mapped IBKR fields get standard names; other columns keep their names.
    """

    raw = pd.DataFrame({"conId": ["1002"], "date": ["2026-12-11"], "open": [1.0], "close": [2.0],
                        "barCount": [3]})
    renamed = rename_fields(raw, "ibkr", "TRADES")
    assert renamed.columns.tolist() == ["instrument_id", "timestamp", "open", "close", "barCount"]

def test_rename_fields_is_per_dataset():
    """
    The same source field maps differently per dataset: close is close in
    TRADES and close_adj in ADJUSTED_LAST.
    """

    raw = pd.DataFrame({"close": [1.0]})
    assert rename_fields(raw, "ibkr", "TRADES").columns.tolist() == ["close"]
    assert rename_fields(raw, "IBKR", "ADJUSTED_LAST").columns.tolist() == ["close_adj"]

def test_rename_fields_unknown_dataset_changes_nothing():
    """
    A dataset missing from field_map.csv leaves every column as it is.
    """

    raw = pd.DataFrame({"conId": ["1"], "date": ["2026-12-11"]})
    assert rename_fields(raw, "ibkr", "NO_SUCH_DATASET").columns.tolist() == ["conId", "date"]

def test_contract_details_cover_instrument_columns():
    """
    The CONTRACT_DETAILS fields the download keeps rename to exactly the
    Instrument columns.
    """

    from oxs.etl.extraction.market.ibkr.extract_ibkr import CONTRACT_FIELDS, DETAIL_FIELDS
    from oxs.etl.transform.market.ibkr.instruments import INSTRUMENT_COLUMNS

    raw = pd.DataFrame(columns=CONTRACT_FIELDS + DETAIL_FIELDS)
    renamed = rename_fields(raw, "ibkr", "CONTRACT_DETAILS")
    assert sorted(renamed.columns) == sorted(INSTRUMENT_COLUMNS)

def test_standard_daily_bar_fields():
    """
    DailyBar has the key, the provider and the price columns of the data dictionary.
    """

    assert STANDARD_FIELDS["daily_bar"][:3] == ["instrument_id", "timestamp", "provider"]
    assert {"close_raw", "close_adj", "volume"} <= set(STANDARD_FIELDS["daily_bar"])

# %%
# Close Timestamps

def test_map_date_timestamps_uses_session_closes():
    """
    Each session date maps to its UTC close on the calendar, early closes included.
    """

    cal = xcals.get_calendar("CMES")
    days = pd.Series(pd.to_datetime(["2026-11-25", "2026-11-27", "2026-12-24"]))
    expected = [cal.session_close(d) for d in days]
    assert map_date_timestamps(days, "CMES").tolist() == expected

def test_map_date_timestamps_keeps_missing_dates():
    """
    A missing date gives a missing timestamp, not an error.
    """

    days = pd.Series(pd.to_datetime(["2024-01-02", None]))
    out = map_date_timestamps(days, "XNYS")
    assert out.iloc[0] == pd.Timestamp("2024-01-02 21:00", tz="UTC") and pd.isna(out.iloc[1])

def test_map_date_timestamps_non_strict_only_fills_non_sessions():
    """
    With strict=False a non-session gets the usual close time and a session
    keeps its own (here an early close).
    """

    cal = xcals.get_calendar("CMES")
    days = pd.Series(pd.to_datetime(["2026-12-24", "2026-12-26"]), index=[10, 11])
    out = map_date_timestamps(days, "CMES", strict=False)
    assert out.index.tolist() == [10, 11]
    assert out[10] == cal.session_close("2026-12-24")
    assert out[11] == pd.Timestamp("2026-12-26 16:00", tz="America/Chicago").tz_convert("UTC")

def test_map_date_timestamps_strict_raises():
    """
    A Saturday is not a session in strict mode.
    """

    with pytest.raises(ValueError, match="2026-12-12"):
        map_date_timestamps(pd.Series(pd.to_datetime(["2026-12-11", "2026-12-12"])), "CMES")
