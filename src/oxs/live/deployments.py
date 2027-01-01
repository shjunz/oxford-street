"""
deployments.py - Deployment registry: which strategy trades which account, when, and in which lifecycle state.
"""

# One account, one active strategy at a time, many deployments over time. strategy/deployments.yaml
# (in git, the single source of truth) lists every deployment ever made; a deployment binds one
# strategy to one account (config.yaml paper.account is only the data download connection) and
# owns everything its runs write: its folder holds records/ and _meta/audit/, its id prefixes
# every client_order_id. Status changes go through `python -m oxs.live deployment ...`, which
# checks the transition and rewrites the file; a deploy of oxs-compute then updates the schedules.
#
#     created --activate--> active <--pause/resume--> paused
#     active, paused --stop--> stopped --(performance --settle)--> close --> closed
#
# Flat switch: a second deployment on the same account is activated only after the first is
# closed, i.e. after `performance --settle` found it flat, without open orders and with every
# commission in. The account fence accounts/{ACCOUNT}/_meta/deployment.json, written under the
# account lock (oxs.runtime.task), names the deployment that may trade the account; a run of
# any other deployment, e.g. a task of an older image, refuses to trade.

# %%
# Imports
import hashlib
import json
import re
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

import yaml

from oxs.runtime import storage, task
from oxs.strategy_loader import loader

# %%
# Constants

# Registry file under strategy/
REGISTRY = "deployments.yaml"

# Lifecycle states, and which of them let a run trade, run performance, or hold the account
STATUSES = ("created", "active", "paused", "stopped", "closed")
TRADING = ("active",)
SCHEDULED = ("active", "paused", "stopped")
HOLDING = ("active", "paused", "stopped")

# Trading modes: paper = IBKR paper account (DU...), live = real-money account (U...);
# an account is one or the other for good, and every deployment on it says which
MODES = ("paper", "live")

# Lifecycle commands: action -> (states it starts from, state it ends in)
TRANSITIONS = {
    "activate": (("created",), "active"),
    "pause": (("active",), "paused"),
    "resume": (("paused",), "active"),
    "stop": (("active", "paused"), "stopped"),
    "close": (("stopped",), "closed"),
}

# Ids: lower case, digits, _ and -; short enough for oxs-rebalance-{id}-{HHMM} (64 characters)
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,44}$")
ACCOUNT_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]*$")

# Keys of one registry entry
REQUIRED_KEYS = ("id", "strategy", "account", "mode", "status")
OPTIONAL_KEYS = ("start", "end", "capital", "config_version", "folder")

# A value that is not known for an entry made before the registry existed
UNKNOWN = "UNKNOWN"

# Settlement record performance --settle writes into records/
SETTLEMENT = "settlement.json"

# Header kept on top of the registry when a command rewrites it
HEADER = """\
# Deployment registry: the single source of truth of which strategy trades which account, and when.
# Change it with python -m oxs.live deployment {create,activate,pause,resume,stop,close}, which checks each
# transition; then deploy oxs-compute so the schedules follow (docs/3_architecture/Infra_architecture/README.md AD-59).
# mode: paper or live, the kind of IBKR account; every deployment on one account has the same mode, and it
# must match the trading_mode of the environment in infra/cdk.json (AD-59).
# start / end: ISO times; start null = since the account's first record, end null = still running.
# folder: where the deployment's records/ and _meta/ live, relative to the strategy folder ("." = the
# strategy folder itself, kept by the deployment made before this file existed).
"""

# %%
# Deployment

