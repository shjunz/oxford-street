"""Finish a Structurizr-exported PlantUML view: labels, key table, boundary titles, badges.

Three kinds of view, told apart by their title:

- Static views (C1 System Context, C2 Container, C3 Component): no arrow carries a step number (steps.py checks
  workspace.dsl). In C1 and C2 every arrow shows only a number 1, 2, 3… in the order of workspace.dsl, valid in that
  view only; the number table in the legend gives each number's start, end, label and technology, and the legend lists
  the numbers per kind of arrow (arrows.py); side-by-side.py moves the legend to the right of the diagram. C3 arrows
  keep their short label and technology, unnumbered.
- Dynamic views (sequence diagrams, one per scene; their exported first title line "Dynamic View: …" is dropped): each message shows its step number ("RB5"); the key table takes the
  step's text from step-mapping.csv (steps.py), adds the message's own "｜<detail>", and says in which C3 the code is and
  in which D4 diagram the data. One colour per scene: the message arrows are drawn in it.
- The deployment view: numbered arrows (the TK steps) show their number next to the arrow's start, unnumbered ones a
  letter; the key table above the diagram (side-by-side.py moves it to the right) has one row per number.

All views: arrows tagged "Undirected" are drawn without an arrowhead, "HeadLabel" carry their number at the arrow's end,
"NoKey" are plain lines without label; "{steps}" in a view title becomes the list of steps the view draws; container
and component views get titled boundaries (Oxford Street and each container with its code path). Run by
`make diagrams` after the Structurizr export and before PlantUML renders the .puml.

    uv run --no-project python docs/architecture/System_architecture/render/compact-labels.py <file.puml> [...]
"""

import base64
import re
import sys
from pathlib import Path

from arrows import arrow_guide
from owners import OWNER, ROLES
from steps import SCENE_FOLDERS, SCENES, STEP_RE, expand_steps, join_steps, load_steps, scene_of, split_steps, step_key, step_ranges, step_refs

REL = re.compile(r'^(\S+) --> (\S+) <<(Relationship-([A-Za-z0-9+/=]+))>>(?: : "(.*)")?$')
TECH = re.compile(r'\\n<size:\d+>\[(.*)\]</size>$')
# Boxes of the exported diagram: the numbers in their text must be in the key table
BOX = re.compile(r'^\s*(?:rectangle|database|person|component|participant|actor|node) "')
# A boundary or group of a container view: its opening line
EMPTY_OPEN = re.compile(r'^\s*rectangle "[^"]*" <<(?:Boundary|Group)-[^>]*>>.*\{$')
# A message of a task workflow, exported or already finished: "a -> b <<style>> : …" or "a -[#colour]> b …"
WORKFLOW_MESSAGE = re.compile(r'^(\S+) -+(?:\[#[0-9A-Fa-f]{6}\])?> (\S+) <<Relationship-[^>]*>> : (.*)$', re.M)
# Name of a box (its first line, after the bold mark "==") and its alias
BOX_NAME = re.compile(r'^\s*(?:rectangle|database|person|component|node|queue) "(?:==)?(.*?)(?:\\n.*)?" <<[^>]*>> as (\S+)', re.M)
LABEL_SIZE = 26  # step number on the arrow
KEY_SIZE = 22  # key table text
# Dynamic (sequence) views: "a -> b <<style>> : 3: RB5｜detail"
SEQ = re.compile(r'^(\S+) (-+>) (\S+) <<(Relationship-[A-Za-z0-9+/=]+)>> : (\d+): (.*)$')
SEQ_ALIGN = "direction"  # message number sits at the sending end of the arrow
OTHER_PHASE = "其他（无编号）"
PHASE_BG = "#EEEEEE"
# One colour per scene: arrows of a dynamic view, numbers in the deployment view's key table
SCENE_COLOURS = {
    "LC": "#843c39",
    "TK": "#3182bd",
    "RB": "#1f77b4",
    "PF": "#9467bd",
    "MD": "#2ca02c",
    "FN": "#637939",
    "HY": "#8c564b",
    "BT": "#b8860b",
    "DS": "#c2489f",
}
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
    "经济假设": "/src/oxs/agent_hypothesis",
    "任务运行与存储": "/src/oxs/runtime",
    "策略加载": "/src/oxs/strategy_loader",
    "券商接口定义": "/src/oxs/broker_interface",
}
# Container boxes in the C2 container and deployment views also show their folder under the name
STORE_PATHS = {
    "策略数据": "/strategy/{name}",
    "共享数据": "/providers、/gold、/feature、/research",
}
STATIC_VIEWS = ("System Context View:", "Container View:", "Component View:")
# Static views whose arrows show only a number, valid in that view only, at the arrow's start
NUMBERED_STATIC = ("System Context View:", "Container View:", "Component View:")
# Written in a view description in workspace.dsl; replaced by the steps the view draws ("本图步骤：RB1–RB15")
STEPS_PLACEHOLDER = "{steps}"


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


