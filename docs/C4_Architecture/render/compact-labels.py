"""Move arrow descriptions out of a Structurizr-exported PlantUML diagram into a key table.

Each arrow keeps only its step number (①-㉚, or a sub-step such as ㉔.1, or just ㉖ when
㉖.1, ㉖.2, ... share one arrow; unnumbered arrows get A, B, ...), drawn as a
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

STEPS = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳㉑㉒㉓㉔㉕㉖㉗㉘㉙㉚"
REL = re.compile(r'^(\S+) --> (\S+) <<(Relationship-([A-Za-z0-9+/=]+))>>(?: : "(.*)")?$')
TECH = re.compile(r'\\n<size:\d+>\[(.*)\]</size>$')
LABEL_SIZE = 26  # step number on the arrow
KEY_SIZE = 22  # key table text
# Dynamic (sequence) views: "a -> b <<style>> : 3: ⑭ text"
SEQ = re.compile(r'^(\S+) (-+>) (\S+) <<(Relationship-[A-Za-z0-9+/=]+)>> : (\d+): (.*)$')
SEQ_ALIGN = "direction"  # message number sits at the sending end of the arrow
STYLE = re.compile(r"^\s*\.(\S+) \{\n(.*?)^\s*\}", re.M | re.S)
# Key table phases: (first step, heading); lettered arrows go under OTHER_PHASE
PHASES = [
    ("①", "研究、策略移植与上线（①–⑦，人工）"),
    ("⑧", "rebalance 调仓请求（⑧–㉓，交易日盘中）"),
    ("㉔", "performance 核对上一轮（㉔–㉗，每轮调仓前）"),
]
OTHER_PHASE = "其他（无编号）"
# C2 container view only: (text, text with a note) for what the code does not do yet, in the key table
# and the container boxes. A text that is no longer in the view stops the run, so a stale note is noticed.
NOT_BUILT = "设计，尚未实现"
C2_NOTES = [
    # Performance runs as its own command after the close, not before every rebalance
    ("**performance 核对上一轮（㉔–㉗，每轮调仓前）**",
     f"**performance 核对上一轮（㉔–㉗，每轮调仓前）**（{NOT_BUILT}；现在 performance 收盘后单独运行）"),
    ("每轮调仓前（表现评估请求）", f"每轮调仓前（表现评估请求；{NOT_BUILT}）"),
    # No scheduler in the repo yet: both commands are run by hand
    ("1：rebalance 调仓（定时）\\n2：performance 表现评估（定时）",
     f"1：rebalance 调仓（定时）\\n2：performance 表现评估（定时）\\n（定时运行：{NOT_BUILT}）"),
    # Pre-trade checks data, weights and account only
    ("上一轮核对结果（未成交订单已撤、未成交比例）",
     f"上一轮核对结果（未成交订单已撤、未成交比例；{NOT_BUILT}）"),
    # Performance does not cancel the previous round's open orders
    ("上一轮仍未成交的本策略订单撤单（只撤 client_order_id 前缀是本策略的单，不动人工下的单）",
     f"上一轮仍未成交的本策略订单撤单（只撤 client_order_id 前缀是本策略的单，不动人工下的单；{NOT_BUILT}）"),
]
PHASE_BG = "#EEEEEE"
# Boundary titles in container and component views: Oxford Street, and each container with its code path
SYSTEM_TITLE = "Oxford Street /src/fbs"
CONTAINER_PATHS = {
    "策略包": "/strategy/{name}",
    "数据ETL": "/src/fbs/etl",
    "回测": "/src/fbs/backtesting",
    "实盘交易": "/src/fbs/live",
    "Pre-trade 风控": "/src/fbs/risk/pre_trade",
    "Post-trade 风控": "/src/fbs/risk/post_trade",
    "订单生成与提交": "/src/fbs/execution",
    "策略研究": "/src/fbs/research",
}
# Container boxes in the C2 container and deployment views also show their folder under the name
STORE_PATHS = {
    "策略数据": "/strategy/{name}/data",
    "运行记录": "/strategy/{name}/records",
}
# Views (C1 / C2) whose key gets the 分类 column
CATEGORISED_VIEWS = ("System Context View:", "Container View:", "Deployment View:")
# C1 / C2 key: one rough category per step (the container doing the work), shown with its folder
EXTERNAL = "外部系统"
STEP_CATEGORIES = [
    ("①", EXTERNAL),
    ("②", "策略研究"),
    ("③", EXTERNAL),
    ("⑥", "策略包"),
    ("⑦", "实盘交易"),
    ("⑧", "策略包"),
    ("⑨", "数据ETL"),
    ("⑫", "策略包"),
    ("⑭", "实盘交易"),
    ("⑮", "回测"),
    ("⑰", "Pre-trade 风控"),
    ("㉑", "订单生成与提交"),
    ("㉓", "实盘交易"),
    ("㉔", "Post-trade 风控"),
]
# Written in a view description in workspace.dsl; replaced by the steps the view draws ("本图步骤：⑧-⑬、⑮")
STEPS_PLACEHOLDER = "{steps}"
# IBKR username boxes (tag "Username") and the dashed group drawn around them
USERNAME_STYLE = "<<Element-" + base64.b64encode("Element,Username".encode()).decode() + ">>"
USERNAME_GROUP = "IBKR 账户的用户名（1 个账户，同一用户名同时只能登录一处）"
GROUP_STYLE = "Group-" + base64.b64encode(USERNAME_GROUP.encode()).decode()


def phase_of(key: str) -> str:
    """'⑮' -> rebalance heading, '㉔.1' -> performance heading, 'A' -> OTHER_PHASE."""
    if key[0] not in STEPS:
        return OTHER_PHASE
    heading = PHASES[0][1]
    for first, text in PHASES:
        if STEPS.index(key[0]) >= STEPS.index(first):
            heading = text
    return heading


def category_of(key: str) -> str:
    """'⑩' -> '数据ETL /src/fbs/etl', '①' -> '外部系统', 'A' -> ''."""
    if key[0] not in STEPS:
        return ""
    name = STEP_CATEGORIES[0][1]
    for first, text in STEP_CATEGORIES:
        if STEPS.index(key[0]) >= STEPS.index(first):
            name = text
    path = CONTAINER_PATHS.get(name)
    return f"{name} {path}" if path else name


def path_containers(puml: str) -> str:
    """Container and deployment views: add each container's folder under its name ('==策略包\\n/strategy/{name}')."""
    for name, path in {**CONTAINER_PATHS, **STORE_PATHS}.items():
        puml = re.sub(rf'(rectangle|database) "=={re.escape(name)}\\n(<size:16>\[Container)',
                      lambda m: f'{m.group(1)} "=={name}\\n<size:20>{path}</size>\\n{m.group(2)}', puml, count=1)
    return puml


