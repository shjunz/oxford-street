"""
test_identity_stack.py - Unit tests of infra/identity_stack.py: roles and the SSM settings of I3.
"""

# %%
# Imports
import json

import pytest

# %%
# Identity

# Template of the identity stack
@pytest.fixture
def identity(synth, make_env):
    """
    The synthesized oxs-identity template.
    """

    return synth(make_env())["identity"]

def test_connection_settings_but_not_the_account_id(identity, resources):
    """
    HOST, PORT and CLIENT_ID per account; ACCOUNT_ID is put in by hand and not in the template.
    """

    params = {p["Properties"]["Name"]: p["Properties"]["Value"]
              for p in resources(identity, "AWS::SSM::Parameter").values()}
    assert params == {
        "/oxs/ibkr/IBKR_DEMO_HOST": "ib-gateway.oxs.local", "/oxs/ibkr/IBKR_DEMO_PORT": "4004",
        "/oxs/ibkr/IBKR_DEMO_CLIENT_ID": "10",
        "/oxs/ibkr/IBKR_OTHER_HOST": "ib-gateway.oxs.local", "/oxs/ibkr/IBKR_OTHER_PORT": "4004",
        "/oxs/ibkr/IBKR_OTHER_CLIENT_ID": "20",
    }

def test_logins_are_not_in_the_template(identity, resources):
    """
    The IBKR logins are SecureString parameters put in by hand: no secret, no TWS_* parameter (AD-9).
    """

    assert resources(identity, "AWS::SecretsManager::Secret") == {}
    names = [p["Properties"]["Name"] for p in resources(identity, "AWS::SSM::Parameter").values()]
    assert not [n for n in names if "TWS_" in n]

def _role_policies(identity, resources):
    """
    Policy statements per role name; a role without a policy is left out.
    """

    names = {k: r["Properties"]["RoleName"] for k, r in resources(identity, "AWS::IAM::Role").items()}
    return {names[p["Properties"]["Roles"][0]["Ref"]]: p["Properties"]["PolicyDocument"]["Statement"]
            for p in resources(identity, "AWS::IAM::Policy").values()}

def test_gateway_role_has_no_policy(identity, resources):
    """
    The stack has five roles, and the one of ib-gateway may do nothing (AD-10).
    """

    roles = {r["Properties"]["RoleName"] for r in resources(identity, "AWS::IAM::Role").values()}
    assert roles == {"oxs-task-execution", "oxs", "oxs-data-update", "ib-gateway", "oxs-research"}
    assert "ib-gateway" not in _role_policies(identity, resources)

@pytest.mark.parametrize("name", ["oxs", "oxs-data-update"])
def test_task_roles_reach_only_the_bucket(identity, resources, name):
    """
    The oxs and oxs-data-update task roles have S3 actions on the one bucket and nothing else (AD-10).
    """

    statements = _role_policies(identity, resources)[name]
    actions = {a for s in statements for a in s["Action"]}
    assert all(a.startswith("s3:") for a in actions) and "s3:DeleteObject*" in actions
    assert "oxs-test-bucket" in json.dumps(statements)

def _writes(identity, resources, name):
    """
    S3 object prefixes the role may write.
    """

    roles = {r["Properties"]["RoleName"]: k for k, r in resources(identity, "AWS::IAM::Role").items()}
    statements = [s for p in resources(identity, "AWS::IAM::Policy").values()
                  if p["Properties"]["Roles"][0]["Ref"] == roles[name]
                  for s in p["Properties"]["PolicyDocument"]["Statement"] if "s3:PutObject" in s["Action"]]
    return json.dumps(statements)

def test_live_role_writes_its_prefixes_only(identity, resources):
    """
    oxs (oxs-live) writes providers/, gold/, strategy/, accounts/, never feature/ or research/ (AD-10).
    """

    text = _writes(identity, resources, "oxs")
    assert all(f"/{p}/*" in text for p in ("providers", "gold", "strategy", "accounts"))
    assert "/feature/" not in text and "/research/" not in text

def test_data_role_never_writes_strategy_or_accounts(identity, resources):
    """
    oxs-data-update writes providers/, gold/, feature/, research/news/, never strategy/ or accounts/ (AD-10).
    """

    text = _writes(identity, resources, "oxs-data-update")
    assert all(f"/{p}/*" in text for p in ("providers", "gold", "feature", "research/news"))
    assert "/strategy/" not in text and "/accounts/" not in text

def test_research_role_reaches_three_prefixes_and_one_model(identity, resources):
    """
    oxs-research reads providers/fed/ and gold/, reads and writes research/ and calls only the model of
    the hypothesis config; no strategy/, accounts/ or SSM (AD-61, AD-63).
    """

    roles = {r["Properties"]["RoleName"]: k for k, r in resources(identity, "AWS::IAM::Role").items()}
    statements = [s for p in resources(identity, "AWS::IAM::Policy").values()
                  if p["Properties"]["Roles"][0]["Ref"] == roles["oxs-research"]
                  for s in p["Properties"]["PolicyDocument"]["Statement"]]
    text = json.dumps(statements)
    assert "/providers/fed/*" in text and "/gold/*" in text and "/research/*" in text
    assert "strategy/" not in text and "accounts/" not in text and "ssm:" not in text
    writes = [s for s in statements if "s3:PutObject" in s["Action"]]
    assert writes and all("/research/*" in json.dumps(s["Resource"]) and "providers" not in json.dumps(s["Resource"])
                          and "gold" not in json.dumps(s["Resource"])
                          for s in writes)
    bedrock, = [s for s in statements if s["Action"] == "bedrock:InvokeModel"]
    assert "foundation-model/amazon.nova-micro-v1:0" in json.dumps(bedrock["Resource"])
    assert ":bedrock:eu-west-2::" in json.dumps(bedrock["Resource"])
    # Spans: only into the log group of the trace (AD-67)
    logs, = [s for s in statements if "logs:PutLogEvents" in s["Action"]]
    assert sorted(logs["Action"]) == ["logs:CreateLogStream", "logs:PutLogEvents"]
    assert all("log-group:/aws/bedrock-agentcore/runtimes/oxs-research" in json.dumps(r) for r in logs["Resource"])
    assert [s["Action"] for s in statements if s["Resource"] == "*"] == ["xray:PutTraceSegments"]

def test_execution_role_reads_the_settings(identity, resources):
    """
    The execution role reads /oxs/ibkr/*, logins included, to inject them (AD-9).
    """

    text = json.dumps(list(resources(identity, "AWS::IAM::Policy").values()))
    assert "ssm:GetParameters" in text and "parameter/oxs/ibkr/*" in text and "secretsmanager" not in text
