"""
monitoring.py - Alerts, alarms, dashboards and the automatic stops of oxs-ops: SNS topics, EventBridge rules, the stop event log, metric filters, the dashboards OXS-Infra and OXS-Strategy, and the Lambdas oxs-cost-stop and oxs-research-stop.
"""

# The design is I6 (docs/3_architecture/Infra_architecture/I6_Monitoring/). Every text comes from
# alert_messages.py (AD-48). Resources of other stacks are found by their fixed names
# (deploy_config), so oxs-ops depends on no other and deploys on its own. The functions put the resources
# straight into the stack: a Construct around them would change the ids of deployed resources.

# %%
# Imports
from pathlib import Path

import aws_cdk as cdk
import jsii
from aws_cdk import aws_cloudwatch as cloudwatch
from aws_cdk import aws_cloudwatch_actions as cw_actions
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk import aws_sns as sns
from aws_cdk import aws_sns_subscriptions as subscriptions

import dashboards
from alert_messages import (ALARM_DESCRIPTIONS, COST_STOPPED, RESEARCH_STOPPED, DASHBOARD, STRATEGY_DASHBOARD, TASKS, drawdown_alarm,
                            task_stopped)
from deploy_config import (CLUSTER, DATA_TASK, GATEWAY, LIVE_TASK, RESEARCH_SCHEDULE_GROUP, RESEARCH_TASK, SCHEDULE_GROUP,
                           log_group)
from oxs.runtime.task import METRIC_KEY, PROVIDER_METRICS, RESEARCH_METRICS, STRATEGY_METRICS

# %%
# Constants

# Metric namespace of the success counts
NAMESPACE = "oxs"

# Words of the last log line of a successful task (oxs.runtime.task.TASK_FINISHED)
FINISHED = "task finished:"
SUCCESS = "exit_code=0"

# Alarm on no success for 24 one-hour periods in a row; DAY() is the UTC weekday, 6-7 = weekend
PERIOD = cdk.Duration.hours(1)
HOURS = 24
WEEKDAYS_ONLY = "IF(DAY(m) >= 6, 1, FILL(m, 0))"

# Lambdas oxs-cost-stop and oxs-research-stop share one code, inline (no asset bucket needed); the inline limit is
# 4096 characters; each has a log group /aws/lambda/<name>
COST_STOP = "oxs-cost-stop"
RESEARCH_STOP = "oxs-research-stop"
COST_STOP_LOG = f"/aws/lambda/{COST_STOP}"
COST_STOP_CODE = Path(__file__).with_name("cost_stop.py")

# Log group of every task stop event of the cluster (AD-40, AD-60): failures for the alerts, all stops for the
# start-up wait of OXS-Infra; EventBridge only writes to names under /aws/events/
STOP_EVENTS_LOG = "/aws/events/oxs-task-stopped"

# Strategy metrics (AD-54): one value per session, kept as the daily maximum; the drawdown alarm
# uses config.yaml drawdown.threshold, or DRAWDOWN_ALARM for a strategy without the rule
DAY = cdk.Duration.days(1)
DRAWDOWN_ALARM = 0.10

# Logs Insights queries of OXS-Infra: the failed or unplanned stops (what the rules alert on), and the
# error lines of every log group
STOP_EVENTS_QUERY = [
    "fields @timestamp, detail.group, detail.containers.0.exitCode, detail.stopCode, detail.stoppedReason",
    'filter (detail.group != "service:ib-gateway" and (detail.containers.0.exitCode != 0'
    ' or detail.stopCode = "TaskFailedToStart")) or (detail.group = "service:ib-gateway"'
    ' and detail.stopCode != "ServiceSchedulerInitiated")',
    "sort @timestamp desc",
    "limit 50",
]
ERRORS_QUERY = [
    "fields @timestamp, @log, @message",
    "filter @message like /(?i)(error|exception|traceback)/",
    "sort @timestamp desc",
    "limit 50",
]

