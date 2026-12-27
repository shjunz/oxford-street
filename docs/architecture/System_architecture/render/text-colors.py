"""
text-colors.py - Colour the terms in architecture diagrams, with the same four colours everywhere.

The colours are in text-colors.iuml (next to this file); the terms are listed here:
    aws  = AWS service (red)            awst = AWS resource type or concept (purple)
    job  = our task, service, command (blue)
    res  = a name we gave an AWS resource (green)

Two modes:
    text-colors.py c4 FILE.puml ...      the .puml files structurizr generates (build/diagrams/): wrap each term
                                         in <color:...>, and add the colour key to the legend; run by make diagrams
    text-colors.py source FILE.puml ...  hand-written .puml (D4): wrap each term in $aws("...") and the like,
                                         once; terms already inside $aws("...") are left alone
Only text that is shown is changed: element labels, arrow labels, titles and legend lines; not aliases,
stereotypes, <tags>, sprite names or paths (a term must not touch a letter, digit, _ - / on either side).
"""
import re
import sys
from pathlib import Path

TERMS = {
    "aws": [
        "EventBridge Scheduler", "EventBridge", "ECS", "ECR", "S3", "IAM", "IAM Identity Center",
        "Secrets Manager", "SSM Parameter Store", "Systems Manager Parameter Store", "SSM", "CloudWatch Logs",
        "CloudWatch", "CloudFormation", "Cloud Map", "Fargate", "Graviton", "SNS", "AWS Budgets",
        "Route 53 Resolver", "Route 53", "AWS Organizations", "AWS CDK", "KMS", "VPC", "Amazon Bedrock",
    ],
    "awst": [
        "ECS task", "ECS service", "ECS cluster", "ECS control plane", "task definition", "task execution role",
        "task role", "IAM role", "security group", "public subnet", "private subnet", "subnet", "route table",
        "Internet Gateway", "NAT Gateway", "S3 gateway endpoint", "S3 endpoint", "gateway endpoint",
        "interface endpoint", "private DNS namespace", "private DNS name", "private hosted zone",
        "service discovery", "A record", "public IP", "private IP", "standard parameter", "log group",
        "schedule group", "control plane", "desired count", "termination protection", "versioning",
        "storage class", "lifecycle rules", "lifecycle rule", "multipart upload", "SSE-S3", "KMS key",
        "AWS Region", "Region", "AZ", "VPC DNS", "VPC CIDR", "prefix list", "RunTask", "dashboard", "resource policy",
    ],
    "job": [
        "oxs-live", "oxs-data-update", "oxs-research", "ib-gateway", "daily_sim", "rebalance", "performance",
        "data_update_{provider}", "data_update_fed", "data_update", "research_hypothesis", "backtest",
    ],
    "res": [
        "oxs-s3-bucket-1213", "ib-gateway.oxs.local", "oxs.local", "sg-ib-gateway", "sg-oxs-task", "rt-public",
        "subnet-public-a", "subnet-public-b", "igw-oxs", "vpce-s3", "oxs-task-execution", "oxs-scheduler",
        "oxs/ibkr/credentials", "oxs-storage", "oxs-network", "oxs-identity", "oxs-compute", "oxs-schedule",
        "oxs-ops", "oxs-alerts", "oxs-live-budget", "oxs-live-sg", "oxs-research-sg", "oxs-cost-stop", "oxs-strategies",
        "oxs-research-budget", "oxs-research-stop", "sg-oxs-research",
    ],
}

KIND = {term: kind for kind, terms in TERMS.items() for term in terms}
# Longest first, so "ECS task" wins over "ECS" and "ib-gateway.oxs.local" over "ib-gateway"
ALTERNATION = "|".join(re.escape(t) for t in sorted(KIND, key=len, reverse=True))
TERM = re.compile(rf"(?<![A-Za-z0-9_./\-])({ALTERNATION})(?![A-Za-z0-9_\-/]|\.[A-Za-z0-9])")
# Text that must not be touched: <tags> (incl. sprites), $func("...") calls, literal \n
PROTECTED = re.compile(r'<[^<>]*>|\$(?:aws|awst|job|res)\("[^"]*"\)|\\n')

