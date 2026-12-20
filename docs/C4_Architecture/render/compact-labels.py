"""Move arrow descriptions out of a Structurizr-exported PlantUML diagram into a key table.

Each arrow keeps only its step number (①-㉚ or a data platform step Ⅰ-Ⅸ, or a sub-step such as ㉓.1, or just ㉕ when
㉕.1, ㉕.2, ... share one arrow; unnumbered arrows get A, B, ...), drawn as a
tail label so it sits next to the arrow's start. The full text and technology go into a
table in the top-left corner, grouped under a heading row per phase (PHASES). Arrows tagged "Undirected" in workspace.dsl are drawn without
an arrowhead; arrows tagged "HeadLabel" carry their number at the arrow's end instead; arrows tagged "NoKey" are
plain lines with no number and no key row. Arrows that share a step share one key row, their
"｜<detail>" parts joined by "；". "{steps}" in a view title becomes the list of steps the view draws, and
container / component views get titled boundaries (Oxford Street and each container with its code path). Run by `make diagrams` on the views listed in COMPACT_VIEWS, after the
Structurizr export and before PlantUML renders the .puml.

    uv run --no-project python docs/C4_Architecture/render/compact-labels.py <file.puml> [...]
"""

import base64
import re
import sys

# ①-㉚ = trading round steps; Ⅰ-Ⅸ = data platform steps (docs/D4_architecture/common/steps.iuml), sorted after them
STEPS = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳㉑㉒㉓㉔㉕㉖㉗㉘㉙㉚ⅠⅡⅢⅣⅤⅥⅦⅧⅨ"
REL = re.compile(r'^(\S+) --> (\S+) <<(Relationship-([A-Za-z0-9+/=]+))>>(?: : "(.*)")?$')
TECH = re.compile(r'\\n<size:\d+>\[(.*)\]</size>$')
LABEL_SIZE = 26  # step number on the arrow
KEY_SIZE = 22  # key table text
# Dynamic (sequence) views: "a -> b <<style>> : 3: ⑬ text"
SEQ = re.compile(r'^(\S+) (-+>) (\S+) <<(Relationship-[A-Za-z0-9+/=]+)>> : (\d+): (.*)$')
SEQ_ALIGN = "direction"  # message number sits at the sending end of the arrow
STYLE = re.compile(r"^\s*\.(\S+) \{\n(.*?)^\s*\}", re.M | re.S)
# Key table phases in execution order: (first step, heading); lettered arrows go under OTHER_PHASE
PHASES = [
    ("①", "研究、策略移植与上线（①–⑥，人工）"),
    ("⑦", "rebalance 实盘调仓请求（⑦–⑬、⑯–㉔，EventBridge 按调仓频率定时触发）"),
    ("㉕", "performance 实盘表现评估请求（㉕–㉗，每个交易日收盘后）"),
    ("Ⅰ", "数据更新（Ⅰ–Ⅴ，每个数据供应商：oxs-live 调仓前增量，oxs-data-update 每日休市后全量对账）"),
    ("Ⅵ", "任务开始、股票池、任务结束、本机取数（Ⅵ–Ⅸ）"),
]
# The backtest and the Daily Sim are not part of rebalance and share ⑭, ⑮: workspace.dsl writes "⑭[Backtest]" and
# "⑭[Daily Sim]", and each request gets its own heading and rows after ㉗. Arrows show just ⑭.
REQUESTS = {
    "Backtest": "Backtest 历史数据回测请求（⑭–⑮，独立命令，不需要账户，Quant Developer 在本机手动运行）",
    "Daily Sim": "Daily Sim 每日仿真请求（⑭–⑮，每个交易日，数据更新成功后自动运行）",
}
OTHER_PHASE = "其他（无编号）"
PHASE_BG = "#EEEEEE"
# Boundary titles in container and component views: Oxford Street, and each container with its code path
SYSTEM_TITLE = "Oxford Street"
CONTAINER_PATHS = {
    "策略包": "/strategy/{name}",
    "数据ETL": "/src/oxs/etl",
    "仿真交易": "/src/oxs/simulation",
    "实盘交易": "/src/oxs/live",
    "Pre-trade 风控": "/src/oxs/risk/pre_trade",
    "Post-trade 风控": "/src/oxs/risk/post_trade",
    "订单生成与提交": "/src/oxs/execution",
    "策略研究": "/src/oxs/research",
}
# Container boxes in the C2 container and deployment views also show their folder under the name
STORE_PATHS = {
    "策略数据": "/strategy/{name}",
    "共享数据": "/providers、/gold、/feature",
}
# Views (C1 / C2) whose key gets the 代码位置 column
CATEGORISED_VIEWS = ("System Context View:", "Container View:", "Deployment View:")
# C1 / C2 key, 代码位置 column: one entry per step, the container whose code does it: the arrow's end; the arrow's start
# when the step writes to a store or sends to an external system
EXTERNAL = "外部系统（暂无代码）"
STEP_CATEGORIES = [
    ("①", EXTERNAL),
    ("③", "策略研究"),
    ("④", EXTERNAL),
    ("⑤", "策略包"),
    ("⑥", "实盘交易"),
    ("⑦", "实盘交易"),
    ("⑨", "数据ETL"),
    ("⑫", "策略包"),
    ("⑬", "实盘交易"),
    ("⑭", "仿真交易"),
    ("⑯", "Pre-trade 风控"),
    ("⑰", "实盘交易"),
    ("⑱", "Pre-trade 风控"),
    ("⑲", "订单生成与提交"),
    ("⑳", "Pre-trade 风控"),
    ("㉑", "订单生成与提交"),
    ("㉔", "实盘交易"),
    ("㉕", "Pre-trade 风控"),
    ("㉖", "Post-trade 风控"),
    ("Ⅰ", "数据ETL"),
    ("Ⅵ", "ECS 任务（暂无代码）"),
    ("Ⅶ", "策略包"),
    ("Ⅷ", "ECS 任务（暂无代码）"),
    ("Ⅸ", "共享数据（暂无代码）"),
]
# Sub-steps whose arrow ends in another container than their step's
SUBSTEP_CATEGORIES = {"㉕.4": "实盘交易", "㉖.1": "实盘交易", "㉖.2": "实盘交易", "㉖.3": "实盘交易"}
# Written in a view description in workspace.dsl; replaced by the steps the view draws ("本图步骤：⑦-⑫、⑭")
STEPS_PLACEHOLDER = "{steps}"
# IBKR username boxes (tag "Username") and the dashed group drawn around them
USERNAME_STYLE = "<<Element-" + base64.b64encode("Element,Username".encode()).decode() + ">>"
USERNAME_GROUP = "IBKR 账户的用户名（1 个账户，同一用户名同时只能登录一处）"
GROUP_STYLE = "Group-" + base64.b64encode(USERNAME_GROUP.encode()).decode()