# %%
# All of the monitoring
def build(stack, env_config, live_strategies):
    """
    Topics, rules, alarms, stop Lambdas and dashboards of oxs-ops.

    Parameters
    ----------
    stack : cdk.Stack
        Stack the resources go into: oxs-ops.
    env_config : Environment
        Settings of the environment: alert_email, schedules_enabled, bucket_name.
    live_strategies : list of Strategy
        Strategy deployments whose schedules are enabled.

    Returns
    -------
    alerts, cost_stop_topic, research_stop_topic : sns.Topic
        Topics the budgets notify (infra/cost.py).
    """

    # oxs-alerts: every e-mail (AD-37); oxs-cost-stop: only the $10 line (AD-47); oxs-research-stop: only the
    # $3 line of Amazon Bedrock (AD-65)
    alerts = sns.Topic(stack, "Alerts", topic_name="oxs-alerts")
    if env_config.alert_email:
        alerts.add_subscription(subscriptions.EmailSubscription(env_config.alert_email))
    cost_stop_topic = sns.Topic(stack, "CostStopTopic", topic_name=COST_STOP)
    research_stop_topic = sns.Topic(stack, "ResearchStopTopic", topic_name=RESEARCH_STOP)
    for topic in (alerts, cost_stop_topic, research_stop_topic):
        topic.add_to_resource_policy(iam.PolicyStatement(
            actions=["sns:Publish"], resources=[topic.topic_arn],
            principals=[iam.ServicePrincipal("budgets.amazonaws.com")],
            conditions={"StringEquals": {"aws:SourceAccount": stack.account}}))

    # Log groups /ecs/<task> of oxs-compute, by their fixed names
    task_logs = {task: logs.LogGroup.from_log_group_name(stack, f"{task}Logs", log_group(task))
                 for task in (LIVE_TASK, DATA_TASK, RESEARCH_TASK)}

    stop_events_log(stack)
    task_rules(stack, alerts)
    alarms = missing_alarms(stack, alerts, task_logs, env_config, bool(live_strategies))
    # $10: trading and research stop, and the gateway; $3 of Amazon Bedrock: research only
    stop_lambda(stack, alerts, "CostStop", COST_STOP, cost_stop_topic, [SCHEDULE_GROUP, RESEARCH_SCHEDULE_GROUP], True,
                COST_STOPPED)
    stop_lambda(stack, alerts, "ResearchStop", RESEARCH_STOP, research_stop_topic, [RESEARCH_SCHEDULE_GROUP], False,
                RESEARCH_STOPPED)
    strategy_metrics_and_dashboards(stack, alerts, task_logs, env_config, alarms, live_strategies)

    return alerts, cost_stop_topic, research_stop_topic

# %%
# Log group of the stop events
def stop_events_log(stack):
    """
    Log group STOP_EVENTS_LOG, kept 30 days (AD-14), and the one resource
    policy that lets EventBridge write to it (AD-40).

    Parameters
    ----------
    stack : cdk.Stack
        Stack the resources go into: oxs-ops.

    Returns
    -------
    None
    """

    # Resource policies are account-wide and capped at 10 per Region, so one statement
    # here instead of targets.CloudWatchLogGroup's custom resource per rule
    stop_events = logs.LogGroup(stack, "StopEvents", log_group_name=STOP_EVENTS_LOG,
                                retention=logs.RetentionDays.ONE_MONTH,
                                removal_policy=cdk.RemovalPolicy.DESTROY)
    stop_events.add_to_resource_policy(iam.PolicyStatement(
        actions=["logs:CreateLogStream", "logs:PutLogEvents"], resources=[stop_events.log_group_arn],
        principals=[iam.ServicePrincipal("events.amazonaws.com"),
                    iam.ServicePrincipal("delivery.logs.amazonaws.com")]))

