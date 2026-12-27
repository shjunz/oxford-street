"""
steps.py - The step numbers shared by the C4 and D diagrams, and the check that both use them the same way.

workspace.dsl defines every step once as "<number> <data> >> <effect>｜<detail>"; compact-labels.py builds the key
tables from it. Run as a script (by `make diagrams` and `make data-diagrams`) it stops with an error when:
    1. workspace.dsl gives one step two different texts
    2. a D or network diagram or document uses a number workspace.dsl does not define, or a Roman numeral
    3. registry.md R4 does not list every step exactly once with the C4 text (its "C4 转移数据" column)
    4. docs/architecture/System_architecture/README.md does not point to the full step tables (registry.md R4, which
       check 3 keeps complete, and the key table of C2), or names a step workspace.dsl does not define

    uv run --no-project python docs/architecture/System_architecture/render/steps.py <repo root>
"""

# %%
# Imports
import re
import sys
from pathlib import Path

# %%
# Steps and tasks

STEPS = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳㉑㉒㉓㉔㉕㉖㉗㉘㉙㉚"
ROMAN = re.compile("[\u2160-\u217f]")

# Document that introduces the steps and points to their full tables, relative to the repository root
ARCH_README = "docs/architecture/System_architecture/README.md"

# Blocks of the key tables, in order: research, then the 6 tasks of D4.1. name -> (heading, when it runs)
TASKS = {
    "research": ("研究、策略移植与上线", "人工"),
    "rebalance": ("rebalance 实盘调仓", "EventBridge 按调仓频率定时触发"),
    "performance": ("performance 实盘表现评估", "每个交易日收盘后"),
    "data_update": ("data_update 数据更新", "每日休市后增量更新（第一次即全量），每个数据供应商一个任务"),
    "daily_sim": ("daily_sim 每日仿真", "每个交易日，data_update 成功后自动运行"),
    "backtest": ("backtest 历史数据回测", "Quant Developer 在本机手动运行，不需要账户"),
    "research_hypothesis": ("research_hypothesis 经济假设", "每个交易日，新闻下载之后"),
}
# Tasks that run a step, unless workspace.dsl names them: "⑭[backtest] ...", "㉙[rebalance,performance] ..."
STEP_TASKS = {
    **dict.fromkeys("①②③④⑤⑥㉚", ["research"]),
    **dict.fromkeys(["②.1", "②.2"], ["data_update"]),
    **dict.fromkeys(["②.3", "②.4", "②.5"], ["research_hypothesis"]),
    **dict.fromkeys("⑦⑧⑫⑬⑯⑰⑱⑲⑳㉑㉒㉓㉔", ["rebalance"]),
    **dict.fromkeys("⑨⑩⑪", ["rebalance", "data_update"]),
    "⑪.5": ["data_update"],
    **dict.fromkeys("⑭⑮", ["daily_sim", "backtest"]),
    **dict.fromkeys("㉕㉖㉗", ["performance"]),
    "㉘": ["rebalance", "performance", "data_update", "daily_sim", "backtest", "research_hypothesis"],
    **dict.fromkeys(["㉘.2", "㉘.3", "㉘.4"], ["rebalance", "performance", "data_update"]),
    "㉘.5": ["rebalance", "performance", "daily_sim"],
    "㉙": ["rebalance", "performance", "data_update", "daily_sim", "research_hypothesis"],
}
# Steps made of sub-steps: the text of the plain number, shown where several sub-steps share one arrow
PARENTS = {
    "②": "新闻、经济假设、研究和回测代码 >> 读新闻提出经济假设；研究、回测策略",
    "㉘": "启动请求、连接设置、本策略上次保存的文件 >> 任务开始",
    "㉘.1": "启动请求 >> 启动任务；每个任务一个子编号（㉘.1.1-㉘.1.6）",
    "⑪": "下载到的原始数据 >> 保存原始数据；清洗；写进共享数据",
    "⑫": "公有 gold（价格表）、共享特征 >> 选出品种池；按时点取数",
    "⑯": "上一轮本策略订单 >> 核对上一轮",
    "㉕": "上一轮本策略订单、账户净值和收盘价 >> 核对上一轮；记收盘后的净值和持仓",
    "㉖": "上线以来的运行记录 >> 算策略每日盈亏；做收益归因",
}

