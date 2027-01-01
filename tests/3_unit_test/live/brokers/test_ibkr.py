"""
test_ibkr.py - Unit tests of oxs.live.brokers.ibkr: settings, ledgers, equity
versions and IBKRBroker methods against a fake ib_async socket.
"""

# %%
# Imports
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pandas as pd
import pytest

pytest.importorskip("ib_async")

from oxs.broker_interface.base import NY, OrderIntent, OrderRecord, calendar_clock
from oxs.live.brokers import ibkr
from oxs.runtime import storage

# %%
# Constants

# Paper account id the fake gateway is logged into
ACCOUNT = "DU1234567"

# S3 key of the order ledger of strategy "demo"
LEDGER_KEY = "strategy/demo/records/ibkr-orders.json"

# Contracts the fake gateway knows: conId -> (localSymbol, symbol, last trade date, multiplier)
CONTRACTS = {
    1001: ("MESU6", "MES", "20260918", "5"),
    1003: ("MESH7", "MES", "20270319", "5"),
    1402: ("MGCG7", "MGC", "20270224", "10"),
}

# When the position snapshots were read
TAKEN_AT = datetime(2026, 12, 14, 15, 45, 3, tzinfo=NY)

# %%
# Fake Socket

# ib_async event that supports += and -=
class Event:
    """
    Minimal ib_async Event: handlers are added with +=, removed with -= and
    called by emit.
    """

    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        """
        Add a handler, as event += handler does.
        """

        self.handlers.append(handler)
        return self

    def __isub__(self, handler):
        """
        Remove a handler, as event -= handler does.
        """

        self.handlers.remove(handler)
        return self

    def emit(self, *args):
        """
        Call every handler with args.
        """

        for handler in list(self.handlers):
            handler(*args)

# ib_async.IB stand-in
class FakeSocket:
    """
    The ib_async.IB calls IBKRBroker makes, answered from fixed lists.

    Attributes
    ----------
    summary : list of SimpleNamespace
        accountSummary rows (account, tag, value, currency).
    held : list of SimpleNamespace
        positions rows (contract, position).
    trade_list : list of SimpleNamespace
        trades() rows; openTrades() returns the same list.
    fill_list : list of SimpleNamespace
        fills() rows.
    refuse : set of int
        conIds whose what-if is refused with error 387.
    placed, cancelled, qualified : list
        Calls received.
    """

    def __init__(self):
        self.summary = [SimpleNamespace(account=ACCOUNT, tag="NetLiquidation", value="1000000", currency="USD")]
        self.held, self.trade_list, self.fill_list = [], [], []
        self.refuse = set()
        self.placed, self.cancelled, self.qualified = [], [], []
        self.status = "Submitted"
        self.place_error = None
        self.errorEvent = Event()
        self.bars = {}

    def qualifyContracts(self, *contracts):
        """
        Fill in the contracts of CONTRACTS, as IBKR does by conId.
        """

        self.qualified.append([c.conId for c in contracts])
        for c in contracts:
            if c.conId in CONTRACTS:
                local, symbol, ltd, mult = CONTRACTS[c.conId]
                c.secType, c.localSymbol, c.symbol = "FUT", local, symbol
                c.lastTradeDateOrContractMonth, c.multiplier = ltd, mult
        return contracts

    def positions(self, account):
        """
        Positions of the account.
        """

        return self.held

    def accountSummary(self, account):
        """
        Summary rows of the account.
        """

        return self.summary

    def whatIfOrder(self, contract, order):
        """
        Margin of 500 USD per contract; a refused one sends error 387.
        """

        if contract.conId in self.refuse:
            self.errorEvent.emit(-1, 387, "Unsupported order type", contract)
            return SimpleNamespace(initMarginChange=float("nan"))
        return SimpleNamespace(initMarginChange=str(500.0 * order.totalQuantity))

    def placeOrder(self, contract, order):
        """
        Record the order and answer with its status; place_error is raised.
        """

        self.placed.append((contract, order))
        if self.place_error:
            raise self.place_error
        log = [SimpleNamespace(time=datetime.now(timezone.utc), errorCode=0, message="")]
        if self.status == "Inactive":
            log.append(SimpleNamespace(time=datetime.now(timezone.utc), errorCode=201, message="Order rejected"))
        return SimpleNamespace(order=order, contract=contract, log=log,
                               orderStatus=SimpleNamespace(status=self.status, filled=0.0, avgFillPrice=0.0))

    def sleep(self, seconds):
        """
        Return at once.
        """

        pass

    def reqGlobalCancel(self):
        """
        Fail the test: a global cancel is never allowed.
        """

        raise AssertionError("global cancel would cancel every account's orders")

    def reqAllOpenOrders(self):
        """
        Orders that are still open.
        """

        return [t for t in self.trade_list if t.orderStatus.status not in ("Cancelled", "Filled")]

    def trades(self):
        """
        Trades of this session.
        """

        return self.trade_list

    def openTrades(self):
        """
        Open trades of this session.
        """

        return self.trade_list

    def cancelOrder(self, order):
        """
        Record the cancel and mark the trade as cancelled.
        """

        self.cancelled.append(order.orderRef)
        for t in self.trade_list:
            if t.order is order:
                t.orderStatus.status = "Cancelled"

    def fills(self):
        """
        Fills of this session.
        """

        return self.fill_list

    def reqHistoricalData(self, contract, *args, **kwargs):
        """
        Bars of the contract's symbol, none if not set.
        """

        return self.bars.get(contract.symbol, [])