def split_key(key: str) -> tuple[str, str]:
    """'⑭[Backtest]' -> ('⑭', 'Backtest'); '㉓.1' -> ('㉓.1', '')."""
    step, _, request = key.partition("[")
    return step, request.rstrip("]")


def phase_of(key: str) -> str:
    """'⑦' -> rebalance heading, '⑭[Backtest]' -> Backtest heading, 'A' -> OTHER_PHASE."""
    if key[0] not in STEPS:
        return OTHER_PHASE
    request = split_key(key)[1]
    if request:
        return REQUESTS[request]
    heading = PHASES[0][1]
    for first, text in PHASES:
        if STEPS.index(key[0]) >= STEPS.index(first):
            heading = text
    return heading


def category_of(key: str) -> str:
    """'⑨' -> '数据ETL', '①' -> '外部系统', 'A' -> ''."""
    if key[0] not in STEPS:
        return ""
    if key in SUBSTEP_CATEGORIES:
        return SUBSTEP_CATEGORIES[key]
    name = STEP_CATEGORIES[0][1]
    for first, text in STEP_CATEGORIES:
        if STEPS.index(key[0]) >= STEPS.index(first):
            name = text
    return name


def path_containers(puml: str) -> str:
    """Container and deployment views: add each container's folder under its name ('==策略包\\n/strategy/{name}')."""
    for name, path in {**CONTAINER_PATHS, **STORE_PATHS}.items():
        puml = re.sub(rf'(rectangle|database) "=={re.escape(name)}\\n(<size:16>\[Container)',
                      lambda m: f'{m.group(1)} "=={name}\\n<size:20>{path}</size>\\n{m.group(2)}', puml)
    return puml


