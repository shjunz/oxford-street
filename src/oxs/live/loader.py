'''
loader.py - Load a strategy folder: config.yaml (research settings plus the
paper block), data.py and weights.py.

The same file is in oxs/live and oxs/simulation, so that
neither imports the other; change both together (tests/unit_test/test_copies.py
checks that they are identical).
'''

# %%
# Imports

import datetime as dt
import importlib.util
import math
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import exchange_calendars as xcals
import yaml

from oxs.etl.feature import feature_settings
from oxs.etl.provider.ibkr.extract import INTRADAY_BAR_SIZES
from oxs.etl.provider.ibkr.instruments import universe_calendar
from oxs.execution import ROLL_DAYS, WINDOW_MINUTES, execution_rebalance_times
from oxs.live.brokers import BROKERS, ORDER_TYPES
from oxs.risk.post_trade.attribution import PARTS

# %%
# Constants

# Strategy folders live at <repo>/strategy/<name> (this file is at src/oxs/live/ or src/oxs/simulation/)
REPO_ROOT = Path(__file__).resolve().parents[3]
STRATEGY_ROOT = REPO_ROOT / "strategy"

# Required keys of config.yaml, its paper block and paper.limits
REQUIRED_CONFIG = ("universe", "rebalance", "lookback_sessions", "params", "paper")
REQUIRED_PAPER = ("enabled", "account", "capital", "limits")
REQUIRED_LIMITS = ("max_gross", "max_net", "max_weight", "max_turnover",
                   "max_order_notional", "max_orders", "min_order_notional", "max_margin", "allow_shorts")

# Rebalance days (config rebalance.days): every session, the session after the last
# session of each week, the session after the last session of each month
REBALANCE_RULES = ("D", "W", "M")

# Required keys of config.yaml split (optional block)
REQUIRED_SPLIT = ("is_end", "embargo_sessions")

# Shortest embargo per rebalance rule: one holding period in sessions, so the
# last IS position's return never reaches into OOS
MIN_EMBARGO = {"D": 1, "W": 5, "M": 21}

# Smallest paper.roll_days per rebalance rule: the most sessions between two
# rebalances. Rolls happen only at a rebalance, so with fewer a contract could
# expire before the next one
MIN_ROLL_DAYS = {"D": 1, "W": 5, "M": 23}

# Keys of the optional blocks; a block without any value is switched off
DRAWDOWN_KEYS = ("threshold", "scale", "resume")
COST_KEYS = ("commission_per_contract", "slippage_ticks")
ATTRIBUTION_KEYS = ("parts", "rolling_sessions", "threshold")

# %%
# Strategy

# One loaded strategy folder
@dataclass(frozen=True)
class Strategy:
    """
    One loaded strategy folder.

    Attributes
    ----------
    name : str
        Folder name under strategy/.
    folder : Path
        Strategy folder.
    config : dict
        config.yaml.
    paper : dict
        config.yaml paper block (broker, account, capital, limits, enabled),
        with roll_days filled in.
    data : module
        data.py, defines fetch(config, start, end).
    weights : module
        weights.py, defines compute(data, params).
    calendar : str
        exchange_calendars name every universe member trades on, e.g. "CMES".
    timezone : str
        Time zone of config.yaml rebalance times (rebalance.timezone, else
        the calendar's).
    deployment : Deployment or None
        Deployment the live commands run for (oxs.live.deployments.bind_deployment);
        None for research, backtests and the daily simulation.
    """

    name: str
    folder: Path
    config: dict
    paper: dict
    data: ModuleType
    weights: ModuleType
    calendar: str = "XNYS"
    timezone: str = "America/New_York"
    deployment: object = None

    @property
    def records(self):
        """
        Folder of the run records: the deployment's records/ when one is bound,
        else strategy/{name}/records (backtests, the daily simulation).

        Returns
        -------
        folder : Path
            records/ folder.
        """

        return (Path(self.deployment.folder) if self.deployment is not None else self.folder) / "records"

    @property
    def owner(self):
        """
        Prefix of the client_order_ids: the deployment id when one is bound, else the strategy name.

        Returns
        -------
        owner : str
            Deployment id or strategy name.
        """

        return self.deployment.id if self.deployment is not None else self.name

# %%
# Helpers