_STEP = rf"[{STEPS}](?:\.\d+)*"
_TASK_LIST = rf"\[((?:{'|'.join(TASKS)})(?:,(?:{'|'.join(TASKS)}))*)\]"
# "⑭[backtest] text", "⑯.1 text", "[rebalance,performance] text" (unnumbered, with its tasks)
LABEL = re.compile(rf"({_STEP})?(?:{_TASK_LIST})?\s*")
REF = re.compile(rf"({_STEP})(?:\s*[-–]\s*({_STEP}))?")


def split_steps(text: str) -> list[tuple[str, list[str], str]]:
    """
    Split an arrow's text into its steps.

    '⑬ a / ⑭[backtest] b' -> [('⑬', [], 'a'), ('⑭', ['backtest'], 'b')]; an unnumbered text has step ''.
    """
    out = []
    for part in re.split(rf"\s*/\s*(?=[{STEPS}])", text):
        m = LABEL.match(part)
        out.append((m.group(1) or "", m.group(2).split(",") if m.group(2) else [], part[m.end():].strip()))
    return out


def sub_key(step: str) -> tuple[int, ...]:
    """Sort key of the sub-step numbers, any depth: '⑰' -> (), '⑯.2' -> (2,), '㉘.1.3' -> (1, 3)."""
    return tuple(int(n) for n in step[2:].split(".")) if len(step) > 1 else ()


def join_steps(keys: list[str]) -> list[str]:
    """
    Sub-steps of one step written together, on the last level:
    ['㉖.1', '㉖.2', '㉖.3', '㉗'] -> ['㉖.1/2/3', '㉗']; ['㉘.1.1', '㉘.1.2'] -> ['㉘.1.1/2'].
    """
    subs = {}
    for key in dict.fromkeys(keys):
        head, _, sub = key.rpartition(".")
        subs.setdefault(head if sub and head else key, []).append(sub if head else "")
    return [f"{head}.{'/'.join(sorted(s, key=int))}" if s[0] else head for head, s in subs.items()]


def expand_steps(text: str) -> list[str]:
    """Reverse of join_steps for one number: '㉖.1/2/3' -> ['㉖.1', '㉖.2', '㉖.3']; '㉘.1.1/2' -> ['㉘.1.1', '㉘.1.2']."""
    first, *more = text.split("/")
    head, dot, sub = first.rpartition(".")
    return [first, *(f"{head}.{s}" for s in more)] if dot else [text]


def tasks_of(step: str) -> list[str]:
    """Tasks that run a step: '⑪.5' -> ['data_update'], '⑪.1' -> those of ⑪."""
    return STEP_TASKS.get(step) or STEP_TASKS[step[0]]


def step_refs(text: str) -> set[str]:
    """Every step number written in a text, ranges expanded: '⑨-⑪、⑯.1-⑯.3' -> {⑨, ⑩, ⑪, ⑯.1, ⑯.2, ⑯.3}."""
    out = set()
    for first, last in REF.findall(text):
        out.add(first)
        if not last:
            continue
        out.add(last)
        head, last_head = first.rpartition(".")[0], last.rpartition(".")[0]
        if head and head == last_head:
            out.update(f"{head}.{n}" for n in range(int(first.rpartition(".")[2]), int(last.rpartition(".")[2]) + 1))
        else:
            out.update(STEPS[STEPS.index(first[0]) + 1: STEPS.index(last[0])])
    return out


# %%
# Step texts in workspace.dsl

def dsl_steps(dsl: Path) -> dict[tuple[str, str], str]:
    """
    Text before "｜" of every step in workspace.dsl.

    Returns
    -------
    dict[tuple[str, str], str]
        (step, task) -> text. The task is "" where workspace.dsl names none.

    Raises
    ------
    SystemExit
        If one step has two texts.
    """
    out = {(step, ""): text.split("｜")[0] for step, text in PARENTS.items()}
    for n, line in enumerate(dsl.read_text(encoding="utf-8").split("\n"), 1):
        m = re.search(r'-> \S+ "((?:[^"\\]|\\.)*)"', line)
        # "⑨-⑬ ..." is one message of the sequence diagram that stands for several steps
        if not m or line.strip().startswith("#") or re.match(rf"[{STEPS}]-", m.group(1)):
            continue
        for step, tasks, text in split_steps(m.group(1)):
            if not step:
                continue
            text = text.split("｜")[0].strip()
            for task in tasks or [""]:
                if out.setdefault((step, task), text) != text:
                    sys.exit(f"{dsl}:{n}: {step} 的文字和前面的不一样：\n  {out[step, task]}\n  {text}")
    return out