# Written between the data and its effect in a step text: "通过检查的调仓权重 >> 算整数手订单"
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


def effects_of(text: str) -> list[str]:
    """'a >> b；c' -> ['b', 'c']: the effects of a step text, without their numbers."""
    effect = text.partition(EFFECT_SEP)[2]
    return list(dict.fromkeys(x.strip() for x in re.split(r"[｜；](?![^（）]*）)", effect) if x.strip()))


def numbered(items: list[str]) -> str:
    """['b', 'c'] -> '(1) b\\n (2) c'; one item stays as it is."""
    if len(items) == 1:
        return items[0]
    return "\\n ".join(f"({i}) {item}" for i, item in enumerate(items, 1))


def step_text(step: str, details: list[str]) -> tuple[str, list[str]]:
    """Data and effects of a step from step-mapping.csv, the arrows' own "｜<detail>" parts added last."""
    row = load_steps()[step]
    items = effects_of(f"{row['转移数据']}{EFFECT_SEP}{row['作用']}")
    return row["转移数据"], list(dict.fromkeys(items + [d for d in details if d]))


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


def fill_title(puml: str, keys) -> str:
    """Replace {steps} in the view description with the steps this view actually draws."""
    steps = step_ranges(keys)
    return puml.replace(STEPS_PLACEHOLDER, f"本图步骤：{steps}" if steps else "本图无编号步骤", 1)


def check_table(view: str, shown: set[str], listed: set[str]) -> None:
    """Stop if a number on an arrow or in a box has no row, or is not defined in step-mapping.csv."""
    missing = {s for s in shown - listed if not any(k.startswith(s + ".") for k in listed)}
    if missing:
        sys.exit(f"{view}: 图上的编号在表格里没有：{'、'.join(sorted(missing))}")
    unknown = {s for s in listed if STEP_RE.fullmatch(s) and s not in load_steps()}
    if unknown:
        sys.exit(f"{view}: 编号在 step-mapping.csv 里没有定义：{'、'.join(sorted(unknown))}")


def finish(puml: str) -> str:
    """The changes every view gets, before its arrows are rewritten."""
    puml = unwrap_nodes(puml)
    puml = add_aws_icons(puml)
    puml = no_auto_wrap(puml)
    puml = node_notes(puml)
    puml = title_boundaries(puml)
    puml = escape_names(puml)
    puml = deploy_badges(puml)
    if "Container View:" in puml or "Deployment View:" in puml:
        puml = path_containers(puml)
    return puml


def view_title(puml: str) -> str:
    m = re.search(r"^title (.*)", puml, re.M)
    return m.group(1) if m else "?"


def legend(view: str, lines: list[str], body: list[str], sequence: bool = False, numbered_view: bool = True) -> list[str]:
    """Legend at the top left: what the arrows and boxes mean, then the key table."""
    # Left: the AWS icon library of the deployment view centres all text by default
    return [f"skinparam legendFontSize {KEY_SIZE}", "<style>", "legend {", "  HorizontalAlignment left", "}",
            "</style>", "legend top left", *arrow_guide(view, lines, sequence=sequence, numbered=numbered_view),
            *body, "endlegend"]


