"""
fakes.py - Offline stand-ins for IB Gateway, the broker and Amazon Bedrock,
shared by the unit, integration and end-to-end tests.
"""

# Nothing here talks to the network: FakeIB answers the ib_async calls that
# oxs.etl.extraction.market.ibkr.extract_ibkr makes, FakeBroker implements
# oxs.broker_interface.base.Broker, FakeBedrock answers the Converse requests of
# oxs.agent_hypothesis. All prices are synthetic.

# %%
# Imports
import copy
from dataclasses import is_dataclass, replace
from datetime import date, datetime, time, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from oxs.broker_interface.base import ORDER_TYPES, AccountState, AssetInfo, MarginImpact, MarketClock
from oxs.live.deployments import Deployment

# %%
# Constants

# Time zones: the ledger's times are New York times, CME's are Chicago times
NY = ZoneInfo("America/New_York")
CT = ZoneInfo("America/Chicago")

# Last session FakeIB has a bar for, and its first
TODAY = date(2026, 12, 11)
FIRST_BAR = date(2023, 6, 1)

# Futures products FakeIB knows: contract attributes, price level, and the
# dated contracts as (localSymbol, conId, last trade date, contract month).
# conIds are made up; MESU6 has expired by TODAY.
CATALOG = {
    ("MES", "CME"): {"multiplier": "5", "min_tick": 0.25, "level": 6000.0, "name": "Micro E-Mini S&P 500",
                     "contracts": [("MESU6", 1001, "20260918", "202609"), ("MESZ6", 1002, "20261218", "202612"),
                                   ("MESH7", 1003, "20270319", "202703")]},
    ("MNQ", "CME"): {"multiplier": "2", "min_tick": 0.25, "level": 21000.0, "name": "Micro E-Mini Nasdaq-100",
                     "contracts": [("MNQZ6", 1102, "20261218", "202612"), ("MNQH7", 1103, "20270319", "202703")]},
    ("M2K", "CME"): {"multiplier": "5", "min_tick": 0.1, "level": 2300.0, "name": "Micro E-Mini Russell 2000",
                     "contracts": [("M2KZ6", 1202, "20261218", "202612"), ("M2KH7", 1203, "20270319", "202703")]},
    ("MYM", "CBOT"): {"multiplier": "0.5", "min_tick": 1.0, "level": 44000.0, "name": "Micro E-Mini Dow",
                      "contracts": [("MYMZ6", 1302, "20261218", "202612"), ("MYMH7", 1303, "20270319", "202703")]},
    ("MGC", "COMEX"): {"multiplier": "10", "min_tick": 0.1, "level": 2600.0, "name": "Micro Gold",
                       "contracts": [("MGCG7", 1402, "20270224", "202702"), ("MGCJ7", 1403, "20270428", "202704")]},
    ("MCL", "NYMEX"): {"multiplier": "100", "min_tick": 0.01, "level": 70.0, "name": "Micro WTI Crude Oil",
                       "contracts": [("MCLF7", 1502, "20261217", "202701"), ("MCLG7", 1503, "20270120", "202702")]},
}

# Trading hours of every dated contract, as IBKR writes them: the next sessions from TODAY,
# with Christmas closed
TRADING_HOURS = ("20261210:1700-20261211:1600;20261212:CLOSED;20261213:1700-20261214:1600;"
                 "20261223:1700-20261224:1215;20261225:CLOSED")
LIQUID_HOURS = "20261211:0830-20261211:1500;20261212:CLOSED;20261214:0830-20261214:1500;20261225:CLOSED"

# Products of the small test universe
SMALL = [("MES", "CME"), ("MGC", "COMEX")]

# %%
# Fake IB Gateway

# Synthetic daily closes of one product
def _closes(symbol, level, sessions):
    """
    Random-walk closes of one product, the same on every call.

    Parameters
    ----------
    symbol : str
        Product symbol; seeds the walk.
    level : float
        First close.
    sessions : pd.DatetimeIndex
        Session dates.

    Returns
    -------
    closes : pd.Series
        Close per session date.
    """

    rng = np.random.default_rng(sum(map(ord, symbol)))
    steps = rng.normal(0.0004, 0.01, len(sessions))

    return pd.Series(level * np.exp(np.cumsum(steps)), index=sessions)

