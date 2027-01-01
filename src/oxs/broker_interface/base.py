'''
base.py - What every broker adapter returns and must implement. oxs.live,
oxs.execution, oxs.risk and oxs.strategy_loader only use these records and the
Broker methods, so they work with any broker adapter in oxs.live.brokers.
'''

# %%
# Imports

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol
from zoneinfo import ZoneInfo

# %%
# Constants

# Time zone of run_at and of the order ledger's times
NY = ZoneInfo("America/New_York")

# Exchange calendar when a strategy names none (exchange_calendars name)
CALENDAR = "XNYS"

# client_order_id = {strategy}-{exec_session}T{HHMM}-{symbol}-{reason}; ids written
# before rebalance slots have no T{HHMM}
ORDER_ID = re.compile(r"^.+-(?P<session>\d{4}-\d{2}-\d{2})(?:T(?P<slot>\d{4}))?-.+-(?P<reason>open|close|adjust|roll)$")

# What follows {strategy}- in a client_order_id
ORDER_ID_REST = re.compile(r"^\d{4}-\d{2}-\d{2}(?:T\d{4})?-.+-(?:open|close|adjust|roll)$")

# config.yaml paper.order_type values: market order now, market-on-close, or limit; the first is the default
ORDER_TYPES = ("market", "moc", "limit")

# OrderRecord statuses of an order that can still fill
OPEN_STATUSES = ("pending_new", "accepted", "new", "partially_filled", "pending_cancel",
                 "accepted_for_bidding", "pending_replace", "held")

# OrderRecord statuses of an order that ended without filling completely
FAILED_STATUSES = ("rejected", "canceled", "expired")

# %%
# Records

# One planned order
@dataclass(frozen=True)
class OrderIntent:
    """
    One planned order of whole futures contracts.

    Attributes
    ----------
    instrument_id : str
        The dated contract's IBKR conId, e.g. "815824257".
    symbol : str
        The contract's IBKR localSymbol, e.g. "MESZ6".
    side : {"buy", "sell"}
        Order side.
    qty : int
        Whole contracts, > 0.
    client_order_id : str
        {strategy}-{exec_session}T{HHMM}-{symbol}-{reason}. A re-run of the
        same rebalance slot gives the same id for the same trade; the reason
        changes if part of it filled (open, then adjust).
    target_weight : float
        Target notional / capital of the universe member the contract trades.
    reason : {"open", "close", "adjust", "roll"}
        Why the order exists; roll closes a contract the strategy rolls out of.
    multiplier : float
        Contract multiplier: notional = qty * price * multiplier.
    limit_price : float or None
        Limit price on the contract's tick grid; None unless config.yaml
        paper.order_type is "limit".
    """

    instrument_id: str
    symbol: str
    side: str
    qty: int
    client_order_id: str
    target_weight: float
    reason: str
    multiplier: float = 1.0
    limit_price: float | None = None

# Planned orders that passed every pre-trade check
@dataclass(frozen=True)
class CheckedOrders:
    """
    Planned orders that passed every pre-trade check, the only thing
    oxs.execution sends. Only risk_approve_orders (oxs.risk.pre_trade)
    creates it; tests/3_unit_test/risk/pre_trade/test_order_approval.py checks
    that no other code does.

    Attributes
    ----------
    orders : tuple of OrderIntent
        Orders to send; empty if nothing has to be traded.
    order_type : {"market", "moc", "limit"}
        Order type the margin was checked with; the orders are sent as this
        type.
    """

    orders: tuple[OrderIntent, ...]
    order_type: str

# Account summary
@dataclass(frozen=True)
class AccountState:
    """
    Summary of the account.

    Attributes
    ----------
    equity : float
        Account equity in USD.
    buying_power : float
        Buying power in USD.
    active : bool
        True if the broker reports the account as open and active.
    trading_blocked : bool
        True if the broker blocks trading.
    account_blocked : bool
        True if the broker blocks the account.
    status : str
        The broker's own status text, for display only, e.g. "ACTIVE".
    """

    equity: float
    buying_power: float
    active: bool
    trading_blocked: bool
    account_blocked: bool
    status: str = ""

