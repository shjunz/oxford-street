"""
steps.py - The step numbers of the dynamic views, and the check that every file uses them the same way.

Every step has one number: a two-letter scene prefix and a number inside the scene, RB7.1 for a sub-step
(SCENES). docs/architecture/Core_Entity/step-mapping.csv is the only place that defines a step and its
text; the dynamic views of workspace.dsl name the steps they draw ("RB5" or "RB5｜<what happens on this arrow>"),
compact-labels.py builds their key tables from the CSV. Run as a script (by `make diagrams` and
`make data-diagrams`) it stops with an error when:
    1. step-mapping.csv has a malformed, repeated or unsorted number, or a sub-step without its step
    2. workspace.dsl names a number the CSV does not define, an arrow of a static view (C1, C2, C3) carries a
       number, or a step of the CSV is drawn in no dynamic view and on no line of an Infra I diagram (the TK steps:
       on the lines of I2-compute)
    3. a document, diagram, code file or test uses a number the CSV does not define, or an old step number
       (circled numbers), or a Roman numeral
    4. registry.md R4 does not list every step exactly once with the CSV text (its "转移数据" column)
    5. the D4 column of the CSV does not list exactly the D4 diagrams that use the step
    6. docs/architecture/System_architecture/README.md does not point to step-mapping.csv and registry.md R4

    uv run --no-project python docs/architecture/System_architecture/render/steps.py <repo root>
"""

# %%
# Imports
import csv
import re
import sys
from functools import cache
from pathlib import Path

# %%
# Scenes and steps

# Scene prefix -> (name, when it runs), in reading order (README of System_architecture)
SCENES = {
    "LC": ("策略生命周期", "人工：研究、移植、回测、上线"),
    "TK": ("任务开始和结束", "每个 ECS task 开始和结束时"),
    "RB": ("rebalance 实盘调仓", "EventBridge 按调仓频率定时触发"),
    "PF": ("performance 实盘表现评估", "每个交易日收盘后"),
    "MD": ("data_update 行情数据更新", "每日休市后增量更新，第一次即全量"),
    "FN": ("data_update_fed Fed 新闻下载", "每日休市后"),
    "HY": ("research_hypothesis 经济假设", "每个交易日 17:15（芝加哥时间），在新闻下载之后"),
    "BT": ("backtest 回测", "Quant Developer 在本机手动运行，不需要账户"),
    "DS": ("daily_sim 每日仿真", "每个交易日，data_update 成功后自动运行"),
}
# Folder of each task workflow under C2_Container/: its Workflow_<scene> and C2_<scene> (TK has none)
SCENE_FOLDERS = {
    "LC": "LC_Lifecycle",
    "RB": "RB_Rebalance",
    "PF": "PF_Performance",
    "MD": "MD_DataUpdate",
    "FN": "FN_FedNews",
    "HY": "HY_Hypothesis",
    "BT": "BT_Backtest",
    "DS": "DS_DailySim",
}
# Task each scene runs as; LC is done by hand, TK steps belong to every task ("TK1[rebalance] ..." names one)
SCENE_TASKS = {
    "LC": [],
    "TK": ["rebalance", "performance", "data_update", "data_update_fed", "research_hypothesis", "backtest", "daily_sim"],
    "RB": ["rebalance"],
    "PF": ["performance"],
    "MD": ["data_update"],
    "FN": ["data_update_fed"],
    "HY": ["research_hypothesis"],
    "BT": ["backtest"],
    "DS": ["daily_sim"],
}
TASKS = SCENE_TASKS["TK"]

