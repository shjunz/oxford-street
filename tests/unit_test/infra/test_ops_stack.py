"""
test_ops_stack.py - Unit tests of infra/ops_stack.py: the rules, alarms, budget and Lambda of I5.
"""

# %%
# Imports
import json

import pytest

from alert_messages import ALARM_DESCRIPTIONS, TASKS

# %%
# Ops

# Template of the ops stack
@pytest.fixture
def ops(synth, make_env):
    """
    The synthesized oxs-ops template.
    """

    return synth(make_env())["ops"]

def test_one_rule_per_task(ops, resources):
    """
    oxs tasks alert on an exit code other than 0 or no start (AD-36); the gateway on any stop (AD-46).
    """

    rules = {r["Properties"]["Name"]: r["Properties"] for r in resources(ops, "AWS::Events::Rule").values()}
    assert set(rules) == {f"oxs-{t}-stopped" for t in TASKS}
    live = rules["oxs-oxs-live-stopped"]["EventPattern"]["detail"]
    assert live["group"] == ["family:oxs-live"] and live["lastStatus"] == ["STOPPED"]
    assert {"containers": {"exitCode": [{"anything-but": 0}]}} in live["$or"]
    assert "$or" not in rules["oxs-ib-gateway-stopped"]["EventPattern"]["detail"]

def test_rule_mail_is_the_readable_text(ops, resources):
    """
    The SNS target gets the text of alert_messages, with the event fields filled in (AD-48).
    """

    rule = next(r for r in resources(ops, "AWS::Events::Rule").values()
                if r["Properties"]["Name"] == "oxs-oxs-live-stopped")
    target, = rule["Properties"]["Targets"]
    transformer = target["InputTransformer"]
    assert "$.detail.containers[0].exitCode" in transformer["InputPathsMap"].values()
    assert "[oxs] oxs-live" in transformer["InputTemplate"]

def test_alarms_skip_weekends(ops, resources):
    """
    Each alarm counts successful last log lines per hour; weekend hours (UTC) count as success.
    """

    alarms = {a["Properties"]["AlarmName"]: a["Properties"] for a in resources(ops, "AWS::CloudWatch::Alarm").values()}
    assert set(alarms) == set(ALARM_DESCRIPTIONS)
    for alarm in alarms.values():
        expression, metric = sorted(alarm["Metrics"], key=lambda m: "Expression" not in m)
        assert expression["Expression"] == "IF(DAY(m) >= 6, 1, FILL(m, 0))"
        assert metric["MetricStat"]["Period"] == 3600
        assert alarm["EvaluationPeriods"] == alarm["DatapointsToAlarm"] == 24
    patterns = [f["Properties"]["FilterPattern"] for f in resources(ops, "AWS::Logs::MetricFilter").values()]
    assert len(patterns) == 2 and all("exit_code=0" in p and "task finished:" in p for p in patterns)

def test_no_alarm_while_nothing_is_scheduled(synth, make_env, resources):
    """
    With the schedules off there is no run to miss, so no alarm.
    """

    ops = synth(make_env(schedules_enabled=False), rebalance_scheduled=False)["ops"]
    assert not resources(ops, "AWS::CloudWatch::Alarm")

def test_budget_lines(ops, resources):
    """
    $1 forecast and $2 actual to oxs-alerts, $3 actual to oxs-cost-stop (AD-22, AD-47).
    """

    topics = {t["Properties"]["TopicName"]: k for k, t in resources(ops, "AWS::SNS::Topic").items()}
    budget, = resources(ops, "AWS::Budgets::Budget").values()
    lines = {(n["Notification"]["NotificationType"], n["Notification"]["Threshold"]): n["Subscribers"][0]["Address"]
             for n in budget["Properties"]["NotificationsWithSubscribers"]}
    assert lines == {("FORECASTED", 1): {"Ref": topics["oxs-alerts"]}, ("ACTUAL", 2): {"Ref": topics["oxs-alerts"]},
                     ("ACTUAL", 3): {"Ref": topics["oxs-cost-stop"]}}

def test_cost_stop_lambda(ops, resources):
    """
    Inline code under the 4 KB limit, the mail text, and only the permissions it needs.
    """

    function, = resources(ops, "AWS::Lambda::Function").values()
    p = function["Properties"]
    assert p["FunctionName"] == "oxs-cost-stop" and len(p["Code"]["ZipFile"]) <= 4096
    assert "{schedules}" in p["Environment"]["Variables"]["MESSAGE"]
    policy = json.dumps(list(resources(ops, "AWS::IAM::Policy").values()))
    assert "scheduler:UpdateSchedule" in policy and "ecs:UpdateService" in policy and "service/oxs/ib-gateway" in policy

def test_email_subscription_only_when_given(synth, make_env, resources):
    """
    alert_email empty: the topic has no e-mail subscriber.
    """

    ops = synth(make_env(alert_email=""))["ops"]
    assert [s["Properties"]["Protocol"] for s in resources(ops, "AWS::SNS::Subscription").values()] == ["lambda"]
