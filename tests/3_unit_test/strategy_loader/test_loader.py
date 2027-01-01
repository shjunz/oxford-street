"""
test_loader.py - Unit tests of oxs.strategy_loader.loader: reading and checking a
strategy folder.
"""

# %%
# Imports
import copy
from datetime import date

import pytest
import yaml

from oxs.strategy_loader import loader
from oxs.strategy_loader.loader import load_strategy

# %%
# Constants

# Strategy folders checked into the repository
REPO_STRATEGIES = loader.STRATEGY_ROOT

# config.yaml of strategy_example, the base of every test config, with a fixed monthly rebalance rule whatever
# strategy_example ships with: the roll_days and embargo checks depend on it. Daily bars only: 14:45 is not on
# strategy_example's intraday bar boundary
_EXAMPLE = yaml.safe_load((REPO_STRATEGIES / "strategy_example" / "config.yaml").read_text())
BASE = {**_EXAMPLE, "data": {k: v for k, v in _EXAMPLE["data"].items() if k != "bar_minutes"},
        "rebalance": {"days": "M", "times": ["14:45"], "timezone": "America/Chicago", "window_minutes": 10}}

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

    # Write the three files of strategy demo, with some settings replaced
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

@pytest.mark.parametrize("days,smallest", [("D", 1), ("W", 5), ("M", 23)])
def test_roll_days_cover_the_rebalance_interval(write_strategy, days, smallest):
    """
    roll_days may equal the sessions between two rebalances, not less.
    """

    rebalance = {"days": days, "times": ["14:45"]}
    write_strategy(paper=_paper(roll_days=smallest), rebalance=rebalance)
    assert load_strategy("demo").paper["roll_days"] == smallest
    write_strategy(paper=_paper(roll_days=smallest - 1), rebalance=rebalance)
    with pytest.raises(ValueError, match=f"roll_days must be an integer >= {smallest} for rebalance {days}"):
        load_strategy("demo")

def test_monthly_rebalance_needs_its_own_roll_days(write_strategy):
    """
    Left blank, roll_days is the default 5: too short for rebalance M.
    """

    write_strategy(paper=_paper(roll_days=None))
    with pytest.raises(ValueError, match="got 5: a contract could expire"):
        load_strategy("demo")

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
    ({"paper": _paper(roll_days=-1)}, "roll_days must be an integer >= 23"),
    ({"paper": _paper(roll_days=True)}, "roll_days must be an integer >= 23"),
    ({"paper": _paper(reinvest="yes")}, "paper.reinvest must be true or false"),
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
    with pytest.raises(ValueError, match="universe is empty"):
        load_strategy("demo")

def test_template_code_loads(write_strategy):
    """
    strategy_template's data.py and weights.py load with a filled-in config.
    """

    template = REPO_STRATEGIES / "strategy_template"
    write_strategy(data=(template / "data.py").read_text(), weights=(template / "weights.py").read_text())
    assert load_strategy("demo").calendar == "CMES"

# %%
# Optional Blocks

OPTIONAL = ("drawdown", "costs", "attribution", "features")
RET_21 = {"function": "return", "field": "close", "window": 21}

def test_template_blocks_are_blank():
    """
    The template lists every key of the optional blocks without a value, so
    nothing is switched on.
    """

    config = yaml.safe_load((REPO_STRATEGIES / "strategy_template" / "config.yaml").read_text())
    assert {b: set(config[b]) for b in OPTIONAL} == {
        "drawdown": {"threshold", "scale", "resume"}, "costs": {"commission_per_contract", "slippage_ticks"},
        "attribution": {"parts", "rolling_sessions", "threshold"}, "features": {"set", "version", "values"}}
    assert all(v is None for b in OPTIONAL for v in config[b].values())

def test_example_blocks_are_filled():
    """
    strategy_example fills every key of the optional blocks and loads.
    """

    config = load_strategy("strategy_example").config
    assert all(v is not None for b in OPTIONAL for v in config[b].values())

