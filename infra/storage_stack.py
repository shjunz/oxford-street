"""
storage_stack.py - The S3 bucket of all data and records, with its retention rules.
"""

# The rules are D3.2 (docs/D4_architecture/D3_physical/D3-2-retention.svg).
# S3 lifecycle filters have no wildcards, so strategy/*/records/ and
# providers/*/bronze/ become one rule per strategy and provider in the
# repository: deploy again after adding one.

# %%
# Imports
from pathlib import Path

import aws_cdk as cdk
from aws_cdk import aws_s3 as s3

# %%
# Constants

# Repository root
ROOT = Path(__file__).resolve().parents[1]

# %%
# Prefixes

# Strategies and data providers in the repository
def retained_prefixes(root=ROOT):
    """
    Key prefixes of the records of each strategy and the bronze files of each
    data provider.

    Parameters
    ----------
    root : Path
        Repository root.

    Returns
    -------
    records : dict of str to str
        strategy/{name}/records/ per strategy name.
    bronze : dict of str to str
        providers/{provider}/bronze/ per provider name.
    """

    # 有 config.yaml 的策略文件夹名
    strategies = sorted(p.parent.name for p in (root / "strategy").glob("*/config.yaml"))
    # 有 metadata/provider.yaml 的供应商文件夹名
    providers = sorted(p.parents[1].name
                       for p in (root / "src" / "oxs" / "etl" / "provider").glob("*/metadata/provider.yaml"))

    return ({n: f"strategy/{n}/records/" for n in strategies},   # 策略名 -> 运行记录的前缀
            {n: f"providers/{n}/bronze/" for n in providers})    # 供应商名 -> bronze 文件的前缀

# %%
# Stack
class StorageStack(cdk.Stack):
    """
    One versioned, encrypted, private bucket that outlives the stack.

    Parameters
    ----------
    scope : Construct
        CDK app.
    construct_id : str
        Stack name.
    bucket_name : str or None
        Bucket name. Chosen by CloudFormation if None.
    **kwargs
        cdk.Stack options.
    """

    def __init__(self, scope, construct_id, bucket_name=None, **kwargs):
        super().__init__(scope, construct_id, **kwargs)

        records, bronze = retained_prefixes()   # 每个策略、每个供应商的前缀
        days = cdk.Duration.days                # 简写：days(7) 就是 7 天
        # 生命周期规则：文件放了多少天后怎么处理
        rules = [
            # 没传完的分段上传，7 天后清理
            s3.LifecycleRule(id="abort-multipart", abort_incomplete_multipart_upload_after=days(7)),
            # Replaced gold files: rebuilt from bronze if ever needed
            # gold 被覆盖的旧版本，90 天后删除；当前版本不动
            s3.LifecycleRule(id="gold-old-versions", prefix="gold/", noncurrent_version_expiration=days(90)),
            # Records and ledgers: never expire, old versions included
            # 每个策略一条规则：运行记录 90 天后转低频存储，不删除
            *(s3.LifecycleRule(id=f"records-{name}", prefix=prefix, transitions=[
                s3.Transition(storage_class=s3.StorageClass.INFREQUENT_ACCESS, transition_after=days(90))])
              for name, prefix in records.items()),
            # Bronze: never expires
            # 每个供应商一条规则：30 天后转低频存储，180 天后转 Glacier 即时读取，不删除
            *(s3.LifecycleRule(id=f"bronze-{name}", prefix=prefix, transitions=[
                s3.Transition(storage_class=s3.StorageClass.INFREQUENT_ACCESS, transition_after=days(30)),
                s3.Transition(storage_class=s3.StorageClass.GLACIER_INSTANT_RETRIEVAL, transition_after=days(180))])
              for name, prefix in bronze.items()),
        ]

        # SSE-S3 rather than KMS: oxs.storage relies on an object's ETag being its MD5
        self.bucket = s3.Bucket(
            self, "Data",                                        # 属于这个 stack，内部代号 Data
            bucket_name=bucket_name,                             # 桶名，None 时由 CloudFormation 取名
            versioned=True,                                      # 保留旧版本
            encryption=s3.BucketEncryption.S3_MANAGED,           # AWS 自动加密
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,  # 禁止公开访问
            enforce_ssl=True,                                    # 只接受 HTTPS
            removal_policy=cdk.RemovalPolicy.RETAIN,             # 删 stack 时不删桶
            lifecycle_rules=rules)                               # 上面的规则
        # 部署后输出桶名，填进环境变量 OXS_S3_BUCKET
        cdk.CfnOutput(self, "BucketName", value=self.bucket.bucket_name, description="Value of OXS_S3_BUCKET")