# Import a .py file as a module
def _import(path, module_name):
    """
    Import a .py file that is not on the Python path.

    Parameters
    ----------
    path : Path
        The .py file.
    module_name : str
        Name to give the module, unique per strategy.

    Returns
    -------
    module : module
        The imported module.

    Raises
    ------
    ImportError
        If `path` cannot be loaded as a module.

    Examples
    --------
    >>> module = _import(STRATEGY_ROOT / "strategy_example" / "weights.py",
    ...                  "oxs_strategy_strategy_example_weights")
    >>> callable(module.compute)
    True
    """

    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    return module

# Read a yaml file
def _read_yaml(path):
    """
    Read a yaml file.

    Parameters
    ----------
    path : Path
        The yaml file.

    Returns
    -------
    content : dict
        Parsed content, {} for an empty file.

    Raises
    ------
    FileNotFoundError
        If `path` does not exist.

    Examples
    --------
    >>> config = _read_yaml(STRATEGY_ROOT / "strategy_example" / "config.yaml")
    >>> config["rebalance"]["days"]
    'D'
    """

    if not path.exists():
        raise FileNotFoundError(f"missing {path.relative_to(REPO_ROOT)}")
    with path.open() as f:
        content = yaml.safe_load(f) or {}

    return content

# Required keys check
def _require(mapping, keys, where):
    """
    Raise if any required key is missing.

    Parameters
    ----------
    mapping : dict
        Parsed yaml section.
    keys : tuple of str
        Required keys.
    where : str
        Section name for the error message.

    Returns
    -------
    None

    Raises
    ------
    ValueError
        If a key in `keys` is not in `mapping`.

    Examples
    --------
    >>> _require({"universe": [], "rebalance": "M"}, ("universe", "rebalance"), "config.yaml")
    >>> _require({"universe": []}, ("universe", "rebalance", "paper"), "config.yaml")
    Traceback (most recent call last):
    ...
    ValueError: config.yaml is missing keys: rebalance, paper
    """

    missing = [k for k in keys if k not in mapping]
    if missing:
        raise ValueError(f"{where} is missing keys: {', '.join(missing)}")

# Rebalance block check
def _check_rebalance(rebalance, calendar_tz):
    """
    Check config.yaml rebalance and fill in its defaults.

    Parameters
    ----------
    rebalance : dict
        config.yaml rebalance: days, times or every_minutes (+ start, end),
        timezone, window_minutes.
    calendar_tz : str
        Time zone of the universe's exchange calendar, the default timezone.

    Returns
    -------
    rebalance : dict
        A copy with timezone and window_minutes filled in.

    Raises
    ------
    ValueError
        If rebalance is not a mapping or a value is not allowed.

    Examples
    --------
    >>> _check_rebalance({"days": "M", "times": ["14:45"]}, "America/Chicago")
    {'days': 'M', 'times': ['14:45'], 'timezone': 'America/Chicago', 'window_minutes': 10}
    >>> _check_rebalance("M", "America/Chicago")
    Traceback (most recent call last):
    ...
    ValueError: config.yaml rebalance must be a mapping with days and times (or every_minutes), e.g. {days: M, times: ["14:45"]}
    """

    if not isinstance(rebalance, dict):
        raise ValueError("config.yaml rebalance must be a mapping with days and times (or every_minutes), "
                         'e.g. {days: M, times: ["14:45"]}')
    out = {**rebalance}
    if out.get("days") not in REBALANCE_RULES:
        raise ValueError(f"config.yaml rebalance.days must be one of {REBALANCE_RULES}")
    execution_rebalance_times(out)
    out.setdefault("timezone", calendar_tz)
    try:
        ZoneInfo(str(out["timezone"]))
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError(f"config.yaml rebalance.timezone is not a time zone: {out['timezone']!r}") from None
    out.setdefault("window_minutes", WINDOW_MINUTES)
    window = out["window_minutes"]
    if isinstance(window, bool) or not isinstance(window, (int, float)) or window <= 0:
        raise ValueError("config.yaml rebalance.window_minutes must be > 0")

    return out

