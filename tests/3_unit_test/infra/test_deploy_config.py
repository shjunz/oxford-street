"""
test_deploy_config.py - Unit tests of infra/deploy_config.py: environments from cdk.json, names and the strategy deployments to schedule.
"""

# %%
# Imports
import json
from pathlib import Path

import pytest

import deploy_config
from deploy_config import (PRIVATE_SETTINGS, Environment, deployed_strategies, environment, rebalance_schedules,
                           ssm_name)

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
        """
        Context value, None if not set.
        """

        return self.context.get(key)

# Private settings of every environment, and no dotenv file read
@pytest.fixture(autouse=True)
def private_settings(monkeypatch, tmp_path):
    """
    Test values of OXS_{ENV}_AWS_ACCOUNT and OXS_{ENV}_ALERT_EMAIL; the repo's dotenv file is not read.
    """

    monkeypatch.setattr(deploy_config, "DOTENV", tmp_path / "missing")
    for name in ("PROD", "DEV"):
        monkeypatch.setenv(f"OXS_{name}_AWS_ACCOUNT", "123456789012")
        monkeypatch.setenv(f"OXS_{name}_ALERT_EMAIL", "ops@example.com")

# %%
# Environment

def test_prod_is_the_deployed_account_and_bucket():
    """
    -c env=prod gives the account from OXS_PROD_AWS_ACCOUNT, London and the bucket already deployed.
    """

    env = environment(Node(env="prod"))
    assert (env.account, env.region, env.bucket_name) == ("123456789012", "eu-west-2", "oxs-s3-bucket-1213")
    assert env.alert_email == "ops@example.com"
    assert env.stack("storage") == "oxs-storage" and env.gateway_port == 4004

def test_cdk_json_holds_no_private_setting():
    """
    The account and the alert e-mail never come from the public cdk.json (AD-42).
    """

    context = json.loads(CDK_JSON.read_text())["context"]["environments"]
    assert not any(set(PRIVATE_SETTINGS) & set(values) for values in context.values())

@pytest.mark.parametrize("variable", ["OXS_PROD_AWS_ACCOUNT", "OXS_PROD_ALERT_EMAIL"])
def test_missing_private_setting_stops_the_synth(monkeypatch, variable):
    """
    Without the account or the alert e-mail nothing is synthesized, so a deploy never drops the subscriber.
    """

    monkeypatch.delenv(variable)
    with pytest.raises(ValueError, match=variable):
        environment(Node(env="prod"))

def test_empty_account_stops_the_synth_and_empty_email_means_no_subscriber(monkeypatch):
    """
    An empty account is an error; an empty alert e-mail is allowed and gives no subscriber.
    """

    monkeypatch.setenv("OXS_PROD_ALERT_EMAIL", "")
    assert environment(Node(env="prod")).alert_email == ""
    monkeypatch.setenv("OXS_PROD_AWS_ACCOUNT", " ")
    with pytest.raises(ValueError, match="OXS_PROD_AWS_ACCOUNT"):
        environment(Node(env="prod"))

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

def test_one_strategy_per_deployment_that_holds_an_account(tmp_path):
    """
    Created and closed deployments get no schedule; each other one is the strategy bound to it, with
    its account and capital, and its id names the schedules.
    """

    (tmp_path / "strategy_example").mkdir()
    (tmp_path / "strategy_example" / "config.yaml").write_text("")
    (tmp_path / "deployments.yaml").write_text("""deployments:
- {id: strategy_example, strategy: strategy_example, account: STRATEGY_EXAMPLE, mode: paper, status: closed,
   start: '2026-01-05T00:00:00+00:00', end: '2026-06-01T00:00:00+00:00', folder: .}
- {id: example-b, strategy: strategy_example, account: SECOND, mode: paper, status: paused, capital: 500000,
   start: '2026-06-02T00:00:00+00:00'}
- {id: example-c, strategy: strategy_example, account: THIRD, mode: paper, status: created}
""")
    s, = deployed_strategies(tmp_path)
    assert (s.name, s.owner, s.paper["account"], s.paper["capital"]) == ("strategy_example", "example-b", "SECOND",
                                                                         500000)
    assert not deploy_config.trades(s)
    assert {x["name"] for x in rebalance_schedules(s)} >= {"oxs-rebalance-example-b-0830"}

def test_historical_deployment_keeps_the_schedule_names():
    """
    The deployment made before the registry existed has the strategy's name as id, so the schedules keep
    their names (oxs-rebalance-strategy_example-HHMM) and nothing is re-created.
    """

    s, = [x for x in deployed_strategies() if x.name == "strategy_example"]
    assert s.owner == "strategy_example" and deploy_config.trades(s)
    assert all(x["name"].startswith("oxs-rebalance-strategy_example-") for x in rebalance_schedules(s))

def test_one_schedule_per_rebalance_time(strategies):
    """
    Each time gets its own named schedule with the cron of oxs.execution.
    """

    schedules = rebalance_schedules(strategies[0])
    assert [s["name"] for s in schedules] == ["oxs-rebalance-demo-0900", "oxs-rebalance-demo-1445"]
    assert [s["expression"] for s in schedules] == ["cron(0 9 ? * MON-FRI *)", "cron(45 14 ? * MON-FRI *)"]
    assert {s["timezone"] for s in schedules} == {"America/Chicago"}

def test_gateway_windows_join_close_runs():
    """
    Runs closer than an hour share one window; none gives none; a window past midnight fails (AD-55).
    """

    from datetime import time

    from deploy_config import gateway_windows

    assert gateway_windows([]) == []
    assert gateway_windows([time(14, 45), time(14, 45)]) == [(time(14, 30), time(15, 35))]
    assert gateway_windows([time(13, 30), time(14, 45)]) == [(time(13, 15), time(15, 35))]
    assert len(gateway_windows([time(12, 0), time(14, 45)])) == 2
    with pytest.raises(ValueError, match="crosses midnight"):
        gateway_windows([time(23, 30)])