# A trade row as trades() returns it
def _trade(ref, con_id, qty=2, status="Submitted", filled=0.0, avg=0.0, account=ACCOUNT, action="BUY"):
    """
    SimpleNamespace shaped like an ib_async Trade.
    """

    local, symbol, _, mult = CONTRACTS[con_id]
    order = SimpleNamespace(orderRef=ref, account=account, totalQuantity=qty, filledQuantity=filled, action=action)
    contract = SimpleNamespace(conId=con_id, localSymbol=local, symbol=symbol, multiplier=mult)
    log = [SimpleNamespace(time=datetime(2026, 12, 14, 20, 45, tzinfo=timezone.utc), errorCode=0, message="")]
    return SimpleNamespace(order=order, contract=contract, log=log,
                           orderStatus=SimpleNamespace(status=status, filled=filled, avgFillPrice=avg))

# A fill row as fills() returns it
def _fill(ref, exec_id, shares, price, account=ACCOUNT, commission=None):
    """
    SimpleNamespace shaped like an ib_async Fill.
    """

    ex = SimpleNamespace(orderRef=ref, execId=exec_id, shares=shares, price=price, acctNumber=account,
                         time=datetime(2026, 12, 14, 20, 46, tzinfo=timezone.utc))
    report = SimpleNamespace(commission=commission) if commission is not None else None
    return SimpleNamespace(execution=ex, time=None, commissionReport=report)

# A ledger row
def _record(cid, status="accepted", submitted_at=datetime(2026, 12, 14, 15, 45, tzinfo=NY), **changes):
    """
    OrderRecord for MESH7 with `changes`.
    """

    return OrderRecord(**{"client_order_id": cid, "symbol": "MESH7", "side": "buy", "qty": 2.0, "filled_qty": 0.0,
                          "filled_avg_price": None, "status": status, "submitted_at": submitted_at,
                          "instrument_id": "1003", "multiplier": 5.0, **changes})

# Broker on the fake socket
@pytest.fixture
def broker(tmp_path, monkeypatch):
    """
    IBKRBroker with a FakeSocket and its ledgers in tmp_path, built without
    connecting.
    """

    monkeypatch.setattr(ibkr, "ORDER_WAIT", 0.0)
    b = ibkr.IBKRBroker.__new__(ibkr.IBKRBroker)
    b._account, b._calendar, b._ib = ACCOUNT, "CMES", FakeSocket()
    b._offset, b._fx, b._contracts = timedelta(0), None, {}
    b._orders_path = tmp_path / ibkr.ORDERS_FILE
    b._fills_path = tmp_path / ibkr.FILLS_FILE
    b._equity_path = tmp_path / ibkr.EQUITY_FILE
    b._positions_path = tmp_path / ibkr.POSITIONS_FILE
    return b

# %%
# Settings

def test_settings_overrides(monkeypatch):
    """
    Host, port, client id and market data type come from the environment,
    with whitespace around the account id stripped.
    """

    monkeypatch.setattr(ibkr, "load_dotenv", lambda: None)
    monkeypatch.setenv("IBKR_T1_ACCOUNT_ID", "  DF7654321 ")
    monkeypatch.setenv("IBKR_T1_HOST", "10.0.0.5")
    monkeypatch.setenv("IBKR_T1_PORT", "7497")
    monkeypatch.setenv("IBKR_T1_CLIENT_ID", "9")
    monkeypatch.setenv("IBKR_T1_MARKET_DATA_TYPE", "1")
    assert ibkr.settings("t1") == {"account_id": "DF7654321", "host": "10.0.0.5", "port": 7497, "client_id": 9,
                                   "market_data_type": 1}

def test_client_id_is_base_plus_command_offset(monkeypatch):
    """
    Each command adds its own offset to the base, so commands running at the
    same time on one gateway never share a client id (AD-34).
    """

    monkeypatch.setattr(ibkr, "load_dotenv", lambda: None)
    monkeypatch.setenv("IBKR_T3_ACCOUNT_ID", "DU1")
    monkeypatch.setenv("IBKR_T3_CLIENT_ID", "10")
    ids = {c: ibkr.settings("t3", c)["client_id"] for c in ibkr.CLIENT_ID_OFFSETS}
    assert ids == {"rebalance": 10, "performance": 11, "status": 12, "halt": 13, "flatten": 14, "data_update": 15}
    monkeypatch.delenv("IBKR_T3_CLIENT_ID")
    assert ibkr.settings("t3")["client_id"] == 1
    with pytest.raises(KeyError, match="backtest"):
        ibkr.settings("t3", "backtest")

def test_settings_need_a_paper_account_id(monkeypatch):
    """
    A missing id and a live id (U...) both raise RuntimeError.
    """

    monkeypatch.setattr(ibkr, "load_dotenv", lambda: None)
    monkeypatch.delenv("IBKR_T2_ACCOUNT_ID", raising=False)
    with pytest.raises(RuntimeError, match="set IBKR_T2_ACCOUNT_ID"):
        ibkr.settings("t2")
    monkeypatch.setenv("IBKR_T2_ACCOUNT_ID", "U999")
    with pytest.raises(RuntimeError, match="refusing to trade"):
        ibkr.settings("t2")

# %%
# Helpers

