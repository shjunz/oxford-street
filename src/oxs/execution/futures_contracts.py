'''
futures_contracts.py - Which dated contract each universe member trades, and
what the contracts held are.

The universe lists continuous futures (CONTFUT:{symbol}:{exchange}); orders
go to a dated contract of the product. execution_trade_contracts picks the
nearest contract that still has more than paper.roll_days sessions to its
roll date, so a position rolls roll_days sessions before it: the
old contract is closed (reason "roll") and the new one opened in the same
round. The roll date is the last trade date, or the first notice day for a
physically delivered product (FIRST_NOTICE_PRODUCTS, e.g. MGC). Contracts
come from the public gold instrument table (step MD4, from IBKR contract
details).
'''

# %%
# Imports
from datetime import timedelta

import pandas as pd

from oxs.etl.transform.market.ibkr.instruments import contfut_id, contfut_product

# %%
# Constants

# config.yaml paper.roll_days default: sessions before the roll date at which to roll
ROLL_DAYS = 5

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
# Contracts

# Contract attributes used for orders
def _info(row):
    """
    The attributes of one gold instrument row that orders need.

    Parameters
    ----------
    row : pd.Series
        Row of the gold instrument table (a dated contract).

    Returns
    -------
    info : dict
        instrument_id, symbol (localSymbol), product (CONTFUT id),
        multiplier, min_tick, last_trade_date.
    """

    info = {"instrument_id": str(row["instrument_id"]), "symbol": str(row["local_symbol"]),
            "product": contfut_id(row["symbol"], row["exchange"]),
            "multiplier": float(row["multiplier"]), "min_tick": float(row["min_tick"]),
            "last_trade_date": pd.Timestamp(row["last_trade_date"]).date()}

    return info

