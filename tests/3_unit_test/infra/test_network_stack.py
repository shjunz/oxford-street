"""
test_network_stack.py - Unit tests of infra/network_stack.py: the VPC, security groups and namespace of I1.
"""

# %%
# Imports
import pytest

# %%
# Network

# Template of the network stack
@pytest.fixture
def network(synth, make_env):
    """
    The synthesized oxs-network template.
    """

    return synth(make_env())["network"]

def test_public_subnets_only(network, resources):
    """
    Two public subnets in AZ a and b, and no NAT Gateway (AD-4).
    """

    subnets = resources(network, "AWS::EC2::Subnet").values()
    assert sorted(s["Properties"]["AvailabilityZone"] for s in subnets) == ["eu-west-2a", "eu-west-2b"]
    assert all(s["Properties"]["MapPublicIpOnLaunch"] for s in subnets)
    names = sorted(t["Value"] for s in subnets for t in s["Properties"]["Tags"] if t["Key"] == "Name")
    assert names == ["subnet-public-a", "subnet-public-b"]
    assert not resources(network, "AWS::EC2::NatGateway")

def test_s3_goes_through_the_gateway_endpoint(network, resources):
    """
    One S3 gateway endpoint (AD-5).
    """

    endpoint, = resources(network, "AWS::EC2::VPCEndpoint").values()
    assert endpoint["Properties"]["VpcEndpointType"] == "Gateway"
    assert "s3" in str(endpoint["Properties"]["ServiceName"])

def test_gateway_only_takes_tws_api_from_the_tasks(network, resources):
    """
    sg-ib-gateway lets in 4003 / 4004 from sg-oxs-task only; sg-oxs-task and sg-oxs-research
    let in nothing, and sg-oxs-research cannot reach the gateway (AD-7, AD-63).
    """

    sgs = resources(network, "AWS::EC2::SecurityGroup")
    groups = {t["Value"]: k for k, g in sgs.items() for t in g["Properties"]["Tags"] if t["Key"] == "Name"}
    assert set(groups) == {"sg-oxs-task", "sg-ib-gateway", "sg-oxs-research"}
    # EC2 refuses a GroupName starting sg-; the name lives in the Name tag (AD-27)
    assert all("GroupName" not in g["Properties"] for g in sgs.values())
    rules = list(resources(network, "AWS::EC2::SecurityGroupIngress").values())
    assert sorted(r["Properties"]["FromPort"] for r in rules) == [4003, 4004]
    assert [(r["Properties"]["GroupId"], r["Properties"]["SourceSecurityGroupId"]) for r in rules] == [
        ({"Fn::GetAtt": [groups["sg-ib-gateway"], "GroupId"]}, {"Fn::GetAtt": [groups["sg-oxs-task"], "GroupId"]})] * 2
    assert [name for name in ("sg-oxs-task", "sg-oxs-research")
            if "SecurityGroupIngress" in network["Resources"][groups[name]]["Properties"]] == []

def test_private_namespace(network, resources):
    """
    The gateway's name lives in oxs.local (AD-6).
    """

    namespace, = resources(network, "AWS::ServiceDiscovery::PrivateDnsNamespace").values()
    assert namespace["Properties"]["Name"] == "oxs.local"
