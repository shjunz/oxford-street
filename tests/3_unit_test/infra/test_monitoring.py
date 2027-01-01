"""
test_monitoring.py - Unit tests of infra/monitoring.py: the rules, stop event log, alarms, metric filters, topics and stop Lambdas of I6.
"""

# %%
# Imports
import json

import pytest

from alert_messages import ALARM_DESCRIPTIONS, TASKS
from oxs.runtime.task import PROVIDER_METRICS, RESEARCH_METRICS, STRATEGY_METRICS

# %%
# Monitoring

def test_one_rule_per_task(ops, resources):
    """
    oxs tasks alert on an exit code other than 0 or no start (AD-36); the gateway on any stop (AD-46).
    """

    rules = {r["Properties"]["Name"]: r["Properties"] for r in resources(ops, "AWS::Events::Rule").values()}
    assert set(rules) == {f"oxs-{t}-stopped" for t in TASKS} | {"oxs-task-stopped"}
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

def test_every_described_alarm_exists(ops, resources):
    """
    The stack has one alarm per entry of ALARM_DESCRIPTIONS and the drawdown alarm of demo.
    """

    alarms = {a["Properties"]["AlarmName"] for a in resources(ops, "AWS::CloudWatch::Alarm").values()}
    assert alarms == set(ALARM_DESCRIPTIONS) | {"oxs-drawdown-demo"}

@pytest.mark.parametrize("name", ALARM_DESCRIPTIONS)
def test_alarms_skip_weekends(ops, resources, name):
    """
    Each alarm counts successful last log lines per hour; weekend hours (UTC) count as success.
    """

    alarm, = [a["Properties"] for a in resources(ops, "AWS::CloudWatch::Alarm").values()
              if a["Properties"]["AlarmName"] == name]
    expression, metric = sorted(alarm["Metrics"], key=lambda m: "Expression" not in m)
    assert expression["Expression"] == "IF(DAY(m) >= 6, 1, FILL(m, 0))"
    assert metric["MetricStat"]["Period"] == 3600
    assert alarm["EvaluationPeriods"] == alarm["DatapointsToAlarm"] == 24

def test_success_filters_need_exit_code_0(ops, resources):
    """
    The alarms only count last log lines with exit_code=0.
    """

    patterns = [f["Properties"]["FilterPattern"] for f in resources(ops, "AWS::Logs::MetricFilter").values()
                if "task finished:" in f["Properties"]["FilterPattern"]]
    assert len(patterns) == 2 and all("exit_code=0" in p for p in patterns)
    # The data update alarm counts IBKR runs only, so a Fed news run cannot hide a missing price update
    assert sum("oxs.etl.workflow.workflow_md" in p for p in patterns) == 1

def test_no_alarm_while_nothing_is_scheduled(synth, make_env, resources):
    """
    With the schedules off there is no run to miss, so no alarm.
    """

    ops = synth(make_env(schedules_enabled=False), live_strategies=[])["ops"]
    assert not resources(ops, "AWS::CloudWatch::Alarm")

def test_drawdown_alarm_default_threshold(synth, make_env, strategies, resources):
    """
    A deployment whose strategy has no drawdown rule is alarmed at 10%.
    """

    ops = synth(make_env(), live_strategies=[strategies[1]])["ops"]
    alarm, = [a["Properties"] for a in resources(ops, "AWS::CloudWatch::Alarm").values()
              if a["Properties"]["AlarmName"] == "oxs-drawdown-other"]
    assert alarm["Threshold"] == 0.1

@pytest.mark.parametrize("metrics, log_group, dimension", [
    (STRATEGY_METRICS, "/ecs/oxs-live", "Deployment"), (PROVIDER_METRICS, "/ecs/oxs-data-update", "Provider"),
    (RESEARCH_METRICS, "/ecs/oxs-research", "Research")], ids=["strategy", "provider", "research"])
