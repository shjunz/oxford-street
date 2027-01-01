"""
conftest.py - Offline rebalance and performance runs, and strategy_example on a fake gold, shared by the integration tests.
"""

# %%
# Imports
import json
import shutil
from dataclasses import replace
from datetime import date, datetime
from types import SimpleNamespace

import exchange_calendars as xcals
import pandas as pd
import pytest
import yaml

from oxs.live import operations, shared
from oxs.live.workflow import workflow_pf, workflow_rb
from oxs.strategy_loader import loader
from oxs.strategy_loader.loader import load_strategy
from tests.fakes import CATALOG, CT, FIRST_BAR, FakeBroker, FakeIB, deployed

# %%
# Constants

# Universe of the fake strategy and its dated contracts in the fake gold
MEMBERS = ["CONTFUT:MES:CME", "CONTFUT:MGC:COMEX"]
INSTRUMENTS = pd.DataFrame({
    "instrument_id": ["101", "102", "201"], "sec_type": ["FUT", "FUT", "FUT"],
    "symbol": ["MES", "MES", "MGC"], "local_symbol": ["MESZ6", "MESH7", "MGCG7"],
    "exchange": ["CME", "CME", "COMEX"], "multiplier": [5.0, 5.0, 10.0], "min_tick": [0.25, 0.25, 0.1],
    "last_trade_date": [date(2026, 12, 18), date(2027, 3, 19), date(2027, 2, 24)]})

# Rebalance rule of the fake strategy, whatever strategy_example ships with: one slot at 14:45
REBALANCE = {"days": "M", "times": ["14:45"], "timezone": "America/Chicago", "window_minutes": 10}

# %%
# Fake Strategy

# strategy_example with fake data and weights, writing to a temporary folder
def make_strategy(tmp_path, weight):
    """
    strategy_example on MES and MGC with fixed prices and the same weight on
    each every session, with paper trading enabled and the optional blocks
    (drawdown, costs, attribution, features) off.

    Parameters
    ----------
    tmp_path : Path
        Temporary folder; the strategy folder is tmp_path/strategy/demo.
    weight : float
        Target weight of each member.

    Returns
    -------
    strategy : Strategy
        The fake strategy.
    """

    # Daily bars (open, high, low, close) of every CMES session from start to end
    def fetch(config, start, end):
        index = pd.DatetimeIndex(xcals.get_calendar("CMES").sessions_in_range(start, end))
        close = pd.DataFrame({m: 100.0 for m in MEMBERS}, index=index)
        return pd.concat({f: close for f in ("open", "high", "low", "close")}, axis=1)

    # The same weight on every member and session
    def compute(data, params):
        return pd.DataFrame(weight, index=data.index, columns=data["close"].columns)

    # Limit prices 1% below the close
    def limit_prices(data, params):
        return data["close"] * 0.99

    folder = tmp_path / "strategy" / "demo"
    folder.mkdir(parents=True, exist_ok=True)
    strategy = load_strategy("strategy_example")

    return deployed(replace(strategy, name="demo", folder=folder,
                   config={**strategy.config, "universe": MEMBERS,
                           **dict.fromkeys(("drawdown", "costs", "attribution", "features"))},
                   paper={**strategy.paper, "enabled": True, "capital": 100000},
                   data=SimpleNamespace(fetch=fetch),
                   weights=SimpleNamespace(compute=compute, limit_prices=limit_prices)), account="DEMO")

# %%
# Offline Rebalance and Performance

