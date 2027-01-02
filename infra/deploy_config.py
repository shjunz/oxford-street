"""
deploy_config.py - Names shared by the stacks, the settings of one environment, and the strategy deployments to schedule.
"""

# Every AWS name here follows AD-27 (docs/3_architecture/Infra_architecture/README.md); a stack uses these
# names instead of importing another stack's values wherever it can.

# %%
# Imports
import os
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from pathlib import Path

from dotenv import load_dotenv

# %%
# Names

# Repo root: strategy/ holds the configs the schedules are made from
REPO_ROOT = Path(__file__).resolve().parents[1]
STRATEGY_ROOT = REPO_ROOT / "strategy"

# Settings kept out of the public repo (AD-42): read from OXS_{ENV}_{KEY} in the environment or
# the git-ignored file DOTENV, never from cdk.json. Environment field -> KEY
DOTENV = REPO_ROOT / ".env"
PRIVATE_SETTINGS = {"account": "AWS_ACCOUNT", "alert_email": "ALERT_EMAIL"}

# Strategy folders that are never deployed
SKIPPED_STRATEGIES = ("strategy_template",)

# ECS
CLUSTER = "oxs"
LIVE_TASK = "oxs-live"
DATA_TASK = "oxs-data-update"
RESEARCH_TASK = "oxs-research"
GATEWAY = "ib-gateway"

# IAM groups of the people who sign in to AWS (AD-70); their users are created by hand in the console
FOUNDER_GROUP = "oxs-founder"
REVIEWER_GROUP = "oxs-hypothesis-reviewer"

# Spans of oxs-research, under the prefix the CloudWatch page for agents reads (AD-67); one log stream
TRACE_LOG_GROUP = f"/aws/bedrock-agentcore/runtimes/{RESEARCH_TASK}"
TRACE_LOG_STREAM = "spans"

# ECR repositories
OXS_REPOSITORY = "oxs"
AGENT_REPOSITORY = "oxs-agent"
GATEWAY_REPOSITORY = "ib-gateway"

# Community image copied into GATEWAY_REPOSITORY (AD-43, AD-44)
GATEWAY_SOURCE = "ghcr.io/gnzsnz/ib-gateway"

# Cloud Map: tasks reach the gateway at GATEWAY_HOST (AD-6)
NAMESPACE = "oxs.local"
GATEWAY_HOST = f"{GATEWAY}.{NAMESPACE}"

# TWS API ports of the gnzsnz container: socat relays the gateway's own 4001 / 4002, which
# only accept connections from inside the container
GATEWAY_PORTS = {"live": 4003, "paper": 4004}

# EventBridge Scheduler: trading and data updates, and the research tasks (stopped apart, AD-65)
SCHEDULE_GROUP = "oxs-live-sg"
RESEARCH_SCHEDULE_GROUP = "oxs-research-sg"

# SSM parameters: /oxs/ibkr/ plus the environment variable name (AD-27)
SSM_PREFIX = "/oxs/ibkr/"

# Connection settings per account; ACCOUNT_ID is put in SSM by hand, the rest by oxs-identity
CONNECTION_KEYS = ("ACCOUNT_ID", "HOST", "PORT", "CLIENT_ID")

# IBKR login of the gateway, one SecureString pair per trading mode, put in SSM by hand (AD-9, AD-56)
LOGIN_KEYS = ("TWS_USERID", "TWS_PASSWORD")

# Gateway windows of the paper phase (AD-55): start this long before the first run, stop this
# long after the last one (the oxs task time limit, AD-15), and join windows closer than WINDOW_GAP
GATEWAY_LEAD = timedelta(minutes=15)
GATEWAY_TAIL = timedelta(minutes=50)
WINDOW_GAP = timedelta(minutes=60)