def test_metric_filters(ops, resources, metrics, log_group, dimension):
    """
    One filter per strategy, provider and LLM metric on the log group of its task: the value and the one
    dimension come from the line (AD-54, AD-60, AD-61, AD-62); run and account ids stay in the logs.
    """

    filters = {f["Properties"]["MetricTransformations"][0]["MetricName"]: f["Properties"]
               for f in resources(ops, "AWS::Logs::MetricFilter").values()}
    found = {name: (filters[name]["LogGroupName"], filters[name]["FilterPattern"],
                    [(t["MetricValue"], t["Dimensions"]) for t in filters[name]["MetricTransformations"]])
             for name in metrics}
    dimensions = [{"Key": dimension, "Value": f"$.{dimension.lower()}"}]
    assert found == {name: (log_group, f'{{ $.oxs_metric = "{name}" }}', [("$.value", dimensions)]) for name in metrics}

def test_cost_stop_lambdas(ops, resources):
    """
    Two Lambdas with the same inline code under the 4 KB limit: oxs-cost-stop stops both groups and the gateway,
    oxs-research-stop only the research group; each role may change only its own groups.
    """

    functions = {f["Properties"]["FunctionName"]: f["Properties"]
                 for f in resources(ops, "AWS::Lambda::Function").values()}
    assert set(functions) == {"oxs-cost-stop", "oxs-research-stop"}
    assert all(len(p["Code"]["ZipFile"]) <= 4096 for p in functions.values())
    variables = {name: p["Environment"]["Variables"] for name, p in functions.items()}
    assert all("{schedules}" in v["MESSAGE"] for v in variables.values())
    assert variables["oxs-cost-stop"]["SCHEDULE_GROUPS"] == "oxs-live-sg,oxs-research-sg"
    assert variables["oxs-cost-stop"]["STOP_GATEWAY"] == "true"
    assert variables["oxs-research-stop"]["SCHEDULE_GROUPS"] == "oxs-research-sg"
    assert variables["oxs-research-stop"]["STOP_GATEWAY"] == "false"

    policies = {json.dumps(p["Properties"]["Roles"]): json.dumps(p["Properties"]["PolicyDocument"])
                for p in resources(ops, "AWS::IAM::Policy").values()}
    roles = {r["Properties"]["RoleName"]: k for k, r in resources(ops, "AWS::IAM::Role").items()
             if "RoleName" in r["Properties"]}
    cost = policies[json.dumps([{"Ref": roles["oxs-cost-stop"]}])]
    research = policies[json.dumps([{"Ref": roles["oxs-research-stop"]}])]
    assert "schedule/oxs-live-sg/*" in cost and "schedule/oxs-research-sg/*" in cost
    assert "ecs:UpdateService" in cost and "service/oxs/ib-gateway" in cost
    assert "schedule/oxs-research-sg/*" in research
    assert "oxs-live-sg" not in research and "ecs:UpdateService" not in research

def test_email_subscription_only_when_given(synth, make_env, resources):
    """
    alert_email empty: the topic has no e-mail subscriber; the two stop topics each have their Lambda.
    """

    ops = synth(make_env(alert_email=""))["ops"]
    assert [s["Properties"]["Protocol"] for s in resources(ops, "AWS::SNS::Subscription").values()] == ["lambda"] * 2

def test_stop_events_are_logged(ops, resources):
    """
    One rule sends every stop of the cluster, whole, to one log group under /aws/events/, kept 30 days
    (AD-14, AD-40, AD-60); the alert rules only e-mail, so no stop is logged twice.
    """

    group, = [g["Properties"] for g in resources(ops, "AWS::Logs::LogGroup").values()
              if g["Properties"]["LogGroupName"] == "/aws/events/oxs-task-stopped"]
    assert group["RetentionInDays"] == 30
    rules = {r["Properties"]["Name"]: r["Properties"] for r in resources(ops, "AWS::Events::Rule").values()}
    log = rules.pop("oxs-task-stopped")
    target, = log["Targets"]
    assert "log-group:/aws/events/oxs-task-stopped" in json.dumps(target["Arn"])
    assert set(log["EventPattern"]["detail"]) == {"clusterArn", "lastStatus"}
    assert rules and all(len(rule["Targets"]) == 1 for rule in rules.values())
    assert all("InputTransformer" in rule["Targets"][0] for rule in rules.values())
    policy, = resources(ops, "AWS::Logs::ResourcePolicy").values()
    assert "events.amazonaws.com" in json.dumps(policy["Properties"]["PolicyDocument"])
    assert not [k for k, r in ops["Resources"].items() if r["Type"].startswith("Custom::")]
