"""
identity_stack.py - The task roles, the IBKR secret and the SSM connection settings.
"""

# The design is I3 (docs/architecture/Infra_architecture/I3-identity-secrets.svg). Fargate reads every
# secret and connection setting with the task execution role before the container starts
# (AD-9); the code itself can only reach the bucket (AD-10).
#
# Two values are put in by hand once, so they are never in git:
#     the secret oxs/ibkr/credentials           {"paper_username": ..., "paper_password": ...,
#                                               "live_username": ..., "live_password": ...}
#                                               (AD-56: ib-gateway reads the pair of trading_mode)
#     /oxs/ibkr/IBKR_{ACCOUNT}_ACCOUNT_ID       the paper account id DU..., one per account
# CloudFormation never overwrites them: the secret's value is only generated on creation, and
# the ACCOUNT_ID parameters are not in the template.

# %%
# Imports
import aws_cdk as cdk
from aws_cdk import aws_iam as iam
from aws_cdk import aws_s3 as s3
from aws_cdk import aws_secretsmanager as secretsmanager
from aws_cdk import aws_ssm as ssm

from deploy_config import GATEWAY, GATEWAY_HOST, SSM_PREFIX, ssm_name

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
        oxs-task-execution: pulls images, writes logs, reads the secret and /oxs/ibkr/*.
    task_role : iam.Role
        oxs: reads and writes the one bucket.
    gateway_role : iam.Role
        ib-gateway: no permissions.
    secret : secretsmanager.Secret
        oxs/ibkr/credentials.
    """

    def __init__(self, scope, construct_id, env_config, **kwargs):
        super().__init__(scope, construct_id, **kwargs)

        # Secret with the IBKR user name and password; the generated value is replaced by hand
        self.secret = secretsmanager.Secret(
            self, "IbkrCredentials", secret_name=env_config.secret_name,
            description="IBKR user name and password of IB Gateway: put the real values in by hand",
            generate_secret_string=secretsmanager.SecretStringGenerator(
                secret_string_template='{"username": "set-me"}', generate_string_key="password"),
            removal_policy=cdk.RemovalPolicy.RETAIN)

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
        self.secret.grant_read(self.execution_role)
        self.execution_role.add_to_policy(iam.PolicyStatement(
            actions=["ssm:GetParameters"],
            resources=[self.format_arn(service="ssm", resource="parameter",
                                       resource_name=SSM_PREFIX.strip("/") + "/*")]))

        # Task role of oxs-live and oxs-data-update: the bucket and nothing else (AD-10)
        self.task_role = iam.Role(self, "TaskRole", role_name="oxs",
                                  assumed_by=iam.ServicePrincipal("ecs-tasks.amazonaws.com"))
        bucket = s3.Bucket.from_bucket_name(self, "Bucket", env_config.bucket_name)
        bucket.grant_read_write(self.task_role)

        # Task role of the gateway: no permissions
        self.gateway_role = iam.Role(self, "GatewayRole", role_name=GATEWAY,
                                     assumed_by=iam.ServicePrincipal("ecs-tasks.amazonaws.com"))
