"""
test_calendars.py - Unit tests of oxs.etl.transform.market.ibkr.calendars:
IBKR trading hours, TradingSession rows, the roll rule and RollSchedule rows.
"""

# %%
# Imports
from datetime import date

import exchange_calendars as xcals
import pandas as pd
import pytest

from oxs.etl.transform.market.ibkr.calendars import (ROLL_COLUMNS, SESSION_COLUMNS, build_roll_schedule,
                                                     build_trading_sessions, parse_hours, roll_by)
from oxs.etl.transform.market.transform_market import with_dropped_segments
from oxs.execution import execution_trade_contracts

# %%
# Constants

# Two download times
T0, T1 = pd.Timestamp("2026-12-11 22:30", tz="UTC"), pd.Timestamp("2026-12-14 22:30", tz="UTC")

# One download with the evening and the day segment of 2026-12-28, and a later one without the day segment
BOTH_SEGMENTS, EVENING_ONLY = "20261227:1900-20261228:0745;20261228:0830-20261228:1320", "20261227:1900-20261228:0745"

# %%
# Helpers

# Contract details rows with trading hours
def _details(*trading, zone="US/Central"):
    """
    CONTRACT_DETAILS rows of ES contracts, one per trading hours text, without liquid hours.
    """

    return pd.DataFrame({"symbol": "ES", "exchange": "CME", "timeZoneId": zone, "tradingHours": list(trading),
                         "liquidHours": None})

# Gold instrument rows of some dated contracts
def _instruments(*contracts):
    """
    Instrument rows from (instrument_id, symbol, exchange, contract month, last trade date) tuples.
    """

    rows = pd.DataFrame(contracts, columns=["instrument_id", "symbol", "exchange", "contract_month", "last_trade_date"])

    return rows.assign(sec_type="FUT", local_symbol=rows["symbol"] + rows["contract_month"], multiplier=1.0, min_tick=0.1)

# %%
# Trading Hours

def test_parse_hours_two_segments_in_one_session():
    """
    A night segment and a day segment ending on the same date are one session, in time order.
    """

    hours = parse_hours("20261228:0830-20261228:1320;20261227:1900-20261228:0745", "US/Central")
    assert list(hours) == [date(2026, 12, 28)]
    assert [f"{a:%d %H:%M}-{b:%d %H:%M}" for a, b in hours[date(2026, 12, 28)]] == \
        ["28 01:00-28 13:45", "28 14:30-28 19:20"]

def test_parse_hours_friday_night_is_monday():
    """
    A segment ending on Saturday belongs to Monday, or to Tuesday if Monday is closed.
    """

    friday_night = "20261211:1715-20261212:0300"
    assert list(parse_hours(friday_night, "Hongkong")) == [date(2026, 12, 14)]
    closed_monday = parse_hours(f"{friday_night};20261214:CLOSED", "Hongkong")
    assert closed_monday[date(2026, 12, 14)] == [] and len(closed_monday[date(2026, 12, 15)]) == 1

def test_parse_hours_end_without_date():
    """
    An end without a date is on the start's date.
    """

    [segment] = parse_hours("20261228:0930-1600", "US/Eastern")[date(2026, 12, 28)]
    assert segment[1] == pd.Timestamp("2026-12-28 21:00", tz="UTC")

@pytest.mark.parametrize("text, zone, message", [
    ("20261228:0930", "US/Eastern", "unknown format"),
    ("20261228:1600-20261228:0930", "US/Eastern", "ends before it starts"),
    ("20261228:0930-20261228:1600", "Nowhere/City", "unknown time zone"),
])
def test_parse_hours_errors(text, zone, message):
    """
    Text or a time zone that cannot be read is an error, never a guess.
    """

    with pytest.raises(ValueError, match=message):
        parse_hours(text, zone)

# %%
# Trading Sessions

def test_sessions_follow_most_contracts():
    """
    The expiring contract closes early on its last day; the product keeps the hours the others have.
    """

    normal = "20261217:1700-20261218:1600"
    sessions = build_trading_sessions([(_details("20261217:1700-20261218:0830", normal, normal), T0)])
    assert sessions.columns.tolist() == SESSION_COLUMNS
    assert sessions["close_at"].tolist() == [pd.Timestamp("2026-12-18 22:00", tz="UTC")]

def test_sessions_of_unreadable_hours_are_left_out(capsys):
    """
    Hours that cannot be read give a message and no row, not an error.
    """

    assert build_trading_sessions([(_details("soon"), T0)]).empty
    assert "MD4 no trading sessions of CONTFUT:ES:CME" in capsys.readouterr().out

