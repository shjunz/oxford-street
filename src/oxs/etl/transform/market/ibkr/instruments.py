'''
instruments.py - Instrument and InstrumentIdentifier rows from IBKR contract
details (step MD4).

A dated contract's instrument_id is its IBKR conId. A product's continuous
future, which backtests use, gets instrument_id CONTFUT:{symbol}:{exchange},
because the conId IBKR resolves for a ContFuture is the current dated
contract's and changes at every roll.
'''

# %%
# Imports
import pandas as pd

from oxs.etl.unify import rename_fields

# %%
# Constants

# This provider
PROVIDER = "ibkr"

# Instrument columns (data dictionary: Instrument)
INSTRUMENT_COLUMNS = ["instrument_id", "sec_type", "symbol", "local_symbol", "trading_class",
                      "name", "exchange", "currency", "multiplier", "min_tick", "contract_month",
                      "last_trade_date", "time_zone", "last_trade_time"]

# Years after which a futures code such as ESH5 is used again
CODE_REUSE_YEARS = 10

# IBKR exchange -> exchange_calendars calendar: session dates, close times, trading hours
EXCHANGE_CALENDARS = {"CME": "CMES", "CBOT": "CMES", "NYMEX": "CMES", "COMEX": "CMES",
                      "CFE": "XCBF", "NYBOT": "IEPA", "IPE": "XLON", "EUREX": "XEUR",
                      "OSE.JPN": "XTKS", "HKFE": "XHKG"}

# %%
# Continuous Future IDs

# instrument_id of a product's continuous future
def contfut_id(symbol, exchange):
    """
    instrument_id of one product's continuous future.

    Parameters
    ----------
    symbol : str
        Product symbol.
    exchange : str
        IBKR exchange code.

    Returns
    -------
    instrument_id : str
        CONTFUT:{symbol}:{exchange}.

    Examples
    --------
    >>> contfut_id("ES", "CME")
    'CONTFUT:ES:CME'
    """

    return f"CONTFUT:{symbol}:{exchange}"

# Product of a continuous future id
def contfut_product(instrument_id):
    """
    Symbol and exchange of a continuous future id.

    Parameters
    ----------
    instrument_id : str
        CONTFUT:{symbol}:{exchange}.

    Returns
    -------
    product : tuple of str
        (symbol, exchange).

    Raises
    ------
    ValueError
        If `instrument_id` is not a continuous future id.

    Examples
    --------
    >>> contfut_product("CONTFUT:N225:OSE.JPN")
    ('N225', 'OSE.JPN')
    """

    kind, _, rest = instrument_id.partition(":")
    symbol, _, exchange = rest.partition(":")
    if kind != "CONTFUT" or not symbol or not exchange:
        raise ValueError(f"not a continuous future id (CONTFUT:{{symbol}}:{{exchange}}): {instrument_id!r}")

    return symbol, exchange

# Exchange calendar of a universe
def universe_calendar(members):
    """
    The one exchange calendar every universe member trades on: its sessions,
    trading hours and clock drive a strategy's rebalance times.

    Parameters
    ----------
    members : list of str
        config.yaml universe, CONTFUT:{symbol}:{exchange} each.

    Returns
    -------
    calendar : str
        exchange_calendars name, e.g. "CMES".

    Raises
    ------
    ValueError
        If the universe is empty, a member is not a continuous future id, an
        exchange has no calendar in EXCHANGE_CALENDARS, or the members trade
        on more than one calendar.

    Examples
    --------
    >>> universe_calendar(["CONTFUT:MES:CME", "CONTFUT:MGC:COMEX", "CONTFUT:MYM:CBOT"])
    'CMES'
    >>> universe_calendar(["CONTFUT:MES:CME", "CONTFUT:FDAX:EUREX"])
    Traceback (most recent call last):
    ...
    ValueError: universe trades on more than one exchange calendar: CMES (MES), XEUR (FDAX)
    """

    if not members:
        raise ValueError("universe is empty")
    calendars = {}
    for member in members:
        symbol, exchange = contfut_product(member)
        if exchange not in EXCHANGE_CALENDARS:
            raise ValueError(f"no exchange calendar for {exchange} ({member}); add it to EXCHANGE_CALENDARS")
        calendars.setdefault(EXCHANGE_CALENDARS[exchange], []).append(symbol)
    if len(calendars) > 1:
        raise ValueError("universe trades on more than one exchange calendar: "
                         + ", ".join(f"{c} ({', '.join(s)})" for c, s in sorted(calendars.items())))
    [calendar] = calendars

    return calendar