# One deployment of a strategy to an account
@dataclass(frozen=True)
class Deployment:
    """
    One deployment: a strategy bound to an account for one period.

    Attributes
    ----------
    id : str
        Deployment id, the client_order_id prefix of its orders.
    strategy : str
        Strategy folder name.
    account : str
        Account name; the connection settings are IBKR_{ACCOUNT}_*.
    mode : str
        One of MODES: paper or live account.
    status : str
        One of STATUSES.
    start : datetime or None
        Effective from (UTC); None = since the account's first record.
    end : datetime or None
        Effective to (UTC, exclusive); None while not closed.
    capital : float or None
        Capital in USD; None = config.yaml paper.capital.
    config_version : str
        sha256 prefix of config.yaml when the deployment was created, or UNKNOWN.
    folder : Path
        Folder of its records/ and _meta/.
    """

    id: str
    strategy: str
    account: str
    mode: str
    status: str
    start: datetime | None
    end: datetime | None
    capital: float | None
    config_version: str
    folder: Path

# %%
# Registry

# Registry file
def registry_path():
    """
    Path of the deployment registry.

    Returns
    -------
    path : Path
        strategy/deployments.yaml.
    """

    return loader.STRATEGY_ROOT / REGISTRY

# Time from the registry
def _time(value, where):
    """
    Parse a registry time.

    Parameters
    ----------
    value : str, datetime, date or None
        ISO time; a date means its 00:00 UTC.
    where : str
        Entry and key, for the error message.

    Returns
    -------
    moment : datetime or None
        UTC time, None for None.

    Raises
    ------
    ValueError
        If the value is a time without a time zone.

    Examples
    --------
    >>> _time("2026-12-14T14:45:00-06:00", "x.start")
    datetime.datetime(2026, 12, 14, 20, 45, tzinfo=datetime.timezone.utc)
    >>> _time(None, "x.end") is None
    True
    """

    if value is None:
        return None
    moment = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    if moment.tzinfo is None:
        if len(str(value)) > 10:
            raise ValueError(f"{where} must have a time zone, got {value!r}")
        moment = moment.replace(tzinfo=timezone.utc)

    return moment.astimezone(timezone.utc)

# Hash of a strategy's config.yaml
def config_version(folder):
    """
    Version of a strategy's config.yaml: the first 12 hex digits of its sha256.

    Parameters
    ----------
    folder : Path
        Strategy folder.

    Returns
    -------
    version : str
        e.g. "3f1c0b9e2a41"; UNKNOWN if there is no config.yaml.
    """

    path = Path(folder) / "config.yaml"

    return hashlib.sha256(path.read_bytes()).hexdigest()[:12] if path.exists() else UNKNOWN

# Overlap of two periods
def _overlaps(a, b):
    """
    Whether the periods of two deployments share a moment; a None start or end is open.

    Parameters
    ----------
    a, b : Deployment
        Two deployments.

    Returns
    -------
    flag : bool
        True if they overlap.
    """

    low = datetime.min.replace(tzinfo=timezone.utc)
    high = datetime.max.replace(tzinfo=timezone.utc)

    return (a.start or low) < (b.end or high) and (b.start or low) < (a.end or high)

# Checks across the whole registry
def check_registry(deployments):
    """
    Check the rules between entries.

    Parameters
    ----------
    deployments : list of Deployment
        The parsed registry.

    Returns
    -------
    deployments : list of Deployment
        The same list.

    Raises
    ------
    ValueError
        If an id is used twice.
        If a closed deployment has no end, or an end is not after its start.
        If one account has two deployments in HOLDING states, or two deployments whose periods
        overlap (created ones without a start are plans and are not compared).
        If one account has deployments of both modes.
    """

    seen = set()
    for d in deployments:
        if d.id in seen:
            raise ValueError(f"{REGISTRY}: deployment id {d.id} is used twice")
        seen.add(d.id)
        if d.status == "closed" and d.end is None:
            raise ValueError(f"{REGISTRY}: {d.id} is closed but has no end")
        if d.start is not None and d.end is not None and d.end <= d.start:
            raise ValueError(f"{REGISTRY}: {d.id} ends before it starts")

    # One account, one active strategy at a time
    for account in sorted({d.account for d in deployments}):
        mine = [d for d in deployments if d.account == account]
        modes = sorted({d.mode for d in mine})
        if len(modes) > 1:
            raise ValueError(f"{REGISTRY}: account {account} has deployments of modes {modes}; "
                             "an account is either paper or live")
        holding = [d.id for d in mine if d.status in HOLDING]
        if len(holding) > 1:
            raise ValueError(f"{REGISTRY}: account {account} is held by {holding}; one deployment at a time")
        dated = [d for d in mine if d.status != "created" or d.start is not None]
        for i, a in enumerate(dated):
            for b in dated[i + 1:]:
                if _overlaps(a, b):
                    raise ValueError(f"{REGISTRY}: {a.id} and {b.id} overlap on account {account}")

    return deployments

