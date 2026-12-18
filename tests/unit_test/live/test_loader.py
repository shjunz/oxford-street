"""
test_loader.py - Unit tests of oxs.live.loader: reading and checking a
strategy folder.
"""

# %%
# Imports
import copy
from datetime import date

import pytest
import yaml

from oxs.live import loader
from oxs.live.loader import load_strategy

# %%
# Constants

# Strategy folders checked into the repository
REPO_STRATEGIES = loader.STRATEGY_ROOT

# config.yaml of strategy_example, the base of every test config
BASE = yaml.safe_load((REPO_STRATEGIES / "strategy_example" / "config.yaml").read_text())

# data.py and weights.py of the test strategy
DATA_PY = "def fetch(config, start, end):\n    return None\n"
WEIGHTS_PY = "def compute(data, params):\n    return data\n"
LIMIT_PY = WEIGHTS_PY + "def limit_prices(data, params):\n    return data\n"

# %%
# Helpers

# Strategy folder in a temporary strategy root
@pytest.fixture
def write_strategy(tmp_path, monkeypatch):
    """
    Function that writes strategy/demo under tmp_path and points the loader at it.

    Returns
    -------
    write : callable
        write(config=None, data=DATA_PY, weights=WEIGHTS_PY, **changes)
        writes config.yaml (BASE with `changes` merged into its top level,
        or `config` as given) and the two .py files.
    """

    monkeypatch.setattr(loader, "STRATEGY_ROOT", tmp_path / "strategy")
    monkeypatch.setattr(loader, "REPO_ROOT", tmp_path)

    def write(config=None, data=DATA_PY, weights=WEIGHTS_PY, **changes):
        folder = tmp_path / "strategy" / "demo"
        folder.mkdir(parents=True, exist_ok=True)
        content = config if config is not None else {**copy.deepcopy(BASE), **changes}
        (folder / "config.yaml").write_text(yaml.safe_dump(content))
        (folder / "data.py").write_text(data)
        (folder / "weights.py").write_text(weights)
        return folder

    return write

# BASE paper block with changes
def _paper(**changes):
    """
    strategy_example's paper block with `changes`.
    """

    return {**copy.deepcopy(BASE["paper"]), **changes}

# %%
# Load

def test_load_fills_defaults(write_strategy):
    """
    roll_days, timezone and window_minutes get their defaults; the calendar
    comes from the universe.
    """

    paper = _paper()
    paper.pop("roll_days")
    write_strategy(paper=paper, rebalance={"days": "W", "times": ["14:45"]}, split=None)
    s = load_strategy("demo")
    assert s.paper["roll_days"] == 5 and s.calendar == "CMES" and s.timezone == "America/Chicago"
    assert s.config["rebalance"] == {"days": "W", "times": ["14:45"], "timezone": "America/Chicago",
                                     "window_minutes": 10}
    assert s.config["paper"] is s.paper and callable(s.data.fetch) and callable(s.weights.compute)

def test_missing_config(write_strategy):
    """
    A strategy folder without config.yaml is reported by its path.
    """

    folder = write_strategy()
    (folder / "config.yaml").unlink()
    with pytest.raises(FileNotFoundError, match="missing strategy/demo/config.yaml"):
        load_strategy("demo")

@pytest.mark.parametrize("changes,message", [
    ({"universe": None}, "universe is empty"),
    ({"universe": ["CONTFUT:MES:CME", "CONTFUT:FDAX:EUREX"]}, "more than one exchange calendar"),
    ({"rebalance": "M"}, "rebalance must be a mapping"),
    ({"rebalance": {"days": "Q", "times": ["14:45"]}}, "rebalance.days must be one of"),
    ({"rebalance": {"days": "M", "times": ["14:45"], "timezone": "Mars/Base"}}, "not a time zone"),
    ({"rebalance": {"days": "M", "times": ["14:45"], "window_minutes": 0}}, "window_minutes must be > 0"),
    ({"rebalance": {"days": "M"}}, "either times or every_minutes"),
    ({"paper": [1, 2]}, "paper must be a mapping"),
    ({"paper": {"enabled": False}}, "paper is missing keys: account, capital, limits"),
    ({"paper": _paper(limits=5)}, "paper.limits must be a mapping"),
    ({"paper": _paper(limits={"max_gross": 1.0})}, "paper.limits is missing keys"),
    ({"paper": _paper(mode="live")}, "real-money trading is not supported"),
    ({"paper": _paper(broker="schwab")}, "paper.broker must be one of"),
    ({"paper": _paper(order_type="stop")}, "paper.order_type must be one of"),
    ({"paper": _paper(roll_days=-1)}, "roll_days must be an integer >= 0"),
    ({"paper": _paper(roll_days=True)}, "roll_days must be an integer >= 0"),
    ({"split": [1]}, "split must be a mapping"),
    ({"split": {"is_end": date(2025, 6, 30)}}, "split is missing keys: embargo_sessions"),
    ({"split": {"is_end": "2025-06-30", "embargo_sessions": 21}}, "is_end must be a date"),
    ({"split": {"is_end": date(2023, 12, 29), "embargo_sessions": 21}}, "after backtest_start"),
    ({"split": {"is_end": date(2025, 6, 30), "embargo_sessions": 21.0}}, "integer >= 21"),
])
def test_config_errors(write_strategy, changes, message):
    """
    Each malformed config.yaml value is refused with a message naming it.
    """

    write_strategy(**changes)
    with pytest.raises(ValueError, match=message):
        load_strategy("demo")

def test_missing_required_key(write_strategy):
    """
    A config.yaml without a required key lists what is missing.
    """

    config = copy.deepcopy(BASE)
    del config["lookback_sessions"], config["params"]
    write_strategy(config=config)
    with pytest.raises(ValueError, match="config.yaml is missing keys: lookback_sessions, params"):
        load_strategy("demo")

@pytest.mark.parametrize("data,weights,changes,message", [
    ("x = 1\n", WEIGHTS_PY, {}, "data.py must define fetch"),
    (DATA_PY, "compute = 1\n", {}, "weights.py must define compute"),
    (DATA_PY, WEIGHTS_PY, {"paper": _paper(order_type="limit")}, "must define limit_prices"),
])
def test_code_errors(write_strategy, data, weights, changes, message):
    """
    data.py and weights.py must define their functions; limit orders need
    weights.limit_prices.
    """

    write_strategy(data=data, weights=weights, **changes)
    with pytest.raises(TypeError, match=message):
        load_strategy("demo")

def test_limit_strategy_loads(write_strategy):
    """
    A limit-order strategy with limit_prices loads.
    """

    write_strategy(weights=LIMIT_PY, paper=_paper(order_type="limit"))
    assert load_strategy("demo").paper["order_type"] == "limit"

def test_template_config_is_rejected_until_filled(write_strategy):
    """
    strategy_template ships with blank fields, so its config.yaml is rejected
    as it is.
    """

    template = REPO_STRATEGIES / "strategy_template"
    config = yaml.safe_load((template / "config.yaml").read_text())
    assert not config["universe"]
    write_strategy(config=config)
    with pytest.raises(ValueError):
        load_strategy("demo")

def test_template_code_loads(write_strategy):
    """
    strategy_template's data.py and weights.py load with a filled-in config.
    """

    template = REPO_STRATEGIES / "strategy_template"
    write_strategy(data=(template / "data.py").read_text(), weights=(template / "weights.py").read_text())
    assert load_strategy("demo").calendar == "CMES"