def escape_names(puml: str) -> str:
    """Component views: show "__main__.py" as it is; PlantUML reads a pair of "__" as underline."""
    return re.sub(r'"==([^"\\]*)__(\w+)__', r'"==\1~__\2~__', puml)


def tags_of(encoded: str) -> set[str]:
    return set(base64.b64decode(encoded).decode("utf-8").split(","))


STEP = re.compile(rf"([{STEPS}](?:\.\d+)?(?:\[(?:{'|'.join(REQUESTS)})\])?)\s*")


def split_steps(text: str) -> list[tuple[str, str]]:
    """'⑬ a / ㉒.1 b' -> [('⑬', 'a'), ('㉒.1', 'b')]; text without a leading step -> [('', text)]."""
    out = []
    for part in re.split(rf"\s*/\s*(?=[{STEPS}])", text):
        m = STEP.match(part)
        if m:
            out.append((m.group(1), part[m.end():].strip()))
        else:
            out.append(("", part.strip()))
    return out


# Written between the data and its effect in a relationship description: "⑲ 通过检查的调仓权重 >> 算整股订单"
EFFECT_SEP = " >> "


def data_effect(text: str) -> tuple[str, str]:
    """'a >> b｜c' -> ('a', 'b｜c'); text without the separator -> (text, '')."""
    data, _, effect = text.partition(EFFECT_SEP)
    return data.strip(), effect.strip()


def arrow_keys(keys: list[str]) -> list[str]:
    """Sub-steps that share an arrow show as their step: ['㉕.1', '㉕.2'] -> ['㉕']; a lone '㉓.1' stays.
    ['⑭[Backtest]', '⑭[Daily Sim]'] -> ['⑭']."""
    keys = list(dict.fromkeys(split_key(k)[0] for k in keys))
    mains = [k.split(".")[0] for k in keys]
    out = []
    for key, main in zip(keys, mains):
        shown = main if mains.count(main) > 1 else key
        if shown not in out:
            out.append(shown)
    return out


def add_username_group(puml: str) -> str:
    """Container views drop the model group of IBKR usernames: draw the same dashed box around them."""
    members = [line for line in puml.split("\n") if line.startswith("rectangle ") and USERNAME_STYLE in line]
    if not members or "<<Group-" in puml:
        return puml
    style = (f"  .{GROUP_STYLE} {{\n    BackgroundColor: #ffffff;\n    LineColor: #444444;\n    LineStyle: 2-2;\n"
             "    LineThickness: 2;\n    FontColor: #444444;\n    FontSize: 24;\n"
             "    HorizontalAlignment: center;\n    Shadowing: 0;\n  }\n</style>")
    puml = puml.replace("</style>", style, 1)
    # The box goes where the first member was, before any arrow uses the members
    box = [f'rectangle "{USERNAME_GROUP}" <<{GROUP_STYLE}>> as usernameGroup {{'] + [f"  {x}" for x in members] + ["}"]
    for line in members[1:]:
        puml = puml.replace(line + "\n", "", 1)
    puml = puml.replace(members[0] + "\n", "\n".join(box) + "\n", 1)
    return puml


