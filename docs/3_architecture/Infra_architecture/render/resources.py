"""
resources.py - Write the resource table of each Infra domain README from the CloudFormation templates of `cdk synth`.

Every resource of infra/cdk.out/*.template.json goes in the README of one domain folder (I1_Network/ ... I7_Cost/), one
row each: AWS service, resource type, name, key settings and the CDK file that defines it. The table sits between the
markers <!-- resources:start --> and <!-- resources:end -->; everything else in the README is kept. Account ids and
e-mail addresses never reach the table (AD-42): a 12-digit number becomes <account>, an address becomes <e-mail>.
Run by `make infra-resources` (and so `make infra-diagrams`) right after `cdk synth`; a resource type with no domain
stops the run, so a new kind of resource cannot be left out.

    uv run --no-project python docs/3_architecture/Infra_architecture/render/resources.py <repo root>
"""

# %%
# Imports
import json
import re
import sys
from pathlib import Path

# %%
# Domains

INFRA_DOCS = Path("docs/3_architecture/Infra_architecture")
CDK_OUT = Path("infra/cdk.out")
START, END = "<!-- resources:start -->", "<!-- resources:end -->"
# Resource type prefix -> (domain folder, AWS service)
DOMAINS = {
    "AWS::EC2::": ("I1_Network", "VPC"),
    "AWS::ServiceDiscovery::": ("I1_Network", "Cloud Map"),
    "AWS::ECS::": ("I2_Compute", "ECS"),
    "AWS::ECR::": ("I2_Compute", "ECR"),
    "AWS::Scheduler::": ("I2_Compute", "EventBridge Scheduler"),
    "AWS::S3::": ("I3_Storage", "S3"),
    "AWS::IAM::": ("I4_Identity", "IAM"),
    "AWS::SSM::": ("I5_Security", "SSM Parameter Store"),
    "AWS::Logs::": ("I6_Monitoring", "CloudWatch Logs"),
    "AWS::Events::": ("I6_Monitoring", "EventBridge"),
    "AWS::CloudWatch::": ("I6_Monitoring", "CloudWatch"),
    "AWS::SNS::": ("I6_Monitoring", "SNS"),
    "AWS::Lambda::": ("I6_Monitoring", "Lambda"),
    "AWS::Budgets::": ("I7_Cost", "AWS Budgets"),
}
SKIPPED = {"AWS::CDK::Metadata"}
# Stack -> CDK file; some resource types are in another file than the rest of their stack (AD-69)
STACK_FILES = {
    "oxs-storage": "storage_stack.py",
    "oxs-network": "network_stack.py",
    "oxs-identity": "identity_stack.py",
    "oxs-compute": "compute_stack.py",
    "oxs-ops": "monitoring.py",
}
TYPE_FILES = {
    "AWS::CloudWatch::Dashboard": ["dashboards.py"],
    "AWS::Lambda::Function": ["monitoring.py", "cost_stop.py"],
    "AWS::SSM::Parameter": ["security.py"],
    "AWS::Budgets::Budget": ["cost.py"],
}
# Property that holds the physical name, per resource type
NAME_KEYS = ["ClusterName", "RepositoryName", "Family", "ServiceName", "LogGroupName", "RoleName", "Name",
             "BucketName", "TopicName", "FunctionName", "AlarmName", "DashboardName"]


# %%
# Reading values

def tag_name(props):
    """
    Value of the Name tag, or None.
    """
    for tag in props.get("Tags") or []:
        if isinstance(tag, dict) and tag.get("Key") == "Name":
            return tag.get("Value")
    return None


def physical_name(resource, logical_id):
    """
    Name a person sees in the console: the name property, the Name tag, or the construct path.

    Parameters
    ----------
    resource : dict
        One entry of a template's Resources.
    logical_id : str
        Its logical id, used when nothing else names it.

    Returns
    -------
    name : str
        Name of the resource.
    """
    props = resource.get("Properties", {})
    if resource["Type"] == "AWS::IAM::Group":
        return props["GroupName"]
    if resource["Type"] == "AWS::Budgets::Budget":
        return props["Budget"].get("BudgetName", logical_id)
    for key in NAME_KEYS:
        if isinstance(props.get(key), str):
            return props[key]
    if tag_name(props):
        return tag_name(props)
    path = resource.get("Metadata", {}).get("aws:cdk:path", logical_id)
    return "/".join(path.split("/")[1:]) or logical_id