# Sample split check
def _check_split(config):
    """
    Raise if config.yaml split is malformed. The block is optional.

    Parameters
    ----------
    config : dict
        config.yaml.

    Returns
    -------
    None

    Raises
    ------
    ValueError
        If split is not a mapping, lacks a key, is_end is not a date after
        backtest_start, or embargo_sessions is shorter than one holding period.

    Examples
    --------
    >>> _check_split({"rebalance": {"days": "M"}})
    >>> _check_split({"rebalance": {"days": "M"},
    ...               "split": {"is_end": dt.date(2023, 12, 29), "embargo_sessions": 5}})
    Traceback (most recent call last):
    ...
    ValueError: config.yaml split.embargo_sessions must be an integer >= 21 for rebalance M
    """

    split = config.get("split")
    if split is None:
        return
    if not isinstance(split, dict):
        raise ValueError("config.yaml split must be a mapping with is_end and embargo_sessions")
    _require(split, REQUIRED_SPLIT, "config.yaml split")

    # is_end: a date after backtest_start
    is_end = split["is_end"]
    if not isinstance(is_end, dt.date):
        raise ValueError("config.yaml split.is_end must be a date, YYYY-MM-DD")
    start = config.get("backtest_start")
    if start is not None and is_end <= dt.date.fromisoformat(str(start)):
        raise ValueError("config.yaml split.is_end must be after backtest_start")

    # embargo_sessions: at least one holding period
    embargo = split["embargo_sessions"]
    days = config["rebalance"]["days"]
    floor = MIN_EMBARGO[days]
    if isinstance(embargo, bool) or not isinstance(embargo, int) or embargo < floor:
        raise ValueError(f"config.yaml split.embargo_sessions must be an integer >= {floor} "
                         f"for rebalance {days}")

# Intraday bar length check
def _check_bar_minutes(config):
    """
    Check config.yaml data.bar_minutes: empty for daily bars only, otherwise
    an intraday bar length IBKR serves, with every rebalance time on a bar
    boundary, so the bar before a slot ends exactly at it.

    Parameters
    ----------
    config : dict
        config.yaml, rebalance already checked.

    Returns
    -------
    None

    Raises
    ------
    ValueError
        If bar_minutes is not one of INTRADAY_BAR_SIZES.
        If a rebalance time is not a multiple of bar_minutes after midnight.

    Examples
    --------
    >>> _check_bar_minutes({"data": {}, "rebalance": {"times": ["14:45"]}})
    >>> _check_bar_minutes({"data": {"bar_minutes": 30}, "rebalance": {"every_minutes": 30, "start": "08:30",
    ...                                                                 "end": "15:00"}})
    >>> _check_bar_minutes({"data": {"bar_minutes": 30}, "rebalance": {"times": ["14:45"]}})
    Traceback (most recent call last):
    ...
    ValueError: config.yaml rebalance time 14:45 is not on a 30-minute bar boundary (data.bar_minutes)
    """

    minutes = (config.get("data") or {}).get("bar_minutes")
    if minutes is None:
        return
    if isinstance(minutes, bool) or minutes not in INTRADAY_BAR_SIZES:
        raise ValueError(f"config.yaml data.bar_minutes must be one of {sorted(INTRADAY_BAR_SIZES)}, not {minutes!r}")
    for t in execution_rebalance_times(config["rebalance"]):
        if (t.hour * 60 + t.minute) % minutes:
            raise ValueError(f"config.yaml rebalance time {t:%H:%M} is not on a {minutes}-minute bar boundary "
                             "(data.bar_minutes)")

# Optional block of config.yaml
def _optional_block(config, name, keys):
    """
    Values of an optional block.

    Parameters
    ----------
    config : dict
        config.yaml.
    name : str
        Block name.
    keys : tuple of str
        Keys the block may have.

    Returns
    -------
    block : dict or None
        Value per key in `keys`, None for a key left blank. None if the
        block is missing or every key is blank.

    Raises
    ------
    ValueError
        If the block is not a mapping or has an unknown key.

    Examples
    --------
    >>> _optional_block({"costs": {"slippage_ticks": 1}}, "costs", COST_KEYS)
    {'commission_per_contract': None, 'slippage_ticks': 1}
    >>> _optional_block({"costs": {"slippage_ticks": None}}, "costs", COST_KEYS) is None
    True
    """

    block = config.get(name)
    if block is None:
        return None
    if not isinstance(block, dict):
        raise ValueError(f"config.yaml {name} must be a mapping with {', '.join(keys)}")
    unknown = [str(k) for k in block if k not in keys]
    if unknown:
        raise ValueError(f"config.yaml {name} has unknown keys: {', '.join(unknown)}")
    values = {k: block.get(k) for k in keys}

    return None if all(v is None for v in values.values()) else values