# Deployment views: AWS service icons from PlantUML's bundled awslib14, in AWS category colours,
# written above the title of each node whose title starts with the key; aws-icons.py then moves
# them to the box's top-left corner
AWS_INCLUDES = [
    "!include <awslib14/AWSCommon>",
    "!include <awslib14/ApplicationIntegration/EventBridge>",
    "!include <awslib14/SecurityIdentityCompliance/SecretsManager>",
    "!include <awslib14/Storage/SimpleStorageService>",
    "!include <awslib14/Containers/Fargate>",
]
AWS_ICONS = {
    "==EventBridge Scheduler": "<$EventBridge{scale=0.35,color=#E7157B}>",
    "==Secrets Manager": "<$SecretsManager{scale=0.35,color=#DD344C}>",
    "Amazon S3\\n": "<$SimpleStorageService{scale=0.35,color=#7AA116}>",
    "ECS task: ": "<$Fargate{scale=0.35,color=#ED7100}>",
    "ECS service: ": "<$Fargate{scale=0.35,color=#ED7100}>",
}
# Deployment nodes tagged "Unwrapped" in workspace.dsl: their box is dropped, their contents stay
UNWRAPPED = re.compile(r'^rectangle "[^"]*" <<DeploymentNode-([A-Za-z0-9+/=]+)>> as \S+ \{$')


def add_aws_icons(puml: str) -> str:
    """Deployment views: put the AWS service icon above the title of each AWS node."""
    if "Deployment View:" not in puml:
        return puml
    for title, icon in AWS_ICONS.items():
        puml = re.sub(rf'^(\s*rectangle "){re.escape(title)}',
                      lambda m: f"{m.group(1)}{icon}\\n{title}", puml, flags=re.M)
    return puml.replace("@startuml", "@startuml\n" + "\n".join(AWS_INCLUDES), 1)


def node_notes(puml: str) -> str:
    """Deployment views: a node technology 'X｜note' shows the note on its own line under '[Deployment Node: X]' (#C00001: aws-icons.py centres it and turns it red)."""
    return re.sub(r'(<size:22>\[Deployment Node: [^\]｜]*)｜([^\]]*)\]</size>',
                  r'\1]</size>\\n<size:26><color:#C00001>\2</color></size>', puml)


def unwrap_nodes(puml: str) -> str:
    """Deployment views: drop the box of each node tagged Unwrapped, keeping what is inside; its arrows go to the box inside."""
    lines = puml.split("\n")
    out = []
    depth = None  # brace depth of the node being dropped
    level = 0
    dropped = {}  # alias of a dropped node -> alias of the first box inside it
    node = None
    for line in lines:
        m = UNWRAPPED.match(line.strip())
        if depth is None and m and "Unwrapped" in tags_of(m.group(1)):
            depth = level
            level += 1
            node = line.strip().split()[-2]
            continue
        if depth is not None and node not in dropped:
            inner = re.search(r" as (\S+)", line)
            if inner:
                dropped[node] = inner.group(1).rstrip("{").strip()
        if line.strip().endswith("{"):
            level += 1
        elif line.strip() == "}":
            level -= 1
            if depth is not None and level == depth:
                depth = None
                continue
        out.append(line[2:] if depth is not None and line.startswith("  ") else line)
    puml = "\n".join(out)
    for alias, inner in dropped.items():
        puml = re.sub(rf"(?m)^({re.escape(alias)})( \S*-\S*> )", rf"{inner}\2", puml)
        puml = re.sub(rf"(?m)^(\S+ \S*-\S*> ){re.escape(alias)}\b", rf"\1{inner}", puml)
    return puml


