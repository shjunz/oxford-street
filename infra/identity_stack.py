"""
identity_stack.py - Stack oxs-identity: the task roles, the groups of the people who sign in, and the SSM
connection settings (security.py).
"""

# The design is I4 and I5 (docs/3_architecture/Infra_architecture/I4_Identity/, I5_Security/). Fargate reads every
# login and connection setting with the task execution role before the container starts
# (AD-9); the code itself can only reach the bucket (AD-10).
# People get their permissions from two groups (AD-70); their users and passwords are created by hand in the
# console, never here.
# The settings themselves, and which ones are put in by hand, are in security.py.

# %%
# Imports
import aws_cdk as cdk
from aws_cdk import aws_iam as iam
from aws_cdk import aws_s3 as s3

import security
from deploy_config import (DATA_TASK, FOUNDER_GROUP, GATEWAY, RESEARCH_TASK, REVIEWER_GROUP, SSM_PREFIX,
                           TRACE_LOG_GROUP)

# %%
# Constants

# S3 prefixes of oxs-research (AD-63): it reads the Fed news and the gold (the agent's price_history tool),
# and reads and writes research/
RESEARCH_READS = ["providers/fed/*", "gold/*"]
RESEARCH_WRITES = "research/*"

# S3 prefixes of oxs-live (AD-10): rebalance updates the data before it trades (providers/, gold/), reads the
# shared features through the strategy's data.py, and owns strategy/ (records, deployments) and accounts/
LIVE_READS = ["feature/*"]
LIVE_WRITES = ["providers/*", "gold/*", "strategy/*", "accounts/*"]

# S3 prefixes of oxs-data-update (AD-10): data_update writes bronze, gold and the shared features,
# data_update_fed writes the Fed news and its index; it never touches strategy/ or accounts/
DATA_WRITES = ["providers/*", "gold/*", "feature/*", "research/news/*"]

# AWS managed policies of oxs-founder (AD-70): see everything, run `aws login`, change their own password
FOUNDER_POLICIES = ["ReadOnlyAccess", "SignInLocalDevelopmentAccess", "IAMUserChangePassword"]

# S3 prefix oxs-hypothesis-reviewer writes (AD-70): the decisions of `oxs.agent_hypothesis review`
REVIEW_WRITES = "research/hypothesis_review/*"

