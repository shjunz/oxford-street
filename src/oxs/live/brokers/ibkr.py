'''
ibkr.py - Interactive Brokers paper trading adapter, the only code in the repo
that opens IBKR connections (oxs.etl.extraction.market.ibkr downloads data through
connect). Connects to a running TWS or IB Gateway with ib_async and returns
the records in base.py.

What IBKR lacks or does differently, and what this file does about it:
    connection  TWS / IB Gateway must be running and logged into a paper
                account (account id DU...). Every connected account must be a
                paper account, or construction fails.
    clock       No clock or calendar API: the strategy's exchange calendar
                from exchange_calendars (CMES for CME Globex futures;
                base.calendar_clock, calendar_sessions).
    contracts   Futures only. A contract is named by its conId (instrument_id
                in the public gold); positions, prices and orders are keyed
                by it. MOC is not supported on CME futures: the what-if order
                in margin() reports it before anything is sent.
    orders      client_order_id is sent as orderRef. IBKR does not enforce
                unique orderRefs and forgets finished orders after a few days,
                so every order sent is also kept in records/ibkr-orders.json;
                re-runs skip any client_order_id found there or at IBKR.
                Each execution of those orders is kept in
                records/ibkr-fills.json.
    equity      No portfolio history API: each connection during or after a
                session records the previous session's closing equity
                (PreviousDayEquityWithLoanValue) and, after the close, today's
                NetLiquidation, in records/ibkr-equity.csv. A changed value
                adds a new version (known_from / known_to); nothing is
                overwritten.
    positions   IBKR only reports the positions held now: record_positions
                adds a snapshot to records/ibkr-positions.csv before the
                orders of a round and after each session's close.
'''

# %%
# Imports

import atexit
import json
import math
import os
import time as clock_time
from dataclasses import asdict, replace
from datetime import datetime, time, timedelta, timezone

from dotenv import load_dotenv

from oxs.broker_interface.base import (CALENDAR, FAILED_STATUSES, NY, AccountState, AssetInfo, MarginImpact, OrderIntent,
                                   OrderRecord,
                                   calendar_clock, calendar_sessions, order_id_parts, session_closed)
from oxs.runtime import storage

# %%
# Constants

# IBKR paper account ids start with DU (individual) or DF (advisor master)
PAPER_ACCOUNT_PREFIXES = ("DU", "DF")

# Connection defaults: IB Gateway paper port (TWS paper is 7497)
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 4002
DEFAULT_CLIENT_ID = 1
CONNECT_TIMEOUT = 15

# Added to IBKR_{ACCOUNT}_CLIENT_ID per command, so commands that run at the same time on one
# IB Gateway never share a client id (AD-34). On AWS each strategy's base is a multiple of 10
# (10, 20, ...), so strategies never share one either
CLIENT_ID_OFFSETS = {"rebalance": 0, "performance": 1, "status": 2, "halt": 3, "flatten": 4, "data_update": 5}

# reqMarketDataType: 1 live only, 3 live if subscribed else 15-minute delayed
DEFAULT_MARKET_DATA_TYPE = 3

# Seconds to wait for an order to be acknowledged
ORDER_WAIT = 5.0

# Seconds to wait for market data snapshots (latest_prices)
TICKER_WAIT = 15.0

# Fewest days a daily_closes request covers: IBKR answers a one-day request with no data (error 162)
CLOSE_MIN_DAYS = 5

# config.yaml paper.order_type -> IBKR orderType
IB_ORDER_TYPES = {"market": "MKT", "moc": "MOC", "limit": "LMT"}

# Account summary and what-if values are in the account's base currency.
# Spot FX needs an IDEALPRO data subscription, so the USD rate is the last
# close of the CME micro FX future (USD per unit of the base currency).
FX_FUTURES = {"GBP": "M6B", "EUR": "M6E", "AUD": "M6A"}

# Local state under strategy/{name}/records/
ORDERS_FILE = "ibkr-orders.json"
FILLS_FILE = "ibkr-fills.json"
EQUITY_FILE = "ibkr-equity.csv"
POSITIONS_FILE = "ibkr-positions.csv"

# Columns of records/ibkr-equity.csv
EQUITY_COLUMNS = ["session", "known_from", "known_to", "equity", "source"]

# Columns of records/ibkr-positions.csv
POSITION_COLUMNS = ["taken_at", "instrument_id", "session", "slot", "qty", "price", "multiplier", "market_value"]

# IBKR order status -> OrderRecord status (lower-case, see base.OrderRecord)
IB_STATUS = {
    "PendingSubmit": "pending_new",
    "ApiPending": "pending_new",
    "PreSubmitted": "accepted",
    "Submitted": "new",
    "ValidationError": "accepted",   # usually corrected by IBKR and still live
    "ApiUpdate": "new",
    "PendingCancel": "pending_cancel",
    "ApiCancelled": "canceled",
    "Cancelled": "canceled",
    "Filled": "filled",
    "Inactive": "rejected",
}

# One socket per (host, port, client id) per process: IBKR refuses a second
# connection with the same client id
_CONNECTIONS = {}

# %%
# Settings

# Connection settings of one paper account
def settings(account, command="rebalance"):
    """
    Connection settings of one IBKR paper account, from the environment or
    .env:

        IBKR_{ACCOUNT}_ACCOUNT_ID        required, the paper account id DU...
        IBKR_{ACCOUNT}_HOST              default 127.0.0.1
        IBKR_{ACCOUNT}_PORT              default 4002 (IB Gateway paper)
        IBKR_{ACCOUNT}_CLIENT_ID         base client id, default 1
        IBKR_{ACCOUNT}_MARKET_DATA_TYPE  default 3

    The client id is the base plus the command's CLIENT_ID_OFFSETS value.

    Parameters
    ----------
    account : str
        Account name from config.yaml paper.account.
    command : str
        Command that connects, a key of CLIENT_ID_OFFSETS.

    Returns
    -------
    s : dict
        account_id, host, port, client_id, market_data_type.

    Raises
    ------
    RuntimeError
        If IBKR_{ACCOUNT}_ACCOUNT_ID is missing or is not a paper account id.
    KeyError
        If `command` is not a key of CLIENT_ID_OFFSETS.

    Examples
    --------
    >>> os.environ["IBKR_DEMO_ACCOUNT_ID"] = "DU1234567"
    >>> settings("demo")
    {'account_id': 'DU1234567', 'host': '127.0.0.1', 'port': 4002, 'client_id': 1, 'market_data_type': 3}
    >>> settings("demo", "status")["client_id"]
    3
    >>> os.environ["IBKR_DEMO_ACCOUNT_ID"] = "U1234567"
    >>> settings("demo")
    Traceback (most recent call last):
    ...
    RuntimeError: refusing to trade: IBKR_DEMO_ACCOUNT_ID=U1234567 is not a paper account (DU... or DF...)
    >>> del os.environ["IBKR_DEMO_ACCOUNT_ID"]
    """

    offset = CLIENT_ID_OFFSETS[command]
    load_dotenv()
    prefix = f"IBKR_{account.upper()}"
    account_id = os.getenv(f"{prefix}_ACCOUNT_ID", "").strip()
    if not account_id:
        raise RuntimeError(f"set {prefix}_ACCOUNT_ID (the paper account id DU...) in the environment or .env")
    if not account_id.startswith(PAPER_ACCOUNT_PREFIXES):
        raise RuntimeError(f"refusing to trade: {prefix}_ACCOUNT_ID={account_id} is not a paper account (DU... or DF...)")

    s = {
        "account_id": account_id,
        "host": os.getenv(f"{prefix}_HOST", DEFAULT_HOST),
        "port": int(os.getenv(f"{prefix}_PORT", DEFAULT_PORT)),
        "client_id": int(os.getenv(f"{prefix}_CLIENT_ID", DEFAULT_CLIENT_ID)) + offset,
        "market_data_type": int(os.getenv(f"{prefix}_MARKET_DATA_TYPE", DEFAULT_MARKET_DATA_TYPE)),
    }

    return s