def box_names(puml: str) -> dict[str, str]:
    """Alias -> name (the bold first line) of every box in a view."""
    return {m.group(2): m.group(1) for m in BOX_NAME.finditer(puml)}


def workflow_steps(folder: Path | None) -> dict[tuple[str, str], dict[str, list[str]]]:
    """(start, end) -> scene -> the steps its task workflow (structurizr-Workflow_<scene>.puml in `folder`) draws
    between them or between their files, scenes in the order of SCENES, steps in their order."""
    found = {}
    for scene in SCENES:
        path = folder / f"structurizr-Workflow_{scene}.puml" if folder else None
        if not path or not path.exists():
            continue
        for m in WORKFLOW_MESSAGE.finditer(path.read_text(encoding="utf-8")):
            # A file box of a container's workflow ("OxfordStreet.数据ETL.extractpy") stands for its container
            src, dst = (".".join(alias.split(".")[:2]) for alias in m.group(1, 2))
            if src == dst:
                continue
            # The message's steps: exported "3: BT1.3｜detail" or finished "<size:26>**BT1.3**</size>"
            label = re.sub(r"^\d+: ", "", m.group(3)).split("｜")[0]
            steps = found.setdefault((src, dst), {}).setdefault(scene, [])
            steps += [x for text in STEP_RE.findall(label) for x in expand_steps(text) if x not in steps]
    return found


def workflow_scenes(folder: Path | None) -> dict[tuple[str, str], list[str]]:
    """(start, end) -> the scenes whose task workflow draws a message between them, in the order of SCENES."""
    return {pair: list(scenes) for pair, scenes in workflow_steps(folder).items()}