COLOR_FILE = Path(__file__).with_name("text-colors.iuml")
COLOR = dict(re.findall(r'!function \$(\w+)\(\$t\)\n!return "<color:(#[0-9A-Fa-f]{6})>"', COLOR_FILE.read_text()))
KEY_C4 = "<b>文字颜色</b>　" + "；".join(f"<color:{COLOR[k]}>{c}</color> = {t}" for k, c, t in [
    ("aws", "红", "AWS service"), ("awst", "紫", "AWS 资源类型和概念"),
    ("job", "蓝", "我们的任务、服务、命令"), ("res", "绿", "我们给 AWS 资源起的名字")])

LABEL = re.compile(r'^(\s*(?:rectangle|database|node|person|actor|queue|component|cloud|folder|frame|package|'
                   r'entity|participant|card|file|storage|artifact|agent|collections|usecase|class|state)\s+")'
                   r'((?:[^"\\]|\\.)*)(")')
ARROW_LABEL = re.compile(r'^(\s*\S+\s+\S*(?:->|<-|\.>|<\.)\S*\s+\S+.*?\s:\s)(.*)$')
QUOTED_ARROW = re.compile(r'^(\s*\S+\s+")((?:[^"\\]|\\.)*)("\s+\S*(?:->|<-)\S*\s)')


def colour(text: str, wrap) -> str:
    """Wrap every term in the shown parts of text; tags, $func calls and \\n stay as they are."""
    out, last = [], 0
    for m in PROTECTED.finditer(text):
        out.append(TERM.sub(lambda t: wrap(t.group(1)), text[last:m.start()]))
        out.append(m.group(0))
        last = m.end()
    out.append(TERM.sub(lambda t: wrap(t.group(1)), text[last:]))
    return "".join(out)


def c4_wrap(term: str) -> str:
    return f"<color:{COLOR[KIND[term]]}>{term}</color>"


def source_wrap(term: str) -> str:
    return f'${KIND[term]}("{term}")'


def shown_line(line: str, wrap, whole: bool) -> str:
    """Colour the shown part of one line; whole = the line is all text (legend, multi-line title)."""
    s = line.strip()
    if not s or s.startswith(("'", "!", "skinparam", "@", "hide ", "show ", "left to", "top to")):
        return line
    if whole or s.startswith("title "):
        return colour(line, wrap)
    for pattern in (LABEL, QUOTED_ARROW):
        m = pattern.match(line)
        if m:
            return m.group(1) + colour(m.group(2), wrap) + m.group(3) + line[m.end():]
    m = ARROW_LABEL.match(line)
    if m:
        return m.group(1) + colour(m.group(2), wrap)
    return line


def process(path: Path, wrap, add_key: bool) -> None:
    out, whole, coloured = [], False, False
    for line in path.read_text().split("\n"):
        s = line.strip()
        if (s.startswith("legend") and s != "legend {") or s == "title":
            whole = True
        new = shown_line(line, wrap, whole)
        if s in ("endlegend", "end title"):
            whole = False
        coloured |= new != line
        out.append(new)
    if add_key and coloured and not any("文字颜色" in line for line in out):
        for i, line in enumerate(out):
            if line.strip().startswith("legend") and line.strip() != "legend {":
                out.insert(i + 1, KEY_C4)
                break
    path.write_text("\n".join(out))


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in ("c4", "source"):
        sys.exit("usage: text-colors.py c4|source FILE.puml ...")
    wrap = c4_wrap if sys.argv[1] == "c4" else source_wrap
    for name in sys.argv[2:]:
        process(Path(name), wrap, add_key=sys.argv[1] == "c4")


if __name__ == "__main__":
    main()
