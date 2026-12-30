'''
calendars.py - Trading calendar and roll calendar rows from IBKR contract
details (step MD4): TradingSession, the trading hours of each product per
session date, and RollSchedule, the date each dated contract must be rolled
by. The roll rule is also what oxs.execution.futures_contracts picks the
contract to trade with, so both always agree.
'''

# %%
# Imports
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import exchange_calendars as xcals
import pandas as pd

from oxs.etl.transform.market.ibkr.instruments import EXCHANGE_CALENDARS, contfut_id

# %%
# Constants

# TradingSession and RollSchedule columns (data dictionary: REF-3, REF-4)
SESSION_COLUMNS = ["instrument_id", "session", "kind", "segment", "known_from", "closed", "open_at",
                   "close_at", "time_zone"]
ROLL_COLUMNS = ["instrument_id", "product", "contract_month", "last_trade_date", "rule", "roll_by",
                "next_instrument_id", "computed_at"]

# Contract details field of each kind of trading hours
HOURS_KINDS = {"trading": "tradingHours", "liquid": "liquidHours"}

# One entry of IBKR trading hours: a closed date, or a start and an end (whose date may be left out)
CLOSED_ENTRY = re.compile(r"(\d{8}):CLOSED")
HOURS_ENTRY = re.compile(r"(\d{8}):(\d{4})-(?:(\d{8}):)?(\d{4})")

# Physically delivered products, (symbol, exchange). They roll by the first
# notice day, not the last trade date: IBKR closes physically delivered
# positions before first notice. IBKR contract details have no first notice
# date; for these products it is the last business day of the month before
# the contract month.
FIRST_NOTICE_PRODUCTS = {
    # Metals
    *((s, "COMEX") for s in ("GC", "MGC", "SI", "SIL", "HG", "MHG")), *((s, "NYMEX") for s in ("PL", "PA")),
    # US Treasuries
    *((s, "CBOT") for s in ("ZT", "ZF", "ZN", "TN", "ZB", "UB")),
    # Grains and oilseeds
    *((s, "CBOT") for s in ("ZC", "ZW", "KE", "ZS", "ZM", "ZL", "ZO", "ZR", "YC", "YW", "YK"))}

# Physically delivered products whose first notice day follows another rule,
# not written yet: they are not traded
NO_ROLL_RULE_PRODUCTS = {("LE", "CME"), *((s, "NYBOT") for s in ("KC", "CC", "CT", "OJ"))}

# %%
# Trading Sessions

# Segments of one trading hours text
def parse_hours(text, time_zone):
    """
    Trading segments per session date of one IBKR trading hours text. A
    segment belongs to the date it ends on; one that ends on a weekend or on
    a closed date (a night session before a holiday) belongs to the next
    open weekday.

    Parameters
    ----------
    text : str
        tradingHours or liquidHours of the contract details, e.g.
        "20261227:1700-20261228:1600;20270101:CLOSED".
    time_zone : str
        timeZoneId of the contract details.

    Returns
    -------
    segments : dict of datetime.date to list of tuple
        (open_at, close_at) in UTC per segment, in time order; an empty list
        for a closed date.

    Raises
    ------
    ValueError
        If an entry has another format or ends before it starts.
        If the time zone is unknown.

    Examples
    --------
    >>> hours = parse_hours("20261227:1700-20261228:1600;20270101:CLOSED", "US/Central")
    >>> for session, segments in hours.items():
    ...     print(session, [f"{a:%m-%d %H:%M} {b:%m-%d %H:%M}" for a, b in segments])
    2026-12-28 ['12-27 23:00 12-28 22:00']
    2027-01-01 []
    """

    try:
        zone = ZoneInfo(time_zone)
    except (KeyError, ValueError, OSError):
        raise ValueError(f"unknown time zone {time_zone!r}") from None

    # Closed dates and segments, UTC
    entries = [e.strip() for e in text.split(";") if e.strip()]
    closed, spans = set(), []
    for entry in entries:
        if match := CLOSED_ENTRY.fullmatch(entry):
            closed.add(datetime.strptime(match[1], "%Y%m%d").date())
            continue
        match = HOURS_ENTRY.fullmatch(entry)
        if match is None:
            raise ValueError(f"trading hours entry {entry!r} has an unknown format")
        start = datetime.strptime(match[1] + match[2], "%Y%m%d%H%M").replace(tzinfo=zone)
        end = datetime.strptime((match[3] or match[1]) + match[4], "%Y%m%d%H%M").replace(tzinfo=zone)
        if end <= start:
            raise ValueError(f"trading hours entry {entry!r} ends before it starts")
        spans.append((start, end))

    # Session date of each segment
    segments = {day: [] for day in closed}
    for start, end in sorted(set(spans)):
        day = end.date()
        while day.weekday() >= 5 or day in closed:
            day += timedelta(days=1)
        segments.setdefault(day, []).append((start.astimezone(timezone.utc), end.astimezone(timezone.utc)))

    return dict(sorted(segments.items()))