@pytest.mark.parametrize("value, expected", [
    (Decimal("2.5"), 2.5), ("3", 3.0), ("abc", None), (float("inf"), None), (-1.5, -1.5), (0, 0.0),
])
def test_number(value, expected):
    """
    Decimals and numeric strings convert; text and infinities give None.
    """

    assert ibkr._number(value) == expected

@pytest.mark.parametrize("ib_status, filled, expected", [
    ("PreSubmitted", 1, "partially_filled"),
    ("Filled", 1, "filled"),
    ("Cancelled", 1, "canceled"),
    ("ApiCancelled", 0, "canceled"),
    ("PendingSubmit", 0, "pending_new"),
])
def test_status(ib_status, filled, expected):
    """
    Only live statuses become partially_filled; a cancelled partial fill
    stays canceled.
    """

    assert ibkr._status(ib_status, filled, 2) == expected

# %%
# Local Ledgers

def test_old_ledger_rows_get_session_and_reason(tmp_path):
    """
    A row written before futures (no exec_session, reason, instrument_id,
    multiplier) loads with session and reason from its id and the defaults.
    """

    path = tmp_path / ibkr.ORDERS_FILE
    cid = "demo-2024-12-31-SPY-open"
    path.write_text(json.dumps({cid: {"client_order_id": cid, "symbol": "SPY", "side": "buy", "qty": 10.0,
                                      "filled_qty": 10.0, "filled_avg_price": 586.37, "status": "filled",
                                      "submitted_at": "2024-12-31T15:00:00-05:00", "updated_at": None}}))
    r = ibkr._load_orders(path)[cid]
    assert (r.exec_session, r.reason, r.instrument_id, r.multiplier) == ("2024-12-31", "open", None, 1.0)
    assert r.submitted_at.tzinfo is not None and r.updated_at is None

def test_no_ledger_path_reads_and_writes_nothing():
    """
    A broker without state_dir has no ledger: loads are empty, saves do nothing.
    """

    ibkr._save_orders(None, {"x": _record("x")})
    ibkr._save_fills(None, {"e": {}})
    assert ibkr._load_orders(None) == {} and ibkr._load_fills(None) == {}

def test_merge_keeps_ledger_only_orders_and_live_times():
    """
    Orders IBKR no longer reports stay as they are; an order only IBKR knows
    keeps IBKR's submission time.
    """

    old = _record("demo-2026-12-11T1445-MESH7-open", status="filled")
    live = _record("demo-2026-12-14T1445-MESH7-adjust", submitted_at=datetime(2026, 12, 14, 15, 46, tzinfo=NY))
    merged = ibkr._merge({old.client_order_id: old}, {live.client_order_id: live})
    assert merged[old.client_order_id] == old
    assert merged[live.client_order_id].submitted_at == live.submitted_at

def test_merge_keeps_ledger_qty_of_a_completed_order():
    """
    IBKR reports an order quantity of 0 for an order filled before this
    connection: the ledger's quantity stays, and an order only IBKR knows
    gets its filled quantity.
    """

    sent = _record("demo-2026-12-23T1400-MCLH7-open", qty=11.0)
    done = _record(sent.client_order_id, qty=0.0, filled_qty=11.0, status="filled")
    other = _record("demo-2026-12-23T1400-MESH7-open", qty=0.0, filled_qty=2.0, status="filled")
    merged = ibkr._merge({sent.client_order_id: sent}, {done.client_order_id: done, other.client_order_id: other})
    assert merged[sent.client_order_id].qty == 11.0
    assert merged[sent.client_order_id].status == "filled"
    assert merged[other.client_order_id].qty == 2.0

def test_reconnect_keeps_ledger_qty(broker):
    """
    A new connection (the performance run) that sees the filled order with
    totalQuantity 0 does not overwrite the quantity that was sent.
    """

    ref = "demo-2026-12-23T1400-MESH7-open"
    ibkr._save_orders(broker._orders_path, {ref: _record(ref, qty=2.0)})
    broker._ib.trade_list = [_trade(ref, 1003, qty=0, status="Filled", filled=2.0, avg=7427.0)]
    ledger = broker._sync_orders(None)
    assert (ledger[ref].qty, ledger[ref].filled_qty, ledger[ref].status) == (2.0, 2.0, "filled")

# %%
# Equity History

def test_equity_file_without_rows_saves_again(tmp_path):
    """
    A new paper account has no previous-day equity, so the first run writes only the header; the next run
    reads that file and saves it again without adding a row.
    """

    path = tmp_path / ibkr.EQUITY_FILE
    ibkr._save_equity(path, ibkr._load_equity(None))
    versions = ibkr._load_equity(path)
    assert versions.empty and pd.api.types.is_datetime64_any_dtype(versions["session"])
    ibkr._save_equity(path, versions)
    assert path.read_text().strip() == ",".join(ibkr.EQUITY_COLUMNS)

def test_equity_change_below_half_cent_adds_no_version():
    """
    A value within 0.005 USD of the current version is the same value.
    """

    day = pd.Timestamp("2026-12-11")
    v = ibkr._equity_versions(ibkr._load_equity(None), day, 100000.0, "NetLiquidation",
                              pd.Timestamp("2026-12-11 22:05", tz="UTC"))
    same = ibkr._equity_versions(v, day, 100000.004, "PreviousDayEquityWithLoanValue",
                                 pd.Timestamp("2026-12-14 15:00", tz="UTC"))
    assert len(same) == 1

