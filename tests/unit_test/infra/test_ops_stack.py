"""
test_ops_stack.py - Unit tests of infra/ops_stack.py and infra/dashboards.py: the rules, stop event log, alarms, the two dashboards, budget and Lambda of I5.
"""

# %%
# Imports
import json
import re

import pytest

from alert_messages import ALARM_DESCRIPTIONS, DASHBOARD, STRATEGY_DASHBOARD, TASKS
from oxs.runtime.task import PROVIDER_METRICS, RESEARCH_METRICS, STRATEGY_METRICS

# %%
# Ops

# Template of the ops stack
@pytest.fixture
def ops(synth, make_env):
    """
    The synthesized oxs-ops template.
    """

    return synth(make_env())["ops"]

# Section titles of each dashboard (AD-60)
SECTIONS = {
    "OXS-Infra": ["Overview", "Cost Control", "Runtime & Scheduling", "Research", "Strategy", "ETL", "Simulation",
                  "Live & IBKR Gateway", "Pre-trade Risk", "Execution", "Post-trade Risk",
                  "Storage, Network & Security", "Alerts & Incidents", "Engineering Metrics"],
    "OXS-Strategy": ["Overview", "Research", "Strategy", "ETL & Data Quality", "Simulation", "Live Portfolio",
                     "Pre-trade Risk", "Execution", "Post-trade Risk & Attribution", "IBKR Reconciliation",
                     "Rebalance & Deployment History"],
}

# Dashboard bodies by name, parsed; references to other resources become "REF"
def _bodies(ops, resources):
    bodies = {}
    for b in resources(ops, "AWS::CloudWatch::Dashboard").values():
        body = b["Properties"]["DashboardBody"]
        parts = body["Fn::Join"][1] if isinstance(body, dict) else [body]
        bodies[b["Properties"]["DashboardName"]] = json.loads("".join(x if isinstance(x, str) else "REF" for x in parts))
    return bodies

# Dashboard bodies by name, as JSON text
def _boards(ops, resources):
    return {name: json.dumps(body, ensure_ascii=False) for name, body in _bodies(ops, resources).items()}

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
    # The data update alarm counts IBKR runs only, so a Fed news run cannot hide a missing price update
    assert sum("oxs.etl.provider.ibkr.pipeline" in p for p in patterns) == 1

def test_no_alarm_while_nothing_is_scheduled(synth, make_env, resources):
    """
    With the schedules off there is no run to miss, so no alarm.
    """

    ops = synth(make_env(schedules_enabled=False), live_strategies=[])["ops"]
    assert not resources(ops, "AWS::CloudWatch::Alarm")

