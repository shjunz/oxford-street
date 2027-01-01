"""
cost.py - The budgets of oxs-ops: oxs-live-budget and oxs-research-budget.
"""

# The design is I7 (docs/3_architecture/Infra_architecture/I7_Cost/). The topics the budgets notify and the Lambdas
# that stop the schedules are I6 (monitoring.py).

# %%
# Imports
from aws_cdk import aws_budgets as budgets

# %%
# Constants

# Budget lines in USD of the test phase (AD-22): forecast, actual, actual with the automatic stop
FORECAST_LINE = 10
ACTUAL_LINE = 7
STOP_LINE = 10

# Amazon Bedrock has a budget of its own (NFR-21, AD-65): oxs-live-budget leaves it out, oxs-research-budget
# counts only it, e-mails above RESEARCH_LINE and stops the research schedules at RESEARCH_STOP_LINE
BEDROCK = "Amazon Bedrock"
RESEARCH_LINE = 2
RESEARCH_STOP_LINE = 3

# Both budgets count usage before credits and refunds (AD-66): credits would hide the spend until they run out
CREDITS = ["Credit", "Refund"]
COST_METRIC = "UnblendedCost"

# %%
# Budgets
def build(stack, alerts, cost_stop_topic, research_stop_topic):
    """
    Budget oxs-live-budget with the three lines of AD-22, Amazon Bedrock left out, and
    budget oxs-research-budget of Amazon Bedrock only, with a $2 and a $3 line (AD-65);
    both count usage before credits and refunds (AD-66). Budgets allows one SNS topic
    per notification, so each stop line goes to its stop topic only and the Lambda
    e-mails oxs-alerts after it stopped the schedules.

    Parameters
    ----------
    stack : cdk.Stack
        Stack the resources go into: oxs-ops.
    alerts : sns.Topic
        oxs-alerts.
    cost_stop_topic : sns.Topic
        oxs-cost-stop.
    research_stop_topic : sns.Topic
        oxs-research-stop.

    Returns
    -------
    None
    """

    # Notification of a budget to an SNS topic above an amount in USD
    def line(kind, amount, topic):
        return budgets.CfnBudget.NotificationWithSubscribersProperty(
            notification=budgets.CfnBudget.NotificationProperty(
                notification_type=kind, comparison_operator="GREATER_THAN", threshold=amount,
                threshold_type="ABSOLUTE_VALUE"),
            subscribers=[budgets.CfnBudget.SubscriberProperty(subscription_type="SNS", address=topic.topic_arn)])

    # Budget filter on one cost dimension
    def dimension(key, values):
        return budgets.CfnBudget.ExpressionProperty(
            dimensions=budgets.CfnBudget.ExpressionDimensionValuesProperty(key=key, values=values))

    bedrock = dimension("SERVICE", [BEDROCK])
    usage = budgets.CfnBudget.ExpressionProperty(not_=dimension("RECORD_TYPE", CREDITS))
    budgets.CfnBudget(
        stack, "Monthly",
        budget=budgets.CfnBudget.BudgetDataProperty(
            budget_name="oxs-live-budget", budget_type="COST", time_unit="MONTHLY",
            budget_limit=budgets.CfnBudget.SpendProperty(amount=STOP_LINE, unit="USD"),
            filter_expression=budgets.CfnBudget.ExpressionProperty(
                and_=[budgets.CfnBudget.ExpressionProperty(not_=bedrock), usage]),
            metrics=[COST_METRIC]),
        notifications_with_subscribers=[
            line("FORECASTED", FORECAST_LINE, alerts),
            line("ACTUAL", ACTUAL_LINE, alerts),
            line("ACTUAL", STOP_LINE, cost_stop_topic),
        ])
    budgets.CfnBudget(
        stack, "Research",
        budget=budgets.CfnBudget.BudgetDataProperty(
            budget_name="oxs-research-budget", budget_type="COST", time_unit="MONTHLY",
            budget_limit=budgets.CfnBudget.SpendProperty(amount=RESEARCH_STOP_LINE, unit="USD"),
            filter_expression=budgets.CfnBudget.ExpressionProperty(and_=[bedrock, usage]),
            metrics=[COST_METRIC]),
        notifications_with_subscribers=[
            line("ACTUAL", RESEARCH_LINE, alerts),
            line("ACTUAL", RESEARCH_STOP_LINE, research_stop_topic),
        ])