def test_equity_sessions_are_versioned_independently():
    """
    A new value for one session closes only that session's current version.
    """

    v = ibkr._load_equity(None)
    for day, value, at in [("2026-12-10", 99000.0, "2026-12-10 22:05"), ("2026-12-11", 100000.0, "2026-12-11 22:05"),
                           ("2026-12-11", 100010.0, "2026-12-14 15:00")]:
        v = ibkr._equity_versions(v, pd.Timestamp(day), value, "NetLiquidation", pd.Timestamp(at, tz="UTC"))
    assert v["known_to"].isna().tolist() == [True, False, True]

def test_equity_history_uses_current_positive_values(broker):
    """
    equity_history keeps each session's current value from `start` on,
    leaving out superseded and non-positive values.
    """

    v = ibkr._load_equity(None)
    for day, value, at in [("2026-12-09", 98000.0, "2026-12-09 22:05"), ("2026-12-10", 0.0, "2026-12-10 22:05"),
                           ("2026-12-11", 100000.0, "2026-12-11 22:05"), ("2026-12-11", 100010.0, "2026-12-14 15:00")]:
        v = ibkr._equity_versions(v, pd.Timestamp(day), value, "NetLiquidation", pd.Timestamp(at, tz="UTC"))
    ibkr._save_equity(broker._equity_path, v)
    equity = broker.equity_history(date(2026, 12, 10))
    assert equity.to_dict() == {pd.Timestamp("2026-12-11"): 100010.0}

# %%
# Account And Contracts

def test_positions_keep_nonzero_futures(broker):
    """
    Only non-zero futures positions are returned, keyed by conId text.
    """

    broker._ib.held = [SimpleNamespace(contract=SimpleNamespace(conId=1003, secType="FUT"), position=-2.0),
                       SimpleNamespace(contract=SimpleNamespace(conId=1402, secType="FUT"), position=0.0),
                       SimpleNamespace(contract=SimpleNamespace(conId=7, secType="STK"), position=5.0)]
    assert broker.positions() == {"1003": -2}

def test_assets_mark_expired_and_unknown_contracts(broker):
    """
    A contract past its last trade date and an unknown conId are not tradable.
    """

    assets = broker.assets(["1003", "1001", "999"])
    assert assets["1003"].tradable and assets["1003"].shortable
    assert not assets["1001"].tradable and not assets["999"].tradable

def test_qualified_contracts_are_cached(broker):
    """
    Each conId is asked for once, unknown ones included.
    """

    broker._qualified(["1003", "999"])
    broker._qualified(["1003", "999", "1402"])
    assert broker._ib.qualified == [[1003, 999], [1402]]

def test_summary_converts_to_usd(broker):
    """
    Non-USD values are converted at the base currency rate; the first value
    of a tag wins and other accounts are ignored.
    """

    broker._fx = 1.25
    broker._ib.summary = [
        SimpleNamespace(account=ACCOUNT, tag="NetLiquidation", value="1000", currency="GBP"),
        SimpleNamespace(account=ACCOUNT, tag="NetLiquidation", value="5", currency="USD"),
        SimpleNamespace(account=ACCOUNT, tag="BuyingPower", value="400", currency="USD"),
        SimpleNamespace(account="DU0000001", tag="InitMarginReq", value="9", currency="USD"),
        SimpleNamespace(account=ACCOUNT, tag="AccountType", value="INDIVIDUAL", currency=""),
    ]
    assert broker._summary() == {"NetLiquidation": 1250.0, "BuyingPower": 400.0}

def test_usd_rate_from_fx_future_once(broker):
    """
    A GBP account reads the M6B close once; an unsupported currency raises.
    """

    broker._ib.summary = [SimpleNamespace(account=ACCOUNT, tag="NetLiquidation", value="1", currency="GBP")]
    broker._ib.bars = {"M6B": [SimpleNamespace(close=1.2), SimpleNamespace(close=1.27)]}
    assert broker._usd_rate() == 1.27
    broker._ib.bars = {}
    assert broker._usd_rate() == 1.27
    broker._fx = None
    broker._ib.summary[0].currency = "JPY"
    with pytest.raises(RuntimeError, match="JPY"):
        broker._usd_rate()

# %%
# Margin

def test_margin_collects_refusals(broker):
    """
    Priced orders add up their margin change; a refused what-if and an
    unknown conId become error lines with IBKR's message.
    """

    broker._ib.refuse = {1402}
    broker._ib.summary += [SimpleNamespace(account=ACCOUNT, tag="InitMarginReq", value="2000", currency="USD"),
                           SimpleNamespace(account=ACCOUNT, tag="EquityWithLoanValue", value="90000", currency="USD")]
    intents = [OrderIntent("1003", "MESH7", "buy", 2, "d-2026-12-14T1445-MESH7-open", 0.3, "open", 5.0),
               OrderIntent("1402", "MGCG7", "buy", 1, "d-2026-12-14T1445-MGCG7-open", 0.2, "open", 10.0),
               OrderIntent("999", "XXZ6", "sell", 1, "d-2026-12-14T1445-XXZ6-close", 0.0, "close")]
    impact = broker.margin(intents, "moc")
    assert (impact.init_before, impact.init_change, impact.equity_with_loan) == (2000.0, 1000.0, 90000.0)
    assert impact.errors == ("MGCG7: IBKR what-if refused the moc order: 387 Unsupported order type",
                             "XXZ6: IBKR does not know conId 999")
    assert broker._ib.errorEvent.handlers == []

