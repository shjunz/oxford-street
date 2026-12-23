"""
ops_stack.py - Alerts, the dashboard and the automatic stop: EventBridge rules, the stop event log, CloudWatch alarms and dashboard, the budget, two SNS topics and Lambda oxs-cost-stop.
"""

# The design is I5 (docs/I_Infra_architecture/I5-alerts.svg). Every text comes from
# alert_messages.py (AD-48). Resources of other stacks are found by their fixed names
# (deploy_config), so this stack depends on no other and deploys on its own.

# %%
# Imports
from pathlib import Path

import aws_cdk as cdk
import jsii
from aws_cdk import aws_budgets as budgets
from aws_cdk import aws_cloudwatch as cloudwatch
from aws_cdk import aws_cloudwatch_actions as cw_actions
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk import aws_sns as sns
from aws_cdk import aws_sns_subscriptions as subscriptions

from alert_messages import (ALARM_DESCRIPTIONS, COST_STOPPED, DASHBOARD, STRATEGY_DASHBOARD, TASKS, drawdown_alarm,
                            task_stopped)
from deploy_config import CLUSTER, DATA_TASK, GATEWAY, LIVE_TASK, SCHEDULE_GROUP, log_group
from oxs.runtime.task import METRIC_KEY, STRATEGY_METRICS

# %%
# Constants

# Budget lines in USD of the test phase (AD-22): forecast, actual, actual with the automatic stop
FORECAST_LINE = 1
ACTUAL_LINE = 2
STOP_LINE = 3

# Metric namespace of the success counts
NAMESPACE = "oxs"

# Words of the last log line of a successful task (oxs.runtime.task.TASK_FINISHED)
FINISHED = "task finished:"
SUCCESS = "exit_code=0"

# Alarm on no success for 24 one-hour periods in a row; DAY() is the UTC weekday, 6-7 = weekend
PERIOD = cdk.Duration.hours(1)
HOURS = 24
WEEKDAYS_ONLY = "IF(DAY(m) >= 6, 1, FILL(m, 0))"

# Lambda oxs-cost-stop, its log group, and its code, inline (no asset bucket needed); the inline limit is 4096 characters
COST_STOP = "oxs-cost-stop"
COST_STOP_LOG = f"/aws/lambda/{COST_STOP}"
COST_STOP_CODE = Path(__file__).with_name("cost_stop.py")

# Log group of every task stop event the rules match (AD-40); EventBridge only writes to names under /aws/events/
STOP_EVENTS_LOG = "/aws/events/oxs-task-stopped"

# Time range the dashboard of AD-40 opens with
DASHBOARD_RANGE = "-P7D"

# Strategy metrics (AD-54): one value per session, kept as the daily maximum; the drawdown alarm
# uses config.yaml drawdown.threshold, or DRAWDOWN_ALARM for a strategy without the rule
DAY = cdk.Duration.days(1)
DRAWDOWN_ALARM = 0.10
STRATEGY_RANGE = "-P90D"