# Windows in which ib-gateway runs
def gateway_windows(starts):
    """
    Time windows that cover every run that needs ib-gateway, joined when
    they are close.

    Parameters
    ----------
    starts : iterable of time
        Start times of the runs, all in one time zone.

    Returns
    -------
    windows : list of (time, time)
        (start, stop) per window, sorted; empty for no runs.

    Raises
    ------
    ValueError
        If a window would cross midnight.

    Examples
    --------
    Rebalance 14:45, performance 16:15, data update 16:45: one window.

    >>> gateway_windows([time(14, 45), time(16, 15), time(16, 45)])
    [(datetime.time(14, 30), datetime.time(17, 35))]

    A morning rebalance gets a window of its own.

    >>> gateway_windows([time(9, 0), time(16, 15)])
    [(datetime.time(8, 45), datetime.time(9, 50)), (datetime.time(16, 0), datetime.time(17, 5))]
    """

    day = datetime(2000, 1, 3)
    spans = sorted((datetime.combine(day, t) - GATEWAY_LEAD, datetime.combine(day, t) + GATEWAY_TAIL)
                   for t in set(starts))
    joined = []
    for start, stop in spans:
        if joined and start - joined[-1][1] <= WINDOW_GAP:
            joined[-1][1] = max(joined[-1][1], stop)
        else:
            joined.append([start, stop])
    if any(start.date() != day.date() or stop.date() != day.date() for start, stop in joined):
        raise ValueError("an ib-gateway window crosses midnight")

    return [(start.time(), stop.time()) for start, stop in joined]

# Command of a deployment's daily simulation
def daily_sim_command(strategy):
    """
    Command that simulates the last completed session of one deployment. It
    carries what oxs.simulation needs of the registry, which it does not read.

    Parameters
    ----------
    strategy : Strategy
        Strategy bound to its deployment (deployed_strategies).

    Returns
    -------
    command : list of str
        python -m oxs.simulation daily-sim ...; --capital only if the deployment has its own.
    """

    d = strategy.deployment
    folder = Path(d.folder).relative_to((STRATEGY_ROOT / strategy.name).resolve()).as_posix()
    capital = ["--capital", str(d.capital)] if d.capital else []

    return ["python", "-m", "oxs.simulation", "daily-sim", strategy.name, "--deployment", d.id,
            "--account", strategy.paper["account"], "--mode", d.mode, "--folder", folder, *capital]

# Log group of one task
def log_group(task):
    """
    Log group name of one task (AD-14).

    Parameters
    ----------
    task : str
        Task name.

    Returns
    -------
    name : str
        /ecs/<task>.

    Examples
    --------
    >>> log_group("oxs-live")
    '/ecs/oxs-live'
    """

    return f"/ecs/{task}"

# Environment variable of one connection setting
def env_name(account, key):
    """
    Environment variable that oxs.live.brokers.ibkr.settings reads.

    Parameters
    ----------
    account : str
        Account name from config.yaml paper.account.
    key : str
        One of CONNECTION_KEYS.

    Returns
    -------
    name : str
        IBKR_{ACCOUNT}_{KEY}.

    Examples
    --------
    >>> env_name("strategy_example", "CLIENT_ID")
    'IBKR_STRATEGY_EXAMPLE_CLIENT_ID'
    """

    return f"IBKR_{account.upper()}_{key}"

# SSM parameter of one connection setting
def ssm_name(account, key):
    """
    SSM parameter name that holds IBKR_{ACCOUNT}_{KEY}.

    Parameters
    ----------
    account : str
        Account name from config.yaml paper.account.
    key : str
        One of CONNECTION_KEYS.

    Returns
    -------
    name : str
        /oxs/ibkr/IBKR_{ACCOUNT}_{KEY}.

    Examples
    --------
    >>> ssm_name("strategy_example", "PORT")
    '/oxs/ibkr/IBKR_STRATEGY_EXAMPLE_PORT'
    """

    return f"{SSM_PREFIX}{env_name(account, key)}"

# SSM parameter of one login value
def login_name(mode, key):
    """
    SecureString parameter that holds the gateway's TWS_USERID or TWS_PASSWORD of one trading mode.

    Parameters
    ----------
    mode : str
        paper or live.
    key : str
        One of LOGIN_KEYS.

    Returns
    -------
    name : str
        /oxs/ibkr/{MODE}_{KEY}.

    Examples
    --------
    >>> login_name("paper", "TWS_PASSWORD")
    '/oxs/ibkr/PAPER_TWS_PASSWORD'
    """

    return f"{SSM_PREFIX}{mode.upper()}_{key}"

