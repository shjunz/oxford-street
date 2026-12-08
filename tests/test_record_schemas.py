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

from fbs.live import runner
from fbs.live.brokers.base import AccountState, AssetInfo, MarketClock
from fbs.live.loader import load_strategy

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
    """

    def __init__(self, now):
        self.now = now
        self.cal = xcals.get_calendar("XNYS")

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
        No orders sent before.
        """

        return []

    def submit_moc(self, intent):
        """
        Accept every order.
        """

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

    folder = tmp_path / "strategy" / "demo"
    folder.mkdir(parents=True)
    strategy = load_strategy("strategy_example")

    return replace(strategy, name="demo", folder=folder,
                   paper={**strategy.paper, "enabled": True},
                   data=SimpleNamespace(fetch=fetch),
                   weights=SimpleNamespace(compute=compute))

# Offline rebalance() returning the run record it wrote
@pytest.fixture
def run(tmp_path, monkeypatch):
    """
    Function that runs rebalance() offline on 2024-12-31 14:00 New York time.

    Returns
    -------
    run : callable
        run(weight=0.05, **kwargs) passes kwargs to rebalance() and returns
        the parsed records/{exec_session}-rebalance.json.
    """

    def _run(weight=0.05, **kwargs):
        strategy = _strategy(tmp_path, weight)
        now = datetime(2024, 12, 31, 14, 0, tzinfo=NY)
        monkeypatch.setattr(runner, "load_strategy", lambda name: strategy)
        monkeypatch.setattr(runner, "make_broker", lambda s: FakeBroker(now))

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