STEP = rf"(?:{'|'.join(SCENES)})\d+(?:\.\d+)*"
# A number starts a word, or follows the two characters \n of a PlantUML label (\nRB15)
_START = r"(?:(?<![A-Za-z0-9_])|(?<=\\n))"
STEP_RE = re.compile(rf"{_START}{STEP}(?![\d.]*\d)")
OLD = re.compile("[\u2460-\u2473\u3251-\u325a]")  # circled 1-20 and 21-30
ROMAN = re.compile("[\u2160-\u217f]")
_TASK_LIST = rf"\[((?:{'|'.join(TASKS)})(?:,(?:{'|'.join(TASKS)}))*)\]"
# "TK1[rebalance] text", "RB7.1 text", "RB5｜detail", "[rebalance] text" (unnumbered, with its tasks)
LABEL = re.compile(rf"({STEP})?(?:{_TASK_LIST})?\s*")
# "RB1–RB15", "MD3-MD6", "RB7.1–RB7.3"
RANGE = re.compile(rf"{_START}({STEP})(?:\s*[-–]\s*({STEP}))?(?![\d.]*\d)")

ROOT = Path(__file__).resolve().parents[4]
MAPPING = "docs/architecture/Core_Entity/step-mapping.csv"
WORKSPACE = "docs/architecture/System_architecture/render/workspace.dsl"
ARCH_README = "docs/architecture/System_architecture/README.md"
D4_FILES = {
    "D4-1": "docs/architecture/Data_architecture/D4_lineage/D4-1-pipeline-dag.puml",
    "D4-2": "docs/architecture/Data_architecture/D4_lineage/D4-2-dataset-lineage.puml",
    "D4-3": "docs/architecture/Data_architecture/D4_lineage/D4-3-trading-round-execution.puml",
}


@cache
def load_steps(root: Path = ROOT) -> dict[str, dict[str, str]]:
    """
    Every step of step-mapping.csv, in its order.

    Returns
    -------
    dict[str, dict[str, str]]
        number -> the row: 转移数据, 作用, 旧编号, 代码位置, D4.
    """
    with (root / MAPPING).open(encoding="utf-8", newline="") as f:
        return {row["编号"]: row for row in csv.DictReader(f)}


def step_text(step: str, root: Path = ROOT) -> str:
    """'RB5' -> '每日权重 >> 交给实盘交易，用来调仓'."""
    row = load_steps(root)[step]
    return f"{row['转移数据']} >> {row['作用']}"


def scene_of(step: str) -> str:
    """'RB7.1' -> 'RB'."""
    return step[:2]


def sub_key(step: str) -> tuple[int, ...]:
    """Numbers of a step inside its scene: 'RB7' -> (7,), 'RB7.2' -> (7, 2)."""
    return tuple(int(n) for n in step[2:].split("."))


def step_key(step: str) -> tuple:
    """Sort key: scenes in reading order, then the numbers: RB5 < RB7 < RB7.1 < RB10 < PF1."""
    return (list(SCENES).index(scene_of(step)), sub_key(step))


def parents(root: Path = ROOT) -> set[str]:
    """Steps made of sub-steps (RB7 of RB7.1-RB7.3): written where the sub-steps are not told apart."""
    return {s.rpartition(".")[0] for s in load_steps(root) if "." in s}


def tasks_of(step: str) -> list[str]:
    """Tasks that run a step: 'RB5' -> ['rebalance']; the TK steps run in every task."""
    return SCENE_TASKS[scene_of(step)]


def split_steps(text: str) -> list[tuple[str, list[str], str]]:
    """
    Split an arrow's text into its steps.

    'TK1[rebalance] a / TK1[performance] b' -> [('TK1', ['rebalance'], 'a'), ('TK1', ['performance'], 'b')];
    'RB5｜detail' -> [('RB5', [], '｜detail')]; an unnumbered text has step ''.
    """
    out = []
    for part in re.split(rf"\s*/\s*(?={STEP})", text):
        m = LABEL.match(part)
        out.append((m.group(1) or "", m.group(2).split(",") if m.group(2) else [], part[m.end():].strip()))
    return out