def show(value, names):
    """
    Short text of a template value: names for Ref and GetAtt, joined parts for Join, "…" for other intrinsics.

    Parameters
    ----------
    value : object
        A property value, possibly an intrinsic function.
    names : dict
        Logical id -> physical name of every resource in every template.

    Returns
    -------
    text : str
        Text for the table.
    """
    if isinstance(value, dict):
        if "Ref" in value:
            return names.get(value["Ref"], value["Ref"].removeprefix("AWS::"))
        if "Fn::GetAtt" in value:
            return names.get(value["Fn::GetAtt"][0], value["Fn::GetAtt"][0])
        if "Fn::Join" in value:
            return "".join(show(part, names) for part in value["Fn::Join"][1])
        if "Fn::ImportValue" in value:
            return "（另一个 stack）"
        return "…"
    if isinstance(value, list):
        return "、".join(show(item, names) for item in value)
    return str(value)


def on(flag):
    """
    "开" or "关" for a flag.
    """
    return "开" if flag else "关"


def as_list(value):
    """
    A value as a list: None -> [], a single value -> [value].
    """
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def services(document):
    """
    AWS services named as principals in a policy document, without ".amazonaws.com".
    """
    found = {p for s in document.get("Statement", []) for p in as_list((s.get("Principal") or {}).get("Service"))}
    return "、".join(sorted(p.removesuffix(".amazonaws.com") for p in found)) or "—"


# %%
# Key settings

def network_settings(kind, get, names):
    """
    Key settings of a VPC or Cloud Map resource, or None for another type.
    """
    if kind == "AWS::EC2::VPC":
        return f"{get('CidrBlock')}；DNS 解析 {on(get('EnableDnsSupport'))}、DNS 主机名 {on(get('EnableDnsHostnames'))}"
    if kind == "AWS::EC2::Subnet":
        return f"{get('AvailabilityZone')}，{get('CidrBlock')}；启动时给 public IP：{on(get('MapPublicIpOnLaunch'))}"
    if kind == "AWS::EC2::Route":
        target = get("GatewayId") or get("NatGatewayId") or get("VpcEndpointId")
        return f"{get('DestinationCidrBlock')} → {show(target, names)}"
    if kind == "AWS::EC2::SubnetRouteTableAssociation":
        return f"subnet {show(get('SubnetId'), names)} 用这张路由表"
    if kind == "AWS::EC2::VPCGatewayAttachment":
        return f"Internet Gateway {show(get('InternetGatewayId'), names)} 挂到 VPC {show(get('VpcId'), names)}"
    if kind == "AWS::EC2::VPCEndpoint":
        service = show(get("ServiceName"), names).rsplit(".", 1)[-1]
        return f"{get('VpcEndpointType')} endpoint，service {service}；写进 {len(get('RouteTableIds') or [])} 张路由表"
    if kind == "AWS::EC2::SecurityGroup":
        egress = "全部放行" if any(r.get("CidrIp") == "0.0.0.0/0" and r.get("IpProtocol") == "-1"
                                   for r in get("SecurityGroupEgress") or []) else "按规则"
        return f"{get('GroupDescription')}；outbound {egress}"
    if kind == "AWS::EC2::SecurityGroupIngress":
        return (f"{show(get('GroupId'), names)} 放行来源 {show(get('SourceSecurityGroupId'), names)}，"
                f"{get('IpProtocol')} {get('FromPort')}（{get('Description')}）")
    if kind == "AWS::ServiceDiscovery::PrivateDnsNamespace":
        return f"private DNS namespace，只有 VPC {show(get('Vpc'), names)} 能查"
    if kind == "AWS::ServiceDiscovery::Service":
        records = (get("DnsConfig") or {}).get("DnsRecords", [])
        return "、".join(f"{r['Type']} record，TTL {r['TTL']} 秒" for r in records) or "—"
    return None


def compute_settings(kind, get, names):
    """
    Key settings of an ECS, ECR or EventBridge Scheduler resource, or None for another type.
    """
    if kind == "AWS::ECS::TaskDefinition":
        arch = (get("RuntimePlatform") or {}).get("CpuArchitecture", "—")
        return (f"{int(get('Cpu')) / 1024:g} vCPU / {int(get('Memory')) / 1024:g} GB，{arch}；"
                f"{len(get('ContainerDefinitions') or [])} 个 container")
    if kind == "AWS::ECS::Service":
        deploy = get("DeploymentConfiguration") or {}
        return (f"desired count {get('DesiredCount')}；minimumHealthyPercent {deploy.get('MinimumHealthyPercent')}、"
                f"maximumPercent {deploy.get('MaximumPercent')}")
    if kind == "AWS::ECR::Repository":
        policy = (get("LifecyclePolicy") or {}).get("LifecyclePolicyText", '{"rules": []}')
        keep = "；".join(r.get("description", "") for r in json.loads(policy)["rules"]) or "没有 lifecycle rule"
        return f"tag {get('ImageTagMutability') or 'MUTABLE'}；{keep}"
    if kind == "AWS::Scheduler::Schedule":
        return (f"{get('ScheduleExpression')}（{get('ScheduleExpressionTimezone') or 'UTC'}），{get('State')}；"
                f"{get('Description') or ''}")
    return None


