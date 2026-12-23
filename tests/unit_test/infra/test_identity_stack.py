"""
test_identity_stack.py - Unit tests of infra/identity_stack.py: roles, the IBKR secret and the SSM settings of I3.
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

def test_secret_is_kept_and_its_value_is_not_in_git(identity, resources):
    """
    The secret survives the stack and starts from a generated placeholder.
    """

    secret, = resources(identity, "AWS::SecretsManager::Secret").values()
    assert secret["DeletionPolicy"] == "Retain"
    assert secret["Properties"]["Name"] == "oxs/ibkr/credentials"
    assert "SecretString" not in secret["Properties"]

def test_task_role_reaches_only_the_bucket(identity, resources):
    """
    The oxs task role has S3 actions on the one bucket and nothing else (AD-10).
    """

    roles = {r["Properties"]["RoleName"]: k for k, r in resources(identity, "AWS::IAM::Role").items()}
    assert set(roles) == {"oxs-task-execution", "oxs", "ib-gateway"}
    policies = {p["Properties"]["Roles"][0]["Ref"]: p["Properties"]["PolicyDocument"]["Statement"]
                for p in resources(identity, "AWS::IAM::Policy").values()}
    assert roles["ib-gateway"] not in policies
    actions = {a for s in policies[roles["oxs"]] for a in s["Action"]}
    assert all(a.startswith("s3:") for a in actions) and "s3:DeleteObject*" in actions
    assert "oxs-test-bucket" in json.dumps(policies[roles["oxs"]])

def test_execution_role_reads_the_settings(identity, resources):
    """
    The execution role reads /oxs/ibkr/* and the secret, to inject them (AD-9).
    """

    text = json.dumps(list(resources(identity, "AWS::IAM::Policy").values()))
    assert "ssm:GetParameters" in text and "parameter/oxs/ibkr/*" in text and "secretsmanager:GetSecretValue" in text
