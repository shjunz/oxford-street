"""
conftest.py - Shared fixtures of the infra tests: an environment, sample strategies and the synthesized templates.
"""

# %%
# Imports
import shutil
from types import SimpleNamespace

import pytest

from deploy_config import STRATEGY_ROOT

# %%
# Fixtures

# Settings of a test environment, with overrides
@pytest.fixture
def make_env():
    """
    Build an Environment like cdk.json's prod, with some fields replaced.
    """

    from deploy_config import Environment

    # Environment with some fields replaced
    def make(**overrides):
        values = dict(name="prod", account="123456789012", region="eu-west-2", bucket_name="oxs-test-bucket",
                      stack_prefix="oxs", schedules_enabled=True,
                      trading_mode="paper", client_id_base={"DEMO": 10, "OTHER": 20}, data_update={"ibkr": "DEMO"},
                      ib_gateway_version="10.50.1l", ib_gateway_digest="", ib_gateway_count=0,
                      alert_email="ops@example.com")
        return Environment(**{**values, **overrides})

    return make

# Strategy objects as oxs.strategy_loader.loader returns them, with only what the stacks read
@pytest.fixture
def strategies():
    """
    Strategies bound to a deployment (deploy_config.deployed_strategies), whose
    id is the strategy name. demo: enabled and active, two rebalance times,
    drawdown rule at 8%; other: not enabled, one time, no drawdown rule.
    """

    # Strategy bound to a deployment
    def strategy(name, account, enabled, times, drawdown=None, status="active"):
        deployment = SimpleNamespace(id=name, mode="paper", status=status, capital=None,
                                     folder=STRATEGY_ROOT.resolve() / name / "deployments" / name)
        return SimpleNamespace(name=name, owner=name, deployment=deployment,
                               paper={"account": account, "enabled": enabled},
                               config={"rebalance": {"days": "D", "times": times}, "drawdown": drawdown},
                               calendar="CMES", timezone="America/Chicago")

    return [strategy("demo", "DEMO", True, ["09:00", "14:45"], {"threshold": 0.08, "scale": 0.5, "resume": 0.04}),
            strategy("other", "OTHER", False, ["14:45"])]

# All stacks of one environment, synthesized
@pytest.fixture
def synth(strategies):
    """
    Build every stack of an environment and return their templates as dicts;
    skipped without aws-cdk-lib or Node.js.
    """

    cdk = pytest.importorskip("aws_cdk")
    if shutil.which("node") is None:
        pytest.skip("CDK needs Node.js")
    from aws_cdk.assertions import Template

    from compute_stack import ComputeStack
    from identity_stack import IdentityStack
    from network_stack import NetworkStack
    from ops_stack import OpsStack

    # Templates of the four stacks, by name
    def run(env, strategies=strategies, live_strategies=None):
        app = cdk.App()
        aws = cdk.Environment(account=env.account, region=env.region)
        network = NetworkStack(app, "network", env, env=aws)
        identity = IdentityStack(app, "identity", env, env=aws)
        compute = ComputeStack(app, "compute", env, network, identity, strategies, "abc123", env=aws)
        live = [s for s in strategies if s.paper["enabled"]] if live_strategies is None else live_strategies
        ops = OpsStack(app, "ops", env, live_strategies=live, env=aws)
        return {name: Template.from_stack(stack).to_json()
                for name, stack in [("network", network), ("identity", identity), ("compute", compute), ("ops", ops)]}

    return run

# Template of the identity stack
@pytest.fixture
def identity(synth, make_env):
    """
    The synthesized oxs-identity template.
    """

    return synth(make_env())["identity"]

# Template of the ops stack
@pytest.fixture
def ops(synth, make_env):
    """
    The synthesized oxs-ops template.
    """

    return synth(make_env())["ops"]

# Resources of one type in a template
@pytest.fixture
def resources():
    """
    Function giving the resources of one CloudFormation type, by logical id.
    """

    # Resources of one type, by logical id
    def pick(template, kind):
        return {k: r for k, r in template["Resources"].items() if r["Type"] == kind}

    return pick