def static(puml: str, folder: Path | None = None, scene: str | None = None) -> str:
    """C1, C2, C3: C1 and C2 show only a number on every arrow, its text in the number table (side-by-side.py moves
    the legend to the right); the full C2 numbers its arrows by task workflow, so the table has one part per scene, and
    the C2 of one workflow (`scene`) writes on each arrow the steps of that workflow it carries ("BT1.3"), the same
    numbers as its Workflow_<scene>; C3 arrows keep their label; the legend explains the lines and boxes."""
    view = view_title(puml)
    numbering = any(kind in puml for kind in NUMBERED_STATIC)
    by_workflow = numbering and "Container View:" in puml and scene is None
    names = box_names(puml)
    scenes_of = workflow_scenes(folder) if by_workflow else {}
    steps_of = {pair: by_scene[scene] for pair, by_scene in workflow_steps(folder).items() if scene in by_scene} if scene else {}
    lines = puml.split("\n")
    arrows = []  # (line index, src, dst, style, tags, text, technology, scenes)
    for i, line in enumerate(lines):
        m = REL.match(line)
        if not m:
            continue
        src, dst, style, encoded, label = m.groups()
        if label and STEP_RE.match(label):
            sys.exit(f"{view}: 静态视图的箭头不带步骤编号：{label}")
        text, tech = label or "", ""
        t = TECH.search(text)
        if t:
            tech, text = t.group(1), text[: t.start()]
        # One line per row: the label's own line breaks become a space
        text = re.sub(r"\s*\\n\s*", " ", text).strip()
        arrows.append((i, src, dst, style, tags_of(encoded), text, tech, scenes_of.get((src, dst), [])))
    if by_workflow:
        if not scenes_of:
            sys.exit(f"{view}: 找不到任务流程图（structurizr-Workflow_*.puml），编号表没法按任务流程分")
        # First the arrows of LC, then RB, …; an arrow drawn by several workflows goes under the first one
        order = list(SCENES)
        arrows.sort(key=lambda a: (order.index(a[7][0]) if a[7] else len(order), a[0]))
    if scene:
        missing = [f"{a[1]} → {a[2]}" for a in arrows if (a[1], a[2]) not in steps_of]
        if missing:
            sys.exit(f"{view}: 这些箭头在 Workflow_{scene} 里没有步骤：{'、'.join(missing)}")
        # In step order, so the table reads like the workflow
        arrows.sort(key=lambda a: min(map(step_key, steps_of[(a[1], a[2])])))

    head = "|= 编号 |" + ("= 任务流程 |" if by_workflow else "") + "= 从 |= 到 |= 传的是什么 |"
    note = "；按任务流程分组，画在几张任务流程图里的箭头排在第一张，「任务流程」列出全部" if by_workflow else ""
    table = [f"**编号表**　箭头上的编号在这里查：从哪里到哪里、传的是什么{note}", head]
    numbers, colours, current = {}, {}, 0
    for count, (i, src, dst, _, tags, text, _, scenes) in enumerate(arrows, 1):
        numbers[i] = " ".join(join_steps(sorted(steps_of[(src, dst)], key=step_key))) if scene else count
        # A call line of a workflow's C2 is not a data flow: no step number, "调用" in the table
        if scene and "Call" in tags:
            numbers[i] = None
        if by_workflow and (scenes[:1] or [None])[0] != current:
            current = (scenes[:1] or [None])[0]
            heading = f"{current} {SCENES[current][0]}（Workflow_{current}）" if current else "其他（不在任务流程图里）"
            table.append(f"|<{PHASE_BG}> |<{PHASE_BG}> |<{PHASE_BG}> **{heading}** |<{PHASE_BG}> |<{PHASE_BG}> |")
        colour = SCENE_COLOURS.get(scene or current)
        colours[i] = current if by_workflow else None
        if numbers[i] is None:
            number = "调用"
        elif colour and (scene or by_workflow):
            number = f"<color:{colour}>**{numbers[i]}**</color>"
        else:
            number = f"**{numbers[i]}**"
        scenes_cell = f" {'、'.join(scenes) or '—'} |" if by_workflow else ""
        table.append(f"| {number} |{scenes_cell} {names.get(src, src)} | {names.get(dst, dst)} | {text or '—'} |")

    out = []
    arrow_at = {a[0]: a for a in arrows}
    for i, line in enumerate(lines):
        if i not in arrow_at:
            out.append(line)
            continue
        _, src, dst, style, tags, text, tech, _ = arrow_at[i]
        arrow = "--" if "Undirected" in tags else "-->"
        label = REL.match(line).group(5)
        if numbering and numbers[i] is not None:
            # Same colour as the number in the table: the scene's in a workflow's C2 and in the full C2's parts
            colour = SCENE_COLOURS.get(scene or colours.get(i))
            shown = f"<color:{colour}>{numbers[i]}</color>" if colour else f"{numbers[i]}"
            label = f"<size:{LABEL_SIZE}>**{shown}**</size>"
        elif numbering:
            label = None
        if "NoKey" in tags and not numbering or not label:
            out.append(f"{src} {arrow} {dst} <<{style}>>")
            continue
        # The number sits at the arrow's start, like I0 and the task workflows; C3 without numbers keeps its label
        out.append(f'{src} "{label}" {arrow} {dst} <<{style}>>' if numbering else f'{src} {arrow} {dst} <<{style}>> : "{label}"')
    end = out.index("@enduml")
    out = out[:end] + legend(view, out, table if numbering else [], numbered_view=numbering) + out[end:]
    return "\n".join(out).replace(STEPS_PLACEHOLDER + "｜", "").replace(STEPS_PLACEHOLDER, "")


