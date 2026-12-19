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

from storage_stack import StorageStack, retained_prefixes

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
    The rules of D3.2. Only old gold versions are ever deleted.
    """

    rules = {r["Id"]: r for r in bucket["Properties"]["LifecycleConfiguration"]["Rules"]}
    assert rules["abort-multipart"]["AbortIncompleteMultipartUpload"] == {"DaysAfterInitiation": 7}
    assert rules["gold-old-versions"]["NoncurrentVersionExpiration"] == {"NoncurrentDays": 90}
    records, bronze = rules["records-strategy_example"], rules["bronze-ibkr"]
    assert records["Prefix"] == "strategy/strategy_example/records/"
    assert records["Transitions"] == [{"StorageClass": "STANDARD_IA", "TransitionInDays": 90}]
    assert bronze["Prefix"] == "providers/ibkr/bronze/"
    assert bronze["Transitions"] == [{"StorageClass": "STANDARD_IA", "TransitionInDays": 30},
                                     {"StorageClass": "GLACIER_IR", "TransitionInDays": 180}]
    expiring = [i for i, r in rules.items() if any("Expiration" in k for k in r)]
    assert expiring == ["gold-old-versions"]

def test_every_strategy_and_provider_has_a_rule(bucket):
    """
    One rule per strategy and provider in the repository.
    """

    prefixes = {r.get("Prefix") for r in bucket["Properties"]["LifecycleConfiguration"]["Rules"]}
    records, bronze = retained_prefixes()
    assert records and bronze and {*records.values(), *bronze.values()} <= prefixes