# Finite number check
def _is_number(value):
    """
    Whether a config value is a finite number.

    Parameters
    ----------
    value : object
        Parsed yaml value.

    Returns
    -------
    number : bool
        True if `value` is a finite int or float, not a bool.

    Examples
    --------
    >>> _is_number(0.1), _is_number(True), _is_number("0.1"), _is_number(float("nan"))
    (True, False, False, False)
    """

    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

# Drawdown block check
def _check_drawdown(config):
    """
    Check config.yaml drawdown.

    Parameters
    ----------
    config : dict
        config.yaml.

    Returns
    -------
    drawdown : dict or None
        threshold, scale and resume; None if switched off.

    Raises
    ------
    ValueError
        If only some keys are filled in or a value is out of range.

    Examples
    --------
    >>> _check_drawdown({}) is None
    True
    >>> _check_drawdown({"drawdown": {"threshold": 0.1, "scale": 0.5, "resume": 0.2}})
    Traceback (most recent call last):
    ...
    ValueError: config.yaml drawdown needs 0 < resume <= threshold < 1 and 0 <= scale <= 1
    """

    block = _optional_block(config, "drawdown", DRAWDOWN_KEYS)
    if block is None:
        return None
    if not all(_is_number(v) for v in block.values()):
        raise ValueError(f"config.yaml drawdown needs a number for each of {', '.join(DRAWDOWN_KEYS)}")
    if not 0 < block["resume"] <= block["threshold"] < 1 or not 0 <= block["scale"] <= 1:
        raise ValueError("config.yaml drawdown needs 0 < resume <= threshold < 1 and 0 <= scale <= 1")

    return block

# Cost block check
def _check_costs(config):
    """
    Check config.yaml costs.

    Parameters
    ----------
    config : dict
        config.yaml.

    Returns
    -------
    costs : dict or None
        commission_per_contract and slippage_ticks; None if switched off.

    Raises
    ------
    ValueError
        If only one key is filled in or a value is not a number >= 0.

    Examples
    --------
    >>> _check_costs({"costs": {"commission_per_contract": 0.5}})
    Traceback (most recent call last):
    ...
    ValueError: config.yaml costs needs a number >= 0 for each of commission_per_contract, slippage_ticks
    """

    block = _optional_block(config, "costs", COST_KEYS)
    if block is not None and not all(_is_number(v) and v >= 0 for v in block.values()):
        raise ValueError(f"config.yaml costs needs a number >= 0 for each of {', '.join(COST_KEYS)}")

    return block

# Attribution block check
def _check_attribution(config):
    """
    Check config.yaml attribution.

    Parameters
    ----------
    config : dict
        config.yaml.

    Returns
    -------
    attribution : dict or None
        parts, rolling_sessions and threshold, None for a key left blank;
        None if the whole block is blank.

    Raises
    ------
    ValueError
        If parts is not a list of known parts, rolling_sessions is not an
        integer >= 1, or threshold is not > 0 or has no rolling_sessions.

    Examples
    --------
    >>> _check_attribution({"attribution": {"parts": ["commission"]}})
    {'parts': ['commission'], 'rolling_sessions': None, 'threshold': None}
    >>> _check_attribution({"attribution": {"threshold": 0.01}})
    Traceback (most recent call last):
    ...
    ValueError: config.yaml attribution.threshold needs rolling_sessions
    """

    block = _optional_block(config, "attribution", ATTRIBUTION_KEYS)
    if block is None:
        return None
    parts, rolling, threshold = (block[k] for k in ATTRIBUTION_KEYS)
    if parts is not None and (not isinstance(parts, list) or any(p not in PARTS for p in parts)
                              or len(set(parts)) != len(parts)):
        raise ValueError(f"config.yaml attribution.parts must be a list without repeats from {PARTS}")
    if rolling is not None and (isinstance(rolling, bool) or not isinstance(rolling, int) or rolling < 1):
        raise ValueError("config.yaml attribution.rolling_sessions must be an integer >= 1")
    if threshold is not None and (not _is_number(threshold) or threshold <= 0):
        raise ValueError("config.yaml attribution.threshold must be > 0")
    if threshold is not None and rolling is None:
        raise ValueError("config.yaml attribution.threshold needs rolling_sessions")

    return block

# %%
# Load