# %%
# Helpers

# A usable number or None
def _number(value):
    """
    float(value) if it is a finite number IBKR actually set, else None. IBKR
    marks unset values with NaN or the largest double.

    Parameters
    ----------
    value : float or Decimal or None
        Raw IBKR value.

    Returns
    -------
    x : float or None
        The number, or None.

    Examples
    --------
    >>> import sys
    >>> _number(586.37), _number(float("nan")), _number(sys.float_info.max), _number(None)
    (586.37, None, None, None)
    """

    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(x) or abs(x) > 1e300:
        return None

    return x

# IBKR status -> OrderRecord status
def _status(ib_status, filled, qty):
    """
    OrderRecord status of an IBKR order status.

    Parameters
    ----------
    ib_status : str
        IBKR status, e.g. "Submitted".
    filled : float
        Filled shares.
    qty : float
        Ordered shares.

    Returns
    -------
    status : str
        e.g. "new", "partially_filled", "filled".

    Examples
    --------
    >>> _status("Submitted", 0, 10), _status("Submitted", 4, 10), _status("Inactive", 0, 10)
    ('new', 'partially_filled', 'rejected')
    >>> _status("Something new", 0, 10)
    'something new'
    """

    status = IB_STATUS.get(ib_status, ib_status.lower())
    if status in ("new", "accepted") and 0 < filled < qty:
        status = "partially_filled"

    return status

# %%
# Local Order Ledger

# Read records/ibkr-orders.json
def _load_orders(path):
    """
    Orders kept in the local ledger.

    Parameters
    ----------
    path : Path or None
        records/ibkr-orders.json. None for no ledger.

    Returns
    -------
    orders : dict of str to OrderRecord
        Keyed by client_order_id. Empty if the file does not exist.

    Examples
    --------
    >>> import tempfile
    >>> from pathlib import Path
    >>> path = Path(tempfile.mkdtemp()) / ORDERS_FILE
    >>> _load_orders(path)
    {}
    >>> r = OrderRecord("demo-2024-12-31-SPY-open", "SPY", "buy", 10.0, 10.0, 586.37, "filled",
    ...                 datetime(2024, 12, 31, 15, 0, tzinfo=NY), "2024-12-31", "open",
    ...                 datetime(2024, 12, 31, 16, 5, tzinfo=NY))
    >>> _save_orders(path, {r.client_order_id: r})
    >>> _load_orders(path) == {r.client_order_id: r}
    True
    """

    if path is None or not path.exists():
        return {}
    orders = {}
    for cid, row in json.loads(path.read_text()).items():
        times = {k: datetime.fromisoformat(row[k]) if row.get(k) else None for k in ("submitted_at", "updated_at")}
        session, reason = order_id_parts(cid)
        orders[cid] = OrderRecord(**{"exec_session": session, "reason": reason, **row, **times})

    return orders

# Write records/ibkr-orders.json
def _save_orders(path, orders):
    """
    Write the local ledger.

    Parameters
    ----------
    path : Path or None
        records/ibkr-orders.json. None for no ledger.
    orders : dict of str to OrderRecord
        Keyed by client_order_id.

    Returns
    -------
    None

    Examples
    --------
    See _load_orders.
    """

    if path is None:
        return
    rows = {cid: {**asdict(r), **{k: getattr(r, k).isoformat() if getattr(r, k) else None
                                  for k in ("submitted_at", "updated_at")}}
            for cid, r in sorted(orders.items())}
    storage.save(path, json.dumps(rows, indent=2), "oxs.live.brokers.ibkr")

# Ledger updated with what IBKR reports now
def _merge(ledger, live):
    """
    The ledger with each order IBKR still knows replaced by IBKR's view; the
    ledger's submission time is kept. IBKR reports an order quantity of 0
    for an order completed before this connection, so then the ledger's
    quantity is kept, or the filled quantity for an order not in the ledger.

    Parameters
    ----------
    ledger : dict of str to OrderRecord
        Local ledger.
    live : dict of str to OrderRecord
        Orders IBKR reports now.

    Returns
    -------
    merged : dict of str to OrderRecord
        Keyed by client_order_id.

    Examples
    --------
    >>> sent = OrderRecord("demo-2024-12-31-SPY-open", "SPY", "buy", 10.0, 0.0, None, "accepted",
    ...                    datetime(2024, 12, 31, 15, 0, tzinfo=NY))
    >>> now = replace(sent, filled_qty=10.0, filled_avg_price=586.37, status="filled", submitted_at=None)
    >>> m = _merge({sent.client_order_id: sent}, {now.client_order_id: now})
    >>> m[sent.client_order_id].status, m[sent.client_order_id].submitted_at.hour
    ('filled', 15)
    >>> done = replace(now, qty=0.0)
    >>> _merge({sent.client_order_id: sent}, {done.client_order_id: done})[sent.client_order_id].qty
    10.0
    >>> _merge({}, {done.client_order_id: done})[done.client_order_id].qty
    10.0
    """

    merged = dict(ledger)
    for cid, r in live.items():
        old = ledger.get(cid)
        qty = r.qty or (old.qty if old else 0.0) or r.filled_qty
        merged[cid] = replace(r, qty=qty, submitted_at=(old.submitted_at if old else None) or r.submitted_at)

    return merged

# %%
# Local Fill Ledger

# Read records/ibkr-fills.json
def _load_fills(path):
    """
    Executions kept in the local fill ledger.

    Parameters
    ----------
    path : Path or None
        records/ibkr-fills.json. None for no ledger.

    Returns
    -------
    fills : dict of str to dict
        Keyed by IBKR execId; each value has broker, exec_id,
        client_order_id, qty, price, filled_at, commission. Empty if the
        file does not exist.

    Examples
    --------
    >>> import tempfile
    >>> from pathlib import Path
    >>> path = Path(tempfile.mkdtemp()) / FILLS_FILE
    >>> _load_fills(path)
    {}
    >>> row = {"broker": "ibkr", "exec_id": "0000e0d5.6763b1c2.01.01",
    ...        "client_order_id": "demo-2024-12-31-SPY-open", "qty": 10.0, "price": 586.37,
    ...        "filled_at": "2024-12-31T21:00:01+00:00", "commission": 1.0}
    >>> _save_fills(path, {row["exec_id"]: row})
    >>> _load_fills(path)[row["exec_id"]]["price"]
    586.37
    """

    if path is None or not path.exists():
        return {}
    fills = json.loads(path.read_text())

    return fills

# Write records/ibkr-fills.json
def _save_fills(path, fills):
    """
    Write the local fill ledger, sorted by execId.

    Parameters
    ----------
    path : Path or None
        records/ibkr-fills.json. None for no ledger.
    fills : dict of str to dict
        Keyed by IBKR execId.

    Returns
    -------
    None

    Examples
    --------
    See _load_fills.
    """

    if path is None:
        return
    storage.save(path, json.dumps(dict(sorted(fills.items())), indent=2), "oxs.live.brokers.ibkr")

# %%
# Local Equity History