# IB Gateway answering the historical data and contract details calls
class FakeIB:
    """
    The part of ib_async.IB that the IBKR data download uses, with synthetic
    bars from FIRST_BAR to `today` on the CME Globex calendar.

    Parameters
    ----------
    products : list of tuple
        (symbol, exchange) in CATALOG. All of CATALOG if None.
    today : datetime.date
        Last session with a bar; a request without an end date ends here.

    Attributes
    ----------
    requests : list of tuple
        (whatToShow, conId or "CONTFUT:{symbol}", endDateTime) per
        reqHistoricalData call.
    scale : dict of tuple to float
        (symbol, exchange) -> factor on every price of that product, to
        simulate IBKR revising its data.
    now : datetime
        Current time for intraday bars (UTC): the last bar returned is the
        one still forming at `now`. 21:00 UTC on `today`.
    """

    def __init__(self, products=None, today=TODAY):
        self.products = {p: CATALOG[p] for p in (products or CATALOG)}
        self.today = today
        self.requests = []
        self.scale = {}
        self.now = datetime.combine(today, time(21, 0), tzinfo=timezone.utc)
        sessions = pd.DatetimeIndex(xcals.get_calendar("CMES").sessions_in_range(FIRST_BAR, today))
        self.closes = {p: _closes(p[0], spec["level"], sessions) for p, spec in self.products.items()}

    def _contract(self, con_id):
        """
        Product and dated contract of a conId.
        """

        for product, spec in self.products.items():
            for local, cid, last, month in spec["contracts"]:
                if cid == con_id:
                    return product, spec, (local, cid, last, month)
        raise KeyError(con_id)

    def reqContractDetails(self, contract):
        """
        Every dated contract of the product, as ContractDetails-like objects.
        """

        spec = self.products.get((contract.symbol, contract.exchange))
        if spec is None:
            return []
        return [SimpleNamespace(
            contract=SimpleNamespace(conId=cid, secType="FUT", symbol=contract.symbol, localSymbol=local,
                                     tradingClass=contract.symbol, exchange=contract.exchange, currency="USD",
                                     multiplier=spec["multiplier"], lastTradeDateOrContractMonth=last),
            longName=spec["name"], minTick=spec["min_tick"], contractMonth=month, timeZoneId="US/Central",
            lastTradeTime="08:30", tradingHours=TRADING_HOURS, liquidHours=LIQUID_HOURS)
            for local, cid, last, month in spec["contracts"]]

    def qualifyContracts(self, *contracts):
        """
        The continuous futures FakeIB knows, unchanged.
        """

        return [c for c in contracts if (c.symbol, c.exchange) in self.products]

    def _intraday(self, contract, durationStr, barSizeSetting):
        """
        Intraday bars of a continuous future: one every bar length from
        midnight UTC `durationStr` days before `now` up to the bar still
        forming at `now`, dates as UTC datetimes (formatDate=2), prices near
        the product's last close that depend only on the bar's start time.
        """

        number, unit = barSizeSetting.split()
        minutes = int(number) * (60 if unit.startswith("hour") else 1)
        days = int(durationStr.split()[0])
        first = datetime.combine(self.now.date() - timedelta(days=days - 1), time(0), tzinfo=timezone.utc)
        starts = pd.date_range(first, self.now, freq=f"{minutes}min", inclusive="left")
        product = (contract.symbol, contract.exchange)
        self.requests.append(("TRADES", f"CONTFUT:{contract.symbol}", f"{barSizeSetting}/{durationStr}"))
        level = float(self.closes[product].iloc[-1]) * self.scale.get(product, 1.0)
        moves = [(s.hour * 60 + s.minute) / 60 for s in starts]
        return [SimpleNamespace(date=s.to_pydatetime(), open=level + m, high=level + m + 1, low=level + m - 1,
                                close=level + m + 0.5, volume=10.0)
                for m, s in zip(moves, starts)]

    def reqHistoricalData(self, contract, endDateTime, durationStr, barSizeSetting, whatToShow, useRTH,
                          formatDate=1, timeout=0):
        """
        Daily bars up to endDateTime (today if empty): the product's closes
        for a continuous future; for a dated contract the same closes 0.1%
        higher, only up to its last trade date, and 1% lower for
        ADJUSTED_LAST. An intraday bar size gives _intraday.
        """

        if barSizeSetting != "1 day":
            return self._intraday(contract, durationStr, barSizeSetting)
        end = self.today if not endDateTime else datetime.strptime(endDateTime[:8], "%Y%m%d").date()
        if contract.secType == "CONTFUT":
            product = (contract.symbol, contract.exchange)
            closes = self.closes[product]
            key = f"CONTFUT:{contract.symbol}"
        else:
            product, _, (_, cid, last, _) = self._contract(contract.conId)
            closes = self.closes[product] * 1.001
            closes = closes[closes.index <= pd.Timestamp(last)]
            key = cid
        self.requests.append((whatToShow, key, endDateTime))
        closes = closes[closes.index <= pd.Timestamp(end)] * self.scale.get(product, 1.0)
        if whatToShow == "ADJUSTED_LAST":
            closes = closes * 0.99
        opens = closes.shift(1).fillna(closes.iloc[0] if len(closes) else 0.0)

        return [SimpleNamespace(date=d.date(), open=float(o), high=float(max(o, c) * 1.002),
                                low=float(min(o, c) * 0.998), close=float(c), volume=1000.0)
                for d, o, c in zip(closes.index, opens, closes)]