# %%
# E-mail rules of the tasks
def task_rules(stack, alerts):
    """
    One EventBridge rule per task in TASKS: a failed oxs task (AD-36) or an
    unplanned stop of ib-gateway (AD-46, AD-55) becomes a readable e-mail (AD-48); one
    more rule sends every stop of the cluster, whole, to the log group STOP_EVENTS_LOG
    (AD-40, AD-60), where OXS-Infra reads failures and start-up waits.

    Parameters
    ----------
    stack : cdk.Stack
        Stack the resources go into: oxs-ops.
    alerts : sns.Topic
        oxs-alerts.

    Returns
    -------
    None
    """

    cluster_arn = stack.format_arn(service="ecs", resource="cluster", resource_name=CLUSTER)
    failed = [{"containers": {"exitCode": [{"anything-but": 0}]}}, {"stopCode": ["TaskFailedToStart"]}]
    groups = {LIVE_TASK: f"family:{LIVE_TASK}", DATA_TASK: f"family:{DATA_TASK}",
              RESEARCH_TASK: f"family:{RESEARCH_TASK}", GATEWAY: f"service:{GATEWAY}"}
    for task in TASKS:
        detail = {"clusterArn": [cluster_arn], "lastStatus": ["STOPPED"], "group": [groups[task]]}
        if task != GATEWAY:
            detail["$or"] = failed
        else:
            # A planned stop (window end, deployment, desired count 0) is not an alert (AD-55)
            detail["stopCode"] = [{"anything-but": ["ServiceSchedulerInitiated"]}]
        events.Rule(
            stack, f"{task}Stopped", rule_name=f"oxs-{task}-stopped",
            description=f"{task} stopped" + ("" if task == GATEWAY else " with an exit code other than 0"),
            event_pattern=events.EventPattern(source=["aws.ecs"], detail_type=["ECS Task State Change"],
                                              detail=detail),
            targets=[targets.SnsTopic(alerts, message=events.RuleTargetInput.from_multiline_text(
                task_stopped(task, events.EventField.from_path)))])
    events.Rule(
        stack, "TaskStoppedLog", rule_name="oxs-task-stopped", description="every task stop of the cluster",
        event_pattern=events.EventPattern(source=["aws.ecs"], detail_type=["ECS Task State Change"],
                                          detail={"clusterArn": [cluster_arn], "lastStatus": ["STOPPED"]}),
        targets=[LogGroupTarget(stack.format_arn(service="logs", resource="log-group", resource_name=STOP_EVENTS_LOG,
                                                  arn_format=cdk.ArnFormat.COLON_RESOURCE_NAME))])

# %%
# Alarms on missing runs
def missing_alarms(stack, alerts, task_logs, env_config, rebalance_scheduled):
    """
    CloudWatch alarms on missing successful runs (AD-46), counted from the
    last log line of each task.

    Parameters
    ----------
    stack : cdk.Stack
        Stack the resources go into: oxs-ops.
    alerts : sns.Topic
        oxs-alerts.
    task_logs : dict
        Log group /ecs/<task> of oxs-compute per task name.
    env_config : Environment
        schedules_enabled: no data_update alarm while the schedules are off.
    rebalance_scheduled : bool
        True to make the rebalance alarm.

    Returns
    -------
    alarms : list of (cloudwatch.Alarm, cloudwatch.Metric)
        Each alarm made and its hourly success count, for the dashboard.
    """

    alarms = []
    checks = {
        # Only the IBKR data update: a successful Fed news run must not hide a missing price update
        "oxs-data-update-missing": (DATA_TASK, "DataUpdateSucceeded", [FINISHED, "oxs.etl.workflow.workflow_md", SUCCESS],
                                    env_config.schedules_enabled),
        "oxs-rebalance-audit-missing": (LIVE_TASK, "RebalanceSucceeded", [FINISHED, "oxs.live rebalance", SUCCESS],
                                        rebalance_scheduled),
    }
    for name, (task, metric_name, terms, wanted) in checks.items():
        if not wanted:
            continue
        count = logs.MetricFilter(
            stack, f"{metric_name}Filter", log_group=task_logs[task], metric_namespace=NAMESPACE, metric_name=metric_name,
            filter_pattern=logs.FilterPattern.all_terms(*terms), metric_value="1").metric(
            statistic="Sum", period=PERIOD)
        alarm = cloudwatch.Alarm(
            stack, name, alarm_name=name, alarm_description=ALARM_DESCRIPTIONS[name],
            metric=cloudwatch.MathExpression(expression=WEEKDAYS_ONLY, using_metrics={"m": count}, period=PERIOD),
            threshold=1, comparison_operator=cloudwatch.ComparisonOperator.LESS_THAN_THRESHOLD,
            evaluation_periods=HOURS, datapoints_to_alarm=HOURS,
            treat_missing_data=cloudwatch.TreatMissingData.BREACHING)
        alarm.add_alarm_action(cw_actions.SnsAction(alerts))
        alarms.append((alarm, count))

    return alarms

