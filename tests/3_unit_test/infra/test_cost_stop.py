"""
test_cost_stop.py - Unit tests of infra/cost_stop.py: the Lambdas that stop trading and research at $10, research only at $3 of Amazon Bedrock.
"""

# %%
# Imports
import pytest

cost_stop = pytest.importorskip("cost_stop")

# %%
# Fakes

# AWS clients of the Lambda, recording what it does
class FakeAws:
    """
    scheduler, ecs and sns clients with two schedules in oxs-live-sg, one enabled, and one
    enabled schedule in oxs-research-sg.
    """

    def __init__(self):
        self.schedules = {
            "oxs-rebalance-demo-1445": {"Name": "oxs-rebalance-demo-1445", "GroupName": "oxs-live-sg",
                                        "State": "ENABLED", "ScheduleExpression": "cron(45 14 ? * MON-FRI *)",
                                        "FlexibleTimeWindow": {"Mode": "OFF"}, "Target": {"Arn": "a"},
                                        "Arn": "not sent back", "CreationDate": "not sent back"},
            "oxs-performance-demo": {"Name": "oxs-performance-demo", "GroupName": "oxs-live-sg", "State": "DISABLED"},
            "oxs-research": {"Name": "oxs-research", "GroupName": "oxs-research-sg", "State": "ENABLED"},
        }
        self.updated, self.services, self.messages = [], [], []

    def client(self, name):
        """
        The same object stands for every AWS client.
        """

        return self

    def get_paginator(self, operation):
        """
        Paginator of list_schedules, the only one used.
        """

        assert operation == "list_schedules"
        return self

    def paginate(self, GroupName):
        """
        One page with the schedules of a group.
        """

        return [{"Schedules": [{"Name": n, "State": s["State"]} for n, s in self.schedules.items()
                               if s["GroupName"] == GroupName]}]

    def get_schedule(self, Name, GroupName):
        """
        Full definition of a schedule.
        """

        return self.schedules[Name]

    def update_schedule(self, **kwargs):
        """
        Record the schedule update.
        """

        self.updated.append(kwargs)

    def update_service(self, **kwargs):
        """
        Record the service update.
        """

        self.services.append(kwargs)

    def publish(self, **kwargs):
        """
        Record the SNS message.
        """

        self.messages.append(kwargs)

# Lambda run against the fakes
@pytest.fixture
def aws(monkeypatch):
    """
    FakeAws in place of boto3, with the environment of oxs-cost-stop.
    """

    fake = FakeAws()
    monkeypatch.setattr(cost_stop.boto3, "client", fake.client)
    for key, value in {"SCHEDULE_GROUPS": "oxs-live-sg,oxs-research-sg", "STOP_GATEWAY": "true", "CLUSTER": "oxs",
                       "SERVICE": "ib-gateway", "ALERT_TOPIC_ARN": "arn:topic",
                       "MESSAGE": "stopped: {schedules}"}.items():
        monkeypatch.setenv(key, value)

    return fake

# %%
# Handler

def test_enabled_schedules_are_disabled_unchanged(aws):
    """
    Only the enabled schedule is updated, with its own fields and State DISABLED.
    """

    assert cost_stop.handler({}, None) == {"disabled": ["oxs-rebalance-demo-1445", "oxs-research"]}
    update = aws.updated[0]
    assert update["State"] == "DISABLED" and update["ScheduleExpression"] == "cron(45 14 ? * MON-FRI *)"
    assert "Arn" not in update and "CreationDate" not in update

def test_gateway_stops_and_mail_names_the_schedules(aws):
    """
    The gateway's desired count goes to 0 and the e-mail lists what was disabled.
    """

    cost_stop.handler({}, None)
    assert aws.services == [{"cluster": "oxs", "service": "ib-gateway", "desiredCount": 0}]
    assert aws.messages == [{"TopicArn": "arn:topic", "Message": "stopped: oxs-rebalance-demo-1445, oxs-research"}]

def test_research_stop_leaves_trading_alone(aws, monkeypatch):
    """
    oxs-research-stop: only oxs-research-sg is disabled and the gateway keeps running (AD-65).
    """

    monkeypatch.setenv("SCHEDULE_GROUPS", "oxs-research-sg")
    monkeypatch.setenv("STOP_GATEWAY", "false")
    assert cost_stop.handler({}, None) == {"disabled": ["oxs-research"]}
    assert aws.services == []