def join_steps(keys: list[str]) -> list[str]:
    """Sub-steps of one step written together, on the last level: ['RB7.1', 'RB7.2', 'RB8'] -> ['RB7.1/2', 'RB8']."""
    subs = {}
    for key in dict.fromkeys(keys):
        head, _, sub = key.rpartition(".")
        subs.setdefault(head if sub and head else key, []).append(sub if head else "")
    return [f"{head}.{'/'.join(sorted(s, key=int))}" if s[0] else head for head, s in subs.items()]


def expand_steps(text: str) -> list[str]:
    """Reverse of join_steps for one number: 'RB7.1/2/3' -> ['RB7.1', 'RB7.2', 'RB7.3']."""
    first, *more = text.split("/")
    head, dot, _ = first.rpartition(".")
    return [first, *(f"{head}.{s}" for s in more)] if dot else [text]


def step_refs(text: str, root: Path = ROOT) -> set[str]:
    """
    Every step number written in a text, ranges expanded with the steps of the CSV between both ends.

    'RB1–RB3、PF1' -> {RB1, RB2, RB3, PF1}; 'RB7.1–RB7.3' -> {RB7.1, RB7.2, RB7.3}. A number the CSV does not define
    is returned as it is, so the check can report it.
    """
    steps = load_steps(root)
    out = set()
    for first, last in RANGE.findall(text):
        out.add(first)
        if not last:
            continue
        out.add(last)
        if scene_of(first) == scene_of(last):
            low, high = step_key(first), step_key(last)
            out.update(s for s in steps if low <= step_key(s) <= high and (len(sub_key(s)) <= len(sub_key(last))
                                                                            or sub_key(s)[0] < sub_key(last)[0]))
    return out


def step_ranges(keys) -> str:
    """{'RB1', 'RB2', 'RB3', 'RB7.1', 'PF1'} -> 'RB1–RB3、RB7、PF1': top-level numbers, runs joined; letters left out."""
    tops = sorted({(scene_of(k), sub_key(k)[0]) for k in keys if STEP_RE.fullmatch(k)},
                  key=lambda s: (list(SCENES).index(s[0]), s[1]))
    runs = []
    for scene, n in tops:
        if runs and runs[-1][0] == scene and runs[-1][2] == n - 1:
            runs[-1][2] = n
        else:
            runs.append([scene, n, n])
    return "、".join(f"{s}{a}" if a == b else f"{s}{a}–{s}{b}" for s, a, b in runs)


# %%
# Steps drawn in workspace.dsl

# Views that may number their arrows: the dynamic views (the TK steps are drawn in the Infra I diagrams)
_NUMBERED_VIEW = re.compile(r"^\s*dynamic ")
_ARROW = re.compile(r'^\s*(\S+) -> (\S+) "((?:[^"\\]|\\.)*)"')


def dsl_steps(dsl: Path) -> tuple[dict[str, list[int]], list[str]]:
    """
    Step numbers written on the arrows of workspace.dsl.

    Returns
    -------
    drawn : dict[str, list[int]]
        number -> lines of the dynamic views that draw it.
    errors : list[str]
        Arrows of the model (static views) that carry a number.
    """
    drawn, errors = {}, []
    depth, numbered_at = 0, None
    for n, line in enumerate(dsl.read_text(encoding="utf-8").split("\n"), 1):
        code = "" if line.strip().startswith("#") else line
        if numbered_at is None and _NUMBERED_VIEW.match(code):
            numbered_at = depth
        m = _ARROW.match(code)
        if m:
            for step, _, _ in split_steps(m.group(3)):
                if not step:
                    continue
                if numbered_at is None:
                    errors.append(f"{dsl.name}:{n}: 静态视图（C1、C2、C3）的箭头不带编号：{step}")
                else:
                    drawn.setdefault(step, []).append(n)
        depth += code.count("{") - code.count("}")
        if numbered_at is not None and depth <= numbered_at:
            numbered_at = None
    return drawn, errors


