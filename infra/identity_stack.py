"""
identity_stack.py - The task roles and the SSM connection settings.
"""

# The design is I4 and I5 (docs/3_architecture/Infra_architecture/I4_Identity/, I5_Security/). Fargate reads every
# login and connection setting with the task execution role before the container starts
# (AD-9); the code itself can only reach the bucket (AD-10).
#
# Two kinds of values are put in by hand once, so they are never in git:
#     /oxs/ibkr/{MODE}_TWS_USERID, _TWS_PASSWORD   SecureString, the IBKR login per trading mode
#                                                   (AD-56: ib-gateway reads the pair of trading_mode)
#     /oxs/ibkr/IBKR_{ACCOUNT}_ACCOUNT_ID           the paper account id DU..., one per account
# CloudFormation cannot create SecureString parameters, and the ACCOUNT_ID parameters are not
# in the template either, so a deploy never overwrites them.

# %%
# Imports
import aws_cdk as cdk
from aws_cdk import aws_iam as iam
from aws_cdk import aws_s3 as s3
from aws_cdk import aws_ssm as ssm

from deploy_config import DATA_TASK, GATEWAY, GATEWAY_HOST, RESEARCH_TASK, SSM_PREFIX, TRACE_LOG_GROUP, ssm_name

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
    """

    def __init__(self, scope, construct_id, env_config, **kwargs):
        super().__init__(scope, construct_id, **kwargs)

        # Connection settings that are not secret, one set per account (AD-9); ACCOUNT_ID is by hand
        for account, base in sorted(env_config.client_id_base.items()):
            values = {"HOST": GATEWAY_HOST, "PORT": str(env_config.gateway_port), "CLIENT_ID": str(base)}
            for key, value in values.items():
                ssm.StringParameter(self, f"{account}{key}", parameter_name=ssm_name(account, key),
                                    string_value=value, tier=ssm.ParameterTier.STANDARD)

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