# %%
# Automatic stop
def stop_lambda(stack, alerts, construct_id, name, topic, groups, stop_gateway, message):
    """
    One stop Lambda and its role: disable the schedules of `groups` and, if
    `stop_gateway`, stop ib-gateway (AD-47, AD-65).

    Parameters
    ----------
    stack : cdk.Stack
        Stack the resources go into: oxs-ops.
    alerts : sns.Topic
        oxs-alerts.
    construct_id : str
        Start of the construct ids.
    name : str
        Function, role and topic name: oxs-cost-stop or oxs-research-stop.
    topic : sns.Topic
        Topic that runs it.
    groups : list of str
        Schedule groups to disable.
    stop_gateway : bool
        True to set the desired count of ib-gateway to 0.
    message : str
        E-mail text; {schedules} becomes the names of the disabled schedules.

    Returns
    -------
    None
    """

    role = iam.Role(stack, f"{construct_id}Role", role_name=name,
                    assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
                    managed_policies=[iam.ManagedPolicy.from_aws_managed_policy_name(
                        "service-role/AWSLambdaBasicExecutionRole")])
    role.add_to_policy(iam.PolicyStatement(actions=["scheduler:ListSchedules"], resources=["*"]))
    role.add_to_policy(iam.PolicyStatement(
        actions=["scheduler:GetSchedule", "scheduler:UpdateSchedule"],
        resources=[stack.format_arn(service="scheduler", resource="schedule", resource_name=f"{group}/*")
                   for group in groups]))
    role.add_to_policy(iam.PolicyStatement(
        actions=["iam:PassRole"],
        resources=[stack.format_arn(service="iam", region="", resource="role", resource_name="oxs-scheduler")]))
    if stop_gateway:
        role.add_to_policy(iam.PolicyStatement(
            actions=["ecs:UpdateService"],
            resources=[stack.format_arn(service="ecs", resource="service", resource_name=f"{CLUSTER}/{GATEWAY}")]))
    alerts.grant_publish(role)

    function = lambda_.Function(
        stack, construct_id, function_name=name, role=role, runtime=lambda_.Runtime.PYTHON_3_12,
        handler="index.handler", code=lambda_.Code.from_inline(COST_STOP_CODE.read_text()),
        timeout=cdk.Duration.minutes(1),
        environment={"SCHEDULE_GROUPS": ",".join(groups), "STOP_GATEWAY": str(stop_gateway).lower(),
                     "CLUSTER": CLUSTER, "SERVICE": GATEWAY,
                     "ALERT_TOPIC_ARN": alerts.topic_arn, "MESSAGE": message},
        log_group=logs.LogGroup(stack, f"{construct_id}Logs", log_group_name=f"/aws/lambda/{name}",
                                retention=logs.RetentionDays.ONE_MONTH,
                                removal_policy=cdk.RemovalPolicy.DESTROY))
    topic.add_subscription(subscriptions.LambdaSubscription(function))

