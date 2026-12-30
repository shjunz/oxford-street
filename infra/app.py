"""
app.py - AWS CDK app of Oxford Street. Run through the CDK CLI from infra/ with -c env=prod or -c env=dev.
"""

# Stacks (AD-25, docs/3_architecture/Infra_architecture/I2_Compute/README.md 3):
#     oxs-storage    S3 bucket                                       (already deployed)
#     oxs-network    VPC, subnets, S3 gateway endpoint, security groups, oxs.local
#     oxs-identity   roles, the SSM connection settings (the logins are put in by hand)
#     oxs-compute    ECS cluster, ECR, task definitions, ib-gateway, EventBridge schedule groups oxs-live-sg
#                    and oxs-research-sg and their schedules
#     oxs-ops        alerts, dashboards OXS-Infra and OXS-Strategy, budgets oxs-live-budget and oxs-research-budget,
#                    Lambdas oxs-cost-stop and oxs-research-stop (deployed after oxs-compute: its metric filters sit on
#                    the log groups oxs-compute creates; reads strategy/deployments.yaml and strategy/*/config.yaml)

# %%
# Imports
import aws_cdk as cdk

from compute_stack import ComputeStack
from deploy_config import deployed_strategies, environment, image_tag
from identity_stack import IdentityStack
from network_stack import NetworkStack
from ops_stack import OpsStack
from storage_stack import StorageStack

# %%
# App
app = cdk.App()                                                # 整个 CDK 程序的根
env = environment(app.node)                                    # -c env=prod 选出 cdk.json 里的一组设置
aws = cdk.Environment(account=env.account, region=env.region)  # 部署到哪个账号、哪个 Region（AD-41）
strategies = deployed_strategies()                             # strategy/deployments.yaml 里占着账户的 deployment

StorageStack(app, env.stack("storage"), bucket_name=env.bucket_name, env=aws,
             termination_protection=True)                      # 防止误删 stack
network = NetworkStack(app, env.stack("network"), env, env=aws)
identity = IdentityStack(app, env.stack("identity"), env, env=aws)
compute = ComputeStack(app, env.stack("compute"), env, network, identity, strategies, image_tag(app.node), env=aws)
ops = OpsStack(app, env.stack("ops"), env, env=aws,           # 只给 schedule 已启用的 deployment 做 metric 和回撤 alarm
               live_strategies=[s for s in strategies if env.schedules_enabled and s.paper["enabled"]])
ops.add_stack_dependency(compute)                              # metric filter 挂在 compute 建的 log group 上，没有引用，CDK 不会自己排顺序
app.synth()                                                    # 生成 CloudFormation 模板