# Load and check a strategy folder
def load_strategy(name):
    """
    Load strategy/<name>, check its config and import its code.

    Parameters
    ----------
    name : str
        Folder name under strategy/.

    Returns
    -------
    strategy : Strategy
        The loaded strategy.

    Raises
    ------
    FileNotFoundError
        If the folder or config.yaml is missing.
    ValueError
        If a required key is missing, a value is not allowed (including
        the optional split, drawdown, costs, attribution and features
        blocks), paper.roll_days is shorter than the time between two
        rebalances, or the universe is not continuous
        futures on one exchange calendar.
    TypeError
        If data.py or weights.py lacks its function, including
        weights.limit_prices when paper.order_type is "limit".

    Examples
    --------
    >>> strategy = load_strategy("strategy_example")
    >>> strategy.name, strategy.config["rebalance"]["days"], strategy.calendar, strategy.timezone
    ('strategy_example', 'D', 'CMES', 'America/Chicago')
    >>> load_strategy("no_such_strategy")
    Traceback (most recent call last):
    ...
    FileNotFoundError: no strategy folder strategy/no_such_strategy
    """

    # Folder
    folder = STRATEGY_ROOT / name
    if not folder.is_dir():
        raise FileNotFoundError(f"no strategy folder strategy/{name}")

    # config.yaml
    config = _read_yaml(folder / "config.yaml")
    _require(config, REQUIRED_CONFIG, "config.yaml")
    calendar = universe_calendar(config["universe"])
    config = {**config, "rebalance": _check_rebalance(config["rebalance"], str(xcals.get_calendar(calendar).tz))}
    _check_split(config)
    _check_bar_minutes(config)

    # Optional blocks: None = switched off
    config.update(drawdown=_check_drawdown(config), costs=_check_costs(config),
                  attribution=_check_attribution(config), features=feature_settings(config))

    # config.yaml paper block
    paper = config["paper"]
    if not isinstance(paper, dict):
        raise ValueError("config.yaml paper must be a mapping")
    _require(paper, REQUIRED_PAPER, "config.yaml paper")
    if not isinstance(paper["limits"], dict):
        raise ValueError("config.yaml paper.limits must be a mapping")
    _require(paper["limits"], REQUIRED_LIMITS, "config.yaml paper.limits")
    if paper.get("mode", "paper") != "paper":
        raise ValueError("config.yaml paper.mode must be 'paper'; real-money trading is not supported")
    if paper.get("broker", "ibkr") not in BROKERS:
        raise ValueError(f"config.yaml paper.broker must be one of {BROKERS}")
    if paper.get("order_type", ORDER_TYPES[0]) not in ORDER_TYPES:
        raise ValueError(f"config.yaml paper.order_type must be one of {ORDER_TYPES}")
    if not isinstance(paper.get("reinvest", False), bool):
        raise ValueError("config.yaml paper.reinvest must be true or false")

    # paper.roll_days: at least the sessions between two rebalances
    roll_days = ROLL_DAYS if paper.get("roll_days") is None else paper["roll_days"]
    days = config["rebalance"]["days"]
    if isinstance(roll_days, bool) or not isinstance(roll_days, int) or roll_days < MIN_ROLL_DAYS[days]:
        raise ValueError(f"config.yaml paper.roll_days must be an integer >= {MIN_ROLL_DAYS[days]} for rebalance "
                         f"{days}, got {roll_days}: a contract could expire before the next rebalance")
    paper = {**paper, "roll_days": roll_days}
    config["paper"] = paper

    # data.py and weights.py
    data = _import(folder / "data.py", f"oxs_strategy_{name}_data")
    weights = _import(folder / "weights.py", f"oxs_strategy_{name}_weights")
    if not callable(getattr(data, "fetch", None)):
        raise TypeError(f"strategy/{name}/data.py must define fetch(config, start, end)")
    if not callable(getattr(weights, "compute", None)):
        raise TypeError(f"strategy/{name}/weights.py must define compute(data, params)")
    if paper.get("order_type") == "limit" and not callable(getattr(weights, "limit_prices", None)):
        raise TypeError(f"strategy/{name}/weights.py must define limit_prices(data, params) for limit orders")

    strategy = Strategy(name=name, folder=folder, config=config, paper=paper, data=data, weights=weights,
                        calendar=calendar, timezone=str(config["rebalance"]["timezone"]))

    return strategy