# Margin the planned orders need
@dataclass(frozen=True)
class MarginImpact:
    """
    Initial margin of the account before and after the planned orders, from
    the broker's what-if orders (nothing is sent).

    Attributes
    ----------
    init_before : float
        Initial margin the account needs now, in USD.
    init_change : float
        Sum of each order's initial margin change, in USD.
    equity_with_loan : float
        Equity that can carry margin, in USD.
    errors : tuple of str
        One line per order the broker refused to price, e.g. an order type
        the exchange does not support.
    """

    init_before: float
    init_change: float
    equity_with_loan: float
    errors: tuple = ()

# Trading permissions of one contract
@dataclass(frozen=True)
class AssetInfo:
    """
    What the broker allows for one contract.

    Attributes
    ----------
    tradable : bool
        Active and tradable at the broker.
    shortable : bool
        The broker allows short positions (always true for futures).
    easy_to_borrow : bool
        Nothing needs to be borrowed for a short (always true for futures).
    """

    tradable: bool
    shortable: bool
    easy_to_borrow: bool

# Market clock
@dataclass(frozen=True)
class MarketClock:
    """
    Market clock at one moment.

    Attributes
    ----------
    timestamp : datetime
        Now, time zone aware.
    is_open : bool
        True during the session's trading hours (exchange calendar).
    next_open : datetime
        Next session open.
    next_close : datetime
        Close of the current session if open, else of the next session.
    session : date or None
        Session trading now, else the next one (a CME Globex session opens
        the evening before its date). None if the broker does not say.
    """

    timestamp: datetime
    is_open: bool
    next_open: datetime
    next_close: datetime
    session: date | None = None

# One sent order and its fills
@dataclass(frozen=True)
class OrderRecord:
    """
    One order sent to the broker, any status.

    Attributes
    ----------
    client_order_id : str
        The OrderIntent's client_order_id.
    symbol : str
        IBKR localSymbol of the contract, e.g. "MESZ6".
    side : {"buy", "sell"}
        Order side.
    qty : float
        Ordered contracts.
    filled_qty : float
        Filled contracts so far.
    filled_avg_price : float or None
        Average fill price, None if nothing is filled.
    status : str
        Lower-case broker-neutral status: "pending_new", "accepted",
        "new", "partially_filled", "filled", "pending_cancel", "canceled",
        "expired", "rejected", ...
    submitted_at : datetime or None
        When the order was sent, time zone aware.
    exec_session : str or None
        Execution session (YYYY-MM-DD) from the client_order_id; None if
        the id does not follow {strategy}-{exec_session}T{HHMM}-{symbol}-{reason}.
    reason : str or None
        "open", "close", "adjust" or "roll" from the client_order_id; None as above.
    updated_at : datetime or None
        Last time the status was read from the broker, time zone aware.
    instrument_id : str or None
        The contract's IBKR conId; None in ledger rows written before futures.
    multiplier : float
        Contract multiplier, 1 in ledger rows written before futures.
    """

    client_order_id: str
    symbol: str
    side: str
    qty: float
    filled_qty: float
    filled_avg_price: float | None
    status: str
    submitted_at: datetime | None
    exec_session: str | None = None
    reason: str | None = None
    updated_at: datetime | None = None
    instrument_id: str | None = None
    multiplier: float = 1.0

# %%
# Client Order Id

