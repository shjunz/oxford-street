"""
test_deploy_config.py - Unit tests of infra/deploy_config.py: environments from cdk.json, names and the strategies to schedule.
"""

# %%
# Imports
import json
from pathlib import Path

import pytest

import deploy_config
from deploy_config import Environment, deployed_strategies, environment, rebalance_schedules, ssm_name

# %%
# Helpers

# cdk.json of the repo
CDK_JSON = Path(deploy_config.__file__).with_name("cdk.json")

# Stand-in for the CDK app's node
class Node:
    """
    try_get_context over a dict, as constructs.Node gives it.
    """

    def __init__(self, **context):
        self.context = {**json.loads(CDK_JSON.read_text())["context"], **context}

    def try_get_context(self, key):
        return self.context.get(key)

# %%
# Environment

def test_prod_is_the_deployed_account_and_bucket():
    """
    -c env=prod gives the prod account, London and the bucket already deployed.
    """

    env = environment(Node(env="prod"))
    assert (env.account, env.region, env.bucket_name) == ("444533562476", "eu-west-2", "oxs-s3-bucket-1213")
    assert env.stack("storage") == "oxs-storage" and env.gateway_port == 4004

def test_every_environment_has_the_same_fields():
    """
    prod and dev are both complete Environments.
    """

    context = json.loads(CDK_JSON.read_text())["context"]["environments"]
    assert set(context) == {"prod", "dev"}
    assert all(isinstance(environment(Node(env=name)), Environment) for name in context)

def test_overrides_from_the_command_line():
    """
    -c values are strings: ib_gateway_count and schedules_enabled are converted.
    """

    env = environment(Node(env="prod", ib_gateway_count="0", schedules_enabled="true"))
    assert env.ib_gateway_count == 0 and env.schedules_enabled is True

def test_env_is_required():
    """
    Without -c env=... nothing is synthesized.
    """

    with pytest.raises(ValueError, match="pass -c env="):
        environment(Node())

def test_digest_wins_over_the_version(make_env):
    """
    The gateway image is pinned by digest once it is known (AD-43).
    """

    assert make_env().gateway_image == "10.50.1l"
    assert make_env(ib_gateway_digest="sha256:ab").gateway_image == "sha256:ab"

def test_live_mode_uses_the_live_port(make_env):
    """
    socat publishes live on 4003, paper on 4004.
    """

    assert make_env(trading_mode="live").gateway_port == 4003

# %%
# Names

def test_ssm_names_match_what_the_code_reads(monkeypatch):
    """
    The SSM names end in the environment variable oxs.live.brokers.ibkr reads.
    """

    ibkr = pytest.importorskip("oxs.live.brokers.ibkr")
    monkeypatch.setattr(ibkr, "load_dotenv", lambda: None)
    for key in deploy_config.CONNECTION_KEYS:
        monkeypatch.setenv(ssm_name("demo", key).removeprefix(deploy_config.SSM_PREFIX),
                           {"ACCOUNT_ID": "DU1", "HOST": "h", "PORT": "4004", "CLIENT_ID": "10"}[key])
    assert ibkr.settings("demo") == {"account_id": "DU1", "host": "h", "port": 4004, "client_id": 10,
                                     "market_data_type": 3}

# %%
# Strategies

def test_template_is_never_deployed():
    """
    strategy_template has an empty config; it is skipped, strategy_example is found.
    """

    names = [s.name for s in deployed_strategies()]
    assert "strategy_template" not in names and "strategy_example" in names

def test_one_schedule_per_rebalance_time(strategies):
    """
    Each time gets its own named schedule with the cron of oxs.execution.
    """

    schedules = rebalance_schedules(strategies[0])
    assert [s["name"] for s in schedules] == ["oxs-rebalance-demo-0900", "oxs-rebalance-demo-1445"]
    assert [s["expression"] for s in schedules] == ["cron(0 9 ? * MON-FRI *)", "cron(45 14 ? * MON-FRI *)"]
    assert {s["timezone"] for s in schedules} == {"America/Chicago"}
