"""
conftest.py - Offline rebalance runs shared by the integration tests.
"""

# %%
# Imports
import json
from dataclasses import replace
from datetime import date, datetime
from types import SimpleNamespace

import exchange_calendars as xcals
import pandas as pd
import pytest

from oxs.live import operations, shared
from oxs.live.workflow import workflow_pf, workflow_rb
from oxs.strategy_loader.loader import load_strategy
from tests.fakes import CT, FakeBroker, deployed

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
# Offline Rebalance

# rebalance() on the fake strategy and broker
class Runner:
    """
    Callable that runs rebalance() offline on Monday 2026-12-14 (14:50
    Chicago time by default) and returns the run record it wrote.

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

    def __call__(self, weight=0.05, previous=(), paper=None, rebalance=None, at=None, broker=None, config=None,
                 deployment=None, **kwargs):
        """
        Run rebalance("demo", **kwargs).

        Parameters
        ----------
        weight : float
            Target weight of each member.
        previous : list of OrderRecord
            Earlier rounds' orders at the broker.
        paper, rebalance : dict or None
            Overrides of config.yaml paper and rebalance (days defaults to D).
        at : tuple or None
            (hour, minute) Chicago time of the clock instead of 14:50.
        broker : dict or None
            Extra FakeBroker arguments.
        config : dict or None
            Overrides of other config.yaml blocks.
        deployment : dict or None
            Overrides of the deployment (id, account, status, folder); records
            and order ids follow its id and folder.

        Returns
        -------
        record : dict or None
            The newest records/*-rebalance.json of the deployment, None if no record was written.
        """

        strategy = make_strategy(self.tmp_path, weight)
        if deployment:
            strategy = replace(strategy, deployment=replace(strategy.deployment, **deployment))
        strategy = replace(strategy, paper={**strategy.paper, "account": strategy.deployment.account, **(paper or {})},
                           config={**strategy.config,
                                   "rebalance": {**REBALANCE, "days": "D", **(rebalance or {})},
                                   **(config or {})})
        hour, minute = at or (14, 50)
        self.broker = FakeBroker(datetime(2026, 12, 14, hour, minute, tzinfo=CT), previous, **(broker or {}))
        self.folder = strategy.folder
        self.monkeypatch.setattr(shared, "load_strategy", lambda name: strategy)
        for module in (workflow_rb, workflow_pf, operations):
            self.monkeypatch.setattr(module, "make_broker", lambda s, command="rebalance": self.broker)
        self.monkeypatch.setattr(shared, "gold_instruments", lambda: (INSTRUMENTS, []))

        self.code = workflow_rb.rebalance("demo", **kwargs)
        paths = sorted(strategy.records.glob("*-rebalance.json"))
        return json.loads(paths[-1].read_text()) if paths else None

# Offline rebalance runner
@pytest.fixture
def run(tmp_path, monkeypatch):
    """
    Runner on tmp_path; see Runner.__call__.
    """

    return Runner(tmp_path, monkeypatch)