# Execution session and reason in a client_order_id
def order_id_parts(client_order_id):
    """
    Execution session and reason written in a client_order_id.

    Parameters
    ----------
    client_order_id : str
        {strategy}-{exec_session}T{HHMM}-{symbol}-{reason}.

    Returns
    -------
    exec_session : str or None
        YYYY-MM-DD, None if the id does not follow the pattern.
    reason : str or None
        "open", "close", "adjust" or "roll", None if the id does not follow
        the pattern.

    Examples
    --------
    >>> order_id_parts("strategy_example-2026-12-14T1445-MESZ6-roll")
    ('2026-12-14', 'roll')
    >>> order_id_parts("strategy_example-2024-12-31-BRK.B-adjust")
    ('2024-12-31', 'adjust')
    >>> order_id_parts("flatten-2024-12-31-SPY")
    (None, None)
    """

    match = ORDER_ID.match(client_order_id)
    parts = (match["session"], match["reason"]) if match else (None, None)

    return parts

# Rebalance round of a client_order_id
def order_round(client_order_id):
    """
    The rebalance round an order belongs to: execution session and slot.
    round_sort_key puts rounds in time order.

    Parameters
    ----------
    client_order_id : str
        {strategy}-{exec_session}T{HHMM}-{symbol}-{reason}.

    Returns
    -------
    round : str or None
        YYYY-MM-DDTHHMM; YYYY-MM-DD for an id written before slots; None if
        the id does not follow the pattern.

    Examples
    --------
    >>> order_round("strategy_example-2026-12-14T1445-MESZ6-adjust")
    '2026-12-14T1445'
    >>> order_round("strategy_example-2024-12-31-SPY-open")
    '2024-12-31'
    >>> order_round("2026-12-14T1445") is None
    True
    """

    match = ORDER_ID.match(client_order_id)
    if not match:
        return None
    key = match["session"] + (f"T{match['slot']}" if match["slot"] else "")

    return key

# Time order of rebalance rounds
def round_sort_key(round_key, calendar=CALENDAR, timezone=NY.key):
    """
    Sort key that puts rounds in time order. The text order is wrong for an
    evening slot: 18:00 of a CME session comes before its 09:00.

    Parameters
    ----------
    round_key : str
        Output of order_round: YYYY-MM-DDTHHMM, or YYYY-MM-DD for the start
        of the session, before all its slots.
    calendar : str
        exchange_calendars name of the strategy.
    timezone : str
        Time zone of the slots (config.yaml rebalance.timezone).

    Returns
    -------
    key : tuple
        (session, 0 start / 1 evening before / 2 session date, HHMM).

    Examples
    --------
    >>> rounds = ["2026-12-15T0900", "2026-12-15T1800", "2026-12-14T1445", "2026-12-15"]
    >>> sorted(rounds, key=lambda r: round_sort_key(r, "CMES", "America/Chicago"))
    ['2026-12-14T1445', '2026-12-15', '2026-12-15T1800', '2026-12-15T0900']
    """

    import exchange_calendars as xcals

    session, _, slot = round_key.partition("T")
    if not slot:
        return session, 0, ""

    # A time after the session's close is on the evening before
    cal = xcals.get_calendar(calendar)
    evening = False
    if cal.is_session(session):
        moment = datetime.strptime(round_key, "%Y-%m-%dT%H%M").replace(tzinfo=ZoneInfo(timezone))
        evening = moment >= cal.session_close(session)

    return session, 1 if evening else 2, slot

# Whether an order belongs to one strategy
def is_strategy_order(client_order_id, strategy):
    """
    True if the client_order_id is one of this strategy's rebalance orders:
    {strategy}- followed directly by the execution session. A plain prefix
    test would also take the orders of a strategy named e.g. "demo-x" as
    orders of "demo".

    Parameters
    ----------
    client_order_id : str
        Order id.
    strategy : str
        Strategy name.

    Returns
    -------
    flag : bool
        True if the id is {strategy}-{exec_session}[T{HHMM}]-{symbol}-{reason}.

    Examples
    --------
    >>> is_strategy_order("demo-2026-12-14T1445-MESH7-open", "demo")
    True
    >>> is_strategy_order("demo-x-2026-12-14T1445-MESH7-open", "demo")
    False
    >>> is_strategy_order("demo-x-2026-12-14T1445-MESH7-open", "demo-x")
    True
    >>> is_strategy_order("flatten-2026-12-14-MESH7", "flatten")
    False
    """

    prefix = f"{strategy}-"
    flag = client_order_id.startswith(prefix) and bool(ORDER_ID_REST.match(client_order_id[len(prefix):]))

    return flag