# %%
# Metric filters, drawdown alarms and dashboards
def strategy_metrics_and_dashboards(stack, alerts, task_logs, env_config, alarms, live_strategies):
    """
    The news, LLM and strategy metrics, a drawdown alarm per scheduled deployment, and
    the two dashboards OXS-Infra and OXS-Strategy (AD-60, infra/dashboards.py).

    Parameters
    ----------
    stack : cdk.Stack
        Stack the resources go into: oxs-ops.
    alerts : sns.Topic
        oxs-alerts.
    task_logs : dict
        Log group /ecs/<task> of oxs-compute per task name.
    env_config : Environment
        bucket_name, for the S3 widgets.
    alarms : list of (cloudwatch.Alarm, cloudwatch.Metric)
        Alarms of missing_alarms and their success counts; empty while nothing is scheduled.
    live_strategies : list of Strategy
        Strategy deployments whose schedules are enabled.

    Returns
    -------
    None
    """

    # News metrics of the data updates, dimension Provider (AD-62)
    for name in PROVIDER_METRICS:
        logs.MetricFilter(
            stack, f"{name}Filter", log_group=task_logs[DATA_TASK], metric_namespace=NAMESPACE,
            metric_name=name, metric_value="$.value", dimensions={"Provider": "$.provider"},
            filter_pattern=logs.FilterPattern.string_value(f"$.{METRIC_KEY}", "=", name))

    # LLM cost of the day and whether the daily limit was reached, dimension Research (AD-61)
    for name in RESEARCH_METRICS:
        logs.MetricFilter(
            stack, f"{name}Filter", log_group=task_logs[RESEARCH_TASK], metric_namespace=NAMESPACE,
            metric_name=name, metric_value="$.value", dimensions={"Research": "$.research"},
            filter_pattern=logs.FilterPattern.string_value(f"$.{METRIC_KEY}", "=", name))

    # One metric filter per metric name; the Deployment dimension comes from the line (AD-54)
    if live_strategies:
        for name in STRATEGY_METRICS:
            logs.MetricFilter(
                stack, f"{name}Filter", log_group=task_logs[LIVE_TASK], metric_namespace=NAMESPACE,
                metric_name=name, metric_value="$.value", dimensions={"Deployment": "$.deployment"},
                filter_pattern=logs.FilterPattern.string_value(f"$.{METRIC_KEY}", "=", name))

    # Daily strategy metric of one deployment
    def metric(name, deployment, statistic="Maximum"):
        return cloudwatch.Metric(namespace=NAMESPACE, metric_name=name, dimensions_map={"Deployment": deployment},
                                 statistic=statistic, period=DAY)

    # A drawdown alarm per deployment, at config.yaml drawdown.threshold
    drawdowns = []
    for s in live_strategies:
        threshold = float((s.config.get("drawdown") or {}).get("threshold", DRAWDOWN_ALARM))
        alarm = cloudwatch.Alarm(
            stack, f"{s.owner}Drawdown", alarm_name=f"oxs-drawdown-{s.owner}",
            alarm_description=drawdown_alarm(s.owner, threshold), metric=metric("Drawdown", s.owner),
            threshold=threshold, comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
            evaluation_periods=1, treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING)
        alarm.add_alarm_action(cw_actions.SnsAction(alerts))
        drawdowns.append((alarm, s.owner, threshold))

    every_alarm = [alarm for alarm, _ in alarms] + [alarm for alarm, _, _ in drawdowns]
    dashboards.build(stack, "Dashboard", DASHBOARD, dashboards.INFRA_RANGE, dashboards.infra_sections(
        every_alarm, [count for _, count in alarms], STOP_EVENTS_LOG, COST_STOP_LOG, STOP_EVENTS_QUERY,
        ERRORS_QUERY, env_config.bucket_name))
    dashboards.build(stack, "StrategyDashboard", STRATEGY_DASHBOARD, dashboards.STRATEGY_RANGE,
                     dashboards.strategy_sections(drawdowns, metric))

# %%
# Rule target that writes the whole event to a log group
@jsii.implements(events.IRuleTarget)
class LogGroupTarget:
    """
    EventBridge rule target of a log group, without the custom resource of
    targets.CloudWatchLogGroup; the log group's resource policy is made apart.

    Parameters
    ----------
    arn : str
        Log group ARN without the trailing :*.
    """

    def __init__(self, arn):
        self.arn = arn

    def bind(self, rule, id=None):
        """
        Target settings of the rule.

        Parameters
        ----------
        rule : events.IRule
            Rule the target is added to.
        id : str
            Target id; not read.

        Returns
        -------
        config : events.RuleTargetConfig
            The log group ARN.
        """

        return events.RuleTargetConfig(arn=self.arn)