def test_budget_lines(ops, resources):
    """
    oxs-live-budget without Amazon Bedrock: $10 forecast and $7 actual to oxs-alerts, $10 actual to oxs-cost-stop
    (AD-22, AD-47); oxs-research-budget with Amazon Bedrock only: $2 actual to oxs-alerts, $3 actual to
    oxs-research-stop (AD-65); both count usage before credits and refunds (AD-66).
    """

    topics = {t["Properties"]["TopicName"]: k for k, t in resources(ops, "AWS::SNS::Topic").items()}
    budgets = {b["Properties"]["Budget"]["BudgetName"]: b["Properties"]
               for b in resources(ops, "AWS::Budgets::Budget").values()}
    assert set(budgets) == {"oxs-live-budget", "oxs-research-budget"}

    def lines(name):
        return {(n["Notification"]["NotificationType"], n["Notification"]["Threshold"]): n["Subscribers"][0]["Address"]
                for n in budgets[name]["NotificationsWithSubscribers"]}

    assert lines("oxs-live-budget") == {("FORECASTED", 10): {"Ref": topics["oxs-alerts"]},
                                        ("ACTUAL", 7): {"Ref": topics["oxs-alerts"]},
                                        ("ACTUAL", 10): {"Ref": topics["oxs-cost-stop"]}}
    assert lines("oxs-research-budget") == {("ACTUAL", 2): {"Ref": topics["oxs-alerts"]},
                                            ("ACTUAL", 3): {"Ref": topics["oxs-research-stop"]}}
    bedrock = {"Dimensions": {"Key": "SERVICE", "Values": ["Amazon Bedrock"]}}
    usage = {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit", "Refund"]}}}
    assert budgets["oxs-live-budget"]["Budget"]["FilterExpression"] == {"And": [{"Not": bedrock}, usage]}
    assert budgets["oxs-research-budget"]["Budget"]["FilterExpression"] == {"And": [bedrock, usage]}
    assert budgets["oxs-live-budget"]["Budget"]["BudgetLimit"]["Amount"] == 10
    assert budgets["oxs-research-budget"]["Budget"]["BudgetLimit"]["Amount"] == 3
    for name in budgets:
        assert budgets[name]["Budget"]["Metrics"] == ["UnblendedCost"]
        assert "CostTypes" not in budgets[name]["Budget"]

def test_cost_stop_lambdas(ops, resources):
    """
    Two Lambdas with the same inline code under the 4 KB limit: oxs-cost-stop stops both groups and the gateway,
    oxs-research-stop only the research group; each role may change only its own groups.
    """

    functions = {f["Properties"]["FunctionName"]: f["Properties"]
                 for f in resources(ops, "AWS::Lambda::Function").values()}
    assert set(functions) == {"oxs-cost-stop", "oxs-research-stop"}
    for p in functions.values():
        assert len(p["Code"]["ZipFile"]) <= 4096 and "{schedules}" in p["Environment"]["Variables"]["MESSAGE"]
    variables = {name: p["Environment"]["Variables"] for name, p in functions.items()}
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
    for rule in rules.values():
        sns_target, = rule["Targets"]
        assert "InputTransformer" in sns_target
    policy, = resources(ops, "AWS::Logs::ResourcePolicy").values()
    assert "events.amazonaws.com" in json.dumps(policy["Properties"]["PolicyDocument"])
    assert not [k for k, r in ops["Resources"].items() if r["Type"].startswith("Custom::")]

def test_only_two_dashboards(ops, resources):
    """
    oxs-ops makes OXS-Infra and OXS-Strategy and no other dashboard (AD-60).
    """

    assert set(_boards(ops, resources)) == {DASHBOARD, STRATEGY_DASHBOARD} == {"OXS-Infra", "OXS-Strategy"}

@pytest.mark.parametrize("name, count", [("OXS-Infra", 14), ("OXS-Strategy", 11)])
def test_dashboard_sections_and_filters(ops, resources, name, count):
    """
    Each dashboard has its numbered sections in order, and the account, strategy, deployment and task
    filters as pattern variables whose tokens are in its queries.
    """

    body = _bodies(ops, resources)[name]
    titles = [w["properties"]["markdown"] for w in body["widgets"]
              if w["type"] == "text" and w["properties"]["markdown"].startswith("## ")]
    assert titles == [f"## {i:02d}. {s}" for i, s in enumerate(SECTIONS[name], 1)] and len(titles) == count
    assert [(v["type"], v["pattern"], v["defaultValue"]) for v in body["variables"]] == [
        ("pattern", f"__oxs_{key}__", ".*") for key in ("account", "strategy", "deployment", "task")]
    text = json.dumps(body, ensure_ascii=False)
    assert all(f"__oxs_{key}__" in text for key in ("account", "strategy", "deployment", "task")) and "N/A" in text

@pytest.mark.parametrize("name", ["OXS-Infra", "OXS-Strategy"])
def test_stats_aliases_are_not_fields_the_query_reads(ops, resources, name):
    """
    No stats alias repeats a field its query reads before or inside the stats (latest(status) as status):
    Logs Insights refuses such a query, or drops the aggregates that use the field.
    """

    clashes = []
    for widget in _bodies(ops, resources)[name]["widgets"]:
        if widget["type"] != "log":
            continue
        before, _, stats = widget["properties"]["query"].rpartition("stats ")
        aggregates = stats.split(" by ")[0].split("\n")[0]
        aliases = set(re.findall(r"\bas (\w+)", aggregates))
        read = set(re.findall(r"[@\w.]+", before)) | set(re.findall(r"\(([^()]*)\)", aggregates))
        clashes += [(widget["properties"]["title"], a) for a in sorted(aliases & read)]
    assert not clashes

def test_infra_dashboard_reads_the_logs_and_metrics(ops, resources):
    """
    OXS-Infra: the alarms, ib-gateway CPU and memory, Billing in us-east-1, the stop events, the step
    and run lines of both oxs tasks and the error lines of every log group.
    """

    body = _boards(ops, resources)["OXS-Infra"]
    assert '"type": "alarm"' in body and "DataUpdateSucceeded" in body and "RebalanceSucceeded" in body
    assert "MemoryUtilization" in body and "ib-gateway" in body and "EstimatedCharges" in body and "us-east-1" in body
    assert "/aws/events/oxs-task-stopped" in body and "toMillis(detail.startedAt)" in body
    assert all(f"/ecs/{task}" in body for task in TASKS) and "/aws/lambda/oxs-cost-stop" in body
    assert "ispresent(oxs_step) and depth = 0" in body and "ispresent(oxs_run)" in body

def test_engineering_metrics_section(ops, resources):
    """
    Section 14 of OXS-Infra sums up the engineering metrics: P95 run time, task success rate from the exit
    codes, the AI evaluation of oxs-research, the LLM calls, the news downloaded, and N/A for what is not measured.
    """

    body = _boards(ops, resources)["OXS-Infra"]
    assert "pct(seconds, 95) as p95_s" in body and "1 - least(abs(exit_code), 1)" in body
    assert "success_pct" in body and 'oxs_event = \\"hypothesis\\"' in body and "adoption_pct" in body
    assert "summary_invalid_pct" in body and "hypothesis_invalid_pct" in body and 'oxs_event = \\"llm_call\\"' in body
    assert "NewsBytes" in body and "Scalability" in body and "Productivity" in body

def test_dashboard_without_alarms(synth, make_env, resources):
    """
    With nothing scheduled OXS-Infra still shows the gateway and the logs, and says there is no alarm.
    """

    ops = synth(make_env(schedules_enabled=False), live_strategies=[])["ops"]
    body = _boards(ops, resources)["OXS-Infra"]
    assert "Succeeded" not in body and "MemoryUtilization" in body and "没有 alarm" in body

def test_component_cost_is_counted_once(ops, resources):
    """
    The component cost only sums top-level steps (depth 0) at the task's Fargate price: a nested step
    is never counted twice, and a run's time outside every step is a column of its own.
    """

    import dashboards

    body = _boards(ops, resources)["OXS-Infra"]
    assert body.count("ispresent(oxs_step) and depth = 0") == 2 and "seconds - steps_seconds" in body
    assert dashboards.LIVE_HOURLY == pytest.approx(0.5 * 0.03725 + 2 * 0.00409 + 0.005)
    assert dashboards.DATA_HOURLY == pytest.approx(1 * 0.03725 + 4 * 0.00409 + 0.005)
    assert f"{dashboards.LIVE_HOURLY / 3600:.10f}" in body and f"{dashboards.DATA_HOURLY / 3600:.10f}" in body

def test_strategy_metric_filters(ops, resources):
    """
    One filter per strategy metric on /ecs/oxs-live: the value and the Deployment dimension come from
    the line (AD-54, AD-60); run and account ids stay in the logs.
    """

    filters = {f["Properties"]["MetricTransformations"][0]["MetricName"]: f["Properties"]
               for f in resources(ops, "AWS::Logs::MetricFilter").values()}
    for name in STRATEGY_METRICS:
        f = filters[name]
        assert f["LogGroupName"] == "/ecs/oxs-live" and f["FilterPattern"] == f'{{ $.oxs_metric = "{name}" }}'
        transform, = f["MetricTransformations"]
        assert transform["MetricValue"] == "$.value" and transform["Dimensions"] == [
            {"Key": "Deployment", "Value": "$.deployment"}]

def test_provider_metric_filters(ops, resources):
    """
    One filter per provider metric on /ecs/oxs-data-update, with the Provider dimension from the line
    (AD-62).
    """

    filters = {f["Properties"]["MetricTransformations"][0]["MetricName"]: f["Properties"]
               for f in resources(ops, "AWS::Logs::MetricFilter").values()}
    for name in PROVIDER_METRICS:
        f = filters[name]
        assert f["LogGroupName"] == "/ecs/oxs-data-update" and f["FilterPattern"] == f'{{ $.oxs_metric = "{name}" }}'
        transform, = f["MetricTransformations"]
        assert transform["MetricValue"] == "$.value" and transform["Dimensions"] == [
            {"Key": "Provider", "Value": "$.provider"}]

def test_research_metric_filters(ops, resources):
    """
    One filter per LLM metric on /ecs/oxs-research, with the Research dimension from the line
    (AD-61); OXS-Infra plots them and reads the oxs-research runs.
    """

    filters = {f["Properties"]["MetricTransformations"][0]["MetricName"]: f["Properties"]
               for f in resources(ops, "AWS::Logs::MetricFilter").values()}
    for name in RESEARCH_METRICS:
        f = filters[name]
        assert f["LogGroupName"] == "/ecs/oxs-research" and f["FilterPattern"] == f'{{ $.oxs_metric = "{name}" }}'
        transform, = f["MetricTransformations"]
        assert transform["Dimensions"] == [{"Key": "Research", "Value": "$.research"}]
    body = _boards(ops, resources)["OXS-Infra"]
    assert "LlmCost" in body and "LlmCapped" in body and "oxs-research 每次运行" in body

def test_drawdown_alarm_per_live_deployment(ops, resources):
    """
    Only enabled deployments get an alarm, at config.yaml drawdown.threshold, and lines on OXS-Strategy.
    """

    alarms = {a["Properties"]["AlarmName"]: a["Properties"] for a in resources(ops, "AWS::CloudWatch::Alarm").values()}
    demo = alarms["oxs-drawdown-demo"]
    assert "oxs-drawdown-other" not in alarms
    assert demo["Threshold"] == 0.08 and demo["ComparisonOperator"] == "GreaterThanOrEqualToThreshold"
    assert demo["Dimensions"] == [{"Name": "Deployment", "Value": "demo"}] and demo["Period"] == 86400
    assert demo["TreatMissingData"] == "notBreaching" and "demo" in demo["AlarmDescription"]
    boards = _boards(ops, resources)
    assert "CumulativeReturn" in boards["OXS-Strategy"] and "other" not in boards["OXS-Strategy"]
    alarm_widget, = [w for w in _bodies(ops, resources)["OXS-Infra"]["widgets"] if w["type"] == "alarm"]
    assert len(alarm_widget["properties"]["alarms"]) == 3

def test_drawdown_alarm_default_threshold(synth, make_env, strategies, resources):
    """
    A deployment whose strategy has no drawdown rule is alarmed at 10%.
    """

    ops = synth(make_env(), live_strategies=[strategies[1]])["ops"]
    alarm, = [a["Properties"] for a in resources(ops, "AWS::CloudWatch::Alarm").values()
              if a["Properties"]["AlarmName"] == "oxs-drawdown-other"]
    assert alarm["Threshold"] == 0.1

def test_strategy_dashboard_without_live_strategies(synth, make_env, resources):
    """
    Nothing scheduled: OXS-Strategy says so (N/A), with no strategy metric filter or drawdown alarm; only
    the provider and research metric filters stay.
    """

    ops = synth(make_env(schedules_enabled=False), live_strategies=[])["ops"]
    assert "没有上线的 deployment" in _boards(ops, resources)["OXS-Strategy"]
    names = {f["Properties"]["MetricTransformations"][0]["MetricName"]
             for f in resources(ops, "AWS::Logs::MetricFilter").values()}
    assert names == set(PROVIDER_METRICS) | set(RESEARCH_METRICS) and not resources(ops, "AWS::CloudWatch::Alarm")

def test_widgets_fit_the_grid(ops, resources):
    """
    Every widget of both dashboards lies inside the 24 columns of the grid.
    """

    for name, body in _bodies(ops, resources).items():
        assert body["widgets"] and all(w["x"] + w["width"] <= 24 for w in body["widgets"]), name