# %%
# Broker Interface

# Methods oxs.live's workflow files call on a broker
class Broker(Protocol):
    """
    What oxs.live's workflow_rb.py and workflow_pf.py need from a broker. IBKRBroker implements it;
    see it for the full docstrings.
    """

    def clock(self) -> MarketClock:
        """
        Market clock now.
        """

    def sessions(self, start: date, end: date) -> list[date]:
        """
        Trading sessions from start to end, inclusive, ascending.
        """

    def account(self) -> AccountState:
        """
        Current account summary.
        """

    def positions(self) -> dict[str, int]:
        """
        Contracts held per instrument_id (conId), negative for shorts.
        """

    def assets(self, instrument_ids: list[str]) -> dict[str, AssetInfo]:
        """
        Trading permissions of each contract; all False if unknown.
        """

    def latest_prices(self, instrument_ids: list[str]) -> dict[str, float]:
        """
        Latest price per contract; contracts without a price are left out.
        """

    def margin(self, intents: list[OrderIntent], order_type: str) -> MarginImpact:
        """
        Initial margin before and after the orders, from what-if orders; nothing is sent.
        """

    def orders_with_prefix(self, prefix: str, since: datetime) -> list[OrderRecord]:
        """
        Orders whose client_order_id starts with prefix, sent after since, oldest first.
        """

    def fills_with_prefix(self, prefix: str) -> list[dict]:
        """
        Fill ledger rows of the orders whose client_order_id starts with prefix, oldest first.
        """

    def equity_history(self, start: date):
        """
        Closing account equity per session since start, as a pd.Series.
        """

    def record_positions(self, taken_at: datetime, session: date, slot: str | None, positions: dict[str, int],
                         multipliers: dict[str, float], prices: dict[str, float]) -> list[str]:
        """
        Add one position snapshot to the records; returns the contracts left out for lack of a price.
        """

    def daily_closes(self, instrument_ids: list[str], start: date, end: date):
        """
        Daily closing price per session and contract, as a pd.DataFrame.
        """

    def submit(self, intent: OrderIntent, order_type: str) -> str:
        """
        Send one order of the given ORDER_TYPES type; returns its OrderRecord-style status.
        """

    def cancel_orders(self, client_order_ids: list[str]) -> list[str]:
        """
        Cancel the open orders with these client_order_ids; returns the ones a cancel was sent for.
        """

    def cancel_all(self) -> list[str]:
        """
        Cancel every open order in the account.
        """

    def close_all_positions(self, prefix: str | None = None) -> None:
        """
        Cancel open orders and close every position in the account.
        """

    def close(self) -> None:
        """
        Release the connection, if any.
        """

# %%
# Calendar Helpers

