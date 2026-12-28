"""What each kind of arrow in a C1-C3, dynamic or deployment view means ("代码文件 → 代码文件"), for its legend.

compact-labels.py calls arrow_guide() with the finished lines of a view: the kinds are read from the boxes at both
ends of every arrow, so a view lists only the kinds it draws; dynamic and deployment views also list the step numbers
of each kind, static views (C1-C3) have none. A kind without a text in MEANINGS stops the run. The C4 code views have their own text in code-diagrams.py, the D diagrams in their
.puml files.
"""

import base64
import re
import sys

from owners import OWNER, ROLES
from steps import STEP_RE, expand_steps, join_steps, step_key

_BOX = re.compile(r'^\s*(?:rectangle|database|person|component|participant|actor|node) "(.*)" (.*)$')
# "a --> b", "a -- b", "a "RB1" --> b"; dynamic views colour the line: "a -[#1f77b4]> b"
_ARROW = re.compile(r'^(\S+) (?:"[^"]*" )?(-+)(?:\[#[0-9A-Fa-f]{6}\])?(>?) (?:"[^"]*" )?(\S+) <<Relationship-([\w+/=]+)>>')
_NUMBER = re.compile(r"\*\*(.*?)\*\*")
_TAGS = re.compile(r"<<(?:Element|DeploymentNode)-([\w+/=]+)>>")
_ALIAS = re.compile(r"\bas (\S+)")

PERSON, EXTERNAL, SYSTEM = "人", "外部系统", "Oxford Street"
CONTAINER, STORE, CODE = "container", "存储", "代码文件"
AWS, GATEWAY, IBKR, TASK, S3, LOCAL = "AWS service", "IB Gateway", "IBKR 服务器", "ECS task", "S3", "本机"

# Boxes of the deployment view that the tags do not tell apart: text in the box -> kind
DEPLOYMENT_KINDS = [
    ("EventBridge Scheduler", AWS),
    ("Secrets Manager", AWS),
    ("SSM Parameter Store", AWS),
    ("Amazon Bedrock", AWS),
    ("IBKR 交易服务器", IBKR),
    ("==IB Gateway", GATEWAY),
    ("Amazon S3", S3),
    ("Quant Developer 本机", LOCAL),
    ("==Quant Developer", PERSON),
    ("ECS task", TASK),
]

FROM_EXTERNAL = "外部系统的数据或代码进来，由终点接收、处理；GET 由终点发出请求，箭头仍按数据的方向画"
DEPLOY = "启动 ECS task，或把连接设置交给 task"
TWO_WAY = "双向连接：请求过去，数据回来"
# (start, end) -> meaning, in the order shown; a line without arrowhead is a kind of its own (see LINE)
MEANINGS = {
    (PERSON, EXTERNAL): "人在外部系统里工作",
    (PERSON, SYSTEM): "人给出指令，系统执行",
    (PERSON, CONTAINER): "人给出指令，container 里的代码执行",
    (PERSON, CODE): "人给出指令或输入，这个文件执行",
    (PERSON, LOCAL): "人在本机手动启动",
    (EXTERNAL, EXTERNAL): "两个外部系统之间传数据，不经过本系统的代码",
    (EXTERNAL, SYSTEM): FROM_EXTERNAL,
    (EXTERNAL, CONTAINER): FROM_EXTERNAL,
    (EXTERNAL, CODE): FROM_EXTERNAL,
    (EXTERNAL, GATEWAY): "外部系统的数据先到 IB Gateway，再转给任务",
    (SYSTEM, PERSON): "人从系统取结果：待看的经济假设、取到本机的数据副本",
    (SYSTEM, EXTERNAL): "本系统把请求、订单或撤单发给外部系统",
    (CONTAINER, EXTERNAL): "container 里的代码把请求、订单或撤单发给外部系统",
    (CODE, EXTERNAL): "这个文件把请求、订单或撤单发给外部系统",
    (CONTAINER, GATEWAY): "container 里的代码把订单交给 IB Gateway，由它转给 IBKR",
    (CONTAINER, CONTAINER): "起点 container 的输出（数据、配置或代码）交给终点 container 用",
    (CONTAINER, CODE): "另一个 container 的输出交给这个文件用",
    (CODE, CONTAINER): "这个文件的输出交给另一个 container 用",
    (CODE, CODE): "起点文件的输出（数据、配置或规则）交给终点文件用；不表示谁调用谁，调用关系看 C4",
    (CONTAINER, STORE): "container 里的代码把结果写进存储",
    (CODE, STORE): "这个文件把结果写进存储",
    (STORE, CONTAINER): "container 里的代码从存储读数据",
    (STORE, CODE): "这个文件从存储读数据",
    (STORE, PERSON): "人把存储里的数据取到自己的电脑",
    (AWS, TASK): DEPLOY,
    (AWS, CONTAINER): DEPLOY + "（task 从这个 container 开始运行）",
    (AWS, GATEWAY): "把 IBKR 用户名、密码交给 IB Gateway",
    (TASK, TASK): "起点任务成功后，启动终点任务",
    (TASK, GATEWAY): "任务连到 IB Gateway 的 TWS API（虚线，无编号）：取数据、查账户、下单都经这条连接",
    (TASK, S3): "任务把文件存进 S3",
    (TASK, AWS): "任务调用 AWS 托管的服务，凭证来自 task role",
    (S3, TASK): "任务开始时从 S3 取回文件",
}
# C3 boxes: code status (fill, workspace.dsl tags) and deployment status (badge, added by compact-labels.py), in the
# order shown in the legend; a view lists only the ones it draws
CODE_STATUS = {
    "Component": "蓝底 = 已实现：代码已经写好，按图上的设计运行",
    "Partial": "黄底 = 部分实现：代码在用，但图上的设计还有一部分没做到，缺什么见 docs/next_update/src_update/",
    "Planned": "灰色虚线框 = 计划：已经决定、还没写的代码，箭头含义和代码文件相同",
    "TBD": "橙色点线框 = 待确认：做法还没有最终确认；没有代码的确认后才写，已有代码的是第一版，确认后可能要改",
}
DEPLOY_STATUS = {
    "Deployed": "[prod·paper] = 已部署到 AWS prod，用 paper 账户定时运行",
    "NotDeployed": "[未部署] = 代码能手动运行，还没有部署成定时任务",
    "LocalOnly": "[只在本机] = 只在 Quant Developer、Quant Researcher 的电脑上手动运行，不部署",
}