def scene_views(puml: str, folder: Path) -> dict[str, str]:
    """
    The C2 of each task workflow, cut from the exported full C2.

    Parameters
    ----------
    puml : str
        Exported full C2 (Container View), not yet finished.
    folder : Path
        Folder of the exported task workflows (structurizr-Workflow_<scene>.puml).

    Returns
    -------
    views : dict[str, str]
        Scene -> finished PlantUML of its C2: only the arrows its workflow draws, the boxes they join, and the
        boundaries that still hold a box.
    """
    finished = finish(puml)
    scenes_of = workflow_scenes(folder)
    views = {}
    for scene in SCENE_FOLDERS:
        lines, used = [], set()
        for line in finished.split("\n"):
            m = REL.match(line)
            if m and scene not in scenes_of.get((m.group(1), m.group(2)), []):
                continue
            if m:
                used |= {m.group(1), m.group(2)}
            lines.append(line)
        if not used:
            continue
        # Boxes start with "==" (bold name); boundary and group lines do not
        lines = [line for line in lines
                 if not ('"==' in line and (b := BOX_NAME.match(line)) and b.group(2) not in used)]
        # Drop boundaries left without a box, innermost first
        changed = True
        while changed:
            changed = False
            for i, line in enumerate(lines):
                if not EMPTY_OPEN.match(line):
                    continue
                j = i + 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
                if j < len(lines) and lines[j].strip() == "}":
                    del lines[i:j + 1]
                    changed = True
                    break
        name = SCENES[scene][0]
        text = re.sub(r"(\\n<size:\d+>)C2 Container｜[^<]*(</size>)",
                      rf"\1C2 {scene} {name}｜只画 Workflow_{scene} 用到的 container 和箭头；全部 container 见 C2-containers\2",
                      "\n".join(lines), count=1)
        views[scene] = static(text, folder, scene)
    return views


def deployment(puml: str) -> str:
    """Deployment view: numbers (TK) or letters on the arrows, their text in a key table."""
    view = view_title(puml)
    rows = {}  # key -> [data, effects, technology, tasks]
    shown = set()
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
        if "NoKey" in tags:
            lines.append(f"{src} {arrow} {dst} <<{style}>>")
            continue
        keys = []
        for step, tasks, text in split_steps(label):
            key = step or next(letters)
            keys.append(key)
            if step:
                data, effects = step_text(step, [x.strip() for x in text.split("｜") if x.strip()])
            else:
                text = re.sub(r"^\[[\w,]+\]\s*", "", text)
                data, effects = text.partition(EFFECT_SEP)[0].strip(), effects_of(text)
            row = rows.setdefault(key, [data, [], tech, []])
            row[1] += [e for e in effects if e not in row[1]]
            row[2] = row[2] or tech
            row[3] += [x for x in tasks if x not in row[3]]
        shown |= {k for k in keys if STEP_RE.fullmatch(k)}
        number = f'"<size:{LABEL_SIZE}>**{" ".join(join_steps(keys))}**</size>"'
        if "HeadLabel" in tags:
            lines.append(f"{src} {arrow} {number} {dst} <<{style}>>")
        else:
            lines.append(f"{src} {number} {arrow} {dst} <<{style}>>")

    table = ["|= 编号 |= 任务 |= 转移数据 |= 作用 |= 协议 |"]
    current = 0
    for key in sorted(rows, key=lambda k: (0, step_key(k), "") if STEP_RE.fullmatch(k) else (1, (), k)):
        scene = scene_of(key) if STEP_RE.fullmatch(key) else None
        if scene != current:
            current = scene
            heading = f"{scene} {SCENES[scene][0]}（{SCENES[scene][1]}）" if scene else OTHER_PHASE
            table.append(f"|<{PHASE_BG}> |<{PHASE_BG}> |<{PHASE_BG}> **{heading}** |<{PHASE_BG}> |<{PHASE_BG}> |")
        data, effects, tech, tasks = rows[key]
        colour = SCENE_COLOURS.get(scene, "#444444")
        table.append(f"| <color:{colour}>**{key}**</color> | {'、'.join(tasks) or '—'} | {data} | {numbered(effects)} | {tech} |")
    check_table(view, shown, set(rows))
    end = lines.index("@enduml")
    out = lines[:end] + legend(view, lines, table) + lines[end:]
    return fill_title("\n".join(out), list(rows))


def d4_cell(row: dict[str, str]) -> str:
    """The D4 diagrams of a step, then registry.md R4."""
    return "、".join([x for x in row["D4"].split("、") if x] + ["R4"])