# %%
# Fake Broker

# Broker on the CME calendar with a fixed clock
class FakeBroker:
    """
    Broker on the CME Globex calendar with a fixed clock, an empty account,
    every contract tradable at one price, and IBKR-like what-if margin: a
    fixed amount per contract, MOC refused (error 387).

    Parameters
    ----------
    now : datetime
        Clock time, time zone aware.
    previous : list of OrderRecord
        Orders of earlier rounds; cancel_orders marks open ones canceled.
    price : float or dict of str to float
        Latest price of every contract, or per conId.
    margin_per_contract : float
        What-if initial margin per contract in USD.
    positions : dict of str to int
        Contracts held per conId.
    reject : set of str
        client_order_ids whose submit raises.
    is_open : bool
        Market open at `now`.

    Attributes
    ----------
    submitted : list of tuple
        (client_order_id, order_type) per accepted submit.
    calls : list of str
        Names of the account-changing methods called.
    snapshots : list of dict
        Arguments of each record_positions call, and `sent`, the number of
        orders submitted before it.
    """

    def __init__(self, now, previous=(), price=100.0, margin_per_contract=1000.0, positions=None, reject=(),
                 is_open=True):
        self.now = now
        self.cal = xcals.get_calendar("CMES")
        self.previous = list(previous)
        self.price = price
        self.margin_per_contract = margin_per_contract
        self._positions = dict(positions or {})
        self.reject = set(reject)
        self.is_open = is_open
        self.submitted = []
        self.calls = []
        self.snapshots = []

    def clock(self):
        """
        Market clock at `now`, closing at the session's close.
        """

        session = self.cal.minute_to_session(pd.Timestamp(self.now).tz_convert("UTC"), direction="next")
        close = self.cal.session_close(session).to_pydatetime()

        return MarketClock(timestamp=self.now, is_open=self.is_open,
                           next_open=self.now + timedelta(days=1), next_close=close, session=session.date())

    def sessions(self, start, end):
        """
        CMES sessions from start to end.
        """

        return [d.date() for d in self.cal.sessions_in_range(start, end)]

    def account(self):
        """
        Active account with 1,000,000 USD equity.
        """

        return AccountState(equity=1_000_000.0, buying_power=4_000_000.0, active=True,
                            trading_blocked=False, account_blocked=False, status="ACTIVE")

    def positions(self):
        """
        Contracts held per conId.
        """

        return dict(self._positions)

    def assets(self, instrument_ids):
        """
        Every contract tradable.
        """

        return {i: AssetInfo(tradable=True, shortable=True, easy_to_borrow=True) for i in instrument_ids}

    def latest_prices(self, instrument_ids):
        """
        The configured price of each contract.
        """

        if isinstance(self.price, dict):
            return {i: self.price[i] for i in instrument_ids if i in self.price}
        return {i: self.price for i in instrument_ids}

    def margin(self, intents, order_type):
        """
        margin_per_contract per contract; MOC refused as on CME.
        """

        errors = tuple(f"{o.symbol}: IBKR what-if refused the moc order: 387 Unsupported order type"
                       for o in intents if order_type == "moc")

        return MarginImpact(0.0, self.margin_per_contract * sum(o.qty for o in intents), 200_000.0, errors)

    def orders_with_prefix(self, prefix, since):
        """
        Earlier rounds' orders with the prefix.
        """

        return [o for o in self.previous if o.client_order_id.startswith(prefix)]

    def cancel_orders(self, client_order_ids):
        """
        Mark the listed earlier orders canceled.
        """

        self.previous = [replace(o, status="canceled") if o.client_order_id in client_order_ids else o
                         for o in self.previous]

        return [c for c in client_order_ids if c in {o.client_order_id for o in self.previous}]

    def submit(self, intent, order_type):
        """
        Accept every order of a known order type, except those in `reject`.
        """

        assert order_type in ORDER_TYPES
        if intent.client_order_id in self.reject:
            raise RuntimeError("201 Order rejected")
        self.submitted.append((intent.client_order_id, order_type))

        return "accepted"

    def fills_with_prefix(self, prefix):
        """
        One fill with a 1 USD commission per filled earlier order.
        """

        return [{"client_order_id": o.client_order_id, "qty": o.filled_qty, "commission": 1.0}
                for o in self.previous if o.client_order_id.startswith(prefix) and o.filled_qty]

    def equity_history(self, start):
        """
        No recorded equity.
        """

        return pd.Series(dtype=float)

    def record_positions(self, taken_at, session, slot, positions, multipliers, prices):
        """
        Keep the arguments; contracts without a price are left out.
        """

        self.snapshots.append({"taken_at": taken_at, "session": session, "slot": slot, "positions": positions,
                               "multipliers": multipliers, "prices": prices, "sent": len(self.submitted)})

        return sorted(i for i in {*multipliers, *positions} if i not in prices)

    def daily_closes(self, instrument_ids, start, end):
        """
        No closes.
        """

        return pd.DataFrame()

    def cancel_all(self):
        """
        Record the call.
        """

        self.calls.append("cancel_all")
        return []

    def close_all_positions(self, prefix=None):
        """
        Record the call and the order id prefix.
        """

        self.calls.append("close_all_positions")
        self.flatten_prefix = prefix