@pytest.mark.parametrize("fresh_downloads, stored_downloads", [
    ([(BOTH_SEGMENTS, T0), (EVENING_ONLY, T1)], []), ([(EVENING_ONLY, T1)], [(BOTH_SEGMENTS, T0)])],
    ids=["earlier version in the same rows", "earlier version stored"])
def test_dropped_segment_is_closed(fresh_downloads, stored_downloads):
    """
    A segment only the earlier version had gets a closed row, whether that
    version is in the same rows or already stored.
    """

    fresh, stored = (pd.concat([pd.DataFrame(), *(build_trading_sessions([(_details(hours), at)])
                                                  for hours, at in downloads)], ignore_index=True)
                     for downloads in (fresh_downloads, stored_downloads))
    last = with_dropped_segments(fresh, stored).iloc[-1]
    assert (last["segment"], last["known_from"], last["closed"]) == (2, T1, True) and pd.isna(last["open_at"])

def test_kept_segments_get_no_closed_row():
    """
    Segments the stored version also has stay as they are.
    """

    both = build_trading_sessions([(_details(BOTH_SEGMENTS), T0)])
    assert len(with_dropped_segments(both, both)) == 2

# %%
# Roll Rule

def test_roll_by_without_contract_month():
    """
    A physically delivered product without a contract month falls back to
    its last trade date.
    """

    row = pd.Series({"symbol": "MGC", "exchange": "COMEX", "contract_month": None,
                     "last_trade_date": date(2027, 2, 24)})
    assert roll_by(row, xcals.get_calendar("CMES")) == date(2027, 2, 24)

@pytest.mark.parametrize("symbol, exchange", [("MGC", "COMEX"), ("PL", "NYMEX"), ("ZN", "CBOT"), ("ZC", "CBOT")])
def test_roll_by_first_notice_day(symbol, exchange):
    """
    Metals, Treasuries and grains roll by the last session before the
    contract month, not by the last trade date.
    """

    row = pd.Series({"symbol": symbol, "exchange": exchange, "contract_month": "202703",
                     "last_trade_date": date(2027, 3, 19)})
    assert roll_by(row, xcals.get_calendar("CMES")) == date(2027, 2, 26)

# %%
# Roll Schedule

def test_schedule_columns_and_missing_rule():
    """
    A product whose rule is not written yet has no roll date; the chain of next contracts stays per product.
    """

    schedule = build_roll_schedule(_instruments(
        ("2", "LE", "CME", "202704", date(2027, 4, 30)), ("1", "LE", "CME", "202702", date(2027, 2, 26)),
        ("3", "MES", "CME", "202703", date(2027, 3, 19))), T0).set_index("instrument_id")
    assert schedule.reset_index().columns.tolist() == ROLL_COLUMNS
    assert schedule.loc["1", "rule"] == "none" and pd.isna(schedule.loc["1", "roll_by"])
    assert schedule.loc["1", "next_instrument_id"] == "2" and pd.isna(schedule.loc["3", "next_instrument_id"])

def test_schedule_beyond_the_default_calendar():
    """
    A gold contract years away gets its own first notice day, not the last date of the default calendar.
    """

    schedule = build_roll_schedule(_instruments(("1", "MGC", "COMEX", "203112", date(2031, 12, 29))), T0)
    assert schedule["roll_by"].tolist() == [date(2031, 11, 28)]

def test_schedule_of_no_contracts():
    """
    An instrument table without dated contracts gives an empty schedule.
    """

    assert build_roll_schedule(_instruments(), T0).empty

@pytest.mark.parametrize("day", [date(2027, 1, 28), date(2027, 1, 29), date(2027, 2, 1)])
def test_schedule_agrees_with_the_contract_traded(day):
    """
    The contract execution_trade_contracts picks with roll_days 0 is the
    first one whose stored roll date is after the execution session.
    """

    instruments = _instruments(("1", "MGC", "COMEX", "202702", date(2027, 2, 24)),
                               ("2", "MGC", "COMEX", "202704", date(2027, 4, 28)))
    schedule = build_roll_schedule(instruments, T0)
    contracts, _ = execution_trade_contracts(["CONTFUT:MGC:COMEX"], instruments, day, "CMES", roll_days=0)
    assert contracts["CONTFUT:MGC:COMEX"]["instrument_id"] == \
        schedule.loc[[d > day for d in schedule["roll_by"]], "instrument_id"].iloc[0]