# Date a contract must be rolled by
def _roll_by(row, cal):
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
    >>> import exchange_calendars as xcals
    >>> from datetime import date
    >>> cal = xcals.get_calendar("CMES")
    >>> row = pd.Series({"symbol": "MGC", "exchange": "COMEX", "contract_month": "202702",
    ...                  "last_trade_date": date(2027, 2, 24)})
    >>> _roll_by(row, cal)
    datetime.date(2027, 1, 29)
    >>> _roll_by(row.replace({"MGC": "MES", "COMEX": "CME"}), cal)
    datetime.date(2027, 2, 24)
    """

    last = row["last_trade_date"]
    month = row.get("contract_month")
    if (row["symbol"], row["exchange"]) not in FIRST_NOTICE_PRODUCTS or pd.isna(month):
        return last
    first = pd.Timestamp(f"{str(month)[:4]}-{str(month)[4:6]}-01")
    day = cal.date_to_session(min(first - pd.Timedelta(days=1), cal.last_session), direction="previous").date()

    return day

# Dated contract of each universe member
def execution_trade_contracts(members, instruments, exec_session, calendar, roll_days=ROLL_DAYS):
    """
    The dated contract each member trades on the execution session: the
    nearest one with more than `roll_days` sessions after `exec_session` up
    to and including its roll date (_roll_by: first notice day for
    physically delivered products, else the last trade date).

    Parameters
    ----------
    members : list of str
        Universe members with a target, CONTFUT:{symbol}:{exchange} each.
    instruments : pd.DataFrame
        Gold instrument table: instrument_id, sec_type, symbol, local_symbol,
        exchange, multiplier, min_tick, last_trade_date.
    exec_session : date
        Execution session.
    calendar : str
        exchange_calendars name, for counting sessions.
    roll_days : int
        config.yaml paper.roll_days.

    Returns
    -------
    contracts : dict of str to dict
        Member -> _info of its contract.
    failures : list of str
        One line per member without a contract to trade.

    Examples
    --------
    >>> from datetime import date
    >>> instruments = pd.DataFrame({
    ...     "instrument_id": ["815824257", "793356225"], "sec_type": ["FUT", "FUT"],
    ...     "symbol": ["MES", "MES"], "local_symbol": ["MESZ6", "MESH7"], "exchange": ["CME", "CME"],
    ...     "multiplier": [5.0, 5.0], "min_tick": [0.25, 0.25],
    ...     "last_trade_date": [date(2026, 12, 18), date(2027, 3, 19)]})
    >>> c, f = execution_trade_contracts(["CONTFUT:MES:CME"], instruments, date(2026, 12, 10), "CMES")
    >>> c["CONTFUT:MES:CME"]["symbol"], f
    ('MESZ6', [])

    Five sessions before the last trade date it rolls to the next contract:

    >>> c, f = execution_trade_contracts(["CONTFUT:MES:CME"], instruments, date(2026, 12, 11), "CMES")
    >>> c["CONTFUT:MES:CME"]["symbol"]
    'MESH7'
    >>> execution_trade_contracts(["CONTFUT:MNQ:CME"], instruments, date(2026, 12, 11), "CMES")[1]
    ['CONTFUT:MNQ:CME: no dated contract in gold with more than 5 sessions to its roll date']

    MGC is physically delivered: it rolls 5 sessions before the first notice
    day (2027-01-29 for MGCG7), weeks before its last trade date:

    >>> gold = pd.DataFrame({
    ...     "instrument_id": ["1", "2"], "sec_type": ["FUT", "FUT"], "symbol": ["MGC", "MGC"],
    ...     "local_symbol": ["MGCG7", "MGCJ7"], "exchange": ["COMEX", "COMEX"],
    ...     "multiplier": [10.0, 10.0], "min_tick": [0.1, 0.1], "contract_month": ["202702", "202704"],
    ...     "last_trade_date": [date(2027, 2, 24), date(2027, 4, 28)]})
    >>> execution_trade_contracts(["CONTFUT:MGC:COMEX"], gold, date(2027, 1, 21), "CMES")[0]["CONTFUT:MGC:COMEX"]["symbol"]
    'MGCG7'
    >>> execution_trade_contracts(["CONTFUT:MGC:COMEX"], gold, date(2027, 1, 22), "CMES")[0]["CONTFUT:MGC:COMEX"]["symbol"]
    'MGCJ7'
    """

    import exchange_calendars as xcals

    cal = xcals.get_calendar(calendar)
    futures = instruments[(instruments["sec_type"] == "FUT") & instruments["last_trade_date"].notna()]
    futures = futures.assign(last_trade_date=pd.to_datetime(futures["last_trade_date"]).dt.date)
    futures = futures[futures["last_trade_date"] > exec_session].sort_values("last_trade_date")

    contracts, failures = {}, []
    for member in members:
        symbol, exchange = contfut_product(member)
        if (symbol, exchange) in NO_ROLL_RULE_PRODUCTS:
            failures.append(f"{member}: physically delivered, but its first notice day rule is not written yet")
            continue
        rows = futures[(futures["symbol"] == symbol) & (futures["exchange"] == exchange)]
        for _, row in rows.iterrows():
            last = min(_roll_by(row, cal), cal.last_session.date())
            left = len(cal.sessions_in_range(exec_session + timedelta(days=1), last))
            if left > int(roll_days):
                contracts[member] = _info(row)
                break
        else:
            failures.append(f"{member}: no dated contract in gold with more than {roll_days} sessions "
                            "to its roll date")

    return contracts, failures

# Attributes of contracts held
def execution_contract_info(instruments, instrument_ids):
    """
    _info of each dated contract found in the gold instrument table.

    Parameters
    ----------
    instruments : pd.DataFrame
        Gold instrument table.
    instrument_ids : list of str
        conIds, e.g. the positions.

    Returns
    -------
    info : dict of str to dict
        conId -> _info; conIds not in gold are left out.

    Examples
    --------
    >>> from datetime import date
    >>> instruments = pd.DataFrame({
    ...     "instrument_id": ["815824257"], "sec_type": ["FUT"], "symbol": ["MES"],
    ...     "local_symbol": ["MESZ6"], "exchange": ["CME"], "multiplier": [5.0],
    ...     "min_tick": [0.25], "last_trade_date": [date(2026, 12, 18)]})
    >>> execution_contract_info(instruments, ["815824257", "1"])["815824257"]["product"]
    'CONTFUT:MES:CME'
    """

    wanted = set(instrument_ids)
    rows = instruments[(instruments["sec_type"] == "FUT") & instruments["instrument_id"].astype(str).isin(wanted)]
    info = {str(r["instrument_id"]): _info(r) for _, r in rows.iterrows()}

    return info
