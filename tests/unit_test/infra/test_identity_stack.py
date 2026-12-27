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

def test_task_role_reaches_only_the_bucket(identity, resources):
    """
    The oxs task role has S3 actions on the one bucket and nothing else (AD-10).
    """

    roles = {r["Properties"]["RoleName"]: k for k, r in resources(identity, "AWS::IAM::Role").items()}
    assert set(roles) == {"oxs-task-execution", "oxs", "ib-gateway", "oxs-research"}
    policies = {p["Properties"]["Roles"][0]["Ref"]: p["Properties"]["PolicyDocument"]["Statement"]
                for p in resources(identity, "AWS::IAM::Policy").values()}
    assert roles["ib-gateway"] not in policies
    actions = {a for s in policies[roles["oxs"]] for a in s["Action"]}
    assert all(a.startswith("s3:") for a in actions) and "s3:DeleteObject*" in actions
    assert "oxs-test-bucket" in json.dumps(policies[roles["oxs"]])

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

def test_execution_role_reads_the_settings(identity, resources):
    """
    The execution role reads /oxs/ibkr/*, logins included, to inject them (AD-9).
    """

    text = json.dumps(list(resources(identity, "AWS::IAM::Policy").values()))
    assert "ssm:GetParameters" in text and "parameter/oxs/ibkr/*" in text and "secretsmanager" not in text