# %%
# Stack
class IdentityStack(cdk.Stack):
    """
    Who may do what, and the settings Fargate injects into the containers.

    Parameters
    ----------
    scope : Construct
        CDK app.
    construct_id : str
        Stack name.
    env_config : Environment
        Settings of the environment; client_id_base gives the accounts.
    **kwargs
        cdk.Stack options.

    Attributes
    ----------
    execution_role : iam.Role
        oxs-task-execution: pulls images, writes logs, reads /oxs/ibkr/* (logins included).
    task_role : iam.Role
        oxs (oxs-live): reads and writes providers/, gold/, strategy/, accounts/; reads feature/.
    data_role : iam.Role
        oxs-data-update: reads and writes providers/, gold/, feature/, research/news/.
    research_role : iam.Role
        oxs-research: reads providers/fed/ and gold/, reads and writes research/, calls the
        Bedrock model of the hypothesis config (AD-61, AD-63), writes its spans (AD-67).
    gateway_role : iam.Role
        ib-gateway: no permissions.
    founder_group : iam.Group
        oxs-founder: reads everything except the values of the SSM parameters (AD-70).
    reviewer_group : iam.Group
        oxs-hypothesis-reviewer: writes research/hypothesis_review/ (AD-70).
    """

    def __init__(self, scope, construct_id, env_config, **kwargs):
        super().__init__(scope, construct_id, **kwargs)

        # Connection settings Fargate injects into the containers (I5)
        security.build(self, env_config)

        # Task execution role: only used to start the containers
        self.execution_role = iam.Role(
            self, "ExecutionRole", role_name="oxs-task-execution",
            assumed_by=iam.ServicePrincipal("ecs-tasks.amazonaws.com"),
            managed_policies=[iam.ManagedPolicy.from_aws_managed_policy_name(
                "service-role/AmazonECSTaskExecutionRolePolicy")])
        # SecureString values use the AWS managed key aws/ssm, which needs no kms:Decrypt grant
        self.execution_role.add_to_policy(iam.PolicyStatement(
            actions=["ssm:GetParameters"],
            resources=[self.format_arn(service="ssm", resource="parameter",
                                       resource_name=SSM_PREFIX.strip("/") + "/*")]))

        # Task roles of oxs-live and oxs-data-update: only the prefixes each one uses (AD-10);
        # listing the bucket is allowed so that a missing file reads as missing, not as denied
        bucket = s3.Bucket.from_bucket_name(self, "Bucket", env_config.bucket_name)
        self.task_role = iam.Role(self, "TaskRole", role_name="oxs",
                                  assumed_by=iam.ServicePrincipal("ecs-tasks.amazonaws.com"))
        for prefix in LIVE_READS:
            bucket.grant_read(self.task_role, prefix)
        for prefix in LIVE_WRITES:
            bucket.grant_read_write(self.task_role, prefix)
        self.data_role = iam.Role(self, "DataRole", role_name=DATA_TASK,
                                  assumed_by=iam.ServicePrincipal("ecs-tasks.amazonaws.com"))
        for prefix in DATA_WRITES:
            bucket.grant_read_write(self.data_role, prefix)

        # Task role of oxs-research: three prefixes of the bucket and one Bedrock model (AD-61, AD-63);
        # listing the bucket is allowed so that a missing file reads as missing, not as denied
        self.research_role = iam.Role(self, "ResearchRole", role_name=RESEARCH_TASK,
                                      assumed_by=iam.ServicePrincipal("ecs-tasks.amazonaws.com"))
        for prefix in RESEARCH_READS:
            bucket.grant_read(self.research_role, prefix)
        bucket.grant_read_write(self.research_role, RESEARCH_WRITES)
        self.research_role.add_to_policy(iam.PolicyStatement(
            actions=["bedrock:InvokeModel"], resources=[research_model_arn(self)]))
        # Its spans: X-Ray takes them without a resource and writes them with this role into one log group (AD-67)
        self.research_role.add_to_policy(iam.PolicyStatement(actions=["xray:PutTraceSegments"], resources=["*"]))
        self.research_role.add_to_policy(iam.PolicyStatement(
            actions=["logs:CreateLogStream", "logs:PutLogEvents"],
            resources=[self.format_arn(service="logs", resource="log-group", resource_name=TRACE_LOG_GROUP + suffix,
                                       arn_format=cdk.ArnFormat.COLON_RESOURCE_NAME) for suffix in ("", ":*")]))

        # Task role of the gateway: no permissions
        self.gateway_role = iam.Role(self, "GatewayRole", role_name=GATEWAY,
                                     assumed_by=iam.ServicePrincipal("ecs-tasks.amazonaws.com"))

        # Founders see everything and change nothing (AD-70). ReadOnlyAccess would also read the IBKR logins,
        # so every parameter is denied: a read by path is checked against the path, not the parameter names
        self.founder_group = iam.Group(
            self, "FounderGroup", group_name=FOUNDER_GROUP,
            managed_policies=[iam.ManagedPolicy.from_aws_managed_policy_name(name) for name in FOUNDER_POLICIES])
        self.founder_group.add_to_policy(iam.PolicyStatement(
            effect=iam.Effect.DENY, actions=["ssm:GetParameter*"], resources=["*"]))

        # The reviewer of the hypotheses also adds decisions, and cannot delete them (AD-70)
        self.reviewer_group = iam.Group(self, "ReviewerGroup", group_name=REVIEWER_GROUP)
        self.reviewer_group.add_to_policy(iam.PolicyStatement(
            actions=["s3:PutObject"], resources=[bucket.arn_for_objects(REVIEW_WRITES)]))

# %%
# Bedrock model of oxs-research
def research_model_arn(stack):
    """
    ARN of the foundation model in src/oxs/agent_hypothesis/config.yaml.

    Parameters
    ----------
    stack : cdk.Stack
        Stack that formats the ARN.

    Returns
    -------
    arn : str
        arn:aws:bedrock:{region}::foundation-model/{model}.
    """

    from oxs.agent_hypothesis.common.llm import load_config

    config = load_config()

    return stack.format_arn(service="bedrock", region=config["region"], account="", resource="foundation-model",
                            resource_name=config["model"])