# Read records/ibkr-equity.csv
def _load_equity(path):
    """
    Every recorded version of the closing equity. A file from before
    versioning (columns session, equity) is read with empty known_from /
    known_to and source "legacy".

    Parameters
    ----------
    path : Path or None
        records/ibkr-equity.csv. None for no file.

    Returns
    -------
    versions : pd.DataFrame
        Equity versions. Index = row number, Columns = session, known_from,
        known_to, equity, source. session is a Timestamp; known_from and
        known_to are UTC Timestamps, NaT for none.

    Examples
    --------
    >>> import tempfile
    >>> from pathlib import Path
    >>> path = Path(tempfile.mkdtemp()) / EQUITY_FILE
    >>> len(_load_equity(path))
    0
    >>> _ = path.write_text("session,equity\\n2024-12-30,100000.0\\n")
    >>> _load_equity(path)[["session", "equity", "source"]]
         session    equity  source
    0 2024-12-30  100000.0  legacy
    """

    import pandas as pd

    if path is None or not path.exists():
        return pd.DataFrame({"session": pd.Series(dtype="datetime64[ns]"),
                             "known_from": pd.Series(dtype="datetime64[ns, UTC]"),
                             "known_to": pd.Series(dtype="datetime64[ns, UTC]"),
                             "equity": pd.Series(dtype=float), "source": pd.Series(dtype=str)})
    df = pd.read_csv(path)
    if "known_from" not in df.columns:
        df = df.assign(known_from=None, known_to=None, source="legacy")
    # Dates also for a file with only the header, which read_csv gives as text columns
    df["session"] = pd.to_datetime(df["session"])
    for col in ("known_from", "known_to"):
        df[col] = pd.to_datetime(df[col], utc=True)
    df["equity"] = df["equity"].astype(float)
    versions = df[EQUITY_COLUMNS].sort_values(["session", "known_from"], na_position="first").reset_index(drop=True)

    return versions

# Write records/ibkr-equity.csv
def _save_equity(path, versions):
    """
    Write every equity version, sorted by (session, known_from).

    Parameters
    ----------
    path : Path or None
        records/ibkr-equity.csv. None for no file.
    versions : pd.DataFrame
        Equity versions. Index = row number, Columns = session, known_from,
        known_to, equity, source.

    Returns
    -------
    None

    Examples
    --------
    See _equity_versions.
    """

    if path is None:
        return
    out = versions.sort_values(["session", "known_from"], na_position="first").copy()
    out["session"] = out["session"].dt.strftime("%Y-%m-%d")
    for col in ("known_from", "known_to"):
        out[col] = out[col].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    storage.save(path, out[EQUITY_COLUMNS].to_csv(index=False), "oxs.live.brokers.ibkr")

# Add a version if the value changed
def _equity_versions(versions, session, equity, source, now):
    """
    Equity versions with a new value for one session: unchanged if the
    session's current version already holds it; else the current version
    gets known_to = now and a new version is added.

    Parameters
    ----------
    versions : pd.DataFrame
        Equity versions. Index = row number, Columns = session, known_from,
        known_to, equity, source.
    session : pd.Timestamp
        The session.
    equity : float
        Closing equity in USD.
    source : str
        "NetLiquidation" or "PreviousDayEquityWithLoanValue".
    now : pd.Timestamp
        Write time, UTC.

    Returns
    -------
    versions : pd.DataFrame
        Same columns, with at most one row added.

    Examples
    --------
    >>> import tempfile
    >>> import pandas as pd
    >>> from pathlib import Path
    >>> v = _load_equity(None)
    >>> day = pd.Timestamp("2024-12-30")
    >>> v = _equity_versions(v, day, 100000.0, "NetLiquidation", pd.Timestamp("2024-12-30 21:05", tz="UTC"))
    >>> v = _equity_versions(v, day, 100000.0, "PreviousDayEquityWithLoanValue", pd.Timestamp("2024-12-31 15:00", tz="UTC"))
    >>> v = _equity_versions(v, day, 100003.5, "PreviousDayEquityWithLoanValue", pd.Timestamp("2024-12-31 21:05", tz="UTC"))
    >>> path = Path(tempfile.mkdtemp()) / EQUITY_FILE
    >>> _save_equity(path, v)
    >>> print(path.read_text().strip())
    session,known_from,known_to,equity,source
    2024-12-30,2024-12-30T21:05:00Z,2024-12-31T21:05:00Z,100000.0,NetLiquidation
    2024-12-30,2024-12-31T21:05:00Z,,100003.5,PreviousDayEquityWithLoanValue
    """

    import pandas as pd

    current = (versions["session"] == session) & versions["known_to"].isna()
    if current.any() and abs(float(versions.loc[current, "equity"].iloc[-1]) - equity) < 0.005:
        return versions
    versions = versions.copy()
    versions.loc[current, "known_to"] = now
    row = pd.DataFrame({"session": [session], "known_from": [now],
                        "known_to": pd.Series([pd.NaT], dtype="datetime64[ns, UTC]"),
                        "equity": [float(equity)], "source": [source]})
    versions = pd.concat([versions, row], ignore_index=True) if len(versions) else row

    return versions

# %%
# Local Position History

# Add rows to records/ibkr-positions.csv
def _append_positions(path, rows):
    """
    Add position snapshot rows at the end of the file. The rows already there
    are kept byte for byte.

    Parameters
    ----------
    path : Path or None
        records/ibkr-positions.csv. None for no file.
    rows : pd.DataFrame
        New rows. Index = row number, Columns = taken_at, instrument_id,
        session, slot, qty, price, multiplier, market_value.

    Returns
    -------
    None

    Examples
    --------
    >>> import tempfile
    >>> import pandas as pd
    >>> from pathlib import Path
    >>> path = Path(tempfile.mkdtemp()) / POSITIONS_FILE
    >>> row = ["2026-12-14T20:45:03Z", "793356225", "2026-12-14", "14:45", 2, 7050.0, 5.0, 70500.0]
    >>> _append_positions(path, pd.DataFrame([row], columns=POSITION_COLUMNS))
    >>> row = ["2026-12-14T22:05:00Z", "793356225", "2026-12-14", None, 0, 7060.0, 5.0, 0.0]
    >>> _append_positions(path, pd.DataFrame([row], columns=POSITION_COLUMNS))
    >>> print(path.read_text().strip())
    taken_at,instrument_id,session,slot,qty,price,multiplier,market_value
    2026-12-14T20:45:03Z,793356225,2026-12-14,14:45,2,7050.0,5.0,70500.0
    2026-12-14T22:05:00Z,793356225,2026-12-14,,0,7060.0,5.0,0.0
    """

    if path is None or rows.empty:
        return
    before = path.read_text() if path.exists() else ""
    body = before + rows[POSITION_COLUMNS].to_csv(index=False, header=not before, lineterminator="\n")
    storage.save(path, body, "oxs.live.brokers.ibkr")

# %%
# Connection

# Shared socket to TWS / IB Gateway
def connect(s):
    """
    Connect to TWS / IB Gateway, reusing this process's open socket with the
    same host, port and client id.

    Parameters
    ----------
    s : dict
        Output of settings.

    Returns
    -------
    ib : ib_async.IB
        Connected client.

    Raises
    ------
    RuntimeError
        If the gateway is logged into a live account or not into s["account_id"].

    Examples
    --------
    Needs a running IB Gateway logged into the paper account:

    >>> ib = connect(settings("STRATEGY_EXAMPLE"))  # doctest: +SKIP
    """

    from ib_async import IB

    key = (s["host"], s["port"], s["client_id"])
    ib = _CONNECTIONS.get(key)
    if ib is not None and ib.isConnected():
        return ib

    # Connect, then refuse anything that is not the configured paper account
    ib = IB()
    ib.connect(s["host"], s["port"], clientId=s["client_id"], timeout=CONNECT_TIMEOUT,
               account=s["account_id"])
    accounts = ib.managedAccounts()
    live = [a for a in accounts if not a.startswith(PAPER_ACCOUNT_PREFIXES)]
    if live or s["account_id"] not in accounts:
        ib.disconnect()
        raise RuntimeError(f"refusing to trade: gateway at {s['host']}:{s['port']} manages {accounts}, "
                           f"expected paper account {s['account_id']}")
    ib.reqMarketDataType(s["market_data_type"])
    _CONNECTIONS[key] = ib

    return ib