# %%
# Submit

def test_submit_writes_ledger_before_sending(broker):
    """
    The pending order is in the ledger when placeOrder runs, and the ledger
    then holds the acknowledged status; the IBKR order carries the id and
    the account.
    """

    seen = []
    place = broker._ib.placeOrder
    broker._ib.placeOrder = lambda c, o: seen.append(ibkr._load_orders(broker._orders_path)) or place(c, o)
    intent = OrderIntent("1003", "MESH7", "sell", 3, "demo-2026-12-14T1445-MESH7-adjust", -0.1, "adjust", 5.0)
    assert broker.submit(intent, "market") == "new"
    assert seen[0][intent.client_order_id].status == "pending_new"
    r = ibkr._load_orders(broker._orders_path)[intent.client_order_id]
    assert (r.status, r.exec_session, r.reason, r.multiplier, r.instrument_id) == ("new", "2026-12-14", "adjust",
                                                                                   5.0, "1003")
    _, order = broker._ib.placed[0]
    assert (order.action, order.totalQuantity, order.orderType, order.orderRef, order.account) == \
        ("SELL", 3, "MKT", intent.client_order_id, ACCOUNT)

def test_submit_limit_sets_price(broker):
    """
    A limit order goes out as LMT at the intent's limit price.
    """

    intent = OrderIntent("1003", "MESH7", "buy", 1, "demo-2026-12-14T1445-MESH7-open", 0.1, "open", 5.0, 6000.25)
    broker.submit(intent, "limit")
    _, order = broker._ib.placed[0]
    assert order.orderType == "LMT" and order.lmtPrice == 6000.25

def test_failed_send_is_dropped_from_ledger(broker):
    """
    placeOrder raising leaves no ledger entry and the error goes up.
    """

    broker._ib.place_error = ConnectionError("socket closed")
    intent = OrderIntent("1003", "MESH7", "buy", 1, "demo-2026-12-14T1445-MESH7-open", 0.1, "open", 5.0)
    with pytest.raises(ConnectionError, match="socket closed"):
        broker.submit(intent, "market")
    assert ibkr._load_orders(broker._orders_path) == {}

# Broker whose ledger is uploaded by a running S3 task
@pytest.fixture
def s3_broker(broker, s3):
    """
    `broker` with its ledgers in strategy/demo/records, inside a task that
    holds the lock of "demo".
    """

    from oxs.etl import paths

    records = paths.DATA_DIR.parent / "strategy" / "demo" / "records"
    broker._orders_path = records / ibkr.ORDERS_FILE
    broker._fills_path = records / ibkr.FILLS_FILE
    broker._equity_path = records / ibkr.EQUITY_FILE
    broker._positions_path = records / ibkr.POSITIONS_FILE
    s3.scope = "strategy/demo/"
    return broker

def test_position_snapshot_is_uploaded_at_once(s3_broker, s3):
    """
    Each snapshot is in S3 as soon as record_positions returns.
    """

    s3_broker.record_positions(TAKEN_AT, date(2026, 12, 14), "14:45", {"1003": 2}, {"1003": 5.0}, {"1003": 7050.0})
    body, _ = s3.get("strategy/demo/records/ibkr-positions.csv")
    assert body == s3_broker._positions_path.read_bytes() and b"1003" in body

def test_pending_order_is_in_s3_before_sending(s3_broker, s3):
    """
    When placeOrder runs, S3 already has the order as pending_new.
    """

    seen = []
    place = s3_broker._ib.placeOrder
    s3_broker._ib.placeOrder = lambda c, o: seen.append(s3.get(LEDGER_KEY)[0]) or place(c, o)
    intent = OrderIntent("1003", "MESH7", "buy", 1, "demo-2026-12-14T1445-MESH7-open", 0.1, "open", 5.0)
    assert s3_broker.submit(intent, "market") == "new"
    assert b'"pending_new"' in seen[0] and b'"new"' in s3.get(LEDGER_KEY)[0]

def test_order_is_not_sent_if_the_ledger_cannot_be_uploaded(s3_broker, s3, monkeypatch):
    """
    A failed upload before sending stops the order and leaves it out of the
    ledger, so a later run can send it.
    """

    # S3 that does not answer
    def broken(*args):
        raise storage.StorageError("no answer")

    monkeypatch.setattr(s3, "put", broken)
    intent = OrderIntent("1003", "MESH7", "buy", 1, "demo-2026-12-14T1445-MESH7-open", 0.1, "open", 5.0)
    with pytest.raises(storage.StorageError, match="no answer"):
        s3_broker.submit(intent, "market")
    assert s3_broker._ib.placed == [] and ibkr._load_orders(s3_broker._orders_path) == {}

def test_sent_order_is_not_reported_as_rejected(s3_broker, s3, monkeypatch):
    """
    If only the upload after sending fails, the order counts as sent and S3
    keeps it as pending_new.
    """

    put, uploads = s3.put, []

    # S3 that only answers the first upload
    def first_only(*args):
        uploads.append(args)
        if len(uploads) > 1:
            raise storage.StorageError("no answer")
        put(*args)

    monkeypatch.setattr(s3, "put", first_only)
    intent = OrderIntent("1003", "MESH7", "buy", 1, "demo-2026-12-14T1445-MESH7-open", 0.1, "open", 5.0)
    assert s3_broker.submit(intent, "market") == "new"
    assert len(s3_broker._ib.placed) == 1 and b'"pending_new"' in s3.get(LEDGER_KEY)[0]