# Environment variable of one private setting
def private_name(env, key):
    """
    Environment variable that holds one setting kept out of cdk.json (AD-42).

    Parameters
    ----------
    env : str
        Environment name, prod or dev.
    key : str
        A value of PRIVATE_SETTINGS.

    Returns
    -------
    name : str
        OXS_{ENV}_{KEY}.

    Examples
    --------
    >>> private_name("prod", "AWS_ACCOUNT")
    'OXS_PROD_AWS_ACCOUNT'
    """

    return f"OXS_{env.upper()}_{key}"

# %%
# Environment

# Settings of one environment, from cdk.json and the private settings
@dataclass(frozen=True)
class Environment:
    """
    One environment (prod or dev) of cdk.json context.environments, with
    its account and alert e-mail from OXS_{ENV}_AWS_ACCOUNT and OXS_{ENV}_ALERT_EMAIL.

    Parameters
    ----------
    name : str
        prod or dev.
    account : str
        AWS account id.
    region : str
        AWS Region.
    bucket_name : str
        S3 bucket, the value of OXS_S3_BUCKET.
    stack_prefix : str
        Start of every stack name, e.g. oxs -> oxs-storage.
    schedules_enabled : bool
        True to switch on the schedules of enabled strategies and the data updates.
    trading_mode : str
        paper or live: the gateway's TRADING_MODE and the port the tasks use.
    client_id_base : dict
        Base client id per account name (multiples of 10, AD-34).
    data_update : dict
        Account name whose connection settings each provider's data update uses.
    ib_gateway_version : str
        gnzsnz/ib-gateway tag copied into ECR.
    ib_gateway_digest : str
        sha256 digest of that image in ECR; the tag is used while it is empty.
    ib_gateway_count : int
        Desired count of the ib-gateway service a deploy sets; 0 before the images are in ECR
        and in the paper phase, where the gateway windows start and stop it (AD-55).
    alert_email : str
        Address of the oxs-alerts subscription; none if empty.
    """

    name: str
    account: str
    region: str
    bucket_name: str
    stack_prefix: str
    schedules_enabled: bool
    trading_mode: str
    client_id_base: dict = field(default_factory=dict)
    data_update: dict = field(default_factory=dict)
    ib_gateway_version: str = ""
    ib_gateway_digest: str = ""
    ib_gateway_count: int = 1
    alert_email: str = ""

    @property
    def gateway_port(self):
        """
        TWS API port the tasks connect to.

        Returns
        -------
        port : int
            4004 for paper, 4003 for live.
        """

        return GATEWAY_PORTS[self.trading_mode]

    @property
    def gateway_image(self):
        """
        Tag or digest of the ib-gateway image in ECR.

        Returns
        -------
        ref : str
            The digest (sha256:...) if known, else the version tag.
        """

        return self.ib_gateway_digest or self.ib_gateway_version

    def stack(self, part):
        """
        Stack name of one part.

        Parameters
        ----------
        part : str
            storage, network, identity, compute or ops.

        Returns
        -------
        name : str
            e.g. oxs-compute.
        """

        return f"{self.stack_prefix}-{part}"