# %%
# Check

def check(root: Path) -> list[str]:
    """Every place where the D diagrams or the documents do not match workspace.dsl."""
    texts = dsl_steps(root / "docs/architecture/System_architecture/workspace.dsl")
    known = {step for step, _ in texts}
    errors = []

    # Numbers used by the D and infra diagrams and documents
    data = root / "docs/architecture/Data_architecture"
    folders = [data, root / "docs/architecture/Infra_architecture"]
    files = [p for folder in folders for p in folder.rglob("*") if p.suffix in {".puml", ".iuml", ".md", ".csv", ".json"}]
    for path in sorted(files):
        for n, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
            where = f"{path.relative_to(root)}:{n}"
            if ROMAN.search(line):
                errors.append(f"{where}: 罗马数字，改用 C4 的编号")
            for step in sorted(step_refs(line) - known):
                errors.append(f"{where}: {step} 在 workspace.dsl 里没有定义")

    # Every D and infra diagram says what its arrows (or lines) mean (C1-C3: arrows.py, C4: code-diagrams.py)
    for path in sorted(p for folder in folders for p in folder.rglob("*.puml")):
        text = path.read_text(encoding="utf-8")
        if "箭头怎么看" not in text and "线怎么看" not in text:
            errors.append(f"{path.relative_to(root)}: 图例里没有「箭头怎么看」")

    # registry.md R4: one row per step, with the C4 text
    registry = (data / "registry.md").read_text(encoding="utf-8")
    r4 = registry.split("## R4 ")[1].split("\n## ")[0]
    rows = {}
    for line in r4.split("\n"):
        m = re.match(rf"\| ({_STEP})(?:（(\w+)）)? \| ([^|]*) \|", line)
        if not m:
            continue
        key = (m.group(1), m.group(2) or "")
        if key in rows:
            errors.append(f"registry.md R4: {key[0]} 写了两行")
        rows[key] = m.group(3).strip()
    # ⑩[data_update] says the same as ⑩: one row is enough where the moved data is the same
    wanted = {}
    for (step, task), text in texts.items():
        wanted.setdefault(step, {})[task] = text.split(" >> ")[0].strip()
    for step, by_task in wanted.items():
        if len(set(by_task.values())) == 1:
            expected = {(step, ""): next(iter(by_task.values()))}
        else:
            expected = {(step, task): text for task, text in by_task.items()}
        for key, text in expected.items():
            name = key[0] + (f"（{key[1]}）" if key[1] else "")
            if key not in rows:
                errors.append(f"registry.md R4: 缺 {name}（{text}）")
            elif rows.pop(key) != text:
                errors.append(f"registry.md R4: {name} 的「C4 转移数据」应为：{text}")
    errors += [f"registry.md R4: {step}{task and f'（{task}）'} 在 workspace.dsl 里没有" for step, task in rows]

    # Architecture README: points to the full tables instead of listing every step; numbers it names must exist
    text = (root / ARCH_README).read_text(encoding="utf-8")
    if "registry.md" not in text or "R4" not in text:
        errors.append(f"{ARCH_README}: 要指向步骤全表 registry.md R4")
    if "图右边的表格" not in text:
        errors.append(f"{ARCH_README}: 要指向 C2 图右边的表格")
    for step in sorted(step_refs(text) - known - set(PARENTS)):
        errors.append(f"{ARCH_README}: {step} 在 workspace.dsl 里没有定义")
    return errors


if __name__ == "__main__":
    problems = check(Path(sys.argv[1]))
    if problems:
        sys.exit("C4 图和 D 图不一致，或 D 图缺箭头说明：\n" + "\n".join(problems))
    print("steps: C4 and D diagrams use the same numbers")