# rebalance() and performance() on the fake strategy and broker
class Runner:
    """
    Callable that runs rebalance() offline on Monday 2026-12-14 (14:50
    Chicago time by default) and returns the run record it wrote;
    performance() evaluates the strategy after the close of a day.

    Attributes
    ----------
    code : int or None
        Exit code of the last run.
    broker : FakeBroker or None
        Broker of the last run.
    folder : Path or None
        Strategy folder of the last run.
    """

    def __init__(self, tmp_path, monkeypatch):
        self.tmp_path, self.monkeypatch = tmp_path, monkeypatch
        self.code = self.broker = self.folder = None

    def prepare(self, now, weight=0.05, previous=(), paper=None, rebalance=None, broker=None, config=None,
                deployment=None, closes=None):
        """
        Put the fake strategy and a FakeBroker in place of the real ones.

        Parameters
        ----------
        now : datetime
            Clock of the run.
        weight : float
            Target weight of each member.
        previous : list of OrderRecord
            Earlier rounds' orders at the broker.
        paper, rebalance : dict or None
            Overrides of config.yaml paper and rebalance (days defaults to D).
        broker : dict or None
            Extra FakeBroker arguments.
        config : dict or None
            Overrides of other config.yaml blocks.
        deployment : dict or None
            Overrides of the deployment (id, account, status, folder); records
            and order ids follow its id and folder.
        closes : pd.DataFrame or None
            Daily closes of the broker. Index = session, Columns = conId. None for no closes.

        Returns
        -------
        strategy : Strategy
            The strategy the run loads.
        """

        strategy = make_strategy(self.tmp_path, weight)
        if deployment:
            strategy = replace(strategy, deployment=replace(strategy.deployment, **deployment))
        strategy = replace(strategy, paper={**strategy.paper, "account": strategy.deployment.account, **(paper or {})},
                           config={**strategy.config,
                                   "rebalance": {**REBALANCE, "days": "D", **(rebalance or {})},
                                   **(config or {})})
        self.broker = FakeBroker(now, previous, **(broker or {}))
        if closes is not None:
            self.broker.daily_closes = lambda ids, start, end: closes.loc[str(start):str(end)]
        self.folder = strategy.folder
        self.monkeypatch.setattr(shared, "load_strategy", lambda name: strategy)
        for module in (workflow_rb, workflow_pf, operations):
            self.monkeypatch.setattr(module, "make_broker", lambda s, command="rebalance": self.broker)
        self.monkeypatch.setattr(shared, "gold_instruments", lambda: (INSTRUMENTS, []))

        return strategy

    def __call__(self, weight=0.05, previous=(), paper=None, rebalance=None, at=None, broker=None, config=None,
                 deployment=None, day=date(2026, 12, 14), closes=None, **kwargs):
        """
        Run rebalance("demo", **kwargs).

        Parameters
        ----------
        weight, previous, paper, rebalance, broker, config, deployment, closes
            As in prepare.
        at : tuple or None
            (hour, minute) Chicago time of the clock instead of 14:50.
        day : date
            Day of the clock.

        Returns
        -------
        record : dict or None
            The newest records/*-rebalance.json of the deployment, None if no record was written.
        """

        now = datetime(day.year, day.month, day.day, *(at or (14, 50)), tzinfo=CT)
        strategy = self.prepare(now, weight, previous, paper, rebalance, broker, config, deployment, closes)
        self.code = workflow_rb.rebalance("demo", **kwargs)
        paths = sorted(strategy.records.glob("*-rebalance.json"))
        return json.loads(paths[-1].read_text()) if paths else None

    def performance(self, day, broker=None, **settings):
        """
        Run performance("demo") at 16:15 Chicago time, when its schedule starts it: CME is closed for its daily break.

        Parameters
        ----------
        day : date
            Day of the clock.
        broker : dict or None
            Extra FakeBroker arguments.
        **settings
            As in prepare.

        Returns
        -------
        records : Path
            records/ folder of the deployment.
        """

        strategy = self.prepare(datetime(day.year, day.month, day.day, 16, 15, tzinfo=CT),
                                broker={"is_open": False, **(broker or {})}, **settings)
        self.code = workflow_pf.performance("demo")
        return strategy.records

# Offline rebalance runner
@pytest.fixture
def run(tmp_path, monkeypatch):
    """
    Runner on tmp_path; see Runner.__call__.
    """

    return Runner(tmp_path, monkeypatch)

# %%
# strategy_example on a Fake Gold

# strategy_example as shipped, on a gold filled by the data update
@pytest.fixture
def example(tmp_path, data_dir, download_clock, monkeypatch):
    """
    Copy strategy_example to tmp_path/strategy, point the loader at it and run the data update (MD) from FakeIB for
    every CATALOG product. The copy has no shared features. Connecting to IB Gateway afterwards is an error.

    Returns
    -------
    example : SimpleNamespace
        folder (the strategy folder) and configure(**changes), which replaces top-level blocks of config.yaml.
    """

    pytest.importorskip("ib_async")
    from oxs.etl.workflow import workflow_md
    from oxs.live.brokers import ibkr

    folder = tmp_path / "strategy" / "strategy_example"
    (folder / "records").mkdir(parents=True)
    for name in ("config.yaml", "data.py", "weights.py"):
        shutil.copy(loader.STRATEGY_ROOT / "strategy_example" / name, folder / name)

    # Replace blocks of config.yaml
    def configure(**changes):
        content = yaml.safe_load((folder / "config.yaml").read_text())
        (folder / "config.yaml").write_text(yaml.safe_dump({**content, **changes}))

    # No run after the data update may connect
    def connect(settings):
        raise AssertionError("connected to IB Gateway")

    configure(features=None)
    monkeypatch.setattr(loader, "STRATEGY_ROOT", tmp_path / "strategy")
    monkeypatch.setattr(ibkr, "connect", connect)
    download_clock(datetime(2026, 12, 11, 16, 45, tzinfo=CT))
    workflow_md.update(FakeIB(), list(CATALOG), FIRST_BAR)

    return SimpleNamespace(folder=folder, configure=configure)