# Environment named on the command line
def environment(node):
    """
    The environment of `cdk ... -c env=prod`, with the overrides given with -c
    and the private settings from the environment or DOTENV.

    Parameters
    ----------
    node : constructs.Node
        The CDK app's node, for its context.

    Returns
    -------
    env : Environment
        Settings of that environment.

    Raises
    ------
    ValueError
        If env is not given or not in cdk.json.
        If OXS_{ENV}_AWS_ACCOUNT is missing or empty, or OXS_{ENV}_ALERT_EMAIL is missing.
        If trading_mode is not paper or live.
    """

    environments = node.try_get_context("environments") or {}
    name = node.try_get_context("env")
    if name not in environments:
        raise ValueError(f"pass -c env=<{'|'.join(environments)}>, got {name!r}")
    values = dict(environments[name])

    # Account and alert e-mail; an empty OXS_{ENV}_ALERT_EMAIL means no e-mail subscriber
    load_dotenv(DOTENV)
    for setting, key in PRIVATE_SETTINGS.items():
        variable = private_name(name, key)
        value = os.environ.get(variable)
        if value is None or (setting == "account" and not value.strip()):
            raise ValueError(f"set {variable} in {DOTENV.name} (see .env.example)")
        values[setting] = value.strip()

    # -c ib_gateway_count=0 / -c schedules_enabled=false for one deploy; -c gives strings
    count = node.try_get_context("ib_gateway_count")
    if count is not None:
        values["ib_gateway_count"] = int(count)
    enabled = node.try_get_context("schedules_enabled")
    if enabled is not None:
        values["schedules_enabled"] = enabled if isinstance(enabled, bool) else str(enabled).lower() == "true"

    env = Environment(name=name, **values)
    if env.trading_mode not in GATEWAY_PORTS:
        raise ValueError(f"trading_mode must be paper or live, got {env.trading_mode!r}")

    return env

# Commit of the oxs image to run
def image_tag(node):
    """
    Tag of the oxs and oxs-agent images: -c image_tag=..., else the current commit (AD-31).

    Parameters
    ----------
    node : constructs.Node
        The CDK app's node.

    Returns
    -------
    tag : str
        Git sha.
    """

    given = node.try_get_context("image_tag")
    if given:
        return given

    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, check=True,
                          capture_output=True, text=True).stdout.strip()

# %%
# Strategies

# Every strategy deployment to schedule
def deployed_strategies(root=STRATEGY_ROOT):
    """
    One strategy per deployment of root/deployments.yaml that still holds its
    account (created and closed ones have no schedule), loaded as the runner
    loads them and bound to that deployment (AD-59).

    Parameters
    ----------
    root : Path
        Folder of the strategy folders and of deployments.yaml.

    Returns
    -------
    strategies : list of Strategy
        oxs.strategy_loader.loader.Strategy bound to its deployment (account, capital,
        records, owner), sorted by deployment id; strategy_template and strategies
        without such a deployment are left out.

    Raises
    ------
    ValueError
        If a config.yaml is not valid (oxs.strategy_loader.loader.load_strategy).
        If deployments.yaml is not valid (oxs.live.deployments.check_registry).
    """

    from oxs.live.deployments import REGISTRY, SCHEDULED, bind_deployment, load_registry
    from oxs.strategy_loader.loader import load_strategy

    names = {p.parent.name for p in root.glob("*/config.yaml") if p.parent.name not in SKIPPED_STRATEGIES}
    registry = load_registry(root / REGISTRY)
    held = sorted((d for d in registry if d.strategy in names and d.status in SCHEDULED), key=lambda d: d.id)

    return [bind_deployment(load_strategy(d.strategy), d.id, registry) for d in held]

# True if a deployment's rebalance may send orders
def trades(strategy):
    """
    True if the strategy's deployment is active; a paused or stopped one only
    keeps its performance run (AD-59).

    Parameters
    ----------
    strategy : Strategy
        Strategy bound to its deployment.

    Returns
    -------
    trading : bool
        True if the deployment status is active.
    """

    from oxs.live.deployments import TRADING

    return strategy.deployment.status in TRADING

# Rebalance schedules of one deployment
def rebalance_schedules(strategy):
    """
    One schedule per rebalance time, as `python -m oxs.live schedule` prints them.

    Parameters
    ----------
    strategy : Strategy
        Strategy bound to its deployment.

    Returns
    -------
    schedules : list of dict
        name (oxs-rebalance-{deployment}-{HHMM}), expression and timezone; the
        historical deployment's id is the strategy name, so its names stay as before.
    """

    from oxs.execution.rebalance_schedule import execution_rebalance_times, execution_schedule

    rule = strategy.config["rebalance"]
    times = execution_rebalance_times(rule)
    schedules = execution_schedule(rule, strategy.calendar, strategy.timezone)

    return [{"name": f"oxs-rebalance-{strategy.owner}-{t:%H%M}", **x} for t, x in zip(times, schedules)]