def access_settings(kind, get, names):
    """
    Key settings of an S3, IAM or SSM resource, or None for another type.
    """
    if kind == "AWS::S3::Bucket":
        versioning = (get("VersioningConfiguration") or {}).get("Status", "Off")
        sse = ((get("BucketEncryption") or {}).get("ServerSideEncryptionConfiguration") or [{}])[0]
        algorithm = sse.get("ServerSideEncryptionByDefault", {}).get("SSEAlgorithm", "—")
        block = get("PublicAccessBlockConfiguration") or {}
        rules = "、".join(r.get("Id", "") for r in (get("LifecycleConfiguration") or {}).get("Rules", []))
        return (f"versioning {versioning}，{'SSE-S3' if algorithm == 'AES256' else algorithm}，"
                f"禁止公开访问 {on(block and all(block.values()))}；lifecycle rule {rules or '无'}")
    if kind == "AWS::S3::BucketPolicy":
        denies = [s for s in (get("PolicyDocument") or {}).get("Statement", []) if s.get("Effect") == "Deny"]
        return "拒绝不用 HTTPS 的请求" if denies else "—"
    if kind == "AWS::IAM::Role":
        return f"给 {services(get('AssumeRolePolicyDocument') or {})} 用"
    if kind == "AWS::IAM::Policy":
        statements = (get("PolicyDocument") or {}).get("Statement", [])
        allowed, denied = (sorted({a for s in statements if s.get("Effect") == effect for a in as_list(s.get("Action"))})
                           for effect in ("Allow", "Deny"))
        rules = "；".join(filter(None, ["、".join(allowed), "拒绝 " + "、".join(denied) if denied else ""]))
        return f"挂在 {show(get('Roles') or get('Groups'), names)}；{rules}"
    if kind == "AWS::IAM::Group":
        managed = [show(arn, names).rsplit("/", 1)[-1] for arn in as_list(get("ManagedPolicyArns"))]
        return f"AWS 自带的 policy：{'、'.join(managed) or '无'}"
    if kind == "AWS::SSM::Parameter":
        return f"{get('Type')}，{get('Tier')}；值 {get('Value')}"
    return None


def ops_settings(kind, get, names, props):
    """
    Key settings of a monitoring or cost resource, or None for another type.
    """
    if kind == "AWS::Logs::LogGroup":
        return f"保留 {get('RetentionInDays') or '永久'} 天"
    if kind == "AWS::Logs::MetricFilter":
        metric = (get("MetricTransformations") or [{}])[0]
        return f"{get('LogGroupName')} → metric {metric.get('MetricNamespace')}/{metric.get('MetricName')}"
    if kind == "AWS::Logs::ResourcePolicy":
        return "允许 EventBridge 写 log group"
    if kind == "AWS::Events::Rule":
        return f"{get('Description') or '—'}，{get('State') or 'ENABLED'}"
    if kind == "AWS::CloudWatch::Alarm":
        metric = get("MetricName") or "metric math"
        return f"{metric} {get('ComparisonOperator')} {get('Threshold')}，{get('EvaluationPeriods')} 个周期"
    if kind == "AWS::SNS::Subscription":
        return f"{get('Protocol')} 订阅 {show(get('TopicArn'), names)}"
    if kind == "AWS::SNS::TopicPolicy":
        return f"允许 {services(get('PolicyDocument') or {})} 发消息"
    if kind == "AWS::Lambda::Function":
        env = "、".join(sorted((get("Environment") or {}).get("Variables", {})))
        return f"{get('Runtime')}，超时 {get('Timeout')} 秒；环境变量 {env or '无'}"
    if kind == "AWS::Lambda::Permission":
        return f"允许 {(get('Principal') or '').removesuffix('.amazonaws.com')} 调用 {show(get('FunctionName'), names)}"
    if kind == "AWS::Budgets::Budget":
        budget = props["Budget"]
        limit = budget.get("BudgetLimit") or {}
        return (f"{budget.get('TimeUnit')} {limit.get('Amount')} {limit.get('Unit')}，{'、'.join(budget.get('Metrics', []))}；"
                f"{len(props.get('NotificationsWithSubscribers') or [])} 条通知线")
    return None


