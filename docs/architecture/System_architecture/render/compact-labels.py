"""Move arrow descriptions out of a Structurizr-exported PlantUML diagram into a key table.

Each arrow keeps only its step number (①-㉚, or a sub-step such as ㉓.1; sub-steps
that share an arrow are written ㉕.1/2/4, and the legend spells them out; unnumbered arrows get A, B, ...), drawn as a
tail label so it sits next to the arrow's start. The full text and technology go into a
table above the diagram (side-by-side.py moves it to the right in the C2 views), in one block for research and one per D4.1 task (TASKS in steps.py). Arrows tagged "Undirected" in workspace.dsl are drawn without
an arrowhead; arrows tagged "HeadLabel" carry their number at the arrow's end instead; arrows tagged "NoKey" are
plain lines with no number and no key row. Arrows that share a step share one key row, their
"｜<detail>" parts joined by "；"; an effect with several parts is numbered (1), (2), ... one per line. "{steps}" in a view title becomes the list of steps the view draws, and
container / component views get titled boundaries (Oxford Street and each container with its code path). The two C2
container views (MERGED_VIEWS) share one key table: the read view gets none, the write view lists the rows of both with
a 读写 column, and side-by-side.py draws them in one SVG. The legend starts with what each kind of arrow in the view
means (arrows.py). Run by `make diagrams` on the views listed in COMPACT_VIEWS, after the
Structurizr export and before PlantUML renders the .puml. The run stops if a number in the diagram has no row in its table.

    uv run --no-project python docs/architecture/System_architecture/render/compact-labels.py <file.puml> [...]
"""

import base64
import re
import sys
from pathlib import Path

from arrows import arrow_guide
from owners import OWNER, ROLES
from steps import STEPS, TASKS, dsl_steps, join_steps, split_steps, step_refs, sub_key, tasks_of

REL = re.compile(r'^(\S+) --> (\S+) <<(Relationship-([A-Za-z0-9+/=]+))>>(?: : "(.*)")?$')
TECH = re.compile(r'\\n<size:\d+>\[(.*)\]</size>$')
# Boxes of the exported diagram: the numbers in their text must be in the key table
BOX = re.compile(r'^\s*(?:rectangle|database|person|component|participant|actor|node) "')
WORKSPACE = Path(__file__).resolve().parent.parent / "workspace.dsl"
LABEL_SIZE = 26  # step number on the arrow
KEY_SIZE = 22  # key table text
# Dynamic (sequence) views: "a -> b <<style>> : 3: ⑬ text"
SEQ = re.compile(r'^(\S+) (-+>) (\S+) <<(Relationship-[A-Za-z0-9+/=]+)>> : (\d+): (.*)$')
SEQ_ALIGN = "direction"  # message number sits at the sending end of the arrow
STYLE = re.compile(r"^\s*\.(\S+) \{\n(.*?)^\s*\}", re.M | re.S)
# Key table blocks are the TASKS of steps.py; unnumbered arrows inside a container (C3) go under OTHER_PHASE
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
    "经济假设": "/src/oxs/research/hypothesis",
    "任务运行与存储": "/src/oxs/runtime",
}
# Container boxes in the C2 container and deployment views also show their folder under the name
STORE_PATHS = {
    "策略数据": "/strategy/{name}",
    "共享数据": "/providers、/gold、/feature",
}
# Deployment view: alias part of the boxes in the oxs-live task, and the requests it runs
LIVE_TASK = ".ECStaskoxslive."
# Deployment view: steps drawn only there (README: ㉘.1–㉘.4 只画在 C2-deployment-ibkr 上), the only rows of its table
DEPLOY_ONLY = ("㉘.1", "㉘.2", "㉘.3", "㉘.4")
LIVE_REQUESTS = {"rebalance", "performance"}
# C2 container views drawn in one SVG (write view on top, read view below): text in the view title -> 读写 column value;
# the read view goes first and has no table, the write view's table lists the rows of both
MERGED_VIEWS = {"C2 Container｜": "写", "C2 Container 下图：读": "读"}
READ_SIDE = "读"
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
    ("㉘", "任务运行与存储"),
    ("㉚", "共享数据（暂无代码）"),
]
# Steps whose sub-steps are in two containers, and sub-steps whose arrow ends in another container than their step's
SUBSTEP_CATEGORIES = {**dict.fromkeys(["㉘.1", "㉘.2", "㉘.3", "㉘.4"], "部署配置"), "㉕": "Pre-trade 风控、实盘交易", "㉖": "实盘交易、Post-trade 风控", "㉕.4": "实盘交易", "㉖.1": "实盘交易", "㉖.2": "实盘交易", "㉖.3": "实盘交易"}
# Written in a view description in workspace.dsl; replaced by the steps the view draws ("本图步骤：⑦-⑫、⑭")
STEPS_PLACEHOLDER = "{steps}"
# IBKR username boxes (tag "Username") and the dashed group drawn around them
USERNAME_STYLE = "<<Element-" + base64.b64encode("Element,Username".encode()).decode() + ">>"
USERNAME_GROUP = "prod 环境：Account Owner 的 IBKR 账户（同一用户名同时只能登录一处）"
GROUP_STYLE = "Group-" + base64.b64encode(USERNAME_GROUP.encode()).decode()