# TradingSession rows of some downloads
def build_trading_sessions(details):
    """
    TradingSession rows of every product: the hours most of its dated
    contracts have, since a contract about to expire closes early on its last
    day. Contract details downloaded before the trading hours were kept give
    no row. A product whose hours cannot be read is left out with a message,
    so that it does not stop the instruments and bars of the same update.

    Parameters
    ----------
    details : list of tuple
        (rows, downloaded_at) per CONTRACT_DETAILS bronze file, oldest first,
        as build_instruments takes them.

    Returns
    -------
    sessions : pd.DataFrame
        One row per download, product, session, kind and segment. Index = row
        number, Columns = SESSION_COLUMNS; a closed date is one row with
        closed true and no times.

    Examples
    --------
    >>> rows = pd.DataFrame({"symbol": ["ES"], "exchange": ["CME"], "timeZoneId": ["US/Central"],
    ...     "tradingHours": ["20261227:1700-20261228:1600;20270101:CLOSED"],
    ...     "liquidHours": ["20261228:0830-20261228:1500"]})
    >>> sessions = build_trading_sessions([(rows, pd.Timestamp("2026-12-27", tz="UTC"))])
    >>> print(sessions[["instrument_id", "session", "kind", "segment", "closed"]].to_string(index=False))
     instrument_id    session    kind  segment  closed
    CONTFUT:ES:CME 2026-12-28 trading        1   False
    CONTFUT:ES:CME 2027-01-01 trading        1    True
    CONTFUT:ES:CME 2026-12-28  liquid        1   False
    """

    found = []
    for rows, downloaded_at in details:
        if not {"timeZoneId", *HOURS_KINDS.values()} <= set(rows.columns):
            continue
        for (symbol, exchange), contracts in rows.groupby(["symbol", "exchange"]):
            product = contfut_id(symbol, exchange)
            for kind, field in HOURS_KINDS.items():
                known = contracts.dropna(subset=["timeZoneId", field])
                if known.empty:
                    continue
                (text, zone), _ = Counter(zip(known[field], known["timeZoneId"])).most_common(1)[0]
                try:
                    hours = parse_hours(text, zone)
                except ValueError as exc:
                    print(f"MD4 no {kind} sessions of {product}: {exc}")
                    continue
                for session, segments in hours.items():
                    for i, (open_at, close_at) in enumerate(segments or [(None, None)], start=1):
                        found.append((product, session, kind, i, downloaded_at, not segments, open_at, close_at, zone))
    sessions = pd.DataFrame(found, columns=SESSION_COLUMNS)
    for col in ("known_from", "open_at", "close_at"):
        sessions[col] = pd.to_datetime(sessions[col], utc=True)

    return sessions

# %%
# Roll Schedule

# Rule a contract rolls by
def roll_rule(symbol, exchange, contract_month):
    """
    Which date a dated contract rolls by.

    Parameters
    ----------
    symbol, exchange : str
        Product.
    contract_month : str or missing
        "YYYYMM". A physically delivered contract without it rolls by its
        last trade date.

    Returns
    -------
    rule : {"first_notice", "last_trade", "none"}
        "none" for a physically delivered product whose rule is not written yet.

    Examples
    --------
    >>> roll_rule("MGC", "COMEX", "202702"), roll_rule("MES", "CME", "202703"), roll_rule("LE", "CME", "202702")
    ('first_notice', 'last_trade', 'none')
    """

    if (symbol, exchange) in NO_ROLL_RULE_PRODUCTS:
        return "none"
    if (symbol, exchange) in FIRST_NOTICE_PRODUCTS and not pd.isna(contract_month):
        return "first_notice"

    return "last_trade"

