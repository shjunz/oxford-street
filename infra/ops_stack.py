"""
ops_stack.py - Alerts and the automatic stop: EventBridge rules, CloudWatch alarms, the budget, two SNS topics and Lambda oxs-cost-stop.
"""

# The design is I5 (docs/I_Infra_architecture/I5-alerts.svg). Every text comes from
# alert_messages.py (AD-48). Resources of other stacks are found by their fixed names
# (deploy_config), so this stack depends on no other and deploys on its own.

# %%
# Imports
from pathlib import Path

import aws_cdk as cdk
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

from alert_messages import ALARM_DESCRIPTIONS, COST_STOPPED, TASKS, task_stopped
from deploy_config import CLUSTER, DATA_TASK, GATEWAY, LIVE_TASK, SCHEDULE_GROUP, log_group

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

# Lambda code, inline (no asset bucket needed); the inline limit is 4096 characters
COST_STOP_CODE = Path(__file__).with_name("cost_stop.py")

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
    rebalance_scheduled : bool
        True if at least one strategy's rebalance schedules are enabled; the
        rebalance alarm is only made then.
    **kwargs
        cdk.Stack options.
    """

    def __init__(self, scope, construct_id, env_config, rebalance_scheduled, **kwargs):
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

        self._task_rules()
        self._alarms(env_config, rebalance_scheduled)
        self._budget(cost_stop_topic)
        self._cost_stop(cost_stop_topic)

    def _task_rules(self):
        """
        One EventBridge rule per task in TASKS: a failed oxs task (AD-36) or any
        stop of ib-gateway (AD-46) becomes a readable e-mail (AD-48).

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
            events.Rule(
                self, f"{task}Stopped", rule_name=f"oxs-{task}-stopped",
                description=f"{task} stopped" + ("" if task == GATEWAY else " with an exit code other than 0"),
                event_pattern=events.EventPattern(source=["aws.ecs"], detail_type=["ECS Task State Change"],
                                                  detail=detail),
                targets=[targets.SnsTopic(self.alerts, message=events.RuleTargetInput.from_multiline_text(
                    task_stopped(task, events.EventField.from_path)))])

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
        None
        """

        checks = {
            "oxs-data-update-missing": (DATA_TASK, "DataUpdateSucceeded", [FINISHED, SUCCESS],
                                        env_config.schedules_enabled),
            "oxs-rebalance-audit-missing": (LIVE_TASK, "RebalanceSucceeded", [FINISHED, "oxs.live rebalance", SUCCESS],
                                            rebalance_scheduled),
        }
        for name, (task, metric_name, terms, wanted) in checks.items():
            if not wanted:
                continue
            group = logs.LogGroup.from_log_group_name(self, f"{task}Logs", log_group(task))
            count = logs.MetricFilter(
                self, f"{metric_name}Filter", log_group=group, metric_namespace=NAMESPACE, metric_name=metric_name,
                filter_pattern=logs.FilterPattern.all_terms(*terms), metric_value="1").metric(
                statistic="Sum", period=PERIOD)
            alarm = cloudwatch.Alarm(
                self, name, alarm_name=name, alarm_description=ALARM_DESCRIPTIONS[name],
                metric=cloudwatch.MathExpression(expression=WEEKDAYS_ONLY, using_metrics={"m": count}, period=PERIOD),
                threshold=1, comparison_operator=cloudwatch.ComparisonOperator.LESS_THAN_THRESHOLD,
                evaluation_periods=HOURS, datapoints_to_alarm=HOURS,
                treat_missing_data=cloudwatch.TreatMissingData.BREACHING)
            alarm.add_alarm_action(cw_actions.SnsAction(self.alerts))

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

        name = "oxs-cost-stop"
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
            log_group=logs.LogGroup(self, "CostStopLogs", log_group_name=f"/aws/lambda/{name}",
                                    retention=logs.RetentionDays.ONE_MONTH,
                                    removal_policy=cdk.RemovalPolicy.DESTROY))
        cost_stop_topic.add_subscription(subscriptions.LambdaSubscription(function))