# Logs Insights queries of the dashboard: the stop events, and the error lines of every log group
STOP_EVENTS_QUERY = [
    "fields @timestamp, detail.group, detail.containers.0.exitCode, detail.stopCode, detail.stoppedReason",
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
# Stack
class OpsStack(cdk.Stack):
    """
    Who is told when something goes wrong, and what stops at $3.

    Parameters
    ----------
    scope : Construct
        CDK app.
    construct_id : str
        Stack name.
    env_config : Environment
        Settings of the environment: alert_email, schedules_enabled.
    live_strategies : list of Strategy
        Strategies whose schedules are enabled (schedules_enabled and
        paper.enabled); the rebalance alarm, the strategy metrics and the
        drawdown alarms are only made for them.
    **kwargs
        cdk.Stack options.
    """

    def __init__(self, scope, construct_id, env_config, live_strategies, **kwargs):
        super().__init__(scope, construct_id, **kwargs)

        # oxs-alerts: every e-mail (AD-37); oxs-cost-stop: only the $3 line (AD-47)
        self.alerts = sns.Topic(self, "Alerts", topic_name="oxs-alerts")
        if env_config.alert_email:
            self.alerts.add_subscription(subscriptions.EmailSubscription(env_config.alert_email))
        cost_stop_topic = sns.Topic(self, "CostStopTopic", topic_name="oxs-cost-stop")
        for topic in (self.alerts, cost_stop_topic):
            topic.add_to_resource_policy(iam.PolicyStatement(
                actions=["sns:Publish"], resources=[topic.topic_arn],
                principals=[iam.ServicePrincipal("budgets.amazonaws.com")],
                conditions={"StringEquals": {"aws:SourceAccount": self.account}}))

        self._stop_events()
        self._task_rules()
        self._task_logs = {}
        alarms = self._alarms(env_config, bool(live_strategies))
        self._budget(cost_stop_topic)
        self._cost_stop(cost_stop_topic)
        self._dashboard(alarms)
        self._strategy_dashboard(live_strategies)

    def _stop_events(self):
        """
        Log group STOP_EVENTS_LOG, kept 30 days (AD-14), and the one resource
        policy that lets EventBridge write to it (AD-40).

        Returns
        -------
        None
        """

        # Resource policies are account-wide and capped at 10 per Region, so one statement
        # here instead of targets.CloudWatchLogGroup's custom resource per rule
        self.stop_events = logs.LogGroup(self, "StopEvents", log_group_name=STOP_EVENTS_LOG,
                                         retention=logs.RetentionDays.ONE_MONTH,
                                         removal_policy=cdk.RemovalPolicy.DESTROY)
        self.stop_events.add_to_resource_policy(iam.PolicyStatement(
            actions=["logs:CreateLogStream", "logs:PutLogEvents"], resources=[self.stop_events.log_group_arn],
            principals=[iam.ServicePrincipal("events.amazonaws.com"),
                        iam.ServicePrincipal("delivery.logs.amazonaws.com")]))

    def _task_rules(self):
        """
        One EventBridge rule per task in TASKS: a failed oxs task (AD-36) or an
        unplanned stop of ib-gateway (AD-46, AD-55) becomes a readable e-mail (AD-48), and the
        whole event goes to the log group STOP_EVENTS_LOG (AD-40).

        Returns
        -------
        None
        """

        cluster_arn = self.format_arn(service="ecs", resource="cluster", resource_name=CLUSTER)
        failed = [{"containers": {"exitCode": [{"anything-but": 0}]}}, {"stopCode": ["TaskFailedToStart"]}]
        groups = {LIVE_TASK: f"family:{LIVE_TASK}", DATA_TASK: f"family:{DATA_TASK}", GATEWAY: f"service:{GATEWAY}"}
        for task in TASKS:
            detail = {"clusterArn": [cluster_arn], "lastStatus": ["STOPPED"], "group": [groups[task]]}
            if task != GATEWAY:
                detail["$or"] = failed
            else:
                # A planned stop (window end, deployment, desired count 0) is not an alert (AD-55)
                detail["stopCode"] = [{"anything-but": ["ServiceSchedulerInitiated"]}]
            events.Rule(
                self, f"{task}Stopped", rule_name=f"oxs-{task}-stopped",
                description=f"{task} stopped" + ("" if task == GATEWAY else " with an exit code other than 0"),
                event_pattern=events.EventPattern(source=["aws.ecs"], detail_type=["ECS Task State Change"],
                                                  detail=detail),
                targets=[targets.SnsTopic(self.alerts, message=events.RuleTargetInput.from_multiline_text(
                    task_stopped(task, events.EventField.from_path))),
                    LogGroupTarget(self.format_arn(service="logs", resource="log-group", resource_name=STOP_EVENTS_LOG,
                                                   arn_format=cdk.ArnFormat.COLON_RESOURCE_NAME))])

    def _alarms(self, env_config, rebalance_scheduled):
        """
        CloudWatch alarms on missing successful runs (AD-46), counted from the
        last log line of each task.

        Parameters
        ----------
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
            "oxs-data-update-missing": (DATA_TASK, "DataUpdateSucceeded", [FINISHED, SUCCESS],
                                        env_config.schedules_enabled),
            "oxs-rebalance-audit-missing": (LIVE_TASK, "RebalanceSucceeded", [FINISHED, "oxs.live rebalance", SUCCESS],
                                            rebalance_scheduled),
        }
        for name, (task, metric_name, terms, wanted) in checks.items():
            if not wanted:
                continue
            count = logs.MetricFilter(
                self, f"{metric_name}Filter", log_group=self._task_log(task), metric_namespace=NAMESPACE, metric_name=metric_name,
                filter_pattern=logs.FilterPattern.all_terms(*terms), metric_value="1").metric(
                statistic="Sum", period=PERIOD)
            alarm = cloudwatch.Alarm(
                self, name, alarm_name=name, alarm_description=ALARM_DESCRIPTIONS[name],
                metric=cloudwatch.MathExpression(expression=WEEKDAYS_ONLY, using_metrics={"m": count}, period=PERIOD),
                threshold=1, comparison_operator=cloudwatch.ComparisonOperator.LESS_THAN_THRESHOLD,
                evaluation_periods=HOURS, datapoints_to_alarm=HOURS,
                treat_missing_data=cloudwatch.TreatMissingData.BREACHING)
            alarm.add_alarm_action(cw_actions.SnsAction(self.alerts))
            alarms.append((alarm, count))

        return alarms

    def _task_log(self, task):
        """
        Log group /ecs/<task> of oxs-compute, imported once by its fixed name.

        Parameters
        ----------
        task : str
            Task name.

        Returns
        -------
        group : logs.ILogGroup
            The log group.
        """

        if task not in self._task_logs:
            self._task_logs[task] = logs.LogGroup.from_log_group_name(self, f"{task}Logs", log_group(task))

        return self._task_logs[task]

    def _budget(self, cost_stop_topic):
        """
        Budget oxs-monthly with the three lines of AD-22; Budgets allows one SNS
        topic per notification, so the $3 line goes to oxs-cost-stop only and the
        Lambda e-mails oxs-alerts after it stopped everything.

        Parameters
        ----------
        cost_stop_topic : sns.Topic
            oxs-cost-stop.

        Returns
        -------
        None
        """

        def line(kind, amount, topic):
            return budgets.CfnBudget.NotificationWithSubscribersProperty(
                notification=budgets.CfnBudget.NotificationProperty(
                    notification_type=kind, comparison_operator="GREATER_THAN", threshold=amount,
                    threshold_type="ABSOLUTE_VALUE"),
                subscribers=[budgets.CfnBudget.SubscriberProperty(subscription_type="SNS", address=topic.topic_arn)])

        budgets.CfnBudget(
            self, "Monthly",
            budget=budgets.CfnBudget.BudgetDataProperty(
                budget_name="oxs-monthly", budget_type="COST", time_unit="MONTHLY",
                budget_limit=budgets.CfnBudget.SpendProperty(amount=STOP_LINE, unit="USD")),
            notifications_with_subscribers=[
                line("FORECASTED", FORECAST_LINE, self.alerts),
                line("ACTUAL", ACTUAL_LINE, self.alerts),
                line("ACTUAL", STOP_LINE, cost_stop_topic),
            ])

    def _cost_stop(self, cost_stop_topic):
        """
        Lambda oxs-cost-stop and its role: disable the schedules of the group
        oxs and stop ib-gateway (AD-47).

        Parameters
        ----------
        cost_stop_topic : sns.Topic
            Topic that runs it.

        Returns
        -------
        None
        """

        name = COST_STOP
        role = iam.Role(self, "CostStopRole", role_name=name,
                        assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
                        managed_policies=[iam.ManagedPolicy.from_aws_managed_policy_name(
                            "service-role/AWSLambdaBasicExecutionRole")])
        role.add_to_policy(iam.PolicyStatement(actions=["scheduler:ListSchedules"], resources=["*"]))
        role.add_to_policy(iam.PolicyStatement(
            actions=["scheduler:GetSchedule", "scheduler:UpdateSchedule"],
            resources=[self.format_arn(service="scheduler", resource="schedule",
                                       resource_name=f"{SCHEDULE_GROUP}/*")]))
        role.add_to_policy(iam.PolicyStatement(
            actions=["iam:PassRole"],
            resources=[self.format_arn(service="iam", region="", resource="role", resource_name="oxs-scheduler")]))
        role.add_to_policy(iam.PolicyStatement(
            actions=["ecs:UpdateService"],
            resources=[self.format_arn(service="ecs", resource="service", resource_name=f"{CLUSTER}/{GATEWAY}")]))
        self.alerts.grant_publish(role)

        function = lambda_.Function(
            self, "CostStop", function_name=name, role=role, runtime=lambda_.Runtime.PYTHON_3_12,
            handler="index.handler", code=lambda_.Code.from_inline(COST_STOP_CODE.read_text()),
            timeout=cdk.Duration.minutes(1),
            environment={"SCHEDULE_GROUP": SCHEDULE_GROUP, "CLUSTER": CLUSTER, "SERVICE": GATEWAY,
                         "ALERT_TOPIC_ARN": self.alerts.topic_arn, "MESSAGE": COST_STOPPED},
            log_group=logs.LogGroup(self, "CostStopLogs", log_group_name=COST_STOP_LOG,
                                    retention=logs.RetentionDays.ONE_MONTH,
                                    removal_policy=cdk.RemovalPolicy.DESTROY))
        cost_stop_topic.add_subscription(subscriptions.LambdaSubscription(function))

    def _dashboard(self, alarms):
        """
        CloudWatch dashboard oxs-infra (AD-40): alarm states, the hourly success counts,
        CPU and memory of ib-gateway, the task stop events and recent error lines.

        Parameters
        ----------
        alarms : list of (cloudwatch.Alarm, cloudwatch.Metric)
            Alarms of _alarms and their success counts; empty while nothing is scheduled.

        Returns
        -------
        None
        """

        board = cloudwatch.Dashboard(self, "Dashboard", dashboard_name=DASHBOARD, start=DASHBOARD_RANGE)
        # Alarm states and the success counts behind them
        if alarms:
            board.add_widgets(
                cloudwatch.AlarmStatusWidget(title="alarm", alarms=[alarm for alarm, _ in alarms], width=8, height=6),
                cloudwatch.GraphWidget(title="每小时的成功次数", left=[count for _, count in alarms],
                                       width=16, height=6))
        # ib-gateway: the ECS service metrics come without Container Insights; no data = not running
        service = {"ClusterName": CLUSTER, "ServiceName": GATEWAY}
        board.add_widgets(cloudwatch.GraphWidget(
            title=f"{GATEWAY} CPU、内存（%，没有数据 = 没在运行；paper 阶段只在时间窗口内运行）", width=24, height=6,
            left=[cloudwatch.Metric(namespace="AWS/ECS", metric_name=name, dimensions_map=service,
                                    statistic="Average", period=cdk.Duration.minutes(5))
                  for name in ("CPUUtilization", "MemoryUtilization")]))
        # Task stops the rules matched, then error lines of every log group
        task_logs = [log_group(task) for task in TASKS]
        board.add_widgets(cloudwatch.LogQueryWidget(
            title="task 停止事件（task 失败、Gateway 掉线）", log_group_names=[STOP_EVENTS_LOG],
            query_lines=STOP_EVENTS_QUERY, width=24, height=6))
        board.add_widgets(cloudwatch.LogQueryWidget(
            title="最近的错误日志", log_group_names=[*task_logs, COST_STOP_LOG],
            query_lines=ERRORS_QUERY, width=24, height=8))
    def _strategy_dashboard(self, live_strategies):
        """
        Dashboard oxs-strategies (AD-54): the metric lines of oxs-live become one
        metric per strategy, each strategy gets a drawdown alarm and a row of graphs.

        Parameters
        ----------
        live_strategies : list of Strategy
            Strategies whose schedules are enabled.

        Returns
        -------
        None
        """

        board = cloudwatch.Dashboard(self, "StrategyDashboard", dashboard_name=STRATEGY_DASHBOARD,
                                     start=STRATEGY_RANGE)
        if not live_strategies:
            board.add_widgets(cloudwatch.TextWidget(
                markdown="没有上线的策略：schedules_enabled 或 paper.enabled 是 false", width=24, height=2))
            return

        # One metric filter per metric name; the Strategy dimension comes from the line
        for name in STRATEGY_METRICS:
            logs.MetricFilter(
                self, f"{name}Filter", log_group=self._task_log(LIVE_TASK), metric_namespace=NAMESPACE,
                metric_name=name, metric_value="$.value", dimensions={"Strategy": "$.strategy"},
                filter_pattern=logs.FilterPattern.string_value(f"$.{METRIC_KEY}", "=", name))

        def metric(name, strategy, statistic="Maximum"):
            return cloudwatch.Metric(namespace=NAMESPACE, metric_name=name, dimensions_map={"Strategy": strategy},
                                     statistic=statistic, period=DAY)

        alarms, rows = [], []
        for s in live_strategies:
            threshold = float((s.config.get("drawdown") or {}).get("threshold", DRAWDOWN_ALARM))
            alarm = cloudwatch.Alarm(
                self, f"{s.name}Drawdown", alarm_name=f"oxs-drawdown-{s.name}",
                alarm_description=drawdown_alarm(s.name, threshold), metric=metric("Drawdown", s.name),
                threshold=threshold, comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
                evaluation_periods=1, treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING)
            alarm.add_alarm_action(cw_actions.SnsAction(self.alerts))
            alarms.append(alarm)
            rows.append([
                cloudwatch.GraphWidget(title=f"{s.name}：累计收益、回撤（占 paper.capital）", width=10, height=6,
                                       left=[metric("CumulativeReturn", s.name), metric("Drawdown", s.name)],
                                       left_annotations=[cloudwatch.HorizontalAnnotation(
                                           value=threshold, label="回撤 alarm", color=cloudwatch.Color.RED)]),
                cloudwatch.GraphWidget(title=f"{s.name}：每日 PnL（USD）", width=8, height=6,
                                       left=[metric("DailyPnl", s.name)]),
                cloudwatch.GraphWidget(title=f"{s.name}：调仓失败次数（每天）", width=6, height=6,
                                       left=[metric("RebalanceFailed", s.name, "Sum")]),
            ])
        board.add_widgets(cloudwatch.AlarmStatusWidget(title="回撤 alarm", alarms=alarms, width=24, height=3))
        for row in rows:
            board.add_widgets(*row)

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