def settings(kind, props, names):
    """
    Key settings of one resource as one short line.

    Parameters
    ----------
    kind : str
        Resource type, e.g. "AWS::EC2::Subnet".
    props : dict
        Its Properties.
    names : dict
        Logical id -> physical name of every resource.

    Returns
    -------
    text : str
        Key settings, "—" when there is nothing worth showing.
    """
    get = props.get
    for text in (network_settings(kind, get, names), compute_settings(kind, get, names),
                 access_settings(kind, get, names), ops_settings(kind, get, names, props)):
        if text is not None:
            return text
    return "—"


# %%
# Private values

# 12-digit AWS account ids and e-mail addresses never go into the README (AD-42)
ACCOUNT = re.compile(r"\b\d{12}\b")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def scrub(text):
    """
    Replace account ids and e-mail addresses, and escape the table separator.
    """
    text = ACCOUNT.sub("<account>", EMAIL.sub("<e-mail>", text))
    return text.replace("|", "\\|").replace("\n", " ")


# %%
# Tables

def collect(root):
    """
    Every resource of every template, grouped by domain folder.

    Parameters
    ----------
    root : Path
        Repository root.

    Returns
    -------
    rows : dict
        Domain folder -> list of (AWS service, resource type, name, key settings, CDK file).

    Raises
    ------
    SystemExit
        If there is no template.
        If a resource type has no domain.
    """
    templates = sorted((root / CDK_OUT).glob("*.template.json"))
    if not templates:
        sys.exit(f"resources.py: {CDK_OUT} 里没有 template，先运行 cdk synth")
    loaded = {path.name.removesuffix(".template.json"): json.loads(path.read_text()) for path in templates}
    names = {logical_id: physical_name(resource, logical_id)
             for template in loaded.values() for logical_id, resource in template.get("Resources", {}).items()}
    rows = {}
    for stack, template in loaded.items():
        for logical_id, resource in template.get("Resources", {}).items():
            kind = resource["Type"]
            if kind in SKIPPED:
                continue
            match = [value for prefix, value in DOMAINS.items() if kind.startswith(prefix)]
            if not match:
                sys.exit(f"resources.py: {kind}（{stack}/{logical_id}）不属于任何 domain，先在 DOMAINS 里加一行")
            folder, service = match[0]
            files = TYPE_FILES.get(kind, [STACK_FILES.get(stack, stack)])
            row = (service, kind.split("::")[-1], names[logical_id],
                   settings(kind, resource.get("Properties", {}), names),
                   "、".join(f"`infra/{name}`" for name in files))
            rows.setdefault(folder, []).append(tuple(scrub(cell) for cell in row))
    return rows


def table(rows):
    """
    Markdown table of one domain, sorted by AWS service, resource type and name.
    """
    lines = ["| AWS service | 资源类型 | 名字 | 主要设置 | CDK 文件 |", "| --- | --- | --- | --- | --- |"]
    for service, kind, name, setting, cdk_file in sorted(rows):
        lines.append(f"| {service} | {kind} | `{name}` | {setting} | {cdk_file} |")
    return "\n".join(lines)


def write(root, folder, rows):
    """
    Put the table of one domain between the markers of its README.

    Parameters
    ----------
    root : Path
        Repository root.
    folder : str
        Domain folder, e.g. "I1_Network".
    rows : list
        Rows of this domain from collect().

    Raises
    ------
    SystemExit
        If the README has no markers.
    """
    readme = root / INFRA_DOCS / folder / "README.md"
    text = readme.read_text()
    if START not in text or END not in text:
        sys.exit(f"resources.py: {readme} 没有 {START} … {END} 标记")
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    note = f"本表由 `make infra-resources` 从 `cdk synth` 的 CloudFormation template 生成，共 {len(rows)} 个资源，不要手改。"
    readme.write_text(f"{head}{START}\n{note}\n\n{table(rows)}\n{END}{tail}")
    print(f"{readme}: {len(rows)} resources")


if __name__ == "__main__":
    repo = Path(sys.argv[1])
    collected = collect(repo)
    for domain in sorted({folder for folder, _ in DOMAINS.values()}):
        write(repo, domain, collected.get(domain, []))
