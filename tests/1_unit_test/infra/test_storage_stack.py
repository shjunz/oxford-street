"""
test_storage_stack.py - Unit tests of infra/storage_stack.py: the CloudFormation
template of the S3 bucket.
"""

# %%
# Imports
import shutil

import pytest

cdk = pytest.importorskip("aws_cdk")
if shutil.which("node") is None:
    pytest.skip("CDK needs Node.js", allow_module_level=True)

from aws_cdk.assertions import Template

from storage_stack import StorageStack

# %%
# Template

# Template of the stack
@pytest.fixture(scope="module")
def bucket():
    """
    The bucket resource of the synthesized template.
    """

    template = Template.from_stack(StorageStack(cdk.App(), "test")).to_json()
    resource, = (r for r in template["Resources"].values() if r["Type"] == "AWS::S3::Bucket")

    return resource

def test_bucket_is_private_versioned_and_kept(bucket):
    """
    Versioning, SSE-S3, no public access, and the bucket survives the stack.
    """

    properties = bucket["Properties"]
    assert bucket["DeletionPolicy"] == bucket["UpdateReplacePolicy"] == "Retain"
    assert properties["VersioningConfiguration"] == {"Status": "Enabled"}
    encryption, = properties["BucketEncryption"]["ServerSideEncryptionConfiguration"]
    assert encryption["ServerSideEncryptionByDefault"] == {"SSEAlgorithm": "AES256"}
    assert set(properties["PublicAccessBlockConfiguration"].values()) == {True}

def test_retention_rules(bucket):
    """
    The rules of D3.1: old gold and feature versions are deleted after 30 days, the Fed news full text
    after 15 days (AD-62), and no file changes its storage class.
    """

    rules = {r["Id"]: r for r in bucket["Properties"]["LifecycleConfiguration"]["Rules"]}
    assert rules["abort-multipart"]["AbortIncompleteMultipartUpload"] == {"DaysAfterInitiation": 7}
    expiring = {r["Prefix"]: r["NoncurrentVersionExpiration"] for i, r in rules.items() if i != "abort-multipart"}
    assert expiring == {
        "gold/": {"NoncurrentDays": 30},
        "feature/": {"NoncurrentDays": 30},
        "providers/fed/bronze/news/": {"NoncurrentDays": 1},
    }
    assert {r["Prefix"]: r["ExpirationInDays"] for r in rules.values() if "ExpirationInDays" in r} == {
        "providers/fed/bronze/news/": 15
    }
    assert not any("Transitions" in r for r in rules.values())