# One registry entry
def _entry(raw, root):
    """
    Parse and check one registry entry.

    Parameters
    ----------
    raw : dict
        The entry as read.
    root : Path
        Folder of the strategy folders.

    Returns
    -------
    deployment : Deployment
        The entry.

    Raises
    ------
    ValueError
        If a key is missing or unknown, or a value is not allowed.
    """

    if not isinstance(raw, dict):
        raise ValueError(f"{REGISTRY}: every deployment must be a mapping")
    missing = [k for k in REQUIRED_KEYS if raw.get(k) in (None, "")]
    unknown = sorted(set(raw) - set(REQUIRED_KEYS) - set(OPTIONAL_KEYS))
    where = f"{REGISTRY} {raw.get('id', '?')}"
    if missing or unknown:
        raise ValueError(f"{where}: missing {missing}, unknown {unknown}")
    if not ID_PATTERN.match(str(raw["id"])):
        raise ValueError(f"{where}: id must match {ID_PATTERN.pattern}")
    if not ACCOUNT_PATTERN.match(str(raw["account"])):
        raise ValueError(f"{where}: account must match {ACCOUNT_PATTERN.pattern}")
    if raw["mode"] not in MODES:
        raise ValueError(f"{where}: mode must be one of {MODES}")
    if raw["status"] not in STATUSES:
        raise ValueError(f"{where}: status must be one of {STATUSES}")
    if not (root / str(raw["strategy"]) / "config.yaml").exists():
        raise ValueError(f"{where}: no strategy folder strategy/{raw['strategy']}")
    capital = raw.get("capital")
    if capital is not None and (isinstance(capital, bool) or not isinstance(capital, (int, float)) or capital <= 0):
        raise ValueError(f"{where}: capital must be a positive number")
    folder = root / str(raw["strategy"]) / str(raw.get("folder") or f"deployments/{raw['id']}")

    return Deployment(id=str(raw["id"]), strategy=str(raw["strategy"]), account=str(raw["account"]),
                      mode=raw["mode"], status=raw["status"], start=_time(raw.get("start"), f"{where} start"),
                      end=_time(raw.get("end"), f"{where} end"),
                      capital=float(capital) if capital is not None else None,
                      config_version=str(raw.get("config_version") or UNKNOWN), folder=folder.resolve())

# Every deployment
def load_registry(path=None):
    """
    Read and check the deployment registry.

    Parameters
    ----------
    path : Path or None
        Registry file; None for strategy/deployments.yaml.

    Returns
    -------
    deployments : list of Deployment
        Every deployment, in file order; empty if there is no file.

    Raises
    ------
    ValueError
        If an entry or the rules between entries are broken (check_registry).

    Examples
    --------
    >>> [d.id for d in load_registry()]
    ['strategy_example']
    """

    path = path or registry_path()
    if not path.exists():
        return []
    content = yaml.safe_load(path.read_text()) or {}
    entries = content.get("deployments") or []

    return check_registry([_entry(e, path.parent) for e in entries])

