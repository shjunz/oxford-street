"""
network_stack.py - The VPC, its two public subnets, the S3 gateway endpoint, the security groups and the oxs.local namespace.
"""

# The design is I1 (docs/3_architecture/Infra_architecture/I1_Network/I1-network.svg): no private subnet and no NAT
# Gateway (AD-4); S3 through the free gateway endpoint (AD-5); inbound blocked by security
# groups whose sources are security groups (AD-7); the gateway found by name (AD-6).

# %%
# Imports
import aws_cdk as cdk
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_servicediscovery as sd

from deploy_config import GATEWAY_PORTS, NAMESPACE

# %%
# Stack
class NetworkStack(cdk.Stack):
    """
    The network of every ECS task and service.

    Parameters
    ----------
    scope : Construct
        CDK app.
    construct_id : str
        Stack name.
    env_config : Environment
        Settings of the environment (deploy_config.Environment).
    **kwargs
        cdk.Stack options.

    Attributes
    ----------
    vpc : ec2.Vpc
        VPC oxs.
    task_sg : ec2.SecurityGroup
        sg-oxs-task: no inbound.
    research_sg : ec2.SecurityGroup
        sg-oxs-research: no inbound; sg-ib-gateway does not let it in (AD-63).
    gateway_sg : ec2.SecurityGroup
        sg-ib-gateway: TWS API ports from sg-oxs-task only.
    namespace : sd.PrivateDnsNamespace
        oxs.local.
    """

    def __init__(self, scope, construct_id, env_config, **kwargs):
        self._zones = [f"{env_config.region}{z}" for z in ("a", "b")]
        super().__init__(scope, construct_id, **kwargs)

        zones = self.availability_zones
        self.vpc = ec2.Vpc(
            self, "Vpc",
            vpc_name="oxs",
            ip_addresses=ec2.IpAddresses.cidr("10.0.0.0/16"),
            availability_zones=zones,
            nat_gateways=0,                                   # AD-4
            subnet_configuration=[ec2.SubnetConfiguration(
                name="public", subnet_type=ec2.SubnetType.PUBLIC, cidr_mask=24)],
            restrict_default_security_group=False)            # no custom resource; nothing uses it

        # Names of the subnets, their route tables and the Internet Gateway (AD-27)
        for zone, subnet in zip("ab", self.vpc.public_subnets):
            cdk.Tags.of(subnet).add("Name", f"subnet-public-{zone}")
            subnet.node.find_child("RouteTable").tags.set_tag("Name", f"rt-public-{zone}")
        self.vpc.node.find_child("IGW").tags.set_tag("Name", "igw-oxs")

        # S3 without leaving the AWS network, free (AD-5)
        endpoint = self.vpc.add_gateway_endpoint("S3", service=ec2.GatewayVpcEndpointAwsService.S3)
        cdk.Tags.of(endpoint).add("Name", "vpce-s3")

        # Tasks: nothing comes in; the name is a Name tag, EC2 refuses a GroupName starting sg- (AD-27)
        self.task_sg = ec2.SecurityGroup(
            self, "TaskSg", vpc=self.vpc,
            description="oxs-live, oxs-data-update: no inbound", allow_all_outbound=True)
        cdk.Tags.of(self.task_sg).add("Name", "sg-oxs-task")

        # oxs-research: nothing comes in, and the gateway is closed to it (AD-63)
        self.research_sg = ec2.SecurityGroup(
            self, "ResearchSg", vpc=self.vpc,
            description="oxs-research: no inbound, no access to ib-gateway", allow_all_outbound=True)
        cdk.Tags.of(self.research_sg).add("Name", "sg-oxs-research")

        # Gateway: only the TWS API ports, only from the tasks (AD-7)
        self.gateway_sg = ec2.SecurityGroup(
            self, "GatewaySg", vpc=self.vpc,
            description="ib-gateway: TWS API from sg-oxs-task only", allow_all_outbound=True)
        cdk.Tags.of(self.gateway_sg).add("Name", "sg-ib-gateway")
        for mode, port in GATEWAY_PORTS.items():
            self.gateway_sg.add_ingress_rule(self.task_sg, ec2.Port.tcp(port), f"TWS API {mode}")

        # ib-gateway.oxs.local (AD-6)
        self.namespace = sd.PrivateDnsNamespace(self, "Namespace", name=NAMESPACE, vpc=self.vpc,
                                                description="Private names of the oxs services")

    @property
    def availability_zones(self):
        """
        The two AZs a and b of the Region, written out so synth needs no AWS lookup.

        Returns
        -------
        zones : list of str
            e.g. eu-west-2a, eu-west-2b.
        """

        return self._zones