# Close every socket at exit
@atexit.register
def _disconnect_all():
    """
    Disconnect every open socket; runs at interpreter exit.

    Parameters
    ----------
    None

    Returns
    -------
    None

    Examples
    --------
    >>> _disconnect_all()
    """

    for ib in _CONNECTIONS.values():
        if ib.isConnected():
            ib.disconnect()
    _CONNECTIONS.clear()

# %%
# IBKR Broker

# IBKR paper trading client
class IBKRBroker:
    """
    IBKR paper trading client, implementing base.Broker. Construction fails
    unless the gateway is logged into the configured paper account. ib_async
    is imported inside the methods, so the rest of oxs.live works without it.

    Parameters
    ----------
    account : str
        Account name from config.yaml paper.account.
    mode : str
        Must be "paper".
    state_dir : Path or None
        Folder for ibkr-orders.json, ibkr-fills.json, ibkr-equity.csv and
        ibkr-positions.csv, normally strategy/{name}/records. None keeps no
        local state.
    calendar : str
        exchange_calendars name of the strategy's universe, e.g. "CMES".
    """

    def __init__(self, account, mode="paper", state_dir=None, calendar=CALENDAR, command="rebalance"):
        """
        Connect to the gateway, sync the local order ledger and record equity.

        Parameters
        ----------
        account : str
            Account name from config.yaml paper.account.
        mode : str
            Must be "paper".
        state_dir : Path or None
            Folder for the local order ledger and equity history.
        calendar : str
            exchange_calendars name for the clock and the sessions.
        command : str
            Command that connects, a key of CLIENT_ID_OFFSETS; picks the client id.

        Returns
        -------
        None

        Raises
        ------
        ValueError
            If `mode` is not "paper".
        RuntimeError
            If the settings are missing, or the gateway is not logged into
            the paper account.

        Examples
        --------
        Needs a running IB Gateway logged into the paper account:

        >>> broker = IBKRBroker("STRATEGY_EXAMPLE")  # doctest: +SKIP
        >>> IBKRBroker("STRATEGY_EXAMPLE", mode="live")
        Traceback (most recent call last):
        ...
        ValueError: IBKRBroker only supports mode='paper'
        """

        # Paper only
        if mode != "paper":
            raise ValueError("IBKRBroker only supports mode='paper'")

        s = settings(account, command)
        self._account = s["account_id"]
        self._calendar = calendar
        self._ib = connect(s)

        # Gateway time minus local time, read once: a second reqCurrentTime on
        # the same socket never gets an answer (TWS 2026-12, ib_async 2.1.0)
        server = self._ib.reqCurrentTime()
        server = server if server.tzinfo else server.replace(tzinfo=timezone.utc)
        self._offset = server - datetime.now(timezone.utc)
        self._fx = None
        self._contracts = {}
        self._orders_path = state_dir / ORDERS_FILE if state_dir is not None else None
        self._fills_path = state_dir / FILLS_FILE if state_dir is not None else None
        self._equity_path = state_dir / EQUITY_FILE if state_dir is not None else None
        self._positions_path = state_dir / POSITIONS_FILE if state_dir is not None else None

        # Bring the local state up to date while IBKR still remembers
        self._sync_orders(None)
        self._record_equity()

    # Market clock
    def clock(self):
        """
        Market clock at the gateway's time (local time plus the offset read
        when connecting), from the strategy's exchange calendar.

        Parameters
        ----------
        None

        Returns
        -------
        clock : MarketClock
            .timestamp, .is_open, .next_open, .next_close.

        Examples
        --------
        >>> broker = IBKRBroker("STRATEGY_EXAMPLE")  # doctest: +SKIP
        >>> broker.clock().is_open  # doctest: +SKIP
        False
        """

        now = (datetime.now(timezone.utc) + self._offset).astimezone(NY)
        clock = calendar_clock(now, self._calendar)

        return clock

    # Trading sessions
    def sessions(self, start, end):
        """
        Sessions of the strategy's exchange calendar between two dates.

        Parameters
        ----------
        start, end : date
            First and last calendar date, inclusive.

        Returns
        -------
        sessions : list of date
            Session dates, ascending.

        Examples
        --------
        >>> from datetime import date
        >>> broker = IBKRBroker("STRATEGY_EXAMPLE")  # doctest: +SKIP
        >>> broker.sessions(date(2024, 12, 23), date(2024, 12, 27))  # doctest: +SKIP
        [datetime.date(2024, 12, 23), datetime.date(2024, 12, 24), datetime.date(2024, 12, 26), datetime.date(2024, 12, 27)]
        """

        sessions = calendar_sessions(start, end, self._calendar)

        return sessions

    # Account summary
    def account(self):
        """
        Current account summary. IBKR has no account status or block flags
        in the API: a connected paper account counts as active.

        Parameters
        ----------
        None

        Returns
        -------
        state : AccountState
            NetLiquidation as equity, BuyingPower as buying power.

        Examples
        --------
        >>> broker = IBKRBroker("STRATEGY_EXAMPLE")  # doctest: +SKIP
        >>> broker.account()  # doctest: +SKIP
        AccountState(equity=1000000.0, buying_power=4000000.0, active=True, trading_blocked=False, account_blocked=False, status='DU1234567 connected')
        """

        s = self._summary()
        state = AccountState(s.get("NetLiquidation", 0.0), s.get("BuyingPower", 0.0), True, False, False,
                             f"{self._account} connected")

        return state

    # Open positions
    def positions(self):
        """
        Open futures positions.

        Parameters
        ----------
        None

        Returns
        -------
        positions : dict of str to int
            Contracts held per instrument_id (conId), negative for shorts.

        Examples
        --------
        >>> broker = IBKRBroker("STRATEGY_EXAMPLE")  # doctest: +SKIP
        >>> broker.positions()  # doctest: +SKIP
        {'815824257': 3, '793356225': -1}
        """

        positions = {str(p.contract.conId): int(p.position) for p in self._ib.positions(self._account)
                     if p.contract.secType == "FUT" and p.position}

        return positions

    # Trading permissions of each contract
    def assets(self, instrument_ids):
        """
        What IBKR allows for each contract: tradable if IBKR resolves the
        conId to a futures contract that has not expired. A futures position
        can always be short.

        Parameters
        ----------
        instrument_ids : list of str
            conIds.

        Returns
        -------
        assets : dict of str to AssetInfo
            All False for a contract IBKR does not know or that has expired.

        Examples
        --------
        >>> broker = IBKRBroker("STRATEGY_EXAMPLE")  # doctest: +SKIP
        >>> broker.assets(["815824257", "1"])  # doctest: +SKIP
        {'815824257': AssetInfo(tradable=True, shortable=True, easy_to_borrow=True), '1': AssetInfo(tradable=False, shortable=False, easy_to_borrow=False)}
        """

        contracts = self._qualified(instrument_ids)
        today = datetime.now(NY).strftime("%Y%m%d")
        assets = {}
        for i in instrument_ids:
            c = contracts.get(i)
            live = c is not None and c.secType == "FUT" and c.lastTradeDateOrContractMonth[:8] >= today
            assets[i] = AssetInfo(live, live, live)

        return assets

    # Latest prices
    def latest_prices(self, instrument_ids):
        """
        Latest trade price of each contract (live or 15-minute delayed,
        depending on the market data subscription); the midpoint or the last
        close if there is no trade. A contract the snapshot gives no price
        for (delayed data is not always sent, e.g. at weekends) gets the
        close of its latest daily bar from the historical data, which is free.

        Parameters
        ----------
        instrument_ids : list of str
            conIds.

        Returns
        -------
        prices : dict of str to float
            Latest price per contract. Contracts without a price are left out.

        Examples
        --------
        >>> broker = IBKRBroker("STRATEGY_EXAMPLE")  # doctest: +SKIP
        >>> broker.latest_prices(["815824257"])  # doctest: +SKIP
        {'815824257': 7068.75}
        """

        contracts = self._qualified(instrument_ids)
        if not contracts:
            return {}
        # A delayed snapshot can stay unanswered (no timeout in reqTickers): wait TICKER_WAIT
        # seconds, then use what arrived
        import asyncio
        from ib_async import util

        try:
            got = util.run(asyncio.wait_for(self._ib.reqTickersAsync(*contracts.values()), TICKER_WAIT))
        except asyncio.TimeoutError:
            got = [t for t in (self._ib.ticker(c) for c in contracts.values()) if t is not None]
        tickers = {t.contract.conId: t for t in got}

        prices = {}
        for i, c in contracts.items():
            t = tickers.get(c.conId)
            if t is None:
                continue
            for p in (t.last, t.marketPrice(), t.close):
                p = _number(p)
                if p and p > 0:
                    prices[i] = p
                    break

        # No snapshot price: close of the latest daily bar
        for i, c in contracts.items():
            if i not in prices:
                bars = self._ib.reqHistoricalData(c, "", "5 D", "1 day", "TRADES", False)
                p = _number(bars[-1].close) if bars else None
                if p and p > 0:
                    prices[i] = p

        return prices

    # Margin of the planned orders
    def margin(self, intents, order_type):
        """
        Initial margin of the account now and the change each planned order
        would make, from IBKR what-if orders (nothing is sent). Each what-if
        is priced against the current positions, so the changes are added up.

        Parameters
        ----------
        intents : list of OrderIntent
            Planned orders.
        order_type : {"market", "moc", "limit"}
            config.yaml paper.order_type.

        Returns
        -------
        impact : MarginImpact
            InitMarginReq as init_before, the sum of initMarginChange,
            EquityWithLoanValue, and one error per order IBKR refused (for
            example error 387, MOC on a CME future).

        Examples
        --------
        >>> broker = IBKRBroker("STRATEGY_EXAMPLE")  # doctest: +SKIP
        >>> broker.margin([intent], "market")  # doctest: +SKIP
        MarginImpact(init_before=0.0, init_change=4933.59, equity_with_loan=1001714.97, errors=())
        """

        values = self._summary()
        change, errors = 0.0, []
        contracts = self._qualified([o.instrument_id for o in intents])

        # IBKR answers a refused what-if with an error message, not an OrderState
        messages = []
        # Keep the error messages IBKR sends
        def on_error(req_id, code, text, contract):
            messages.append(f"{code} {text}")

        self._ib.errorEvent += on_error
        try:
            for o in intents:
                contract = contracts.get(o.instrument_id)
                if contract is None:
                    errors.append(f"{o.symbol}: IBKR does not know conId {o.instrument_id}")
                    continue
                messages.clear()
                state = self._ib.whatIfOrder(contract, self._order(o, order_type))
                x = _number(getattr(state, "initMarginChange", None))
                if x is None:
                    errors.append(f"{o.symbol}: IBKR what-if refused the {order_type} order: "
                                  + ("; ".join(messages) or "no margin returned"))
                    continue
                change += x * self._usd_rate()
        finally:
            self._ib.errorEvent -= on_error
        impact = MarginImpact(values.get("InitMarginReq", 0.0), round(change, 2),
                              values.get("EquityWithLoanValue", 0.0), tuple(errors))

        return impact

    # Recent orders of one strategy
    def orders_with_prefix(self, prefix, since):
        """
        Orders whose client_order_id starts with a prefix, from the local
        ledger updated with what IBKR reports now.

        Parameters
        ----------
        prefix : str
            client_order_id prefix, e.g. "strategy_example-".
        since : datetime
            Only orders submitted after this time.

        Returns
        -------
        orders : list of OrderRecord
            Matching orders, any status, oldest first.

        Examples
        --------
        >>> broker = IBKRBroker("STRATEGY_EXAMPLE")  # doctest: +SKIP
        >>> orders = broker.orders_with_prefix(
        ...     "strategy_example-", datetime(2024, 12, 1, tzinfo=NY))  # doctest: +SKIP
        >>> [o.client_order_id for o in orders]  # doctest: +SKIP
        ['strategy_example-2024-12-31-SPY-adjust']
        """

        ledger = self._sync_orders(prefix)
        orders = [r for cid, r in ledger.items()
                  if cid.startswith(prefix) and (r.submitted_at is None or r.submitted_at >= since)]
        orders.sort(key=lambda r: r.submitted_at or since)

        return orders

    # Fill ledger rows of some orders
    def fills_with_prefix(self, prefix):
        """
        Executions in records/ibkr-fills.json of the orders whose
        client_order_id starts with a prefix. orders_with_prefix updates the
        file, so call it first.

        Parameters
        ----------
        prefix : str
            client_order_id prefix, e.g. "strategy_example-".

        Returns
        -------
        fills : list of dict
            Ledger rows, oldest first; see _load_fills.

        Examples
        --------
        >>> broker = IBKRBroker("STRATEGY_EXAMPLE")  # doctest: +SKIP
        >>> [f["commission"] for f in broker.fills_with_prefix("strategy_example-")]  # doctest: +SKIP
        [1.24]
        """

        fills = [f for f in _load_fills(self._fills_path).values() if f["client_order_id"].startswith(prefix)]
        fills.sort(key=lambda f: f["filled_at"])

        return fills

    # Daily account equity
    def equity_history(self, start):
        """
        Closing equity of the account on each session since a date: the
        current version in records/ibkr-equity.csv. Only sessions on which
        (or the day after which) the broker connected are present.

        Parameters
        ----------
        start : date
            First session.

        Returns
        -------
        equity : pd.Series
            Index = session dates (Timestamp), values = equity in USD.

        Examples
        --------
        >>> from datetime import date
        >>> broker = IBKRBroker("STRATEGY_EXAMPLE")  # doctest: +SKIP
        >>> broker.equity_history(date(2024, 12, 30))  # doctest: +SKIP
        session
        2024-12-30    100000.00
        2024-12-31    100412.37
        Name: equity, dtype: float64
        """

        import pandas as pd

        versions = _load_equity(self._equity_path)
        current = versions[versions["known_to"].isna()]
        equity = current.groupby("session")["equity"].last().astype(float).rename("equity")
        equity = equity[(equity.index >= pd.Timestamp(start)) & (equity > 0)]

        return equity

    # Position snapshot
    def record_positions(self, taken_at, session, slot, positions, multipliers, prices):
        """
        Add one snapshot to records/ibkr-positions.csv: a row per contract
        held and per contract in `multipliers`, with qty 0 if it is not held.

        Parameters
        ----------
        taken_at : datetime
            When the positions were read, time zone aware.
        session : date
            Trading session.
        slot : str or None
            Rebalance time HH:MM of a snapshot before the orders. None after
            the close.
        positions : dict of str to int
            Contracts held per instrument_id.
        multipliers : dict of str to float
            Contract multiplier per instrument_id. IBKR is asked for the
            multiplier of a contract held that is not in here.
        prices : dict of str to float
            Price per instrument_id.

        Returns
        -------
        left_out : list of str
            instrument_ids not recorded because the price or the multiplier
            is missing.

        Examples
        --------
        >>> from datetime import date
        >>> broker = IBKRBroker("STRATEGY_EXAMPLE")  # doctest: +SKIP
        >>> broker.record_positions(datetime.now(timezone.utc), date(2026, 12, 14), "14:45", {"793356225": 2},
        ...                         {"793356225": 5.0}, {"793356225": 7050.0})  # doctest: +SKIP
        []
        """

        import pandas as pd

        # Contracts held that gold does not know
        unknown = [i for i in positions if i not in multipliers]
        found = {i: _number(c.multiplier) for i, c in self._qualified(unknown, expired=True).items()} if unknown else {}
        multipliers = {**multipliers, **found}

        stamp = taken_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        rows, left_out = [], []
        for i in sorted(set(multipliers) | set(positions)):
            price, multiplier = _number(prices.get(i)), multipliers.get(i)
            if not price or price <= 0 or not multiplier:
                left_out.append(i)
                continue
            qty = positions.get(i, 0)
            rows.append([stamp, i, session.isoformat(), slot, qty, price, multiplier,
                         round(qty * price * multiplier, 2)])
        _append_positions(self._positions_path, pd.DataFrame(rows, columns=POSITION_COLUMNS))

        return left_out

    # Daily closing prices
    def daily_closes(self, instrument_ids, start, end):
        """
        Daily closing price (settlement-day close) of each contract, from IBKR
        TRADES daily bars over all trading hours.

        Parameters
        ----------
        instrument_ids : list of str
            conIds.
        start, end : date
            First and last session, inclusive.

        Returns
        -------
        closes : pd.DataFrame
            Index = session dates (Timestamp), Columns = instrument_ids.

        Raises
        ------
        RuntimeError
            If IBKR has no daily close from `start` to `end` for a contract.

        Examples
        --------
        >>> from datetime import date
        >>> broker = IBKRBroker("STRATEGY_EXAMPLE")  # doctest: +SKIP
        >>> broker.daily_closes(["815824257"], date(2026, 12, 10),
        ...                     date(2026, 12, 11))  # doctest: +SKIP
        instrument_id  815824257
        day
        2026-12-10       7053.00
        2026-12-11       7068.75
        """

        import pandas as pd

        contracts = self._qualified(instrument_ids, expired=True)

        # One request per contract, ending on `end`, at least CLOSE_MIN_DAYS long
        days = max((end - start).days + 1, CLOSE_MIN_DAYS)
        duration = f"{days} D" if days <= 365 else f"{math.ceil(days / 365)} Y"
        columns = {}
        for i, c in contracts.items():
            bars = self._ib.reqHistoricalData(c, endDateTime=f"{end:%Y%m%d} 23:59:59", durationStr=duration,
                                              barSizeSetting="1 day", whatToShow="TRADES", useRTH=False)
            columns[i] = pd.Series({pd.Timestamp(b.date): float(b.close) for b in bars}, dtype=float)
        closes = pd.DataFrame(columns, index=pd.DatetimeIndex([]) if not columns else None, dtype=float)
        closes.index = pd.DatetimeIndex(closes.index)
        closes = closes[(closes.index >= pd.Timestamp(start)) & (closes.index <= pd.Timestamp(end))]

        # Stop if a contract has no close in the period: the P&L would be incomplete
        missing = [i for i in instrument_ids if i not in closes or closes[i].dropna().empty]
        if missing:
            names = ", ".join(f"{contracts[i].localSymbol} ({i})" if i in contracts else f"conId {i} (unknown)"
                              for i in missing)
            raise RuntimeError(f"IBKR returned no daily close for {names} from {start} to {end}")
        closes.index.name, closes.columns.name = "day", "instrument_id"

        return closes

    # Market or market-on-close order
    def submit(self, intent, order_type):
        """
        Submit one market (MKT), market-on-close (MOC) or limit (LMT) order
        for a futures contract, with client_order_id as orderRef. The order goes into the local ledger
        before it is sent, so a crash after sending never leads to a second
        send.

        Parameters
        ----------
        intent : OrderIntent
            The order to send.
        order_type : {"market", "moc", "limit"}
            config.yaml paper.order_type; "limit" uses intent.limit_price.

        Returns
        -------
        status : str
            Order status after IBKR acknowledges it, e.g. "accepted".

        Raises
        ------
        ValueError
            If order_type is not one of IB_ORDER_TYPES.
            If a limit order has no limit price.
            If IBKR does not know the contract.
        RuntimeError
            If IBKR rejects or cancels the order.

        Examples
        --------
        >>> from oxs.broker_interface.base import OrderIntent
        >>> broker = IBKRBroker("STRATEGY_EXAMPLE")  # doctest: +SKIP
        >>> intent = OrderIntent("815824257", "MESZ6", "buy", 2,
        ...                      "strategy_example-2026-12-14T1445-MESZ6-open", 0.3, "open", 5.0)
        >>> broker.submit(intent, "market")  # doctest: +SKIP
        'accepted'
        """

        if order_type not in IB_ORDER_TYPES:
            raise ValueError(f"order_type must be one of {tuple(IB_ORDER_TYPES)}")
        if order_type == "limit" and not intent.limit_price:
            raise ValueError(f"{intent.client_order_id}: limit order without a limit price")
        contract = self._qualified([intent.instrument_id]).get(intent.instrument_id)
        if contract is None:
            raise ValueError(f"{intent.symbol}: IBKR does not know conId {intent.instrument_id}")

        # Ledger first
        now = datetime.now(NY)
        session, _ = order_id_parts(intent.client_order_id)
        pending = OrderRecord(intent.client_order_id, intent.symbol, intent.side, float(intent.qty), 0.0, None,
                              "pending_new", now, session, intent.reason, now, intent.instrument_id,
                              float(intent.multiplier))
        try:
            self._put(pending)
        except storage.StorageError:
            # Not saved in S3: do not send, and take the order out of the ledger again. If
            # that upload fails too, the end of the task uploads the ledger once more
            try:
                self._drop(intent.client_order_id)
            except storage.StorageError as exc:
                print(f"  {intent.client_order_id}: ledger not uploaded yet: {exc}")
            raise

        # Send; a send that fails outright leaves nothing at IBKR, so drop it from the ledger
        order = self._order(intent, order_type)
        try:
            trade = self._ib.placeOrder(contract, order)
        except Exception:
            self._drop(intent.client_order_id)
            raise

        # Wait for IBKR to acknowledge it
        deadline = clock_time.monotonic() + ORDER_WAIT
        while trade.orderStatus.status in ("", "PendingSubmit", "ApiPending") and clock_time.monotonic() < deadline:
            self._ib.sleep(0.2)
        status = _status(trade.orderStatus.status, trade.orderStatus.filled, intent.qty)
        try:
            self._put(replace(pending, status=status, updated_at=datetime.now(NY)))
        except storage.StorageError as exc:
            # The order is sent and S3 has it as pending_new; the end of the task uploads the ledger again
            print(f"  {intent.client_order_id}: status not uploaded yet: {exc}")
        if status in ("rejected", "canceled"):
            errors = "; ".join(f"{e.errorCode} {e.message}" for e in trade.log if e.errorCode)
            raise RuntimeError(errors or trade.orderStatus.status)

        return status

    # Cancel some open orders
    def cancel_orders(self, client_order_ids):
        """
        Cancel the open orders of the account whose orderRef is one of
        these client_order_ids, then update the local ledger.

        Parameters
        ----------
        client_order_ids : list of str
            Orders to cancel.

        Returns
        -------
        cancelled : list of str
            client_order_id of each open order a cancel was sent for.

        Examples
        --------
        >>> broker = IBKRBroker("STRATEGY_EXAMPLE")  # doctest: +SKIP
        >>> broker.cancel_orders(["strategy_example-2024-12-30-SPY-adjust"])  # doctest: +SKIP
        ['strategy_example-2024-12-30-SPY-adjust']
        """

        wanted = set(client_order_ids)
        cancelled = []
        for t in self._ib.openTrades():
            o = t.order
            if o.orderRef in wanted and (not o.account or o.account == self._account):
                self._ib.cancelOrder(o)
                cancelled.append(o.orderRef)
        if cancelled:
            self._ib.sleep(1)
            self._sync_orders(None)

        return cancelled

    # Cancel open orders
    def cancel_all(self):
        """
        Cancel every open order of this account, from any API client. IBKR's
        global cancel is not used: it cancels the orders of every account the
        gateway manages.

        Parameters
        ----------
        None

        Returns
        -------
        left : list of str
            orderRef (or order id) of each open order IBKR still reports
            afterwards, e.g. one placed in TWS that the API may not cancel.

        Examples
        --------
        >>> broker = IBKRBroker("STRATEGY_EXAMPLE")  # doctest: +SKIP
        >>> broker.cancel_all()  # doctest: +SKIP
        []
        """

        mine = [t for t in self._ib.reqAllOpenOrders() if t.order.account in ("", None, self._account)]
        for t in mine:
            self._ib.cancelOrder(t.order)
        self._ib.sleep(1)
        left = [t.order.orderRef or str(t.order.orderId) for t in self._ib.reqAllOpenOrders()
                if t.order.account in ("", None, self._account) and t.orderStatus.status not in ("Cancelled", "ApiCancelled")]
        for ref in left:
            print(f"  {ref}: still open after the cancel; cancel it in TWS")
        if mine:
            self._sync_orders(None)

        return left

    # Close all positions
    def close_all_positions(self, prefix=None):
        """
        Cancel this account's open orders and send a market order closing
        every futures position. Outside trading hours the orders wait for the
        open. With `prefix` the orders are sent like rebalance orders
        ({prefix}{session}T{HHMM}-{symbol}-close, through the order ledger), so
        their fills and commissions belong to that deployment.

        Parameters
        ----------
        prefix : str or None
            Deployment id plus "-"; None for orderRefs flatten-{session}-{symbol} outside the ledger.

        Returns
        -------
        None

        Examples
        --------
        >>> broker = IBKRBroker("STRATEGY_EXAMPLE")  # doctest: +SKIP
        >>> broker.close_all_positions(prefix="strategy_example-")  # doctest: +SKIP
        """

        from ib_async import MarketOrder

        self.cancel_all()
        now = datetime.now(NY)
        today = now.date().isoformat()
        positions = self.positions()
        contracts = self._qualified(list(positions))
        for cid, qty in positions.items():
            if cid not in contracts:
                print(f"  conId {cid}: IBKR cannot resolve the contract; close it in TWS")
                continue
            symbol = contracts[cid].localSymbol
            if prefix is not None:
                intent = OrderIntent(cid, symbol, "sell" if qty > 0 else "buy", abs(qty),
                                     f"{prefix}{today}T{now:%H%M}-{symbol}-close", 0.0, "close",
                                     _number(contracts[cid].multiplier) or 1.0)
                try:
                    self.submit(intent, "market")
                except (RuntimeError, ValueError) as exc:
                    print(f"  {intent.client_order_id}: not sent: {exc}")
                continue
            order = MarketOrder("SELL" if qty > 0 else "BUY", abs(qty), tif="DAY", account=self._account,
                                orderRef=f"flatten-{today}-{symbol}")
            self._ib.placeOrder(contracts[cid], order)
        self._ib.sleep(1)

    # Release the connection
    def close(self):
        """
        Disconnect from the gateway.

        Parameters
        ----------
        None

        Returns
        -------
        None

        Examples
        --------
        >>> broker = IBKRBroker("STRATEGY_EXAMPLE")  # doctest: +SKIP
        >>> broker.close()  # doctest: +SKIP
        """

        for key, ib in list(_CONNECTIONS.items()):
            if ib is self._ib:
                ib.disconnect()
                del _CONNECTIONS[key]

    # Qualified futures contracts
    def _qualified(self, instrument_ids, expired=False):
        """
        IBKR contract of each conId IBKR knows, cached for the life of the
        broker.

        Parameters
        ----------
        instrument_ids : list of str
            conIds.
        expired : bool
            True to also look up contracts that have expired (historical
            prices only).

        Returns
        -------
        contracts : dict of str to Contract
            conIds IBKR does not know are left out.
        """

        from ib_async import Contract

        missing = [i for i in dict.fromkeys(instrument_ids) if i not in self._contracts]
        if missing:
            contracts = [Contract(conId=int(i)) for i in missing]
            self._ib.qualifyContracts(*contracts)   # fills the contract in place; unknown ones keep no secType
            for i, c in zip(missing, contracts):
                self._contracts[i] = c if c.secType else None
        contracts = {i: self._contracts[i] for i in instrument_ids if self._contracts.get(i) is not None}

        # Expired contracts, e.g. the old side of a roll; not cached, they cannot be traded
        missing = [i for i in dict.fromkeys(instrument_ids) if i not in contracts] if expired else []
        if missing:
            old = [Contract(conId=int(i), includeExpired=True) for i in missing]
            self._ib.qualifyContracts(*old)
            contracts.update({i: c for i, c in zip(missing, old) if c.secType})

        return contracts

    # ib_async order of an intent
    def _order(self, intent, order_type):
        """
        The IBKR order for an intent: DAY order, client_order_id as orderRef.

        Parameters
        ----------
        intent : OrderIntent
            The planned order.
        order_type : {"market", "moc", "limit"}
            config.yaml paper.order_type.

        Returns
        -------
        order : ib_async.Order
            Not sent.
        """

        from ib_async import Order

        order = Order(action="BUY" if intent.side == "buy" else "SELL", totalQuantity=intent.qty,
                      orderType=IB_ORDER_TYPES[order_type], tif="DAY", orderRef=intent.client_order_id,
                      account=self._account)
        if order_type == "limit":
            order.lmtPrice = intent.limit_price

        return order

    # Account summary values in USD
    def _summary(self):
        """
        Numeric account summary values of the account, in USD.

        Parameters
        ----------
        None

        Returns
        -------
        values : dict of str to float
            e.g. NetLiquidation, BuyingPower, PreviousDayEquityWithLoanValue.
        """

        rate = self._usd_rate()
        values = {}
        for v in self._ib.accountSummary(self._account):
            x = _number(v.value)
            if v.account == self._account and x is not None and v.tag not in values:
                values[v.tag] = x if v.currency == "USD" else x * rate

        return values

    # USD per unit of the account's base currency
    def _usd_rate(self):
        """
        USD per unit of the account's base currency, read once per connection.
        1.0 for a USD account; otherwise the last close of the CME micro FX
        future in FX_FUTURES (IDEALPRO spot needs a data subscription).

        Parameters
        ----------
        None

        Returns
        -------
        rate : float
            e.g. 1.2915 for a GBP account.

        Raises
        ------
        RuntimeError
            Base currency not in FX_FUTURES, or IBKR returned no price.
        """

        if self._fx is not None:
            return self._fx

        from ib_async import Contract

        base = next((v.currency for v in self._ib.accountSummary(self._account)
                     if v.account == self._account and v.tag == "NetLiquidation"), "USD")
        if base in ("USD", "BASE"):
            self._fx = 1.0
            return self._fx
        if base not in FX_FUTURES:
            raise RuntimeError(f"account base currency {base} has no USD rate source; "
                               f"add its CME FX future to FX_FUTURES")
        contract = Contract(secType="CONTFUT", symbol=FX_FUTURES[base], exchange="CME")
        bars = self._ib.reqHistoricalData(contract, "", "10 D", "1 day", "TRADES", False)
        if not bars:
            raise RuntimeError(f"IBKR returned no price for {FX_FUTURES[base]} ({base}/USD)")
        self._fx = float(bars[-1].close)

        return self._fx

    # Orders IBKR reports now
    def _live_orders(self):
        """
        Every order of the account with an orderRef that IBKR reports this
        session (open and recently completed), with fills from the
        executions.

        Parameters
        ----------
        None

        Returns
        -------
        orders : dict of str to OrderRecord
            Keyed by client_order_id (= orderRef).
        """

        # Filled contracts and price-weighted sum per orderRef, from the executions
        now = datetime.now(NY)
        fills = {}
        for f in self._ib.fills():
            ex = f.execution
            if not ex.orderRef or (ex.acctNumber and ex.acctNumber != self._account):
                continue
            shares, notional = fills.get(ex.orderRef, (0.0, 0.0))
            fills[ex.orderRef] = (shares + float(ex.shares), notional + float(ex.shares) * float(ex.price))

        orders = {}
        for t in self._ib.trades():
            o, st = t.order, t.orderStatus
            ref = o.orderRef or ""
            if not ref or (o.account and o.account != self._account):
                continue
            qty = _number(o.totalQuantity) or 0.0
            filled = max(_number(st.filled) or 0.0, _number(o.filledQuantity) or 0.0)
            avg = _number(st.avgFillPrice) or None
            shares, notional = fills.get(ref, (0.0, 0.0))
            if shares:
                filled, avg = max(filled, shares), notional / shares
            status = _status(st.status, filled, qty)
            # A failed order sent again has the same orderRef: the one that did not fail counts
            if ref in orders and status in FAILED_STATUSES and not filled:
                continue
            session, reason = order_id_parts(ref)
            orders[ref] = OrderRecord(
                client_order_id=ref, symbol=t.contract.localSymbol or t.contract.symbol,
                side="buy" if o.action == "BUY" else "sell", qty=qty, filled_qty=filled,
                filled_avg_price=avg if filled else None, status=status,
                submitted_at=t.log[0].time if t.log else None,
                exec_session=session, reason=reason, updated_at=now,
                instrument_id=str(t.contract.conId) if t.contract.conId else None,
                multiplier=_number(t.contract.multiplier) or 1.0,
            )

        return orders

    # Ledger updated from IBKR
    def _sync_orders(self, prefix):
        """
        Update the local ledger with what IBKR reports now and save it.

        Parameters
        ----------
        prefix : str or None
            Also add IBKR orders whose orderRef starts with this prefix. None
            only updates orders already in the ledger.

        Returns
        -------
        ledger : dict of str to OrderRecord
            The updated ledger; just IBKR's orders if there is no state_dir.
        """

        ledger = _load_orders(self._orders_path)
        live = {cid: r for cid, r in self._live_orders().items()
                if cid in ledger or (prefix is not None and cid.startswith(prefix))}
        ledger = _merge(ledger, live)
        _save_orders(self._orders_path, ledger)
        self._sync_fills(ledger)

        return ledger

    # Fill ledger updated from IBKR
    def _sync_fills(self, ledger):
        """
        Add each execution IBKR reports now for an order in the ledger to
        records/ibkr-fills.json. Executions already there are kept as they
        are, except that a commission IBKR reports later is filled in.

        Parameters
        ----------
        ledger : dict of str to OrderRecord
            The order ledger.

        Returns
        -------
        None
        """

        if self._fills_path is None:
            return
        fills = _load_fills(self._fills_path)
        changed = False
        for f in self._ib.fills():
            ex = f.execution
            if ex.orderRef not in ledger or (ex.acctNumber and ex.acctNumber != self._account):
                continue
            report = getattr(f, "commissionReport", None)
            # ib_async gives an empty report (execId "", commission 0) until IBKR sends the real one
            commission = _number(getattr(report, "commission", None)) if getattr(report, "execId", True) else None
            if ex.execId in fills:
                if commission and not fills[ex.execId]["commission"]:
                    fills[ex.execId]["commission"] = commission
                    changed = True
                continue
            fills[ex.execId] = {
                "broker": "ibkr", "exec_id": ex.execId, "client_order_id": ex.orderRef,
                "qty": float(ex.shares), "price": float(ex.price),
                "filled_at": (f.time or ex.time).isoformat(), "commission": commission,
            }
            changed = True
        if changed:
            _save_fills(self._fills_path, fills)

    # Add or replace one ledger entry
    def _put(self, record):
        """
        Add or replace one order in the local ledger.

        Parameters
        ----------
        record : OrderRecord
            The order.

        Returns
        -------
        None
        """

        ledger = _load_orders(self._orders_path)
        ledger[record.client_order_id] = record
        _save_orders(self._orders_path, ledger)

    # Remove one ledger entry
    def _drop(self, client_order_id):
        """
        Remove one order from the local ledger.

        Parameters
        ----------
        client_order_id : str
            The order's id.

        Returns
        -------
        None
        """

        ledger = _load_orders(self._orders_path)
        ledger.pop(client_order_id, None)
        _save_orders(self._orders_path, ledger)

    # Record closing equity
    def _record_equity(self):
        """
        On a session day, during or after the session: record the previous
        session's closing equity (PreviousDayEquityWithLoanValue) and, after
        the close and before the market reopens, today's NetLiquidation, in
        records/ibkr-equity.csv. A value different from the session's current version adds a new
        version; the old one gets known_to.

        Parameters
        ----------
        None

        Returns
        -------
        None
        """

        import pandas as pd

        if self._equity_path is None:
            return
        clock = self.clock()
        now = clock.timestamp.astimezone(NY)
        today = now.date()
        sessions = self.sessions(today - timedelta(days=10), today)
        # Once CME reopens, NetLiquidation already moves with the next session
        done_today = session_closed(now, self._calendar) and not clock.is_open
        if today not in sessions or not (clock.is_open or done_today):
            return

        values = self._summary()
        versions = _load_equity(self._equity_path)
        stamp = pd.Timestamp.now(tz="UTC").floor("s")
        previous = max(d for d in sessions if d < today)
        if values.get("PreviousDayEquityWithLoanValue", 0) > 0:
            versions = _equity_versions(versions, pd.Timestamp(previous), values["PreviousDayEquityWithLoanValue"],
                                        "PreviousDayEquityWithLoanValue", stamp)
        has_today = ((versions["session"] == pd.Timestamp(today)) & versions["known_to"].isna()).any()
        if done_today and values.get("NetLiquidation", 0) > 0 and not has_today:
            versions = _equity_versions(versions, pd.Timestamp(today), values["NetLiquidation"], "NetLiquidation", stamp)
        _save_equity(self._equity_path, versions)
