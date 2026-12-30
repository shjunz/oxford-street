"""
storage_stack.py - The S3 bucket of all data and records, with its retention rules.
"""

# The rules are D3.1 (docs/3_architecture/Data_architecture/D3_physical/D3-1-storage-layout.svg).
# Files are written in the Standard storage class, except research/news/, which oxs.runtime.storage writes
# straight to Glacier Instant Retrieval (AD-62): the files are small, and S3 does not move objects under
# 128 KB to a cheaper class by default.

# %%
# Imports
import aws_cdk as cdk
from aws_cdk import aws_s3 as s3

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

        days = cdk.Duration.days                # 简写：days(7) 就是 7 天
        # 生命周期规则：文件放了多少天后怎么处理
        rules = [
            # 没传完的分段上传，7 天后清理
            s3.LifecycleRule(id="abort-multipart", abort_incomplete_multipart_upload_after=days(7)),
            # Replaced gold files: rebuilt from bronze if ever needed
            # gold 被覆盖的旧版本，30 天后删除；当前版本不动
            s3.LifecycleRule(id="gold-old-versions", prefix="gold/", noncurrent_version_expiration=days(30)),
            # Replaced feature files: rebuilt from gold if ever needed
            # feature 被覆盖的旧版本，30 天后删除；当前版本不动
            s3.LifecycleRule(id="feature-old-versions", prefix="feature/", noncurrent_version_expiration=days(30)),
            # News full text: 15 days are enough to summarize and rerun; the index and summaries stay (AD-62)
            # 新闻全文 15 天后删除；同一天重写留下的旧版本 1 天后删除
            s3.LifecycleRule(id="fed-news-full-text", prefix="providers/fed/bronze/news/", expiration=days(15),
                             noncurrent_version_expiration=days(1)),
        ]

        # SSE-S3 rather than KMS: oxs.runtime.storage relies on an object's ETag being its MD5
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