# Date a contract must be rolled by
def roll_by(row, cal):
    """
    The date a dated contract must be rolled by: the first notice day for a
    product in FIRST_NOTICE_PRODUCTS, otherwise the last trade date.

    Parameters
    ----------
    row : pd.Series
        Gold instrument row: symbol, exchange, contract_month ("YYYYMM"),
        last_trade_date (date).
    cal : exchange_calendars.ExchangeCalendar
        Calendar of the product.

    Returns
    -------
    day : date
        Last session before the contract month for a physically delivered
        product; the last trade date otherwise.

    Examples
    --------
    >>> from datetime import date
    >>> cal = xcals.get_calendar("CMES")
    >>> row = pd.Series({"symbol": "MGC", "exchange": "COMEX", "contract_month": "202702",
    ...                  "last_trade_date": date(2027, 2, 24)})
    >>> roll_by(row, cal)
    datetime.date(2027, 1, 29)
    >>> roll_by(row.replace({"MGC": "MES", "COMEX": "CME"}), cal)
    datetime.date(2027, 2, 24)
    """

    month = row.get("contract_month")
    if roll_rule(row["symbol"], row["exchange"], month) != "first_notice":
        return row["last_trade_date"]
    first = pd.Timestamp(f"{str(month)[:4]}-{str(month)[4:6]}-01")
    day = cal.date_to_session(min(first - pd.Timedelta(days=1), cal.last_session), direction="previous").date()

    return day

# RollSchedule rows of every dated contract
def build_roll_schedule(instruments, computed_at):
    """
    RollSchedule rows of every dated contract in the instrument table.

    Parameters
    ----------
    instruments : pd.DataFrame
        Whole gold instrument table. Index = row number, Columns =
        INSTRUMENT_COLUMNS.
    computed_at : pd.Timestamp
        UTC time written in each row.

    Returns
    -------
    schedule : pd.DataFrame
        Index = row number, Columns = ROLL_COLUMNS. roll_by is empty for the
        rule "none", next_instrument_id for the last listed contract.

    Raises
    ------
    KeyError
        If a physically delivered product's exchange has no calendar in
        EXCHANGE_CALENDARS.

    Examples
    --------
    >>> from datetime import date
    >>> instruments = pd.DataFrame({"instrument_id": ["1", "2"], "sec_type": "FUT", "symbol": "MGC",
    ...     "exchange": "COMEX", "contract_month": ["202702", "202704"],
    ...     "last_trade_date": [date(2027, 2, 24), date(2027, 4, 28)]})
    >>> schedule = build_roll_schedule(instruments, pd.Timestamp("2026-12-30", tz="UTC"))
    >>> print(schedule[["instrument_id", "rule", "roll_by", "next_instrument_id"]].to_string(index=False))
    instrument_id         rule    roll_by next_instrument_id
                1 first_notice 2027-01-29                  2
                2 first_notice 2027-03-31               <NA>
    """

    dated = instruments[(instruments["sec_type"] == "FUT") & instruments["last_trade_date"].notna()]
    dated = dated.assign(last_trade_date=pd.to_datetime(dated["last_trade_date"]).dt.date)
    dated = dated.sort_values(["symbol", "exchange", "last_trade_date", "instrument_id"], ignore_index=True)
    dated["rule"] = [roll_rule(s, e, m) for s, e, m in zip(dated["symbol"], dated["exchange"], dated["contract_month"])]

    # Calendars that reach the last contract; the default ones end about a year from now
    end = pd.Timestamp(max(dated["last_trade_date"], default=computed_at.date())) + pd.Timedelta(days=31)
    exchanges = dated.loc[dated["rule"] == "first_notice", "exchange"].unique()
    calendars = {e: xcals.get_calendar(EXCHANGE_CALENDARS[e], end=end) for e in exchanges}

    dated["roll_by"] = [None if row["rule"] == "none" else roll_by(row, calendars.get(row["exchange"]))
                        for _, row in dated.iterrows()]
    dated["product"] = [contfut_id(s, e) for s, e in zip(dated["symbol"], dated["exchange"])]
    dated["next_instrument_id"] = dated.groupby("product")["instrument_id"].shift(-1)
    dated["computed_at"] = computed_at

    return dated[ROLL_COLUMNS].astype({"instrument_id": "string", "next_instrument_id": "string"})