# Registry written back
def save_registry(deployments, path=None):
    """
    Check the registry and write it.

    Parameters
    ----------
    deployments : list of Deployment
        Every deployment.
    path : Path or None
        Registry file; None for strategy/deployments.yaml.

    Returns
    -------
    path : Path
        The written file.
    """

    path = path or registry_path()
    check_registry(deployments)

    # Time as ISO text in seconds, None if not set
    def stamp(moment):
        return moment.isoformat(timespec="seconds") if moment is not None else None

    entries = [{"id": d.id, "strategy": d.strategy, "account": d.account, "mode": d.mode,
                "status": d.status, "start": stamp(d.start), "end": stamp(d.end), "capital": d.capital,
                "config_version": d.config_version,
                "folder": Path(d.folder).relative_to((path.parent / d.strategy).resolve()).as_posix()}
               for d in deployments]
    path.write_text(HEADER + yaml.safe_dump({"deployments": entries}, sort_keys=False, allow_unicode=True))

    return path

# Deployment of a strategy
def find_deployment(strategy, deployment_id=None, deployments=None):
    """
    The deployment a command on a strategy works on: the one named, or the
    strategy's only deployment in a SCHEDULED state. Never a default account.

    Parameters
    ----------
    strategy : str
        Strategy folder name.
    deployment_id : str or None
        Deployment id from --deployment.
    deployments : list of Deployment or None
        The registry; None to read it.

    Returns
    -------
    deployment : Deployment
        The deployment.

    Raises
    ------
    ValueError
        If the id is unknown or belongs to another strategy.
        If no id is given and the strategy has no, or more than one, deployment in a SCHEDULED state.

    Examples
    --------
    >>> find_deployment("strategy_example").account
    'STRATEGY_EXAMPLE'
    >>> find_deployment("strategy_example", "nope")
    Traceback (most recent call last):
    ...
    ValueError: no deployment nope in deployments.yaml
    """

    deployments = load_registry() if deployments is None else deployments
    if deployment_id is not None:
        found = [d for d in deployments if d.id == deployment_id]
        if not found:
            raise ValueError(f"no deployment {deployment_id} in {REGISTRY}")
        if found[0].strategy != strategy:
            raise ValueError(f"deployment {deployment_id} belongs to strategy {found[0].strategy}, not {strategy}")
        return found[0]

    running = [d for d in deployments if d.strategy == strategy and d.status in SCHEDULED]
    if len(running) != 1:
        ids = [d.id for d in running] or "none"
        raise ValueError(f"strategy {strategy} has {len(running)} running deployments ({ids}) in {REGISTRY}; "
                         f"pass --deployment ID")

    return running[0]

# Strategy bound to its deployment
def bind_deployment(strategy, deployment_id=None, deployments=None):
    """
    The strategy with its deployment's account, mode and capital in paper (and in
    config["paper"], which data.py reads) and the deployment attached, so its
    records and order ids are the deployment's. A strategy already bound to
    that deployment (or to any, when no id is given) is returned as it is.

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy.
    deployment_id : str or None
        Deployment id; None for the strategy's running one (find_deployment).
    deployments : list of Deployment or None
        The registry; None to read it.

    Returns
    -------
    strategy : Strategy
        The bound strategy.

    Raises
    ------
    ValueError
        If no deployment can be found (find_deployment).

    Examples
    --------
    >>> s = bind_deployment(loader.load_strategy("strategy_example"))
    >>> s.deployment.id, s.paper["account"], s.paper["mode"], s.records.name
    ('strategy_example', 'STRATEGY_EXAMPLE', 'paper', 'records')
    """

    bound = getattr(strategy, "deployment", None)
    if bound is not None and deployment_id in (None, bound.id):
        return strategy
    d = find_deployment(strategy.name, deployment_id, deployments)
    paper = {**strategy.paper, "account": d.account, "mode": d.mode,
             **({"capital": d.capital} if d.capital else {})}

    return replace(strategy, paper=paper, config={**strategy.config, "paper": paper}, deployment=d)

