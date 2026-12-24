"""
test_init.py - Unit tests of oxs.live.brokers.make_broker: picking the broker
from config.yaml paper.broker.
"""

# %%
# Imports
from pathlib import Path
from types import SimpleNamespace

import pytest

from oxs.live.brokers import make_broker

# %%
# Make Broker

def test_ibkr_gets_account_mode_records_and_calendar(monkeypatch):
    """
    paper.broker "ibkr" (also the default) builds IBKRBroker with the
    account, the mode, the deployment's records folder and its calendar.
    """

    ibkr = pytest.importorskip("oxs.live.brokers.ibkr")
    seen = []
    monkeypatch.setattr(ibkr, "IBKRBroker", lambda *args, **kwargs: seen.append((args, kwargs)) or "broker")
    strategy = SimpleNamespace(paper={"account": "DEMO"}, folder=Path("/x/demo"), records=Path("/x/demo/deployments/d1/records"),
                               calendar="CMES")
    assert make_broker(strategy) == "broker"
    assert make_broker(strategy, command="status") == "broker"
    kwargs = {"state_dir": Path("/x/demo/deployments/d1/records"), "calendar": "CMES"}
    assert seen == [(("DEMO", "paper"), {**kwargs, "command": "rebalance"}),
                    (("DEMO", "paper"), {**kwargs, "command": "status"})]

def test_calendar_defaults_to_nyse(monkeypatch):
    """
    A strategy object without a calendar passes XNYS.
    """

    ibkr = pytest.importorskip("oxs.live.brokers.ibkr")
    seen = []
    monkeypatch.setattr(ibkr, "IBKRBroker", lambda *args, **kwargs: seen.append(kwargs))
    make_broker(SimpleNamespace(paper={"broker": "ibkr", "account": "DEMO", "mode": "paper"}, folder=Path("/x"),
                                records=Path("/x/records")))
    assert seen[0]["calendar"] == "XNYS"

def test_unknown_broker_is_rejected():
    """
    Any other paper.broker raises ValueError naming it.
    """

    with pytest.raises(ValueError, match="'alpaca'"):
        make_broker(SimpleNamespace(paper={"broker": "alpaca", "account": "DEMO"}, folder=Path("/x")))
