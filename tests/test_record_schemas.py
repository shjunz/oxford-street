"""
test_record_schemas.py - Check JSON records written by the code against their schemas.
"""

# Schemas in docs/D4_architecture/D3_physical/schemas/ and the code that writes
# the JSON files are kept by hand. These tests fail when the two drift apart,
# e.g. a field added in code but not in the schema.
#
# Run from the repository root:
#     uv run --extra dev pytest tests/

# %%
# Imports
import json
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import exchange_calendars as xcals
import pandas as pd
import pytest
from jsonschema import Draft202012Validator, FormatChecker

from oxs.live import runner
from oxs.live.brokers.base import ORDER_TYPES, AccountState, AssetInfo, MarketClock, OrderRecord
from oxs.live.loader import load_strategy

# %%
# Constants

# Repository root and schema folder
ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "docs" / "D4_architecture" / "D3_physical" / "schemas"

# Exchange time zone: sessions are New York dates
NY = ZoneInfo("America/New_York")

# Schema name -> glob of the repository files it describes
FILES = {
    "download-record": "**/bronze/**/*.json",
    "clean-record": "**/gold/**/*.json",
    "sync-state": "strategy/*/data/sync_state.json",
    "run-record": "strategy/*/records/*-rebalance.json",
    "order-ledger": "strategy/*/records/ibkr-orders.json",
}

# %%
# Schema Errors
def schema_errors(name, document):
    """
    Errors of a JSON document against one schema, with date and date-time
    formats checked.

    Parameters
    ----------
    name : str
        Schema name, e.g. 'run-record' for run-record.schema.json.
    document : dict
        Parsed JSON document.

    Returns
    -------
    errors : list of str
        One '<field path>: <message>' per error. Empty if the document matches.
    """

    schema = json.loads((SCHEMA_DIR / f"{name}.schema.json").read_text())
    validator = Draft202012Validator(schema, format_checker=FormatChecker())

    return [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}"
            for e in validator.iter_errors(document)]

# %%
# Schemas
@pytest.mark.parametrize("path", sorted(SCHEMA_DIR.glob("*.schema.json")), ids=lambda p: p.name)
def test_schema_is_valid(path):
    """
    Each schema file is a valid Draft 2020-12 JSON Schema.
    """

    Draft202012Validator.check_schema(json.loads(path.read_text()))

# %%
# Existing Files

# Schema name and path of every repository file that a schema describes
def _existing_files():
    """
    Test cases of the JSON files already in the repository.

    Returns
    -------
    cases : list of pytest.param
        (schema name, file path) per file.
    """

    return [pytest.param(name, path, id=f"{name}:{path.relative_to(ROOT)}")
            for name, pattern in FILES.items()
            for path in sorted(ROOT.glob(pattern)) if ".venv" not in path.parts]

# Each file matches its schema
@pytest.mark.parametrize("name,path", _existing_files())
def test_existing_file_matches_schema(name, path):
    """
    A JSON file in the repository matches its schema.
    """

    assert schema_errors(name, json.loads(path.read_text())) == []