def test_rejected_order_raises_and_stays_in_ledger(broker):
    """
    An Inactive order raises with IBKR's error codes and is kept as rejected.
    """

    broker._ib.status = "Inactive"
    intent = OrderIntent("1003", "MESH7", "buy", 1, "demo-2026-12-14T1445-MESH7-open", 0.1, "open", 5.0)
    with pytest.raises(RuntimeError, match="201 Order rejected"):
        broker.submit(intent, "market")
    assert ibkr._load_orders(broker._orders_path)[intent.client_order_id].status == "rejected"

@pytest.mark.parametrize("intent, order_type, match", [
    (OrderIntent("1003", "MESH7", "buy", 1, "d-2026-12-14T1445-MESH7-open", 0.1, "open"), "stop", "order_type"),
    (OrderIntent("1003", "MESH7", "buy", 1, "d-2026-12-14T1445-MESH7-open", 0.1, "open"), "limit", "limit price"),
    (OrderIntent("999", "XXZ6", "buy", 1, "d-2026-12-14T1445-XXZ6-open", 0.1, "open"), "market", "conId 999"),
])
def test_submit_refuses_bad_orders(broker, intent, order_type, match):
    """
    An unknown order type, a limit order without a price and an unknown
    conId raise ValueError before anything is written or sent.
    """

    with pytest.raises(ValueError, match=match):
        broker.submit(intent, order_type)
    assert broker._ib.placed == [] and not broker._orders_path.exists()

# %%
# Open Orders

def test_cancel_orders_only_in_this_account(broker):
    """
    Only wanted ids of this account (or with no account set) are cancelled.
    """

    broker._ib.trade_list = [_trade("a", 1003), _trade("b", 1003, account="DU0000001"), _trade("c", 1003, account=""),
                             _trade("d", 1003)]
    assert broker.cancel_orders(["a", "b", "c"]) == ["a", "c"]
    assert broker._ib.cancelled == ["a", "c"]

def test_live_orders_average_fills(broker):
    """
    Fill size and average price come from the executions when IBKR's order
    status lags; fills of other accounts and orders without a ref are skipped.
    """

    ref = "demo-2026-12-14T1445-MESH7-open"
    broker._ib.trade_list = [_trade(ref, 1003, qty=2), _trade("", 1402)]
    broker._ib.fill_list = [_fill(ref, "e1", 1.0, 100.0), _fill(ref, "e2", 1.0, 102.0),
                            _fill(ref, "e3", 5.0, 1.0, account="DU0000001")]
    orders = broker._live_orders()
    assert list(orders) == [ref]
    r = orders[ref]
    assert (r.filled_qty, r.filled_avg_price, r.status, r.multiplier, r.instrument_id) == (2.0, 101.0, "new", 5.0,
                                                                                          "1003")

def test_unfilled_live_order_has_no_price(broker):
    """
    An order with nothing filled has filled_avg_price None.
    """

    broker._ib.trade_list = [_trade("demo-2026-12-14T1445-MGCG7-open", 1402, status="PreSubmitted")]
    r = broker._live_orders()["demo-2026-12-14T1445-MGCG7-open"]
    assert r.filled_qty == 0.0 and r.filled_avg_price is None and r.status == "accepted"

def test_sync_fills_adds_each_execution_once(broker):
    """
    Executions of ledger orders are added once by execId; others are skipped.
    """

    ref = "demo-2026-12-14T1445-MESH7-open"
    ledger = {ref: _record(ref)}
    broker._ib.fill_list = [_fill(ref, "e1", 1.0, 100.0, commission=0.62), _fill("other", "e2", 1.0, 100.0)]
    broker._sync_fills(ledger)
    broker._ib.fill_list.append(_fill(ref, "e3", 1.0, 101.0))
    broker._sync_fills(ledger)
    fills = ibkr._load_fills(broker._fills_path)
    assert sorted(fills) == ["e1", "e3"]
    assert fills["e1"]["commission"] == 0.62 and fills["e3"]["commission"] is None
    assert fills["e1"]["filled_at"] == "2026-12-14T20:46:00+00:00"

def test_sync_fills_adds_a_late_commission(broker):
    """
    ib_async's empty report is not a commission of 0; the real one is filled
    in when it arrives, and fills_with_prefix returns it.
    """

    ref = "demo-2026-12-14T1445-MESH7-open"
    fill = _fill(ref, "e1", 1.0, 100.0)
    fill.commissionReport = SimpleNamespace(execId="", commission=0.0)
    broker._ib.fill_list = [fill]
    broker._sync_fills({ref: _record(ref)})
    assert broker.fills_with_prefix("demo-")[0]["commission"] is None
    fill.commissionReport = SimpleNamespace(execId="e1", commission=0.62)
    broker._sync_fills({ref: _record(ref)})
    assert [f["commission"] for f in broker.fills_with_prefix("demo-")] == [0.62]
    assert broker.fills_with_prefix("other-") == []