def compact_sequence(puml: str) -> str:
    """Dynamic views: each message shows its step number, in the scene's colour; text goes into the key table."""
    # Show "__main__.py" as it is, like escape_names does in component views
    puml = re.sub(r'^(participant "[^"\\]*?)__(\w+?)__', r"\1~__\2~__", puml, flags=re.M)
    # Drop the exported first title line ("Dynamic View: Oxford Street"); the view's own title says what it is
    puml = re.sub(r"^(title )<size:\d+>Dynamic View: [^<]*</size>\\n", r"\1", puml, count=1, flags=re.M)
    view = view_title(puml)
    order = []  # steps in message order
    details = {}  # step -> the "｜<detail>" parts of its messages
    lines = []
    for line in puml.split("\n"):
        m = SEQ.match(line)
        if not m:
            lines.append(line)
            continue
        src, _, dst, style, _, label = m.groups()
        t = TECH.search(label)
        if t:
            label = label[: t.start()]
        steps = split_steps(label)
        if not all(step for step, _, _ in steps):
            sys.exit(f"{view}: 任务流程图的每条消息都要带编号：{label}")
        for step, _, text in steps:
            if step not in load_steps():
                sys.exit(f"{view}: {step} 在 step-mapping.csv 里没有定义")
            order.append(step)
            details.setdefault(step, []).extend(x.strip() for x in text.split("｜") if x.strip())
        colour = SCENE_COLOURS[scene_of(steps[0][0])]
        shown = " ".join(join_steps([step for step, _, _ in steps]))
        lines.append(f"{src} -[{colour}]> {dst} <<{style}>> : <size:{LABEL_SIZE}>**{shown}**</size>")

    if order != sorted(order, key=step_key):
        sys.exit(f"{view}: 消息要按编号的顺序排：{' '.join(order)}")
    table = [" ", "|= 编号 |= 转移数据 |= 作用 |= 代码 |= 数据 |"]
    listed = []
    for step in dict.fromkeys(order):
        parent = step.rpartition(".")[0]
        if parent in load_steps() and parent not in listed:
            # The step these arrows split: its own text, the arrows' text in the rows below
            listed.append(parent)
            data, effects = step_text(parent, [])
            row = load_steps()[parent]
            table.append(f"|<{PHASE_BG}> **{parent}** |<{PHASE_BG}> {data} |<{PHASE_BG}> {numbered(effects)} "
                         f"|<{PHASE_BG}> {row['代码位置']} |<{PHASE_BG}> {d4_cell(row)} |")
        data, effects = step_text(step, details[step])
        row = load_steps()[step]
        colour = SCENE_COLOURS[scene_of(step)]
        table.append(f"| <color:{colour}>**{step}**</color> | {data} | {numbered(effects)} | {row['代码位置']} | "
                     f"{d4_cell(row)} |")
    head = [f"skinparam sequenceMessageAlign {SEQ_ALIGN}"]
    shown = set().union(*(step_refs(line) for line in lines if BOX.match(line)), set(order))
    check_table(view, shown, set(order))
    end = lines.index("@enduml")
    out = lines[:end] + head + legend(view, lines, table, sequence=True) + lines[end:]
    return fill_title("\n".join(out), order)


def rewrite(puml: str, folder: Path | None = None) -> str:
    """One exported view, finished; `folder` holds the exported task workflows that C2 numbers its arrows by."""
    if any(SEQ.match(line) for line in puml.split("\n")):
        return compact_sequence(puml)
    puml = finish(puml)
    if "Deployment View:" in puml:
        return deployment(puml)
    if any(kind in puml for kind in STATIC_VIEWS):
        return static(puml, folder)
    sys.exit(f"compact-labels: 认不出视图类型：{view_title(puml)}")


if __name__ == "__main__":
    for path in sys.argv[1:]:
        src = Path(path).read_text(encoding="utf-8")
        folder = Path(path).parent
        Path(path).write_text(rewrite(src, folder), encoding="utf-8")
        print(f"{path}: labels finished")
        # The full C2 also gives one C2 per task workflow, written next to it as structurizr-C2_<scene>.puml
        if "Container View:" in src:
            for scene, text in scene_views(src, folder).items():
                (folder / f"structurizr-C2_{scene}.puml").write_text(text, encoding="utf-8")
                print(f"{folder}/structurizr-C2_{scene}.puml: C2 of Workflow_{scene}")