# %%
# Fake Broker
class FakeBroker:
    """
    Broker with a fixed clock inside market hours, an empty account and every
    asset tradable at $100.

    Parameters
    ----------
    now : datetime
        Clock time, America/New_York.
    previous : list of OrderRecord
        Orders of earlier rounds; cancel_orders marks open ones canceled.
    """

    def __init__(self, now, previous=()):
        self.now = now
        self.cal = xcals.get_calendar("XNYS")
        self.previous = list(previous)

    def clock(self):
        """
        Market open at `now`, closing at the session's close.
        """

        close = self.cal.session_close(self.now.date()).tz_convert(NY).to_pydatetime()

        return MarketClock(timestamp=self.now, is_open=True,
                           next_open=self.now + timedelta(days=1), next_close=close)

    def sessions(self, start, end):
        """
        XNYS sessions from start to end.
        """

        return [d.date() for d in self.cal.sessions_in_range(start, end)]

    def account(self):
        """
        Active account with enough equity for the strategy's capital.
        """

        return AccountState(equity=200_000.0, buying_power=400_000.0, active=True,
                            trading_blocked=False, account_blocked=False, status="ACTIVE")

    def positions(self):
        """
        No positions.
        """

        return {}

    def assets(self, symbols):
        """
        Every symbol tradable and shortable.
        """

        return {s: AssetInfo(tradable=True, shortable=True, easy_to_borrow=True) for s in symbols}

    def latest_prices(self, symbols):
        """
        $100 per symbol.
        """

        return {s: 100.0 for s in symbols}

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
        Accept every order of a known order type.
        """

        assert order_type in ORDER_TYPES

        return "accepted"

# %%
# Rebalance Runs

# strategy_example with fake data and weights, writing to a temporary folder
def _strategy(tmp_path, weight):
    """
    strategy_example with fixed SPY and QQQ prices and the same weight on each
    every session, with paper trading enabled.

    Parameters
    ----------
    tmp_path : Path
        Temporary folder; the strategy folder is tmp_path/strategy/demo.
    weight : float
        Target weight of each symbol.

    Returns
    -------
    strategy : Strategy
        The fake strategy.
    """

    # Prices of every XNYS session from start to end
    def fetch(config, start, end):
        index = pd.DatetimeIndex(xcals.get_calendar("XNYS").sessions_in_range(start, end))
        return pd.DataFrame({"SPY": 500.0, "QQQ": 400.0}, index=index)

    # The same weight on every symbol and session
    def compute(data, params):
        return pd.DataFrame(weight, index=data.index, columns=data.columns)

    # Limit prices 1% below the price
    def limit_prices(data, params):
        return data * 0.99

    folder = tmp_path / "strategy" / "demo"
    folder.mkdir(parents=True)
    strategy = load_strategy("strategy_example")

    return replace(strategy, name="demo", folder=folder,
                   paper={**strategy.paper, "enabled": True},
                   data=SimpleNamespace(fetch=fetch),
                   weights=SimpleNamespace(compute=compute, limit_prices=limit_prices))

# Offline rebalance() returning the run record it wrote
@pytest.fixture
def run(tmp_path, monkeypatch):
    """
    Function that runs rebalance() offline on 2024-12-31 14:00 New York time.

    Returns
    -------
    run : callable
        run(weight=0.05, previous=(), paper=None, minute=0, **kwargs) passes
        kwargs to rebalance(), with `previous` as the earlier rounds' orders at
        the broker, `paper` as overrides of config.yaml paper and the clock at
        15:{minute} instead of 14:00 if `minute` is given, and returns the
        parsed records/{exec_session}-rebalance.json.
    """

    def _run(weight=0.05, previous=(), paper=None, minute=None, **kwargs):
        strategy = _strategy(tmp_path, weight)
        strategy = replace(strategy, paper={**strategy.paper, **(paper or {})})
        now = datetime(2024, 12, 31, 14 if minute is None else 15, minute or 0, tzinfo=NY)
        monkeypatch.setattr(runner, "load_strategy", lambda name: strategy)
        monkeypatch.setattr(runner, "make_broker", lambda s: FakeBroker(now, previous))

        # The real backtest gate needs matplotlib (the live extra) for the PDF,
        # so set only the report name it would record
        def gate(s, record, signal, data, frame):
            record["backtest_report"] = f"{record['exec_session']}-backtest_FULL-20241101-{signal:%Y%m%d}.pdf"
            return []
        monkeypatch.setattr(runner, "_backtest_gate", gate)

        runner.rebalance("demo", force=True, **kwargs)
        [path] = (strategy.folder / "records").glob("*-rebalance.json")
        return json.loads(path.read_text())

    return _run

# Dry run
def test_dry_run_record(run):
    """
    A dry run's record matches run-record.schema.json.
    """

    record = run(asof=date(2024, 12, 27))
    assert record["status"] == "dry_run" and record["orders"]
    assert schema_errors("run-record", record) == []

# Blocked run: 50% per symbol breaks max_weight
def test_blocked_record(run):
    """
    A blocked run's record matches run-record.schema.json.
    """

    record = run(weight=0.5, asof=date(2024, 12, 27))
    assert record["status"] == "blocked" and record["failures"]
    assert schema_errors("run-record", record) == []

# Submitted run
def test_submitted_record(run):
    """
    A submitted run's record matches run-record.schema.json.
    """

    record = run(submit=True)
    assert record["status"] == "submitted" and record["submitted"]
    assert schema_errors("run-record", record) == []

# %%
# Previous Round

# An earlier order of strategy "demo"
def _earlier(symbol, status, filled):
    """
    One 10-share buy of the 2024-12-30 round.

    Parameters
    ----------
    symbol : str
        Symbol.
    status : str
        Order status.
    filled : float
        Filled shares.

    Returns
    -------
    order : OrderRecord
        The order.
    """

    return OrderRecord(f"demo-2024-12-30-{symbol}-open", symbol, "buy", 10.0, filled, 100.0 if filled else None,
                       status, datetime(2024, 12, 30, 15, 0, tzinfo=NY))

# Market orders near the close
def test_market_order_near_close(run):
    """
    Five minutes before the close, market orders are still sent.
    """

    record = run(submit=True, paper={"order_type": "market"}, minute=55)
    assert record["status"] == "submitted"
    assert schema_errors("run-record", record) == []

# Limit orders
def test_limit_orders(run):
    """
    Limit orders carry the strategy's limit price of the signal session.
    """

    record = run(submit=True, paper={"order_type": "limit"})
    assert record["status"] == "submitted"
    assert {(o["symbol"], o["limit_price"]) for o in record["orders"]} == {("SPY", 495.0), ("QQQ", 396.0)}
    assert schema_errors("run-record", record) == []

# Market-on-close orders near the close
def test_moc_order_near_close(run):
    """
    Five minutes before the close, market-on-close orders are blocked by the
    MOC cut-off.
    """

    record = run(submit=True, paper={"order_type": "moc"}, minute=55)
    assert record["status"] == "blocked" and "MOC cut-off" in record["failures"][0]
    assert schema_errors("run-record", record) == []

# Submitted run cancels the open earlier order
def test_previous_round_cancelled(run):
    """
    A --submit run cancels the earlier round's open order and trades.
    """

    record = run(submit=True, previous=[_earlier("SPY", "filled", 10.0), _earlier("QQQ", "new", 8.0)])
    assert record["previous_round"]["cancelled"] == ["demo-2024-12-30-QQQ-open"]
    assert record["previous_round"]["open"] == [] and record["status"] == "submitted"
    assert schema_errors("run-record", record) == []

# Unfilled previous round is only recorded
def test_previous_round_unfilled_recorded(run):
    """
    An earlier round that did not fill is recorded with its unfilled ratio
    and does not block the run.
    """

    record = run(submit=True, previous=[_earlier("SPY", "canceled", 0.0)])
    assert record["previous_round"]["unfilled_ratio"] == 1.0
    assert record["status"] == "submitted" and record["failures"] == []
    assert schema_errors("run-record", record) == []

# %%
# IBKR Ledgers

# Order ledger written by the IBKR adapter
def test_order_ledger_matches_schema(tmp_path):
    """
    records/ibkr-orders.json written by the IBKR adapter, including a record
    from before exec_session / reason / updated_at, matches
    order-ledger.schema.json.
    """

    from oxs.live.brokers.ibkr import _load_orders, _save_orders

    path = tmp_path / "ibkr-orders.json"
    old = {"demo-2024-12-30-SPY-open": {
        "client_order_id": "demo-2024-12-30-SPY-open", "symbol": "SPY", "side": "buy", "qty": 10.0,
        "filled_qty": 10.0, "filled_avg_price": 100.0, "status": "filled",
        "submitted_at": "2024-12-30T15:00:00-05:00"}}
    path.write_text(json.dumps(old))
    ledger = _load_orders(path)
    new = replace(_earlier("QQQ", "accepted", 0.0), exec_session="2024-12-30", reason="open",
                  updated_at=datetime(2024, 12, 30, 15, 1, tzinfo=NY))
    _save_orders(path, {**ledger, new.client_order_id: new})
    document = json.loads(path.read_text())
    assert document["demo-2024-12-30-SPY-open"]["exec_session"] == "2024-12-30"
    assert schema_errors("order-ledger", document) == []