def test_blank_blocks_load_as_none(write_strategy):
    """
    A blank block and a missing block are the same: off.
    """

    write_strategy(drawdown=None, costs={"slippage_ticks": None}, attribution=None, features=None)
    config = load_strategy("demo").config
    assert [config[b] for b in OPTIONAL] == [None] * 4

def test_filled_blocks_load(write_strategy):
    """
    Values arrive unchanged; keys left out of attribution are None.
    """

    write_strategy(drawdown={"threshold": 0.1, "scale": 0, "resume": 0.1},
                   costs={"commission_per_contract": 0.62, "slippage_ticks": 1},
                   attribution={"parts": []}, features={"set": "basic", "version": 1, "values": {"ret_21": RET_21}})
    config = load_strategy("demo").config
    assert config["drawdown"]["scale"] == 0 and config["costs"]["commission_per_contract"] == 0.62
    assert config["attribution"] == {"parts": [], "rolling_sessions": None, "threshold": None}
    assert config["features"]["values"] == {"ret_21": RET_21}

@pytest.mark.parametrize("changes, message", [
    ({"drawdown": {"threshold": 0.1, "scale": 0.5}}, "drawdown needs a number for each"),
    ({"drawdown": {"threshold": 0.1, "scale": 0.5, "resume": 0.2}}, "resume <= threshold"),
    ({"drawdown": {"treshold": 0.1}}, "unknown keys: treshold"),
    ({"drawdown": 0.1}, "drawdown must be a mapping"),
    ({"costs": {"commission_per_contract": 1}}, "costs needs a number"),
    ({"costs": {"commission_per_contract": 1, "slippage_ticks": -1}}, "costs needs a number"),
    ({"attribution": {"parts": ["slippage"]}}, "attribution.parts"),
    ({"attribution": {"rolling_sessions": 0}}, "rolling_sessions"),
    ({"attribution": {"threshold": 0.01}}, "threshold needs rolling_sessions"),
    ({"features": {"set": "Basic", "version": 1, "values": {"r": RET_21}}}, "features.set"),
    ({"features": {"set": "basic", "version": None, "values": {"r": RET_21}}}, "features.version"),
    ({"features": {"set": "basic", "version": 1, "values": None}}, "at least one feature"),
    ({"features": {"set": "basic", "version": 1, "values": {"close": RET_21}}}, "not a gold field"),
    ({"features": {"set": "basic", "version": 1, "values": {"r": {**RET_21, "function": "skew"}}}}, "function"),
    ({"features": {"set": "basic", "version": 1, "values": {"r": {**RET_21, "field": "vwap"}}}}, "field"),
    ({"features": {"set": "basic", "version": 1,
                   "values": {"r": {**RET_21, "function": "volatility", "window": 1}}}}, "window")])
def test_optional_block_errors(write_strategy, changes, message):
    """
    A block filled in halfway or wrongly stops the strategy from loading.
    """

    write_strategy(**changes)
    with pytest.raises(ValueError, match=message):
        load_strategy("demo")

@pytest.mark.parametrize("minutes,message", [
    (7, "data.bar_minutes must be one of"),
    (True, "data.bar_minutes must be one of"),
    (30, "rebalance time 14:45 is not on a 30-minute bar boundary"),
])
def test_bar_minutes_errors(write_strategy, minutes, message):
    """
    A bar length IBKR does not serve, or a slot off the bar grid, is refused.
    """

    write_strategy(config={**copy.deepcopy(BASE), "data": {**BASE["data"], "bar_minutes": minutes}})
    with pytest.raises(ValueError, match=message):
        load_strategy("demo")

def test_bar_minutes_on_the_slot_grid_loads(write_strategy):
    """
    30-minute bars with slots every 30 minutes from 08:30: every slot is on a
    bar boundary.
    """

    write_strategy(config={**copy.deepcopy(BASE), "data": {**BASE["data"], "bar_minutes": 30},
                           "rebalance": {"days": "D", "every_minutes": 30, "start": "08:30", "end": "15:00"},
                           "split": {**BASE["split"], "embargo_sessions": 21}})
    assert load_strategy("demo").config["data"]["bar_minutes"] == 30