def category_of(key: str) -> str:
    """'⑨' -> '数据ETL', '①' -> '外部系统', 'A' -> ''."""
    if key[0] not in STEPS:
        return ""
    # ㉘.1.3 is in the category of ㉘.1
    for part in (key, key.rpartition(".")[0]):
        if part in SUBSTEP_CATEGORIES:
            return SUBSTEP_CATEGORIES[part]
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


# Written between the data and its effect in a relationship description: "⑲ 通过检查的调仓权重 >> 算整数手订单"
EFFECT_SEP = " >> "


def data_effect(text: str) -> tuple[str, str]:
    """'a >> b；c｜d' -> ('a', '(1) b\\n (2) c\\n (3) d'), one line each; a single effect gets no number."""
    data, _, effect = text.partition(EFFECT_SEP)
    # The space after each line break lines (2), (3) up with (1), which follows the "| " of its cell
    # "；" inside brackets belongs to its item
    items = [x.strip() for x in re.split(r"[｜；](?![^（）]*）)", effect) if x.strip()]
    items = list(dict.fromkeys(items))
    if len(items) > 1:
        effect = "\\n ".join(f"({i}) {item}" for i, item in enumerate(items, 1))
    return data.strip(), effect.strip()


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
    "!include <awslib14/ManagementGovernance/SystemsManagerParameterStore>",
    "!include <awslib14/Storage/SimpleStorageService>",
    "!include <awslib14/Containers/Fargate>",
    "!include <awslib14/MachineLearning/MachineLearning>",
]
AWS_ICONS = {
    "==EventBridge Scheduler": "<$EventBridge{scale=0.35,color=#E7157B}>",
    "==Secrets Manager": "<$SecretsManager{scale=0.35,color=#DD344C}>",
    "==SSM Parameter Store": "<$SystemsManagerParameterStore{scale=0.35,color=#E7157B}>",
    "Amazon S3\\n": "<$SimpleStorageService{scale=0.35,color=#7AA116}>",
    "ECS task: ": "<$Fargate{scale=0.35,color=#ED7100}>",
    "ECS service: ": "<$Fargate{scale=0.35,color=#ED7100}>",
    # awslib14 predates Amazon Bedrock: the Machine Learning category icon stands in for it
    "==Amazon Bedrock": "<$MachineLearning{scale=0.35,color=#01A88D}>",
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


# C3 boxes: deployment status tag of workspace.dsl -> badge under the technology line (legend text in arrows.py)
OWNER_COLOUR = "#1F4E79"
DEPLOY_BADGES = {
    "Deployed": ("[prod·paper]", "#2E7D32"),
    "NotDeployed": ("[未部署]", "#C62828"),
    "LocalOnly": ("[只在本机]", "#555555"),
}
COMPONENT_BOX = re.compile(r'^(\s*rectangle "==[^"]*?\[Component: [^\]]*\]</size>)(.*<<Element-([\w+/=]+)>>.*)$')


def deploy_badges(puml: str) -> str:
    """Component views: under its technology, each box shows its deployment status as a coloured badge and the
    role that signs off its business rules (owners.py)."""
    out = []
    for line in puml.split("\n"):
        m = COMPONENT_BOX.match(line)
        tags = tags_of(m.group(3)) if m else set()
        parts = [f"<color:{c}>{t}</color>" for tag, (t, c) in DEPLOY_BADGES.items() if tag in tags]
        parts += [f"<color:{OWNER_COLOUR}>验收：{ROLES[t[len(OWNER):]][1]}</color>"
                  for t in sorted(tags) if t.startswith(OWNER) and t[len(OWNER):] in ROLES]
        if parts:
            line = f"{m.group(1)}\\n<size:20><b>{'　'.join(parts)}</b></size>{m.group(2)}"
        out.append(line)
    return "\n".join(out)


def no_auto_wrap(puml: str) -> str:
    """All views: no box wraps its text by width (lines break only at \\n in workspace.dsl), as in the D4 and I diagrams."""
    puml = re.sub(r"^\s*MaximumWidth: \d+;\n", "", puml, flags=re.M)
    lines = puml.split("\n")
    # After the awslib14 includes, whose AWSCommon turns wrapping on
    at = max((i for i, line in enumerate(lines) if line.startswith(("@startuml", "!include <awslib"))), default=0)
    lines[at + 1:at + 1] = ["skinparam wrapWidth 0", "skinparam maxMessageSize 0"]
    return "\n".join(lines)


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
        # only the dropped node itself: the boxes inside it have aliases that start with its alias and a dot
        puml = re.sub(rf"(?m)^(\S+ \S*-\S*> ){re.escape(alias)}(?![\w.])", rf"\1{inner}", puml)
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


def add_row(rows: dict, key: tuple, colour: str, text: str, tech: str) -> None:
    """Add a key-table row; the same step on several arrows is one row, its "｜<detail>" parts joined by "；"; an effect with several parts is numbered (1), (2), ... one per line."""
    if key not in rows:
        rows[key] = (colour, text, tech)
        return
    colour, old, old_tech = rows[key]
    head, _, detail = text.partition("｜")
    if detail and old.split("｜")[0] == head:
        for part in detail.split("；"):  # a detail can hold several parts: add only the new ones
            if "｜" not in old:
                old = f"{old}｜{part}"
            elif part not in old.split("｜", 1)[1].split("；"):
                old = f"{old}；{part}"
    rows[key] = (colour, old, old_tech or tech)


def check_table(view: str, shown: set[str], listed: set[str], texts: list[str]) -> None:
    """Stop if a number on an arrow, in a box or in the table's own text has no row (view titles may name other views)."""
    missing = shown - listed
    if missing:
        sys.exit(f"{view}: 图上的编号在表格里没有：{'、'.join(sorted(missing))}")
    for text in texts:
        missing = {s for s in step_refs(text) if s not in listed and not any(k.startswith(s + ".") for k in listed)}
        if missing:
            sys.exit(f"{view}: 表格文字里提到的 {'、'.join(sorted(missing))} 在表格里没有：{text}")


def compact(puml: str, merged: dict | None = None) -> str:
    """
    Rewrite one exported view: numbers on the arrows, their text in a key table.

    Parameters
    ----------
    puml : str
        The view as Structurizr exported it.
    merged : dict | None
        Shared by the calls for the two MERGED_VIEWS: the read view leaves its rows and lines here for the write view.

    Returns
    -------
    str
        The rewritten view.
    """
    puml = unwrap_nodes(puml)
    puml = add_aws_icons(puml)
    puml = no_auto_wrap(puml)
    puml = node_notes(puml)
    puml = add_username_group(puml)
    puml = title_boundaries(puml)
    puml = escape_names(puml)
    puml = deploy_badges(puml)
    if "Container View:" in puml or "Deployment View:" in puml:
        puml = path_containers(puml)
    colours = {}
    for name, body in STYLE.findall(puml):
        m = re.search(r"FontColor: (#[0-9a-fA-F]{6});", body)
        if m:
            colours[name] = m.group(1)

    # C1 / C2 views: extra 代码位置 column (the container whose code does the step)
    categorised = any(view in puml for view in CATEGORISED_VIEWS)
    view = re.search(r"@startuml\n(?:.*\n)*?title (.*)", puml)
    view = view.group(1) if view else "?"
    rows = {}  # (task, key) -> (colour, text, technology); task None = unnumbered arrow inside a container
    shared = {}  # (task, key) -> row of a step whose tasks workspace.dsl does not name
    shown = set()  # step numbers drawn in the diagram
    letters = iter("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    lines = []
    for line in puml.split("\n"):
        m = REL.match(line)
        if not m:
            lines.append(line)
            if BOX.match(line):
                shown |= step_refs(line)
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
        for step, tasks, text in split_steps(label):
            # The deployment view repeats the arrows of the C2 container views: leave out what oxs-live never runs (⑪.5)
            if LIVE_TASK in src and step and not set(tasks or tasks_of(step)) & LIVE_REQUESTS:
                continue
            key = step or next(letters)
            keys.append(key)
            if not step and not tasks and categorised:
                sys.exit(f"{view}: 没有编号的箭头要写明任务，例如 \"[rebalance] ...\"：{text}")
            named = bool(tasks) or not step
            table_rows = rows if named else shared
            for task in tasks or (tasks_of(step) if step else [None]):
                add_row(table_rows, (task, key), colours.get(style, "#444444"), text, tech)
        shown |= {k for k in keys if k[0] in STEPS}
        numbers = join_steps(keys)
        number = f'"<size:{LABEL_SIZE}>**{" ".join(numbers)}**</size>"'
        if "HeadLabel" in tags:  # number next to the arrow's end instead of its start
            lines.append(f"{src} {arrow} {number} {dst} <<{style}>>")
        else:
            lines.append(f"{src} {number} {arrow} {dst} <<{style}>>")

    # A step that names its task ("⑩[data_update]") replaces the shared text of the same step in that task
    rows = {**shared, **rows}
    # Numbers written only inside a box, such as ⑪.3
    texts = dsl_steps(WORKSPACE)
    for step in shown - {key for _, key in rows}:
        subs = sorted(key for key, _ in texts if key.startswith(step + "."))
        if subs:
            sys.exit(f"{view}: 图上只写了 {step}，要写明是哪几个小步骤（{'、'.join(dict.fromkeys(subs))}）")
        text = next((t for (k, _), t in texts.items() if k == step), None)
        if text is None:
            sys.exit(f"{view}: 图上的 {step} 在 workspace.dsl 里没有定义")
        colour = next((row[0] for (_, key), row in rows.items() if key[0] == step[0]), "#444444")
        for task in tasks_of(step):
            rows[task, step] = (colour, text, "")

    # C2 container views: the read view hands its rows to the write view, whose table lists both
    side = next((value for text, value in MERGED_VIEWS.items() if text in view), None) if merged is not None else None
    guide_lines = lines
    if side:
        sides = merged.setdefault("sides", {})
        for row in rows:
            sides.setdefault(row, set()).add(side)
        if side == READ_SIDE:
            check_table(view, shown, {key for _, key in rows}, [text for _, text, _ in rows.values()])
            merged["rows"], merged["lines"] = rows, lines
            return "\n".join(lines)
        for row, (colour, text, tech) in merged.get("rows", {}).items():
            add_row(rows, row, colour, text, tech)
        guide_lines = lines + merged.get("lines", [])

    def order(row: tuple[str | None, str]) -> tuple:
        """Task by task; in a task ㉘ (task start) first, then ㉓ < ㉓.1 < ㉓.2 < ㉔, lettered arrows last."""
        task, key = row
        block = list(TASKS).index(task) if task else len(TASKS)
        if key[0] not in STEPS:
            return (block, len(STEPS), (), key)
        return (block, -1 if key[0] == "㉘" else STEPS.index(key[0]), sub_key(key), "")

    header = "|= 编号 |" + ("= 读写 |" if side else "") + ("= 代码位置 |" if categorised else "") + "= 转移数据 |= 作用 |= 协议 |"
    # Left: the AWS icon library of the deployment view centres all text by default
    table = [f"skinparam legendFontSize {KEY_SIZE}",
             "<style>", "legend {", "  HorizontalAlignment left", "}", "</style>", "legend top left", *arrow_guide(view, guide_lines), header]
    # Deployment view: the table lists only ㉘.1–㉘.4, drawn only here; the other numbers are explained in the C2 container views
    listed = rows
    if "Deployment View:" in puml:
        listed = {(task, key): row for (task, key), row in rows.items() if key[0] not in STEPS or key in DEPLOY_ONLY or key.rpartition(".")[0] in DEPLOY_ONLY}
    current = ""
    for task, key in sorted(listed, key=order):
        # Heading row before the first step of each task
        if task != current:
            current = task
            heading = OTHER_PHASE
            if task:
                name, when = TASKS[task]
                # In execution order: ㉘ task start, the task's own steps, ㉙ task end
                drawn = [k for t, k in listed if t == task]
                parts = [[k for k in drawn if k[0] == "㉘"], [k for k in drawn if k[0] not in "㉘㉙"],
                         [k for k in drawn if k[0] == "㉙"]]
                steps = "、".join(step_ranges(part) for part in parts if part)
                heading = f"{name}（{steps}，{when}）" if steps else f"{name}（{when}）"
            blank = f"|<{PHASE_BG}> " * (1 + categorised + bool(side))
            table.append(f"{blank}|<{PHASE_BG}> **{heading}** |<{PHASE_BG}> |<{PHASE_BG}> |")
        colour, text, tech = rows[task, key]
        category = f" {category_of(key)} |" if categorised else ""
        # 读写: 写 = drawn in the top view, 读 = in the view below
        read_write = f" {'、'.join(sorted(merged['sides'][task, key], reverse=True))} |" if side else ""
        data, effect = data_effect(text.replace("|", "/"))
        table.append(f"| <color:{colour}>**{key}**</color> |{read_write}{category} {data} | {effect} | {tech} |")
    if listed is not rows:
        table.append("其他编号的含义见 C2-containers 右边的表格")
    table.append("endlegend")
    check_table(view, shown, {key for _, key in rows}, [text for _, text, _ in rows.values()])

    end = lines.index("@enduml")
    return fill_title("\n".join(lines[:end] + table + lines[end:]), [key for _, key in rows])


def range_notes(steps: list[str]) -> list[str]:
    """Legend line for a message that stands for several steps: "⑨-⑬ = ⑨、⑩、⑪.1/2/3/4、⑫.1/2、⑬"."""
    texts = dsl_steps(WORKSPACE)
    out = []
    for span in dict.fromkeys(s for s in steps if "-" in s):
        keys = []
        for step in STEPS[STEPS.index(span[0]): STEPS.index(span[-1]) + 1]:
            subs = sorted({k for k, _ in texts if k.startswith(step + ".") and "rebalance" in tasks_of(k)})
            keys += subs or [step]
        out.append(f"{span} = {'、'.join(join_steps(keys))}")
    return out


def compact_sequence(puml: str) -> str:
    """Dynamic views: each message shows its order and step ('3 ⑬'), text goes into the key table."""
    # Show "__main__.py" as it is, like escape_names does in component views
    puml = re.sub(r'^(participant "[^"\\]*?)__(\w+?)__', r"\1~__\2~__", puml, flags=re.M)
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
        s = re.match(rf"([{STEPS}]-[{STEPS}])\s*", label)  # "⑨-⑬ ...": one message for several steps
        steps = [(s.group(1), [], label[s.end():].strip())] if s else split_steps(label)
        rows += [(order, step, text, tech) for step, _, text in steps]
        shown = " ".join([order, *join_steps([step for step, _, _ in steps if step])])
        lines.append(f"{src} {arrow} {dst} <<{style}>> : <size:{LABEL_SIZE}>**{shown}**</size>")

    view = re.search(r"^title (.*)", puml, re.M)
    view = view.group(1) if view else "?"
    table = [
        f"skinparam legendFontSize {KEY_SIZE}",
        f"skinparam sequenceMessageAlign {SEQ_ALIGN}",
        "legend top left",
        *arrow_guide(view, lines, sequence=True)[:-1],
        *range_notes([step for _, step, _, _ in rows]),
        " ",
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
            first, last = step[0], step.split("-")[-1][0]
            keys.update(STEPS[STEPS.index(first): STEPS.index(last) + 1] if "-" in step else [step])
    shown = set().union(*(step_refs(line) for line in lines if BOX.match(line)), keys)
    check_table(view, shown, keys, [text for _, _, text, _ in rows])

    end = lines.index("@enduml")
    return fill_title("\n".join(lines[:end] + table + lines[end:]), keys)


def is_read_view(path: str) -> bool:
    """True if the file is the read view of MERGED_VIEWS, which has to run before the write view."""
    text = Path(path).read_text(encoding="utf-8")
    return any(title in text for title, side in MERGED_VIEWS.items() if side == READ_SIDE)


if __name__ == "__main__":
    merged = {}
    for path in sorted(sys.argv[1:], key=lambda p: not is_read_view(p)):
        with open(path, encoding="utf-8") as f:
            src = f.read()
            sequence = any(SEQ.match(line) for line in src.split("\n"))
            puml = compact_sequence(src) if sequence else compact(src, merged)
        with open(path, "w", encoding="utf-8") as f:
            f.write(puml)
        print(f"{path}: arrow labels moved to the key table")