def tags_of(encoded: str) -> set[str]:
    return set(base64.b64decode(encoded).decode("utf-8").split(","))


STEP = re.compile(rf"([{STEPS}](?:\.\d+)?)\s*")


def split_steps(text: str) -> list[tuple[str, str]]:
    """'⑭ a / ㉓.1 b' -> [('⑭', 'a'), ('㉓.1', 'b')]; text without a leading step -> [('', text)]."""
    out = []
    for part in re.split(rf"\s*/\s*(?=[{STEPS}])", text):
        m = STEP.match(part)
        if m:
            out.append((m.group(1), part[m.end():].strip()))
        else:
            out.append(("", part.strip()))
    return out


def arrow_keys(keys: list[str]) -> list[str]:
    """Sub-steps that share an arrow show as their step: ['㉖.1', '㉖.2'] -> ['㉖']; a lone '㉔.1' stays."""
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
    """{'⑧', '⑨', '⑪', '㉕.1'} -> '⑧-⑨、⑪、㉕'; lettered keys are left out."""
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
    puml = add_username_group(puml)
    puml = title_boundaries(puml)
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
            if detail and old.split("｜")[0] == head and detail not in old.split("｜", 1)[-1].split("；"):
                old = f"{old}；{detail}" if "｜" in old else f"{old}｜{detail}"
            rows[key] = (colour, old, old_tech or tech)
        number = f'"<size:{LABEL_SIZE}>**{" ".join(arrow_keys(keys))}**</size>"'
        if "HeadLabel" in tags:  # number next to the arrow's end instead of its start
            lines.append(f"{src} {arrow} {number} {dst} <<{style}>>")
        else:
            lines.append(f"{src} {number} {arrow} {dst} <<{style}>>")

    def order(key: str) -> tuple[int, int, str]:
        """㉔ < ㉔.1 < ㉔.2 < ㉕; lettered arrows (A, B, ...) last."""
        if key[0] in STEPS:
            return (STEPS.index(key[0]), int(key[2:] or 0), "")
        return (len(STEPS), 0, key)

    # C1 / C2 views: extra 分类 column (which container does the step, with its folder)
    categorised = any(view in puml for view in CATEGORISED_VIEWS)
    header = "|= 编号 |= 分类 |= 说明 |= 协议 |" if categorised else "|= 编号 |= 说明 |= 协议 |"
    table = [f"skinparam legendFontSize {KEY_SIZE}", "legend top left", header]
    phase = None
    for key in sorted(rows, key=order):
        # Phase heading row before the first step of each phase
        current = phase_of(key)
        if current != phase:
            phase = current
            blank = f"|<{PHASE_BG}> " * (2 if categorised else 1)
            table.append(f"{blank}|<{PHASE_BG}> **{phase}** |<{PHASE_BG}> |")
        colour, text, tech = rows[key]
        category = f" {category_of(key)} |" if categorised else ""
        table.append(f"| <color:{colour}>**{key}**</color> |{category} {text.replace('|', '/')} | {tech} |")
    table.append("endlegend")

    end = lines.index("@enduml")
    out = fill_title("\n".join(lines[:end] + table + lines[end:]), rows)
    # C2 container view: mark what the code does not do yet
    if "Container View:" in puml:
        for text, noted in C2_NOTES:
            if text not in out:
                sys.exit(f"compact-labels.py: C2_NOTES text not in the C2 container view: {text}")
            out = out.replace(text, noted)
    return out


def compact_sequence(puml: str) -> str:
    """Dynamic views: each message shows its order and step ('3 ⑭'), text goes into the key table."""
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
        "|= 序号 |= 步骤 |= 说明 |= 协议 |",
    ]
    for order, step, text, tech in rows:
        shown = f"**{step}**" if step else ""
        table.append(f"| **{order}** | {shown} | {text.replace('|', '/')} | {tech} |")
    table.append("endlegend")

    # '⑨-⑬' on one message counts as ⑨, ⑩, ..., ⑬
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