# Arrows with these tags in workspace.dsl are not data flows: tag -> (sign, note, {(start, end): meaning})
TAGGED = {
    "Call": ("⇢", "（调用）", {
        (CONTAINER, CONTAINER): "调用（深灰点线）：起点 container 的代码调用终点 container 的函数，先后顺序看 RB、PF 的任务流程图；"
                                "Pre-trade 风控和订单生成与提交之间没有调用，两者都由实盘交易调用",
    }),
    "Definition": ("⇢", "（定义）", {
        (CONTAINER, CONTAINER): "共用的定义（浅灰虚线）：终点 container 的代码 import 起点 container 的数据结构和规则，"
                                "不是数据流；券商接口定义不 import 实盘交易",
    }),
}

# Lines without arrowhead
LINES = {
    (TASK, GATEWAY): TWO_WAY,
    (CONTAINER, GATEWAY): TWO_WAY,
    (GATEWAY, IBKR): TWO_WAY + "；订单也从这里发出",
}


def kind_of(text: str, tags: set[str]) -> str | None:
    """Kind of a box from its Structurizr tags; boxes of the deployment view from their text."""
    if "Person" in tags:
        return PERSON
    if "Component" in tags:
        return CODE
    if "Container" in tags:
        return STORE if "Store" in tags else CONTAINER
    if "Software System" in tags:
        return EXTERNAL if "External" in tags else SYSTEM
    return next((kind for part, kind in DEPLOYMENT_KINDS if part in text), None)


def _order(number: str) -> tuple:
    """RB2 < RB7 < RB7.1 < RB10 < PF1 < 1 < 2 < 10 < A (plain numbers: the arrows of C1 and C2)."""
    if STEP_RE.fullmatch(number):
        return (0, step_key(number), "")
    if number.isdigit():
        return (1, (int(number),), "")
    return (2, (), number)


def _runs(numbers: list[str]) -> str:
    """Plain arrow numbers as runs: ['1', '2', '3', '7'] -> '1–3、7'."""
    runs = []
    for n in sorted(int(x) for x in numbers):
        if runs and runs[-1][1] == n - 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    return "、".join(f"{a}" if a == b else f"{a}–{b}" for a, b in runs)


def status_guide(tags: set[str]) -> list[str]:
    """Legend lines for the code and deployment status of the C3 boxes in a view; none when the view has no C3 box."""
    if not tags:
        return []
    out = ["**框怎么看**　底色 = 代码状态，框里的方括号 = 部署状态，「验收」= 审查这个框业务规则的岗位"]
    for table in (CODE_STATUS, DEPLOY_STATUS):
        out += [f"* {text}" for tag, text in table.items() if tag in tags]
    owners = [ROLES[k] for k in ROLES if OWNER + k in tags]
    if owners:
        out.append("* 验收：" + "，".join(f"{short} = {name}" for name, short in owners))
    return out