# %%
# Steps drawn in the Infra I diagrams

# Folder of the I diagrams, and a PlantUML line between two boxes: 'A "label" --> B', 'A <-- B : "label"'
INFRA = "docs/architecture/Infra_architecture"
_LINE = re.compile(r'^\s*\w+\s+(?:"[^"]*"\s+)?[<]?[-.]+(?:\[[^\]]*\])?[-.]*[>]?\s+(?:"[^"]*"\s+)?\w+(?:\s*:.*)?$')


def infra_steps(root: Path) -> dict[str, list[str]]:
    """
    Step numbers written on the lines of the Infra I diagrams.

    Returns
    -------
    drawn : dict[str, list[str]]
        number -> 'file:line' of every I-diagram line that carries it.
    """
    drawn = {}
    for path in sorted((root / INFRA).rglob("*.puml")):
        for n, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
            if line.lstrip().startswith("'") or not _LINE.match(line):
                continue
            for step in step_refs(line, root):
                drawn.setdefault(step, []).append(f"{path.relative_to(root).as_posix()}:{n}")
    return drawn


# %%
# Check

# Files that may keep the old numbers: the mapping table (its 旧编号 column), registry.md (the 旧编号 column of R4,
# checked below), this script; generated files are checked through their sources
OLD_ALLOWED = {MAPPING, "docs/architecture/Core_Entity/registry.md", "docs/architecture/System_architecture/render/steps.py"}
SCAN = ["docs/architecture", "src", "tests", "strategy", "infra", "docs/render", "README.md", "Makefile", "Dockerfile"]
SKIP_PARTS = {"__pycache__", "cdk.out", "node_modules", ".venv", "oxs.egg-info"}
SUFFIXES = {".puml", ".iuml", ".md", ".csv", ".json", ".py", ".dsl", ".yaml", ".yml", ".txt", ""}
# Generated from test-diagrams.py, which is scanned
GENERATED = ("docs/architecture/Test_architecture/T1_coverage/", "docs/architecture/Test_architecture/T2_traceability/")


def scanned_files(root: Path) -> list[Path]:
    """Every text file whose step numbers are checked."""
    out = []
    for name in SCAN:
        base = root / name
        paths = [base] if base.is_file() else base.rglob("*")
        for path in paths:
            rel = path.relative_to(root).as_posix()
            if (path.is_file() and path.suffix in SUFFIXES and not SKIP_PARTS & set(path.parts)
                    and not rel.startswith(GENERATED) and path.name != "step-mapping.csv"):
                out.append(path)
    return sorted(out)