# What stops a deployment from sending orders now
def trading_failures(deployment, now):
    """
    Why a deployment may not send orders at a time.

    Parameters
    ----------
    deployment : Deployment
        The deployment.
    now : datetime
        Time zone aware time.

    Returns
    -------
    failures : list of str
        Empty if the status is in TRADING and `now` is inside [start, end).

    Examples
    --------
    >>> d = find_deployment("strategy_example")
    >>> trading_failures(replace(d, status="paused"), datetime.now(timezone.utc))
    ['deployment strategy_example is paused, not active']
    """

    failures = []
    if deployment.status not in TRADING:
        failures.append(f"deployment {deployment.id} is {deployment.status}, not active")
    if deployment.start is not None and now < deployment.start:
        failures.append(f"deployment {deployment.id} starts at {deployment.start.isoformat()}")
    if deployment.end is not None and now >= deployment.end:
        failures.append(f"deployment {deployment.id} ended at {deployment.end.isoformat()}")

    return failures

# %%
# Account Fence

# Fence file of an account
def fence_path(account):
    """
    File that names the deployment allowed to trade an account.

    Parameters
    ----------
    account : str
        Account name.

    Returns
    -------
    path : Path
        accounts/{ACCOUNT}/_meta/deployment.json.
    """

    return task.account_folder(account) / "_meta" / "deployment.json"

# Current fence
def read_fence(account):
    """
    The deployment the account fence names.

    Parameters
    ----------
    account : str
        Account name.

    Returns
    -------
    fence : dict or None
        deployment, strategy, mode, status (active or closed), updated_at; None if there is none.
    """

    body, _ = storage.read(fence_path(account))

    return json.loads(body) if body else None