def title_boundaries(puml: str) -> str:
    """Container and component views: show the boundary titles (exported white on white) with their code paths."""
    if "Container View:" not in puml and "Component View:" not in puml:
        return puml
    puml = puml.replace('rectangle "Oxford Street\\n<size:16>[Software System]</size>" <<Boundary-',
                        f'rectangle "{SYSTEM_TITLE}" <<Boundary-', 1)
    for name, path in CONTAINER_PATHS.items():
        puml = re.sub(rf'rectangle "{re.escape(name)}\\n<size:16>\[Container: [^\]]*\]</size>" <<Boundary-',
                      f'rectangle "{name} {path}" <<Boundary-', puml, count=1)
    # Each boundary title in its own line colour
    return re.sub(r"(\.Boundary-\S+ \{[^}]*?LineColor: (#[0-9a-fA-F]{6});[^}]*?)FontColor: #ffffff;",
                  r"\1FontColor: \2;", puml)


def step_ranges(keys) -> str:
    """{'⑦', '⑧', '⑩', '㉔.1'} -> '⑦-⑧、⑩、㉔'; lettered keys are left out."""
    idx = sorted({STEPS.index(k[0]) for k in keys if k[0] in STEPS})
    runs = []
    for i in idx:
        if runs and i == runs[-1][1] + 1:
            runs[-1][1] = i
        else:
            runs.append([i, i])
    return "、".join(STEPS[a] if a == b else f"{STEPS[a]}-{STEPS[b]}" for a, b in runs)


def fill_title(puml: str, keys) -> str:
    """Replace {steps} in the view description with the steps this view actually draws."""
    steps = step_ranges(keys)
    return puml.replace(STEPS_PLACEHOLDER, f"本图步骤：{steps}" if steps else "本图无编号步骤", 1)