# Market clock from the exchange calendar
def calendar_clock(now, calendar=CALENDAR):
    """
    Market clock from an exchange calendar, for brokers without a clock API.
    Holidays and early closes follow exchange_calendars.

    Parameters
    ----------
    now : datetime
        Time zone aware time.
    calendar : str
        exchange_calendars name, e.g. "CMES" for CME Globex futures.

    Returns
    -------
    clock : MarketClock
        Clock at `now`.

    Examples
    --------
    Christmas Eve 2024 closes at 13:00 at the NYSE:

    >>> c = calendar_clock(datetime(2024, 12, 24, 10, 0, tzinfo=NY))
    >>> c.is_open, c.next_close.astimezone(NY).strftime("%Y-%m-%d %H:%M")
    (True, '2024-12-24 13:00')
    >>> c = calendar_clock(datetime(2024, 12, 24, 15, 0, tzinfo=NY))
    >>> c.is_open, c.next_open.astimezone(NY).strftime("%Y-%m-%d %H:%M")
    (False, '2024-12-26 09:30')

    CME Globex opens on Sunday at 17:00 Chicago time, for Monday's session:

    >>> c = calendar_clock(datetime(2026, 12, 13, 18, 30, tzinfo=NY), "CMES")
    >>> c.is_open, c.session, c.next_close.astimezone(NY).strftime("%Y-%m-%d %H:%M")
    (True, datetime.date(2026, 12, 14), '2026-12-14 17:00')
    >>> calendar_clock(datetime(2026, 12, 13, 15, 30, tzinfo=NY), "CMES").session
    datetime.date(2026, 12, 14)
    """

    import exchange_calendars as xcals
    import pandas as pd

    cal = xcals.get_calendar(calendar)
    ts = pd.Timestamp(now).tz_convert("UTC").floor("min")
    clock = MarketClock(timestamp=now, is_open=bool(cal.is_open_on_minute(ts)),
                        next_open=cal.next_open(ts).to_pydatetime(),
                        next_close=cal.next_close(ts).to_pydatetime(),
                        session=cal.minute_to_session(ts, direction="next").date())

    return clock

# Trading sessions from the exchange calendar
def calendar_sessions(start, end, calendar=CALENDAR):
    """
    Trading sessions of an exchange calendar between two dates, for brokers
    without a calendar API.

    Parameters
    ----------
    start, end : date
        First and last calendar date, inclusive.
    calendar : str
        exchange_calendars name.

    Returns
    -------
    sessions : list of date
        Session dates, ascending.

    Examples
    --------
    >>> calendar_sessions(date(2024, 12, 23), date(2024, 12, 27))
    [datetime.date(2024, 12, 23), datetime.date(2024, 12, 24), datetime.date(2024, 12, 26), datetime.date(2024, 12, 27)]
    """

    import exchange_calendars as xcals

    sessions = xcals.get_calendar(calendar).sessions_in_range(start, end).date.tolist()

    return sessions

# Trading hours of one session
def session_hours(session, calendar=CALENDAR):
    """
    Open and close of one session of an exchange calendar.

    Parameters
    ----------
    session : date
        Session date.
    calendar : str
        exchange_calendars name.

    Returns
    -------
    open, close : datetime
        Time zone aware (UTC). A CME Globex session opens the evening before
        its date.

    Examples
    --------
    >>> o, c = session_hours(date(2026, 12, 14), "CMES")
    >>> o.astimezone(NY).isoformat(), c.astimezone(NY).isoformat()
    ('2026-12-13T18:00:00-05:00', '2026-12-14T17:00:00-05:00')
    """

    import exchange_calendars as xcals

    cal = xcals.get_calendar(calendar)
    hours = (cal.session_open(session).to_pydatetime(), cal.session_close(session).to_pydatetime())

    return hours

# Whether today's session has closed
def session_closed(now, calendar=CALENDAR):
    """
    True if the New York date of `now` is a session and its close has passed.
    Not the same as a closed market: CME Globex reopens an hour after the
    close from Monday to Thursday, for the next session.

    Parameters
    ----------
    now : datetime
        Time zone aware time.
    calendar : str
        exchange_calendars name.

    Returns
    -------
    flag : bool
        True if today's session has closed.

    Examples
    --------
    Monday before the close, in the daily break and after the reopening, then Saturday:

    >>> times = [datetime(2026, 12, 14, 16, 59), datetime(2026, 12, 14, 17, 0), datetime(2026, 12, 14, 19, 0),
    ...          datetime(2026, 12, 12, 12, 0)]
    >>> [session_closed(t.replace(tzinfo=NY), "CMES") for t in times]
    [False, True, True, False]
    """

    today = now.astimezone(NY).date()
    flag = bool(calendar_sessions(today, today, calendar)) and now >= session_hours(today, calendar)[1]

    return flag
