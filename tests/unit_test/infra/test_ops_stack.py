"""
test_ops_stack.py - Unit tests of infra/ops_stack.py: the rules, stop event log, alarms, dashboard, budget and Lambda of I5.
"""

# %%
# Imports
import json

import pytest

from alert_messages import ALARM_DESCRIPTIONS, TASKS
from oxs.runtime.task import STRATEGY_METRICS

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
    target, _ = rule["Properties"]["Targets"]
    transformer = target["InputTransformer"]
    assert "$.detail.containers[0].exitCode" in transformer["InputPathsMap"].values()
    assert "[oxs] oxs-live" in transformer["InputTemplate"]

def test_alarms_skip_weekends(ops, resources):
    """
    Each alarm counts successful last log lines per hour; weekend hours (UTC) count as success.
    """

    alarms = {a["Properties"]["AlarmName"]: a["Properties"] for a in resources(ops, "AWS::CloudWatch::Alarm").values()}
    assert set(alarms) == set(ALARM_DESCRIPTIONS) | {"oxs-drawdown-demo"}
    for name, alarm in alarms.items():
        if name not in ALARM_DESCRIPTIONS:
            continue
        expression, metric = sorted(alarm["Metrics"], key=lambda m: "Expression" not in m)
        assert expression["Expression"] == "IF(DAY(m) >= 6, 1, FILL(m, 0))"
        assert metric["MetricStat"]["Period"] == 3600
        assert alarm["EvaluationPeriods"] == alarm["DatapointsToAlarm"] == 24
    patterns = [f["Properties"]["FilterPattern"] for f in resources(ops, "AWS::Logs::MetricFilter").values()
                if "task finished:" in f["Properties"]["FilterPattern"]]
    assert len(patterns) == 2 and all("exit_code=0" in p for p in patterns)

def test_no_alarm_while_nothing_is_scheduled(synth, make_env, resources):
    """
    With the schedules off there is no run to miss, so no alarm.
    """

    ops = synth(make_env(schedules_enabled=False), live_strategies=[])["ops"]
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

def test_stop_events_are_logged(ops, resources):
    """
    Every rule also sends the whole event to one log group under /aws/events/, kept 30 days (AD-14, AD-40).
    """

    group, = [g["Properties"] for g in resources(ops, "AWS::Logs::LogGroup").values()
              if g["Properties"]["LogGroupName"] == "/aws/events/oxs-task-stopped"]
    assert group["RetentionInDays"] == 30
    for rule in resources(ops, "AWS::Events::Rule").values():
        sns_target, log_target = rule["Properties"]["Targets"]
        assert "InputTransformer" in sns_target and "InputTransformer" not in log_target
        assert "log-group:/aws/events/oxs-task-stopped" in json.dumps(log_target["Arn"])
    policy, = resources(ops, "AWS::Logs::ResourcePolicy").values()
    assert "events.amazonaws.com" in json.dumps(policy["Properties"]["PolicyDocument"])
    assert not [k for k, r in ops["Resources"].items() if r["Type"].startswith("Custom::")]

def test_dashboard_shows_alarms_gateway_and_logs(ops, resources):
    """
    Dashboard oxs: the alarms, ib-gateway CPU and memory, the stop events and the error lines (AD-40).
    """

    board, = [b for b in resources(ops, "AWS::CloudWatch::Dashboard").values()
              if b["Properties"]["DashboardName"] == "oxs-infra"]
    assert board["Properties"]["DashboardName"] == "oxs-infra"
    body = json.dumps(board["Properties"]["DashboardBody"])
    assert '\\"type\\":\\"alarm\\"' in body and "DataUpdateSucceeded" in body and "RebalanceSucceeded" in body
    assert "MemoryUtilization" in body and "ib-gateway" in body
    assert "/aws/events/oxs-task-stopped" in body
    assert all(f"/ecs/{task}" in body for task in TASKS) and "/aws/lambda/oxs-cost-stop" in body

def test_dashboard_without_alarms(synth, make_env, resources):
    """
    With nothing scheduled the dashboard still shows the gateway and the logs.
    """

    ops = synth(make_env(schedules_enabled=False), live_strategies=[])["ops"]
    board, = [b for b in resources(ops, "AWS::CloudWatch::Dashboard").values()
              if b["Properties"]["DashboardName"] == "oxs-infra"]
    body = json.dumps(board["Properties"]["DashboardBody"])
    assert "Succeeded" not in body and "MemoryUtilization" in body

def test_strategy_metric_filters(ops, resources):
    """
    One filter per strategy metric on /ecs/oxs-live: the value and the Strategy dimension come from the line (AD-54).
    """

    filters = {f["Properties"]["MetricTransformations"][0]["MetricName"]: f["Properties"]
               for f in resources(ops, "AWS::Logs::MetricFilter").values()}
    for name in STRATEGY_METRICS:
        f = filters[name]
        assert f["LogGroupName"] == "/ecs/oxs-live" and f["FilterPattern"] == f'{{ $.oxs_metric = "{name}" }}'
        transform, = f["MetricTransformations"]
        assert transform["MetricValue"] == "$.value" and transform["Dimensions"] == [
            {"Key": "Strategy", "Value": "$.strategy"}]

def test_drawdown_alarm_per_live_strategy(ops, resources):
    """
    Only enabled strategies get an alarm, at config.yaml drawdown.threshold, and a row on oxs-strategies.
    """

    alarms = {a["Properties"]["AlarmName"]: a["Properties"] for a in resources(ops, "AWS::CloudWatch::Alarm").values()}
    demo = alarms["oxs-drawdown-demo"]
    assert "oxs-drawdown-other" not in alarms
    assert demo["Threshold"] == 0.08 and demo["ComparisonOperator"] == "GreaterThanOrEqualToThreshold"
    assert demo["Dimensions"] == [{"Name": "Strategy", "Value": "demo"}] and demo["Period"] == 86400
    assert demo["TreatMissingData"] == "notBreaching" and "demo" in demo["AlarmDescription"]
    boards = {b["Properties"]["DashboardName"]: json.dumps(b["Properties"]["DashboardBody"], ensure_ascii=False)
              for b in resources(ops, "AWS::CloudWatch::Dashboard").values()}
    assert "CumulativeReturn" in boards["oxs-strategies"] and "other" not in boards["oxs-strategies"]

def test_drawdown_alarm_default_threshold(synth, make_env, strategies, resources):
    """
    A strategy without a drawdown rule is alarmed at 10%.
    """

    ops = synth(make_env(), live_strategies=[strategies[1]])["ops"]
    alarm, = [a["Properties"] for a in resources(ops, "AWS::CloudWatch::Alarm").values()
              if a["Properties"]["AlarmName"] == "oxs-drawdown-other"]
    assert alarm["Threshold"] == 0.1

def test_strategy_dashboard_without_live_strategies(synth, make_env, resources):
    """
    Nothing scheduled: oxs-strategies says so, with no metric filter or drawdown alarm.
    """

    ops = synth(make_env(schedules_enabled=False), live_strategies=[])["ops"]
    boards = {b["Properties"]["DashboardName"]: json.dumps(b["Properties"]["DashboardBody"], ensure_ascii=False)
              for b in resources(ops, "AWS::CloudWatch::Dashboard").values()}
    assert "没有上线的策略" in boards["oxs-strategies"]
    assert not resources(ops, "AWS::Logs::MetricFilter") and not resources(ops, "AWS::CloudWatch::Alarm")