def compact(puml: str) -> str:
    puml = unwrap_nodes(puml)
    puml = add_aws_icons(puml)
    puml = node_notes(puml)
    puml = add_username_group(puml)
    puml = title_boundaries(puml)
    puml = escape_names(puml)
    if "Container View:" in puml or "Deployment View:" in puml:
        puml = path_containers(puml)
    colours = {}
    for name, body in STYLE.findall(puml):
        m = re.search(r"FontColor: (#[0-9a-fA-F]{6});", body)
        if m:
            colours[name] = m.group(1)

    rows = {}  # key -> (colour, text, technology)
    letters = iter("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    lines = []
    for line in puml.split("\n"):
        m = REL.match(line)
        if not m:
            lines.append(line)
            continue
        src, dst, style, encoded, label = m.groups()
        label = label or ""
        tech = ""
        t = TECH.search(label)
        if t:
            tech, label = t.group(1), label[: t.start()]
        tags = tags_of(encoded)
        arrow = "--" if "Undirected" in tags else "-->"
        if "NoKey" in tags:  # plain line: no number, no key-table row
            lines.append(f"{src} {arrow} {dst} <<{style}>>")
            continue
        keys = []
        for step, text in split_steps(label):
            key = step or next(letters)
            keys.append(key)
            if key not in rows:
                rows[key] = (colours.get(style, "#444444"), text, tech)
                continue
            # Same step on several arrows: one row, each arrow's file / function detail after "｜", joined by "；"
            colour, old, old_tech = rows[key]
            head, _, detail = text.partition("｜")
            if detail and old.split("｜")[0] == head:
                for part in detail.split("；"):  # a detail can hold several parts: add only the new ones
                    if "｜" not in old:
                        old = f"{old}｜{part}"
                    elif part not in old.split("｜", 1)[1].split("；"):
                        old = f"{old}；{part}"
            rows[key] = (colour, old, old_tech or tech)
        number = f'"<size:{LABEL_SIZE}>**{" ".join(arrow_keys(keys))}**</size>"'
        if "HeadLabel" in tags:  # number next to the arrow's end instead of its start
            lines.append(f"{src} {arrow} {number} {dst} <<{style}>>")
        else:
            lines.append(f"{src} {number} {arrow} {dst} <<{style}>>")

    def order(key: str) -> tuple[float, int, str]:
        """㉓ < ㉓.1 < ㉓.2 < ㉔; after ㉚ ⑭, ⑮ of the Backtest, then of the Daily Sim; lettered arrows (A, B, ...) last."""
        step, request = split_key(key)
        if request:
            return (STEPS.index("㉚") + 0.1 * (1 + list(REQUESTS).index(request)), STEPS.index(step[0]), "")
        if key[0] in STEPS:
            return (STEPS.index(key[0]), int(key[2:] or 0), "")
        return (len(STEPS), 0, key)

    # C1 / C2 views: extra 代码位置 column (the container whose code does the step)
    categorised = any(view in puml for view in CATEGORISED_VIEWS)
    header = "|= 编号 |= 代码位置 |= 转移数据 |= 作用 |= 协议 |" if categorised else "|= 编号 |= 转移数据 |= 作用 |= 协议 |"
    table = [f"skinparam legendFontSize {KEY_SIZE}", "legend top left", header]
    phase = None
    for key in sorted(rows, key=order):
        # Phase heading row before the first step of each phase
        current = phase_of(key)
        if current != phase:
            phase = current
            blank = f"|<{PHASE_BG}> " * (2 if categorised else 1)
            table.append(f"{blank}|<{PHASE_BG}> **{phase}** |<{PHASE_BG}> |<{PHASE_BG}> |")
        colour, text, tech = rows[key]
        category = f" {category_of(key)} |" if categorised else ""
        data, effect = data_effect(text.replace("|", "/"))
        table.append(f"| <color:{colour}>**{split_key(key)[0]}**</color> |{category} {data} | {effect} | {tech} |")
    table.append("endlegend")

    end = lines.index("@enduml")
    out = fill_title("\n".join(lines[:end] + table + lines[end:]), rows)
    return out


def compact_sequence(puml: str) -> str:
    """Dynamic views: each message shows its order and step ('3 ⑬'), text goes into the key table."""
    rows = []
    lines = []
    for line in puml.split("\n"):
        m = SEQ.match(line)
        if not m:
            lines.append(line)
            continue
        src, arrow, dst, style, order, label = m.groups()
        tech = ""
        t = TECH.search(label)
        if t:
            tech, label = t.group(1), label[: t.start()]
        s = re.match(rf"([{STEPS}](?:-[{STEPS}])?)\s*", label)
        step, text = (s.group(1), label[s.end():]) if s else ("", label)
        rows.append((order, step, text.strip(), tech))
        shown = f"{order} {step}".strip()
        lines.append(f"{src} {arrow} {dst} <<{style}>> : <size:{LABEL_SIZE}>**{shown}**</size>")

    table = [
        f"skinparam legendFontSize {KEY_SIZE}",
        f"skinparam sequenceMessageAlign {SEQ_ALIGN}",
        "legend top left",
        "|= 序号 |= 步骤 |= 转移数据 |= 作用 |= 协议 |",
    ]
    for order, step, text, tech in rows:
        shown = f"**{step}**" if step else ""
        data, effect = data_effect(text.replace("|", "/"))
        table.append(f"| **{order}** | {shown} | {data} | {effect} | {tech} |")
    table.append("endlegend")

    # '⑧-⑫' on one message counts as ⑧, ⑨, ..., ⑫
    keys = set()
    for _, step, _, _ in rows:
        if step:
            first, last = step[0], step[-1]
            keys.update(STEPS[STEPS.index(first): STEPS.index(last) + 1])
    end = lines.index("@enduml")
    return fill_title("\n".join(lines[:end] + table + lines[end:]), keys)


if __name__ == "__main__":
    for path in sys.argv[1:]:
        with open(path, encoding="utf-8") as f:
            src = f.read()
            sequence = any(SEQ.match(line) for line in src.split("\n"))
            puml = compact_sequence(src) if sequence else compact(src)
        with open(path, "w", encoding="utf-8") as f:
            f.write(puml)
        print(f"{path}: arrow labels moved to the key table")
