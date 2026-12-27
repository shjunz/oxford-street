"""
cost_stop.py - Lambdas oxs-cost-stop and oxs-research-stop: disable every schedule of some schedule groups, optionally stop ib-gateway.
"""

# AD-47: AWS Budgets sends the $10 line of oxs-live-budget to the SNS topic oxs-cost-stop, whose Lambda
# stops oxs-live-sg, oxs-research-sg and ib-gateway; AD-65: the $3 line of oxs-research-budget goes to
# oxs-research-stop, whose Lambda stops oxs-research-sg only. Both run this code with their own environment.
# Nothing is deleted; the e-mail (alert_messages.COST_STOPPED, RESEARCH_STOPPED) says how to undo it.
# ops_stack.py passes this file as inline code, so it stays under the 4 KB inline limit.

# %%
# Imports
import os

import boto3

# %%
# Constants

# Fields of GetSchedule that UpdateSchedule needs back, unchanged
KEPT = ("Name", "GroupName", "ScheduleExpression", "ScheduleExpressionTimezone", "FlexibleTimeWindow",
        "Target", "Description", "StartDate", "EndDate", "KmsKeyArn", "ActionAfterCompletion")

# %%
# Handler
def handler(event, context):
    """
    Disable the enabled schedules of each group in SCHEDULE_GROUPS, set the
    gateway's desired count to 0 if STOP_GATEWAY is true, and e-mail what was
    done to ALERT_TOPIC_ARN.

    Parameters
    ----------
    event : dict
        SNS event of the budget notification; not read.
    context : object
        Lambda context; not read.

    Returns
    -------
    result : dict
        disabled: names of the schedules switched off.
    """

    env = os.environ
    scheduler = boto3.client("scheduler")

    # Every enabled schedule of each group -> DISABLED
    disabled = []
    for group in env["SCHEDULE_GROUPS"].split(","):
        for page in scheduler.get_paginator("list_schedules").paginate(GroupName=group):
            for item in page["Schedules"]:
                if item["State"] != "ENABLED":
                    continue
                s = scheduler.get_schedule(Name=item["Name"], GroupName=group)
                scheduler.update_schedule(**{k: s[k] for k in KEPT if k in s}, State="DISABLED")
                disabled.append(item["Name"])

    # Gateway: no task left running
    if env["STOP_GATEWAY"] == "true":
        boto3.client("ecs").update_service(cluster=env["CLUSTER"], service=env["SERVICE"], desiredCount=0)

    # E-mail
    names = ", ".join(sorted(disabled)) or "(none were enabled)"
    boto3.client("sns").publish(TopicArn=env["ALERT_TOPIC_ARN"],
                                Message=env["MESSAGE"].replace("{schedules}", names))

    return {"disabled": disabled}
