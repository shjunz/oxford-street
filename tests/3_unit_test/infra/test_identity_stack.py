"""
test_identity_stack.py - Unit tests of infra/identity_stack.py: the roles and the groups of people of I4.
"""

# %%
# Imports
import json

import pytest

# %%
# Identity

def _role_policies(identity, resources):
    """
    Policy statements per role name; a role without a policy is left out.
    """

    names = {k: r["Properties"]["RoleName"] for k, r in resources(identity, "AWS::IAM::Role").items()}
    return {names[p["Properties"]["Roles"][0]["Ref"]]: p["Properties"]["PolicyDocument"]["Statement"]
            for p in resources(identity, "AWS::IAM::Policy").values() if "Roles" in p["Properties"]}

def _group_policies(identity, resources):
    """
    Policy statements per IAM group name.
    """

    names = {k: g["Properties"]["GroupName"] for k, g in resources(identity, "AWS::IAM::Group").items()}
    return {names[p["Properties"]["Groups"][0]["Ref"]]: p["Properties"]["PolicyDocument"]["Statement"]
            for p in resources(identity, "AWS::IAM::Policy").values() if "Groups" in p["Properties"]}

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

    statements = [s for s in _role_policies(identity, resources)[name] if "s3:PutObject" in s["Action"]]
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

    statements = _role_policies(identity, resources)["oxs-research"]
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

    text = json.dumps(_role_policies(identity, resources)["oxs-task-execution"])
    assert "ssm:GetParameters" in text and "parameter/oxs/ibkr/*" in text and "secretsmanager" not in text

# %%
# People

def test_founders_have_only_read_policies(identity, resources):
    """
    oxs-founder gets the AWS read-only policy, `aws login` and its own password, and no other managed policy (AD-70).
    """

    groups = {g["Properties"]["GroupName"]: g["Properties"] for g in resources(identity, "AWS::IAM::Group").values()}
    assert set(groups) == {"oxs-founder", "oxs-hypothesis-reviewer"}
    text = [json.dumps(arn) for arn in groups["oxs-founder"]["ManagedPolicyArns"]]
    names = {"ReadOnlyAccess", "SignInLocalDevelopmentAccess", "IAMUserChangePassword"}
    assert len(text) == len(names) and all(any(f":iam::aws:policy/{n}" in t for t in text) for n in names)
    assert "ManagedPolicyArns" not in groups["oxs-hypothesis-reviewer"]

def test_founders_cannot_read_parameter_values(identity, resources):
    """
    The only statement of oxs-founder denies every read of a parameter value, IBKR logins included (AD-70).
    """

    assert _group_policies(identity, resources)["oxs-founder"] == [
        {"Effect": "Deny", "Action": "ssm:GetParameter*", "Resource": "*"}]

def test_reviewer_only_adds_hypothesis_decisions(identity, resources):
    """
    oxs-hypothesis-reviewer may put objects under research/hypothesis_review/ and nothing else, so no delete (AD-70).
    """

    statement, = _group_policies(identity, resources)["oxs-hypothesis-reviewer"]
    assert statement["Effect"] == "Allow" and statement["Action"] == "s3:PutObject"
    assert json.dumps(statement["Resource"]).endswith('oxs-test-bucket/research/hypothesis_review/*"]]}')

def test_users_are_not_created_by_cdk(identity, resources):
    """
    No IAM user, password or access key is in the template; they are made by hand in the console (AD-70).
    """

    assert not resources(identity, "AWS::IAM::User") and not resources(identity, "AWS::IAM::AccessKey")