# %%
# Deployment

# A strategy bound to a deployment of its own name, as before the registry
def deployed(strategy, deployment_id=None, account=None, status="active", folder=None):
    """
    Bind a test strategy to a deployment, the way bind_deployment does,
    without a registry: the deployment's id defaults to the strategy name
    (so the order ids stay {strategy}-...) and its folder to the strategy
    folder. Works on a Strategy and on a SimpleNamespace stand-in.

    Parameters
    ----------
    strategy : Strategy or SimpleNamespace
        The test strategy.
    deployment_id : str or None
        Deployment id; None for the strategy name.
    account : str or None
        Account name; None for paper.account.
    status : str
        Deployment status.
    folder : Path or None
        Deployment folder; None for the strategy folder.

    Returns
    -------
    strategy : Strategy or SimpleNamespace
        The bound strategy.
    """

    d = Deployment(deployment_id or strategy.name, strategy.name,
                   (account or strategy.paper.get("account") or "DEMO").upper(), "paper", status, None, None, None, "UNKNOWN",
                   folder or strategy.folder)
    if is_dataclass(strategy):
        return replace(strategy, deployment=d)
    strategy.deployment, strategy.records, strategy.owner = d, d.folder / "records", d.id

    return strategy

# %%
# Fake Bedrock
class FakeBedrock:
    """
    bedrock-runtime client that answers each Converse request with the next
    turn of a script and records a copy of every request; each call uses 1000
    input and 100 output tokens.

    Parameters
    ----------
    turns : list
        One entry per request: a list of (tool name, tool input) calls, a
        callable request -> such a list, or an exception to raise; an empty
        list, or a request after the last entry, is answered with text only.
    """

    def __init__(self, turns):
        self.turns = list(turns)
        self.requests = []

    def converse(self, **request):
        """
        Keep the request and give the next turn; an exception is raised.
        """

        # A copy, since the caller changes the conversation in later rounds
        self.requests.append(copy.deepcopy(request))
        turn = self.turns[len(self.requests) - 1] if len(self.requests) <= len(self.turns) else []
        if isinstance(turn, Exception):
            raise turn
        if callable(turn):
            turn = turn(request)
        content = [{"toolUse": {"toolUseId": f"t{len(self.requests)}-{i}", "name": name, "input": given}}
                   for i, (name, given) in enumerate(turn)] or [{"text": "no tool"}]
        return {"output": {"message": {"role": "assistant", "content": content}},
                "stopReason": "tool_use" if turn else "end_turn",
                "usage": {"inputTokens": 1000, "outputTokens": 100, "totalTokens": 1100}}

    def choices(self):
        """
        toolChoice of each request, in order.

        Returns
        -------
        choices : list of dict
            {"any": {}} or {"tool": {"name": ...}} per request.
        """

        return [r["toolConfig"]["toolChoice"] for r in self.requests]

# %%
# Fake Fed Website

# RSS document of some items
def fed_rss(items):
    """
    RSS feed of the Federal Reserve Board with these items.

    Parameters
    ----------
    items : list of tuple
        (guid, pubDate) per item.

    Returns
    -------
    feed : bytes
        RSS document.
    """

    entries = "".join(f"<item><title>T {guid}</title><link>https://fed.test/{guid}.htm</link>"
                      f"<guid>https://fed.test/{guid}.htm</guid><category>Monetary Policy</category>"
                      f"<pubDate>{published}</pubDate></item>" for guid, published in items)
    return f"<rss><channel>{entries}</channel></rss>".encode()
