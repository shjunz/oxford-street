"""
deploy_config.py - Names shared by the stacks, the settings of one environment, and the strategies to schedule.
"""

# Every AWS name here follows AD-27 (docs/I_Infra_architecture/README.md); a stack uses these
# names instead of importing another stack's values wherever it can.

# %%
# Imports
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

# %%
# Names

# Repo root: strategy/ holds the configs the schedules are made from
REPO_ROOT = Path(__file__).resolve().parents[1]
STRATEGY_ROOT = REPO_ROOT / "strategy"

# Strategy folders that are never deployed
SKIPPED_STRATEGIES = ("strategy_template",)

# ECS
CLUSTER = "oxs"
LIVE_TASK = "oxs-live"
DATA_TASK = "oxs-data-update"
GATEWAY = "ib-gateway"

# ECR repositories
OXS_REPOSITORY = "oxs"
GATEWAY_REPOSITORY = "ib-gateway"

# Community image copied into GATEWAY_REPOSITORY (AD-43, AD-44)
GATEWAY_SOURCE = "ghcr.io/gnzsnz/ib-gateway"

# Cloud Map: tasks reach the gateway at GATEWAY_HOST (AD-6)
NAMESPACE = "oxs.local"
GATEWAY_HOST = f"{GATEWAY}.{NAMESPACE}"

# TWS API ports of the gnzsnz container: socat relays the gateway's own 4001 / 4002, which
# only accept connections from inside the container
GATEWAY_PORTS = {"live": 4003, "paper": 4004}

# EventBridge Scheduler
SCHEDULE_GROUP = "oxs"

# SSM parameters: /oxs/ibkr/ plus the environment variable name (AD-27)
SSM_PREFIX = "/oxs/ibkr/"

# Connection settings per account; ACCOUNT_ID is put in SSM by hand, the rest by oxs-identity
CONNECTION_KEYS = ("ACCOUNT_ID", "HOST", "PORT", "CLIENT_ID")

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

# %%
# Environment

# Settings of one environment, from cdk.json
@dataclass(frozen=True)
class Environment:
    """
    One environment (prod or dev) of cdk.json context.environments.

    Parameters
    ----------
    name : str
        prod or dev.
    account : str or None
        AWS account id; None for an environment-agnostic synth.
    region : str
        AWS Region.
    bucket_name : str
        S3 bucket, the value of OXS_S3_BUCKET.
    stack_prefix : str
        Start of every stack name, e.g. oxs -> oxs-storage.
    secret_name : str
        Secrets Manager secret with the IBKR user name and password.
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
        Desired count of the ib-gateway service; 0 before the images are in ECR.
    alert_email : str
        Address of the oxs-alerts subscription; none if empty.
    """

    name: str
    account: str | None
    region: str
    bucket_name: str
    stack_prefix: str
    secret_name: str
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
    The environment of `cdk ... -c env=prod`, with the overrides given with -c.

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
        If trading_mode is not paper or live.
    """

    environments = node.try_get_context("environments") or {}
    name = node.try_get_context("env")
    if name not in environments:
        raise ValueError(f"pass -c env=<{'|'.join(environments)}>, got {name!r}")
    values = dict(environments[name])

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
    Tag of the oxs image: -c image_tag=..., else the current commit (AD-31).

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

# Every strategy that can be deployed
def deployed_strategies(root=STRATEGY_ROOT):
    """
    Strategies under strategy/ with a config.yaml, loaded as the runner loads them.

    Parameters
    ----------
    root : Path
        Folder of the strategy folders.

    Returns
    -------
    strategies : list of Strategy
        oxs.live.loader.Strategy per folder, sorted by name; strategy_template
        and folders without config.yaml are left out.

    Raises
    ------
    ValueError
        If a config.yaml is not valid (oxs.live.loader.load_strategy).
    """

    from oxs.live.loader import load_strategy

    names = sorted(p.parent.name for p in root.glob("*/config.yaml") if p.parent.name not in SKIPPED_STRATEGIES)

    return [load_strategy(n) for n in names]

# Rebalance schedules of one strategy
def rebalance_schedules(strategy):
    """
    One schedule per rebalance time, as `python -m oxs.live schedule` prints them.

    Parameters
    ----------
    strategy : Strategy
        Loaded strategy.

    Returns
    -------
    schedules : list of dict
        name (oxs-rebalance-{strategy}-{HHMM}), expression and timezone.
    """

    from oxs.execution.rebalance_schedule import execution_rebalance_times, execution_schedule

    rule = strategy.config["rebalance"]
    times = execution_rebalance_times(rule)
    schedules = execution_schedule(rule, strategy.calendar, strategy.timezone)

    return [{"name": f"oxs-rebalance-{strategy.name}-{t:%H%M}", **x} for t, x in zip(times, schedules)]