# Fence written
def _write_fence(deployment, status):
    """
    Write the account fence.

    Parameters
    ----------
    deployment : Deployment
        The deployment it names.
    status : str
        active or closed.

    Returns
    -------
    fence : dict
        What was written.
    """

    fence = {"deployment": deployment.id, "strategy": deployment.strategy, "mode": deployment.mode, "status": status,
             "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    storage.save(fence_path(deployment.account), json.dumps(fence, indent=2), "oxs.live.deployments")

    return fence

# Account taken for a deployment
def claim_account(deployment, deployments=None):
    """
    Check the account fence before a run changes anything at the broker, and
    take the account over from a closed deployment. Call it while holding the
    account lock.

    Parameters
    ----------
    deployment : Deployment
        The deployment of the run.
    deployments : list of Deployment or None
        The registry of this run's code; None to read it.

    Returns
    -------
    failures : list of str
        Empty if the fence names this deployment (written now if there was
        none, or if it named a deployment this registry has closed).
    """

    deployments = load_registry() if deployments is None else deployments
    fence = read_fence(deployment.account)
    if fence is None:
        _write_fence(deployment, "active")
        return []
    # A paper account never turns live, nor the other way round
    if fence.get("mode", deployment.mode) != deployment.mode:
        return [f"account {deployment.account} is a {fence['mode']} account (account fence); "
                f"deployment {deployment.id} is {deployment.mode}"]
    if fence["deployment"] == deployment.id:
        if fence["status"] == "closed":
            return [f"account {deployment.account}: deployment {deployment.id} is closed (account fence)"]
        return []
    other = next((d for d in deployments if d.id == fence["deployment"]), None)
    if other is not None and other.status == "closed" and fence["status"] == "closed":
        _write_fence(deployment, "active")
        return []

    return [f"account {deployment.account} is held by deployment {fence['deployment']} "
            f"({fence['status']}); close it before {deployment.id} trades (flat switch)"]

# Fence still ours
def fence_failures(deployment):
    """
    Check, right before orders are sent, that the account fence still names
    this deployment as active.

    Parameters
    ----------
    deployment : Deployment
        The deployment of the run.

    Returns
    -------
    failures : list of str
        Empty if it does.
    """

    fence = read_fence(deployment.account)
    if fence is None or fence["deployment"] != deployment.id or fence["status"] != "active":
        return [f"account {deployment.account}: the account fence is {fence}, not {deployment.id} active; "
                "stale deployment, nothing sent"]

    return []

# Account released after settlement
def release_account(deployment):
    """
    Mark the deployment closed in the account fence, so the next deployment
    can take the account.

    Parameters
    ----------
    deployment : Deployment
        The settled deployment.

    Returns
    -------
    fence : dict
        What was written.
    """

    return _write_fence(deployment, "closed")

# %%
# Lifecycle

# New deployment
def create_deployment(deployment_id, strategy, account, mode, capital=None, start=None, path=None):
    """
    Add a deployment in state created.

    Parameters
    ----------
    deployment_id : str
        New id.
    strategy : str
        Strategy folder name.
    account : str
        Account name.
    mode : str
        paper or live: the kind of the account, given every time (no default).
    capital : float or None
        Capital in USD; None for config.yaml paper.capital.
    start : str or None
        Planned start, ISO time; None to start when activated.
    path : Path or None
        Registry file; None for strategy/deployments.yaml.

    Returns
    -------
    deployment : Deployment
        The new entry.

    Raises
    ------
    ValueError
        If an entry rule or a registry rule is broken.
    """

    path = path or registry_path()
    deployments = load_registry(path)
    raw = {"id": deployment_id, "strategy": strategy, "account": account.upper(), "mode": mode,
           "status": "created",
           "start": start, "capital": capital, "config_version": config_version(path.parent / strategy)}
    new = _entry({k: v for k, v in raw.items() if v is not None}, path.parent)
    save_registry([*deployments, new], path)

    return new

# Settlement record of a deployment
def read_settlement(deployment):
    """
    The record performance --settle wrote.

    Parameters
    ----------
    deployment : Deployment
        The deployment.

    Returns
    -------
    settlement : dict or None
        ok, settled_at, failures and the checks; None if there is none.
    """

    path = Path(deployment.folder) / "records" / SETTLEMENT

    return json.loads(path.read_text()) if path.exists() else None

# Status change
def change_status(deployment_id, action, now=None, path=None):
    """
    Apply one lifecycle command to a deployment and rewrite the registry.

    Parameters
    ----------
    deployment_id : str
        Deployment id.
    action : str
        A key of TRANSITIONS.
    now : datetime or None
        Time of the change; None for now.
    path : Path or None
        Registry file; None for strategy/deployments.yaml.

    Returns
    -------
    deployment : Deployment
        The changed entry.

    Raises
    ------
    ValueError
        If the id is unknown or the transition is not allowed from its state.
        If activate finds another deployment holding the account.
        If close finds no successful settlement record in the deployment's records/.
    """

    path = path or registry_path()
    now = now or datetime.now(timezone.utc)
    deployments = load_registry(path)
    d = next((x for x in deployments if x.id == deployment_id), None)
    if d is None:
        raise ValueError(f"no deployment {deployment_id} in {REGISTRY}")
    sources, target = TRANSITIONS[action]
    if d.status not in sources:
        raise ValueError(f"{action}: {deployment_id} is {d.status}, needs one of {sources}")

    changed = replace(d, status=target)
    if action == "activate":
        holders = [x.id for x in deployments if x.account == d.account and x.status in HOLDING]
        if holders:
            raise ValueError(f"activate: account {d.account} is held by {holders}; stop, settle and close it first")
        changed = replace(changed, start=d.start or now)
    elif action == "close":
        settlement = read_settlement(d)
        if not settlement or not settlement.get("ok"):
            raise ValueError(f"close: {deployment_id} has no successful {SETTLEMENT}; "
                             f"run python -m oxs.live performance {d.strategy} --deployment {d.id} --settle")
        changed = replace(changed, end=_time(settlement["settled_at"], "settled_at"))
    save_registry([changed if x.id == d.id else x for x in deployments], path)

    return changed