# %%
# Instruments

# Instrument and InstrumentIdentifier rows
def build_instruments(details):
    """
    Instrument rows of every dated contract and of each product's continuous
    future, and the local-symbol validity of each dated contract.

    Parameters
    ----------
    details : list of tuple
        (rows, downloaded_at) per CONTRACT_DETAILS bronze file, oldest first;
        rows with IBKR field names, downloaded_at a UTC timestamp. The latest
        download of a contract wins.

    Returns
    -------
    instruments : pd.DataFrame
        Index = row number, Columns = INSTRUMENT_COLUMNS; last_trade_date a
        date, empty for continuous futures; time_zone and last_trade_time
        (HH:MM) empty for downloads made before these fields were kept.
    identifiers : pd.DataFrame
        Index = row number, Columns = id_type, id_value, valid_from, valid_to,
        instrument_id, known_from. A local symbol points to its contract from
        CODE_REUSE_YEARS before its last trade date (the day after) to that
        date; known_from is the download time of its first sighting.

    Examples
    --------
    >>> rows = pd.DataFrame({"conId": ["515416632"], "secType": ["FUT"], "symbol": ["ES"],
    ...     "localSymbol": ["ESZ6"], "tradingClass": ["ES"], "longName": ["E-mini S&P 500"],
    ...     "exchange": ["CME"], "currency": ["USD"], "multiplier": ["50"], "minTick": [0.25],
    ...     "contractMonth": ["202612"], "lastTradeDateOrContractMonth": ["20261218"]})
    >>> inst, ids = build_instruments([(rows, pd.Timestamp("2026-12-11", tz="UTC"))])
    >>> print(inst[["instrument_id", "sec_type", "local_symbol", "multiplier"]].to_string(index=False))
     instrument_id sec_type local_symbol  multiplier
         515416632      FUT         ESZ6        50.0
    CONTFUT:ES:CME  CONTFUT         <NA>        50.0
    >>> print(ids[["id_value", "valid_from", "valid_to", "instrument_id"]].to_string(index=False))
    id_value valid_from   valid_to instrument_id
        ESZ6 2016-12-19 2026-12-18     515416632
    """

    # Every dated contract seen, latest download winning; first sighting kept for known_from
    frames = [rows.assign(known_from=downloaded_at) for rows, downloaded_at in details]
    seen = pd.concat(frames, ignore_index=True)
    first_seen = seen.groupby("conId")["known_from"].min()
    latest = seen.drop_duplicates("conId", keep="last").drop(columns="known_from")

    # Dated contracts, standard names
    dated = rename_fields(latest, PROVIDER, "CONTRACT_DETAILS")
    dated["instrument_id"] = dated["instrument_id"].astype("string")
    dated["multiplier"] = pd.to_numeric(dated["multiplier"]).astype(float)
    dated["last_trade_date"] = pd.to_datetime(dated["last_trade_date"], format="%Y%m%d").dt.date
    dated = dated.reindex(columns=INSTRUMENT_COLUMNS).reset_index(drop=True)
    dated = dated.astype({"time_zone": "string", "last_trade_time": "string"})
    dated["last_trade_time"] = dated["last_trade_time"].str[:5]

    # One continuous future per product, described by its latest dated contract
    last = dated.sort_values("last_trade_date").drop_duplicates(["symbol", "exchange"], keep="last")
    cont = last.assign(instrument_id=[contfut_id(s, e) for s, e in zip(last["symbol"], last["exchange"])],
                       sec_type="CONTFUT", local_symbol=pd.NA, contract_month=pd.NA,
                       last_trade_date=pd.NA, last_trade_time=pd.NA)
    instruments = pd.concat([dated, cont], ignore_index=True).astype({"local_symbol": "string",
                                                                      "contract_month": "string",
                                                                      "last_trade_time": "string"})

    # Local symbol validity of each dated contract
    valid_to = pd.to_datetime(dated["last_trade_date"])
    valid_from = valid_to - pd.DateOffset(years=CODE_REUSE_YEARS) + pd.Timedelta(days=1)
    identifiers = pd.DataFrame({"id_type": "local_symbol", "id_value": dated["local_symbol"],
                                "valid_from": valid_from.dt.date, "valid_to": valid_to.dt.date,
                                "instrument_id": dated["instrument_id"],
                                "known_from": dated["instrument_id"].map(first_seen).to_numpy()})

    return instruments, identifiers