def test_delayed_fill_stays_with_its_deployment(broker, tmp_path):
    """
    After a switch on the same account, the old deployment's late fill and commission go to its own
    ledger folder only: the new deployment's broker never records them, and the old one's next run
    (performance --settle) fills them in.
    """

    old_ref, new_ref = "alpha-a1-2026-12-14T1445-MESH7-open", "beta-b1-2026-12-15T0900-MESH7-open"
    new = ibkr.IBKRBroker.__new__(ibkr.IBKRBroker)
    new.__dict__.update(broker.__dict__)
    new._fills_path = tmp_path / "b1" / ibkr.FILLS_FILE
    new._fills_path.parent.mkdir()
    late = _fill(old_ref, "e1", 1.0, 100.0)
    late.commissionReport = SimpleNamespace(execId="e1", commission=0.62)
    broker._ib.fill_list = [late, _fill(new_ref, "e2", 1.0, 101.0, commission=0.5)]

    new._sync_fills({new_ref: _record(new_ref)})
    broker._sync_fills({old_ref: _record(old_ref)})
    assert list(ibkr._load_fills(new._fills_path)) == ["e2"]
    old = ibkr._load_fills(broker._fills_path)
    assert list(old) == ["e1"] and old["e1"]["commission"] == 0.62

def test_expired_contracts_only_for_prices(broker):
    """
    An expired contract is found for historical prices, never for trading.
    """

    # IBKR that only finds a contract asked for with includeExpired
    def qualify(*contracts):
        for c in contracts:
            if c.includeExpired:
                c.secType = "FUT"
        return contracts

    broker._ib.qualifyContracts = qualify
    assert list(broker._qualified(["1001"], expired=True)) == ["1001"]
    assert broker._qualified(["1001"]) == {}

def test_daily_closes_without_bars_raises(broker):
    """
    IBKR answers error 162 (no bars) for every contract: a RuntimeError
    naming the contracts, not a TypeError from comparing a RangeIndex with a
    date.
    """

    with pytest.raises(RuntimeError, match=r"no daily close for MESH7 \(1003\), MGCG7 \(1402\) from 2026-12-23"):
        broker.daily_closes(["1003", "1402"], date(2026, 12, 23), date(2026, 12, 23))

def test_daily_closes_with_one_contract_missing_raises(broker):
    """
    One contract has closes, the other none in the period: the run stops
    and names only the missing one.
    """

    # One close, for conId 1003 only
    def history(contract, **kwargs):
        return [SimpleNamespace(date=date(2026, 12, 23), close=6023.0)] if contract.conId == 1003 else []

    broker._ib.reqHistoricalData = history
    with pytest.raises(RuntimeError, match=r"no daily close for MGCG7 \(1402\) from"):
        broker.daily_closes(["1003", "1402"], date(2026, 12, 23), date(2026, 12, 23))

def test_daily_closes_unknown_contract_raises(broker):
    """
    A conId IBKR does not know has no close either.
    """

    with pytest.raises(RuntimeError, match=r"conId 999 \(unknown\)"):
        broker.daily_closes(["999"], date(2026, 12, 23), date(2026, 12, 23))

def test_daily_closes_asks_at_least_five_days(broker):
    """
    A one-session request asks IBKR for CLOSE_MIN_DAYS days and keeps only
    the session asked for.
    """

    asked = []

    # Three closes; remembers the duration asked for
    def history(contract, **kwargs):
        asked.append(kwargs["durationStr"])
        return [SimpleNamespace(date=date(2026, 12, d), close=6000.0 + d) for d in (21, 22, 23)]

    broker._ib.reqHistoricalData = history
    closes = broker.daily_closes(["1003"], date(2026, 12, 23), date(2026, 12, 23))
    assert asked == [f"{ibkr.CLOSE_MIN_DAYS} D"]
    assert closes["1003"].to_dict() == {pd.Timestamp(2026, 12, 23): 6023.0}

def test_orders_with_prefix_picks_up_new_ids_and_filters_time(broker):
    """
    Live orders with the prefix join the ledger; orders sent before `since`
    and other strategies' orders are left out; the rest are oldest first.
    """

    old = _record("demo-2026-11-02T1445-MESH7-open", submitted_at=datetime(2026, 11, 2, 15, 45, tzinfo=NY))
    other = _record("other-2026-12-14T1445-MESH7-open")
    ibkr._save_orders(broker._orders_path, {old.client_order_id: old, other.client_order_id: other})
    broker._ib.trade_list = [_trade("demo-2026-12-14T1445-MESH7-open", 1003),
                             _trade("demo-2026-12-11T1445-MGCG7-open", 1402)]
    broker._ib.trade_list[1].log[0].time = datetime(2026, 12, 11, 20, 45, tzinfo=timezone.utc)
    orders = broker.orders_with_prefix("demo-", datetime(2026, 12, 1, tzinfo=NY))
    assert [r.client_order_id for r in orders] == ["demo-2026-12-11T1445-MGCG7-open",
                                                   "demo-2026-12-14T1445-MESH7-open"]
    assert len(ibkr._load_orders(broker._orders_path)) == 4

def test_close_all_positions_sends_opposite_market_orders(broker):
    """
    Each futures position gets an opposite market order tagged flatten-;
    an unknown conId is skipped.
    """

    broker._ib.held = [SimpleNamespace(contract=SimpleNamespace(conId=1003, secType="FUT"), position=2.0),
                       SimpleNamespace(contract=SimpleNamespace(conId=1402, secType="FUT"), position=-1.0),
                       SimpleNamespace(contract=SimpleNamespace(conId=999, secType="FUT"), position=1.0)]
    broker.close_all_positions()
    sent = [(o.action, o.totalQuantity, o.orderRef.split("-")[0], o.orderRef.split("-")[-1])
            for _, o in broker._ib.placed]
    assert sent == [("SELL", 2.0, "flatten", "MESH7"), ("BUY", 1.0, "flatten", "MGCG7")]

