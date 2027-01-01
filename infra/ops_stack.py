"""
ops_stack.py - Stack oxs-ops: the monitoring (monitoring.py) and the budgets (cost.py).
"""

# The design is I6 and I7 (docs/3_architecture/Infra_architecture/I6_Monitoring/, I7_Cost/), one file each. They share
# one stack because the budgets notify the topics of the monitoring (AD-25).

# %%
# Imports
import aws_cdk as cdk

import cost
import monitoring

# %%
# Stack
class OpsStack(cdk.Stack):
    """
    Who is told when something goes wrong, and what stops at $10 and at $3 of Amazon Bedrock.

    Parameters
    ----------
    scope : Construct
        CDK app.
    construct_id : str
        Stack name.
    env_config : Environment
        Settings of the environment: alert_email, schedules_enabled.
    live_strategies : list of Strategy
        Strategy deployments whose schedules are enabled (schedules_enabled and
        paper.enabled, deploy_config.deployed_strategies); the rebalance alarm,
        the strategy metrics and the drawdown alarms are only made for them.
    **kwargs
        cdk.Stack options.
    """

    def __init__(self, scope, construct_id, env_config, live_strategies, **kwargs):
        super().__init__(scope, construct_id, **kwargs)

        alerts, cost_stop_topic, research_stop_topic = monitoring.build(self, env_config, live_strategies)
        cost.build(self, alerts, cost_stop_topic, research_stop_topic)
