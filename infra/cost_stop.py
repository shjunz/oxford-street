"""
cost_stop.py - Lambda oxs-cost-stop: disable every schedule of the group oxs-live-sg and stop ib-gateway.
"""

# AD-47: AWS Budgets sends the $3 notification to the SNS topic oxs-cost-stop, which runs this.
# Nothing is deleted; the e-mail (text from alert_messages.COST_STOPPED) says how to undo it.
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
    Disable the enabled schedules of SCHEDULE_GROUP, set the gateway's desired
    count to 0 and e-mail what was done to ALERT_TOPIC_ARN.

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

    # Every enabled schedule of the group -> DISABLED
    disabled = []
    for page in scheduler.get_paginator("list_schedules").paginate(GroupName=env["SCHEDULE_GROUP"]):
        for item in page["Schedules"]:
            if item["State"] != "ENABLED":
                continue
            s = scheduler.get_schedule(Name=item["Name"], GroupName=env["SCHEDULE_GROUP"])
            scheduler.update_schedule(**{k: s[k] for k in KEPT if k in s}, State="DISABLED")
            disabled.append(item["Name"])

    # Gateway: no task left running
    boto3.client("ecs").update_service(cluster=env["CLUSTER"], service=env["SERVICE"], desiredCount=0)

    # E-mail
    names = ", ".join(sorted(disabled)) or "(none were enabled)"
    boto3.client("sns").publish(TopicArn=env["ALERT_TOPIC_ARN"],
                                Message=env["MESSAGE"].replace("{schedules}", names))

    return {"disabled": disabled}
