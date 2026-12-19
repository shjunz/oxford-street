"""
app.py - AWS CDK app of Oxford Street. Run through the CDK CLI from infra/.
"""

# %%
# Imports
import aws_cdk as cdk

from storage_stack import StorageStack

# %%
# App
app = cdk.App()                                           # 整个 CDK 程序的根
StorageStack(
    app, "oxs-storage",                                   # 挂在 app 下，stack 名为 oxs-storage
    bucket_name=app.node.try_get_context("bucket_name"),  # 命令行 -c bucket_name=桶名，没传就是 None
    termination_protection=True)                          # 防止误删 stack
app.synth()                                               # 生成 CloudFormation 模板