def arrow_guide(view: str, lines: list[str], sequence: bool = False, numbered: bool = True) -> list[str]:
    """Legend lines that explain the arrows of a view: one row per kind of arrow, with the numbers of its arrows
    unless the view is static (numbered False)."""
    boxes, statuses = {}, set()
    for line in lines:
        m = _BOX.match(line)
        tags = m and _TAGS.search(m.group(2))
        alias = m and _ALIAS.search(m.group(2))
        if tags and alias:
            names = set(base64.b64decode(tags.group(1)).decode("utf-8").split(","))
            boxes[alias.group(1)] = kind_of(m.group(1), names)
            if "Component" in names:
                # a box with no other code status is implemented ("Component" stands for it)
                code = names & (set(CODE_STATUS) - {"Component"}) or {"Component"}
                statuses |= code | (names & set(DEPLOY_STATUS)) | {n for n in names if n.startswith(OWNER)}

    short = {}  # number of several sub-steps as drawn on an arrow -> the sub-steps it stands for
    found = {}  # (start, end, has arrowhead) -> numbers
    for line in lines:
        m = _ARROW.match(line)
        if not m:
            if "<<Relationship-" in line:
                sys.exit(f"{view}: 读不出这根箭头：{line}")
            continue
        src, _, head, dst, rel_tags = m.groups()
        pair = (boxes.get(src), boxes.get(dst))
        tagged = [t for t in base64.b64decode(rel_tags).decode("utf-8").split(",") if t in TAGGED]
        kind = tagged[0] if tagged else bool(head)
        table = TAGGED[kind][2] if tagged else MEANINGS if head else LINES
        if pair not in table:
            sys.exit(f"{view}: arrows.py 没有解释这种箭头：{pair[0]} {'→' if head else '—'} {pair[1]}（{src} → {dst}）")
        number = _NUMBER.search(line)
        numbers = found.setdefault((*pair, kind), [])
        # the number without its colour tag (<color:#1f77b4>RB1.1</color>)
        shown = re.sub(r"<[^>]+>", "", number.group(1)).split() if number else []
        for text in shown:
            if "/" in text:
                short[text] = "、".join(expand_steps(text))
        for text in shown:
            numbers += [n for n in expand_steps(text) if n not in numbers]

    if sequence:
        rule = "箭头 = 数据流：起点给出数据，终点收到后处理；从上往下是时间顺序，箭头上写步骤编号，内容见下面的编号表"
    elif numbered and "Container View:" in view and found and all(STEP_RE.fullmatch(n) for ns in found.values() for n in ns):
        rule = ("箭头 = 数据流：起点给出数据，终点收到后处理；箭头上写这个任务的步骤编号，和同一文件夹的任务流程图"
                "（Workflow_xx）相同，一根箭头上有几步就写几个；每步做什么见任务流程图的表")
    elif numbered and found and all(n.isdigit() for ns in found.values() for n in ns):
        rule = ("箭头 = 数据流：起点给出数据，终点收到后处理；箭头上只写编号，传的是什么见下面的编号表；"
                "编号只在本图内有效，和步骤编号无关；先后顺序看各任务流程图（C2_Container/ 的各任务文件夹）")
    elif numbered:
        rule = "箭头 = 数据流：起点给出数据，终点收到后处理；例外写在下表里"
    else:
        rule = "箭头 = 数据流：起点给出数据，终点收到后处理；箭头上写传的是什么，先后顺序看各任务流程图（C2_Container/ 的各任务文件夹）"
    out = [f"**箭头怎么看**　{rule}", "|= 箭头 |= 含义 |" + ("= 本图编号 |" if numbered else "")]
    tables = [(MEANINGS, True, "→", "")] + [(t, k, sign, note) for k, (sign, note, t) in TAGGED.items()]
    for table, kind, sign, note in tables + [(LINES, False, "—", "（无箭头）")]:
        for pair, meaning in table.items():
            if (*pair, kind) in found:
                listed = found[(*pair, kind)]
                if listed and all(n.isdigit() for n in listed):
                    numbers = _runs(listed)
                else:
                    numbers = "、".join(join_steps(sorted(listed, key=_order))) or "无编号"
                out.append(f"| {pair[0]} {sign} {pair[1]}{note} | {meaning} |" + (f" {numbers} |" if numbered else ""))
    out += status_guide(statuses)
    if short and numbered:
        out.append("**编号缩写**　几个小步骤共用一根箭头时合写：" + "；".join(
            f"{text} = {short[text]}" for text in sorted(short, key=lambda t: _order(expand_steps(t)[0]))))
    return out + [" "]