def check(root: Path) -> list[str]:
    """Every place where a file does not use the steps of step-mapping.csv."""
    errors = []
    steps = load_steps(root)
    known = set(steps)

    # 1. The table itself
    previous = None
    for step in steps:
        if not STEP_RE.fullmatch(step):
            errors.append(f"{MAPPING}: 编号格式不对：{step}")
            continue
        if previous and step_key(step) <= step_key(previous):
            errors.append(f"{MAPPING}: {step} 要排在 {previous} 前面，或重复了")
        if "." in step and step.rpartition(".")[0] not in known:
            errors.append(f"{MAPPING}: {step} 没有上一级编号 {step.rpartition('.')[0]}")
        previous = step

    # 2. workspace.dsl: numbers only in the dynamic views; every step drawn there or on a line of an I diagram
    drawn, static = dsl_steps(root / WORKSPACE)
    on_lines = infra_steps(root)
    errors += static
    errors += [f"{WORKSPACE}:{lines[0]}: {s} 在 step-mapping.csv 里没有定义" for s, lines in drawn.items() if s not in known]
    errors += [f"{WORKSPACE}: {s} 没有画在任何任务流程图或 I 图（例如 I2-compute）的线上" for s in steps
               if s not in drawn and s not in on_lines and s not in parents(root)]

    # 3. Every file: no old numbers, no Roman numerals, only defined numbers
    for path in scanned_files(root):
        rel = path.relative_to(root).as_posix()
        try:
            lines = path.read_text(encoding="utf-8").split("\n")
        except UnicodeDecodeError:
            continue
        generated = False
        for n, line in enumerate(lines, 1):
            # The owners table of a module README is written by owners.py from workspace.dsl, checked there
            if "component-owners:start" in line or "component-owners:end" in line:
                generated = "component-owners:start" in line
                continue
            if generated:
                continue
            where = f"{rel}:{n}"
            if OLD.search(line) and rel not in OLD_ALLOWED:
                errors.append(f"{where}: 旧编号 {''.join(dict.fromkeys(OLD.findall(line)))}，改用 step-mapping.csv 的新编号")
            if ROMAN.search(line):
                errors.append(f"{where}: 罗马数字，改用 step-mapping.csv 的编号")
            for step in sorted(step_refs(line, root) - known):
                errors.append(f"{where}: {step} 在 step-mapping.csv 里没有定义")

    # Every D and infra diagram says what its arrows (or lines) mean (C1-C3: arrows.py, C4: code-diagrams.py)
    for folder in ("docs/architecture/Data_architecture", "docs/architecture/Infra_architecture"):
        for path in sorted((root / folder).rglob("*.puml")):
            text = path.read_text(encoding="utf-8")
            if "箭头怎么看" not in text and "线怎么看" not in text:
                errors.append(f"{path.relative_to(root)}: 图例里没有「箭头怎么看」")

    # 4. registry.md R4: one row per step, with the CSV text
    registry = (root / "docs/architecture/Core_Entity/registry.md").read_text(encoding="utf-8")
    r4 = registry.split("## R4 ")[1].split("\n## ")[0]
    rows = {}
    for line in r4.split("\n"):
        m = re.match(rf"\| ({STEP}) \| [^|]* \| ([^|]*) \|", line)
        if not m:
            continue
        if m.group(1) in rows:
            errors.append(f"registry.md R4: {m.group(1)} 写了两行")
        rows[m.group(1)] = m.group(2).strip()
    for step, row in steps.items():
        if step not in rows:
            errors.append(f"registry.md R4: 缺 {step}（{row['转移数据']}）")
        elif rows.pop(step) != row["转移数据"]:
            errors.append(f"registry.md R4: {step} 的「转移数据」应为：{row['转移数据']}")
    errors += [f"registry.md R4: {step} 在 step-mapping.csv 里没有" for step in rows]
    if OLD.search(registry.replace(r4, "")):
        errors.append("registry.md: R4 以外不能用旧编号")

    # 5. The D4 column lists the D4 diagrams that use the step (a step's number stands for its sub-steps too)
    used = {name: step_refs((root / path).read_text(encoding="utf-8"), root) for name, path in D4_FILES.items()}
    for step, row in steps.items():
        listed = {x for x in row["D4"].split("、") if x}
        actual = {name for name, refs in used.items() if step in refs}
        if listed != actual:
            errors.append(f"{MAPPING}: {step} 的 D4 列应为 {'、'.join(sorted(actual)) or '（空）'}")

    # 6. Architecture README: points to the full tables instead of listing every step
    text = (root / ARCH_README).read_text(encoding="utf-8")
    if "step-mapping.csv" not in text or "registry.md" not in text or "R4" not in text:
        errors.append(f"{ARCH_README}: 要指向步骤全表 step-mapping.csv 和 registry.md R4")
    return errors


if __name__ == "__main__":
    problems = check(Path(sys.argv[1]).resolve())
    if problems:
        sys.exit(f"步骤编号不一致（{len(problems)} 处）：\n" + "\n".join(problems))
    print(f"steps: {len(load_steps(Path(sys.argv[1]).resolve()))} steps, every file uses step-mapping.csv")