def test_cancel_all_leaves_other_accounts_alone(broker):
    """
    cancel_all cancels this account's open orders, from any client, and
    never the orders of another account on the same gateway.
    """

    broker._ib.trade_list = [_trade("demo-2026-12-14T1445-MESH7-open", 1003),
                             _trade("other-2026-12-14T1445-MESH7-open", 1003, account="DU7654321")]
    assert broker.cancel_all() == []
    assert broker._ib.cancelled == ["demo-2026-12-14T1445-MESH7-open"]

def test_flatten_with_prefix_goes_through_the_ledger(broker):
    """
    With a deployment prefix, the closing orders are rebalance-style close
    orders in the ledger, so their fills belong to the deployment.
    """

    broker._ib.held = [SimpleNamespace(contract=SimpleNamespace(conId=1003, secType="FUT"), position=2.0)]
    broker.close_all_positions(prefix="demo-")
    (_, order), = broker._ib.placed
    assert order.action == "SELL" and order.orderRef.startswith("demo-") and order.orderRef.endswith("-MESH7-close")
    assert order.orderRef in ibkr._load_orders(broker._orders_path)

# %%
# Position Snapshots

def test_position_snapshot_rows(broker):
    """
    One row per contract, sorted, with qty 0 for a contract not held and a
    negative market value for a short.
    """

    left_out = broker.record_positions(TAKEN_AT, date(2026, 12, 14), "14:45", {"1402": -1},
                                       {"1402": 10.0, "1003": 5.0}, {"1003": 7050.25, "1402": 2600.1})
    assert left_out == []
    assert broker._positions_path.read_text().splitlines() == [
        "taken_at,instrument_id,session,slot,qty,price,multiplier,market_value",
        "2026-12-14T20:45:03Z,1003,2026-12-14,14:45,0,7050.25,5.0,0.0",
        "2026-12-14T20:45:03Z,1402,2026-12-14,14:45,-1,2600.1,10.0,-26001.0"]

def test_position_snapshots_are_only_added(broker):
    """
    A later snapshot leaves the earlier rows as they are; after the close
    slot is empty.
    """

    broker.record_positions(TAKEN_AT, date(2026, 12, 14), "14:45", {}, {"1003": 5.0}, {"1003": 7050.0})
    before = broker._positions_path.read_text()
    broker.record_positions(TAKEN_AT + timedelta(hours=2), date(2026, 12, 14), None, {"1003": 2}, {"1003": 5.0},
                            {"1003": 7060.0})
    after = broker._positions_path.read_text()
    assert after == before + "2026-12-14T22:45:03Z,1003,2026-12-14,,2,7060.0,5.0,70600.0\n"

def test_position_snapshot_asks_ibkr_for_an_unknown_multiplier(broker):
    """
    A contract held that gold does not know gets its multiplier from IBKR.
    """

    assert broker.record_positions(TAKEN_AT, date(2026, 12, 14), None, {"1402": 1}, {}, {"1402": 2600.0}) == []
    assert broker._positions_path.read_text().endswith(",1402,2026-12-14,,1,2600.0,10.0,26000.0\n")

def test_position_snapshot_without_price_is_reported(broker):
    """
    A contract without a usable price is returned, and nothing is written for it.
    """

    left_out = broker.record_positions(TAKEN_AT, date(2026, 12, 14), None, {"1003": 2}, {"1003": 5.0},
                                       {"1003": float("nan")})
    assert left_out == ["1003"] and not broker._positions_path.exists()

# %%
# Equity After The Close

@pytest.mark.parametrize("day, hour, expected", [
    (14, 15, {"2026-12-11": 99.0}),
    (14, 17, {"2026-12-11": 99.0, "2026-12-14": 100.0}),
    (14, 19, {"2026-12-11": 99.0}),
    (18, 17, {"2026-12-17": 99.0, "2026-12-18": 100.0}),
    (12, 12, {})])
def test_todays_equity_is_recorded_between_close_and_reopening(broker, monkeypatch, day, hour, expected):
    """
    Today's NetLiquidation is recorded after the 17:00 New York close, on a
    Monday as on a Friday, but not once CME has reopened for the next session.
    """

    now = datetime(2026, 12, day, hour, 5, tzinfo=NY)
    monkeypatch.setattr(broker, "clock", lambda: calendar_clock(now, "CMES"))
    broker._ib.summary = [SimpleNamespace(account=ACCOUNT, tag=tag, value=value, currency="USD")
                          for tag, value in (("NetLiquidation", "100"), ("PreviousDayEquityWithLoanValue", "99"))]
    broker._record_equity()
    equity = broker.equity_history(date(2026, 12, 1))
    assert {str(k.date()): v for k, v in equity.items()} == expected

# %%
# Orders Sent Again

@pytest.mark.parametrize("order", [("Inactive", "Submitted"), ("Submitted", "Inactive")])
def test_order_sent_again_hides_the_failed_one(broker, order):
    """
    A rejected order and its second send share one orderRef: the live one
    counts, in whichever order IBKR reports them.
    """

    cid = "demo-2026-12-14T1445-MESH7-open"
    broker._ib._trades = [_trade(cid, 1003, status=s) for s in order]
    broker._ib.trades = lambda: broker._ib._trades
    assert broker._live_orders()[cid].status == "new"
