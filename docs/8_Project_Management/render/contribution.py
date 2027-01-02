"""
contribution.py - Check the ideas, drafts and plans in docs/8_Project_Management/, write the table of what each person has
to do and contribution-overview.svg: the four stages of every requirement, who did each one and the points that gives.

Nothing is decided here except the weights (STAGES), everything is read, so change the sources and rerun. The formats are
those of .claude/rules/Project_Management.md:

    idea/<person>/idea.md                       ideas of a person; the finished ones are in archive/idea.md
    Draft/<person>/*.md                         one change each, no code yet; archive/ is not read
    code_next_update/<person>/next_update.md    changes this person writes; the table of section 1 is written here
    <any of the three>/<person>/contribution.md finished stages of that person
    roles.csv                                   the people
    requirements.yaml                           pillars, requirements, their status, deployment and size

Points of a person = size of the requirement x weight of the stage x share in the stage. Run by `make role-diagram`:

    uv run --no-project python docs/8_Project_Management/render/contribution.py <repo root> [--preview <folder>]
"""

# %%
# Imports
import argparse
import csv
import importlib.util
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

# %%
# Constants

# Inputs and output, relative to the repository root
DRAWING = Path("docs/1_Functional_requirements/render/build.py")
PROJECT = Path("docs/8_Project_Management")
ROLES = Path("docs/2_Core_Entity/Role_Entity/roles.csv")
OUT = PROJECT / "contribution-overview.svg"

# Sections of the files, and the parts of every change with their fields
IDEA_SECTIONS, PLAN_SECTIONS = ["## 1. 还没写草案", "## 2. 已经往下走"], ["## 1. 轮到你做的", "## 2. 进行中"]
PARTS = {"想法": ["谁做", "状态", "为什么改"], "草案": ["谁做", "状态", "范围和接口", "待决定", "验收标准"],
         "代码": ["谁做", "状态"], "部署": ["谁做", "状态"]}

# Roles are not people: 谁做 names a person
ROLE_NAMES = ("Account Owner", "Researcher", "Trader", "Risk", "Ops")

# How far a part is; a part that is not needed only says so
STATUS, NOT_NEEDED, OPEN = ("没开始", "进行中", "做完", "不需要"), "不需要", "没开始"

# Stages of a requirement and their weights, a proposal until the three people agree (AGREED); a stage that a requirement
# does not have gives its weight to the others in proportion
STAGES = {"想法": 0.10, "草案": 0.25, "代码": 0.40, "部署": 0.25}
AGREED = False
IDEA, CODE, DEPLOY = "想法", "代码", "部署"

# Points of a requirement by its size, and of one whose size is not decided yet
SIZES, NO_SIZE = {"S": 1, "M": 3, "L": 8}, 1

# Stages that the contribution.md of each folder may name
FOLDERS = {"idea": ("想法",), "Draft": ("草案",), "code_next_update": ("代码", "部署")}

# Headings of the contribution table and of the ideas table
TABLE_HEAD = ["改动", "需求编号", "阶段", "占比", "做了什么", "证据"]
IDEA_HEAD = ["日期", "想法", "需求编号", "证据", "去向"]

# Lines around the table of section 1 of a next_update.md
TODO_START, TODO_END = "<!-- todo:start -->", "<!-- todo:end -->"

# States of requirements.yaml: built, not decided yet; deployed and checked, never deployed
DONE, UNDECIDED = "implemented", ("proposed", "confirm")
DEPLOYED, NOT_DEPLOYED = ("prod", "prod_paper"), ("manual", "local", "external")

# One colour and one light fill per person, in the order of roles.csv
COLOURS = [("#0F766E", "#D5EBE8"), ("#B8741A", "#F6E7CF"), ("#3A6EA5", "#DAE6F3"), ("#8A4F7D", "#EEDFEA")]

# Side margin, width of the pillar panel, size of a requirement and requirements per row, in inches
SIDE, PANEL_W, CHIP_W, CHIP_H, PER_ROW = 0.5, 4.3, 3.95, 0.66, 4


# %%
# Reading

def load_module(path):
    """
    Import a script by its path.

    Parameters
    ----------
    path : Path
        Python file.

    Returns
    -------
    module : module
        The loaded module.
    """
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_table(text, head):
    """
    Rows of the first table with a given heading.

    Parameters
    ----------
    text : str
        Markdown.
    head : list of str
        Column names.

    Returns
    -------
    rows : list of dict
        One per table row. Empty if there is no such table.

    Examples
    --------
    >>> read_table("| 月份 | 谁 |\\n| --- | --- |\\n| 2027-01 | a |\\n\\nx", ["月份", "谁"])
    [{'月份': '2027-01', '谁': 'a'}]
    """
    rows, inside = [], False
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells == head:
            inside = True
        elif inside and not line.startswith("|"):
            break
        elif inside and not set(line) <= set("|- "):
            rows.append(dict(zip(head, cells + [""] * len(head))))
    return rows


# %%
# Checks

def parse_change(block, level):
    """
    Title, requirement and the four parts of a change.

    Parameters
    ----------
    block : str
        Markdown of one change, from its heading on.
    level : int
        Level of the headings of its parts: 2 in a draft, 4 in a next_update.md.

    Returns
    -------
    change : dict
        title, requirement (None if it is missing), names (of the parts, in order) and parts (name -> field -> text, with
        the first word of 状态 under "state").

    Examples
    --------
    >>> change = parse_change("# a\\n\\n- **需求编号**：无\\n\\n## 代码\\n\\n- **谁做**：b\\n- **状态**：没开始；等 c\\n", 2)
    >>> change["title"], change["requirement"], change["parts"]["代码"]["state"]
    ('a', '无', '没开始')
    """
    head, *parts = re.split(rf"^{'#' * level} ", block, flags=re.M)
    found = re.search(r"^- \*\*需求编号\*\*：(.+)", head, flags=re.M)
    change = {"title": head.splitlines()[0].lstrip("# "), "requirement": found[1] if found else None, "names": [], "parts": {}}
    for part in parts:
        fields = dict(re.findall(r"^- \*\*(.+?)\*\*：(.*)", part, flags=re.M))
        fields["state"] = re.split("[；（]", fields.get("状态", ""))[0]
        name = part.splitlines()[0]
        change["names"].append(name)
        change["parts"][name] = fields
    return change


def check_change(change, people):
    """
    Problems of a change: missing parts, fields, states or people.

    Parameters
    ----------
    change : dict
        Output of parse_change.
    people : list of str
        Short names of roles.csv.

    Returns
    -------
    problems : list of str
        Empty if the change follows the template.
    """
    title, problems = change["title"], []
    if not change["requirement"]:
        problems.append(f"“{title}”缺少 需求编号")
    if change["names"] != list(PARTS):
        return [*problems, f"“{title}”要依次有 {'、'.join(PARTS)} 四段"]
    for name, fields in change["parts"].items():
        state = fields["state"]
        missing = [field for field in PARTS[name] if field not in fields and state != NOT_NEEDED]
        if missing:
            problems.append(f"“{title}”的{name}缺少 {'、'.join(missing)}")
        elif state not in STATUS:
            problems.append(f"“{title}”的{name}：状态要以 {'、'.join(STATUS)} 开头")
        who_does = fields.get("谁做", people[0])
        if not any(who in who_does for who in people) or any(role in who_does for role in ROLE_NAMES):
            problems.append(f"“{title}”的{name}：谁做要写 {'、'.join(people)}，不写岗位名")
    return problems


def check_shares(rows, keys, people):
    """
    Problems with the people, shares and evidence of table rows.

    Parameters
    ----------
    rows : list of dict
        Table rows.
    keys : list of str
        Columns whose rows share 100%.
    people : list of str
        Short names of roles.csv.

    Returns
    -------
    problems : list of str
        Empty if the rows can be counted.

    Examples
    --------
    >>> check_shares([{"月份": "2027-01", "谁": "a", "占比": "60%", "证据": "x"}], ["月份"], ["a"])
    ['2027-01 的占比合计 60%，要正好 100%']
    """
    problems, sums = [], defaultdict(int)
    for row in rows:
        name = " ".join(row[key] for key in keys)
        if row["谁"] not in people:
            problems.append(f"{name}：{row['谁']} 不在 roles.csv 里")
        if not row["证据"]:
            problems.append(f"{name} 没有证据")
        if re.fullmatch(r"\d+%", row["占比"]):
            sums[name] += int(row["占比"][:-1])
        else:
            problems.append(f"{name} 的占比要写成 60% 这样")
    return problems + [f"{name} 的占比合计 {total}%，要正好 100%" for name, total in sums.items() if total != 100]


def check_rows(rows, by_id, people):
    """
    Problems in the contribution rows of a record.

    Parameters
    ----------
    rows : list of dict
        Output of read_table.
    by_id : dict
        Requirement id -> requirement.
    people : list of str
        Short names of roles.csv.

    Returns
    -------
    problems : list of str
        Empty if the rows can be counted.

    Examples
    --------
    >>> row = {"需求编号": "FR-X-001", "阶段": "部署", "谁": "a", "占比": "100%", "证据": "x"}
    >>> check_rows([row], {"FR-X-001": {"deploy": "local"}}, ["a"])
    ['FR-X-001 的 deploy 是 local，没有部署并检查通过，不能写部署']
    """
    problems = check_shares(rows, ["需求编号", "阶段"], people)
    for row in rows:
        fr, stage = row["需求编号"], row["阶段"]
        if fr != "无" and fr not in by_id:
            problems.append(f"需求 {fr} 不存在")
        elif stage not in STAGES:
            problems.append(f"{fr} 的阶段 {stage} 不是 {'、'.join(STAGES)}")
        elif fr != "无" and stage == DEPLOY and by_id[fr]["deploy"] not in DEPLOYED:
            problems.append(f"{fr} 的 deploy 是 {by_id[fr]['deploy']}，没有部署并检查通过，不能写部署")
    return problems


# %%
# Points

def weights_of(requirement):
    """
    Weight of each stage a requirement has; they add up to 1.

    Parameters
    ----------
    requirement : dict
        Item of requirements.yaml.

    Returns
    -------
    weights : dict
        Stage -> weight. Without 部署 if the requirement is never deployed.

    Examples
    --------
    >>> {stage: round(w, 2) for stage, w in weights_of({"deploy": "local"}).items()}
    {'想法': 0.13, '草案': 0.33, '代码': 0.53}
    """
    kept = {s: w for s, w in STAGES.items() if s != DEPLOY or requirement["deploy"] not in NOT_DEPLOYED}
    return {stage: weight / sum(kept.values()) for stage, weight in kept.items()}


def credit(records):
    """
    Share of each person in each stage: the mean over the records that name it.

    Parameters
    ----------
    records : list of list of dict
        Rows of each record.

    Returns
    -------
    found : dict
        (requirement id, stage) -> person -> share between 0 and 1.

    Examples
    --------
    >>> def row(who, share):
    ...     return {"需求编号": "FR-X-001", "阶段": "代码", "谁": who, "占比": share}
    >>> credit([[row("a", "100%")], [row("a", "50%"), row("b", "50%")]])
    {('FR-X-001', '代码'): {'a': 0.75, 'b': 0.25}}
    """
    count, found = defaultdict(int), defaultdict(lambda: defaultdict(float))
    for rows in records:
        for key in {(row["需求编号"], row["阶段"]) for row in rows}:
            count[key] += 1
    for rows in records:
        for row in rows:
            key = row["需求编号"], row["阶段"]
            found[key][row["谁"]] += int(row["占比"][:-1]) / 100 / count[key]
    return {key: dict(share) for key, share in found.items()}


def state_of(requirement, stage, shares):
    """
    How far a stage of a requirement is.

    Parameters
    ----------
    requirement : dict
        Item of requirements.yaml.
    stage : str
        One of STAGES.
    shares : dict
        Output of credit.

    Returns
    -------
    state : str
        "none" (the requirement has no such stage), "open", "part" (not all of it, or an idea nobody decided to build yet)
        or "done". Only a stage that is done gives points.

    Examples
    --------
    >>> r = {"id": "FR-X-001", "status": "partial", "deploy": "prod"}
    >>> found = {("FR-X-001", "草案"): {"a": 1.0}, ("FR-X-001", "代码"): {"a": 1.0}}
    >>> [state_of(r, stage, found) for stage in STAGES]
    ['open', 'done', 'part', 'open']
    """
    if stage not in weights_of(requirement):
        return "none"
    if (requirement["id"], stage) not in shares:
        return "open"
    if stage == IDEA:
        return "part" if requirement["status"] in UNDECIDED else "done"
    return "part" if stage in (CODE, DEPLOY) and requirement["status"] != DONE else "done"


def points(requirements, shares):
    """
    Points of each person.

    Parameters
    ----------
    requirements : list of dict
        Items of requirements.yaml.
    shares : dict
        Output of credit.

    Returns
    -------
    found : dict
        Person -> points.

    Examples
    --------
    >>> r = {"id": "FR-X-001", "status": "implemented", "deploy": "prod", "size": "M"}
    >>> found = points([r], {("FR-X-001", "想法"): {"b": 1.0}, ("FR-X-001", "代码"): {"a": 1.0}})
    >>> {who: round(value, 2) for who, value in found.items()}
    {'b': 0.3, 'a': 1.2}
    """
    found = defaultdict(float)
    for r in requirements:
        size = SIZES.get(r.get("size"), NO_SIZE)
        for stage, weight in weights_of(r).items():
            if state_of(r, stage, shares) == "done":
                for who, share in shares[r["id"], stage].items():
                    found[who] += size * weight * share
    return dict(found)


# %%
# Drawing

def draw_cell(page, d, x, y, w, h, stage, state, shares, colour):
    """
    One stage of one requirement: filled in the colours of the people who did it, outlined if it is only partly done.

    Parameters
    ----------
    page : build.Page
        Page to draw on.
    d : module
        build.py.
    x, y, w, h : float
        The cell in inches.
    stage, state : str
        Item of STAGES and output of state_of.
    shares : dict
        Person -> share of this stage.
    colour : dict
        Person -> strong and light colour.
    """
    label, text = f"{stage} {'、'.join(shares)}", d.WHITE if state == "done" else d.TEXT
    if state in ("done", "part"):
        px = x
        for who, share in shares.items():
            strong = colour[who][0]
            page.rect(px, y, w * share, h, strong if state == "done" else d.WHITE, edge=strong, lw=0.8, zorder=4)
            px += w * share
    else:
        page.rect(x, y, w, h, d.LINE if state == "none" else d.WHITE, edge=d.LINE, zorder=4)
        label, text = "不用部署" if state == "none" else stage, d.GRAY
    page.text(label, x, y, w, h, size=8.5, bold=state == "done", color=text, align="center", valign="middle", max_lines=1, zorder=6)


def draw(d, data, people, shares):
    """
    One card per person, then one band per pillar with the four stages of each requirement.

    Parameters
    ----------
    d : module
        build.py.
    data : dict
        Registry (load of build.py).
    people : list of str
        Short names in the order of roles.csv.
    shares : dict
        Output of credit.

    Returns
    -------
    page : build.Page
        The drawn page.
    """
    colour = dict(zip(people, COLOURS, strict=False))
    bands = []
    for cap in data["capabilities"]:
        rows = [r for r in data["requirements"] if r["cap"] == cap["id"]]
        bands.append((cap, rows, max(1.35, -(-len(rows) // PER_ROW) * (CHIP_H + 0.1) + 0.24)))
    top = 3.05
    page = d.Page(w=2 * SIDE + PANEL_W + PER_ROW * (CHIP_W + 0.1), h=top + sum(h + 0.12 for *_, h in bands) + 0.55)
    width = page.w - 2 * SIDE

    def number(value):
        return f"{value:.1f}".removesuffix(".0")

    def finished(who, stage):
        return sum(shares[r["id"], stage].get(who, 0) for r in data["requirements"] if state_of(r, stage, shares) == "done")

    # Title and how the points are counted
    page.text("贡献总览：每个人完成了哪些需求的哪几步", SIDE, 0.3, width, size=22, bold=True, color=d.DARK)
    weights = "、".join(f"{stage} {weight:.0%}" for stage, weight in STAGES.items())
    unsized = sum(r.get("size") not in SIZES for r in data["requirements"])
    page.text(f"得分 = 需求大小 × 阶段权重 × 占比。权重：{weights}{'' if AGREED else '（建议值，三个人还没定）'}。"
              + (f"{unsized} 条需求还没定大小，暂按 {NO_SIZE} 分算。" if unsized else ""), SIDE, 0.85, width, size=12, color=d.GRAY)

    # One card per person: points, and stages finished
    total, x, w = points(data["requirements"], shares), SIDE, (width + 0.15) / len(people)
    for who in people:
        page.box(x, 1.25, w - 0.15, 1.18, colour[who][1])
        page.text(who, x + 0.18, 1.33, w - 0.5, size=16, bold=True, color=colour[who][0])
        page.text(f"{number(total.get(who, 0))} 分", x + 0.18, 1.7, w - 0.5, size=13, bold=True)
        page.text("做完的阶段：" + "，".join(f"{stage} {number(finished(who, stage))}" for stage in STAGES), x + 0.18, 2.03, w - 0.5, size=10.5)
        x += w

    # Key
    x, sample = SIDE, people[0]
    for state, found, label in [("done", {sample: 1}, "做完，颜色是做这一步的人"), ("part", {sample: 1}, "只做了一部分，或还没决定要做，不计分"),
                                ("open", {}, "还没做完")]:
        draw_cell(page, d, x, 2.6, 0.8, 0.26, CODE, state, found, colour)
        page.text(label, x + 0.88, 2.6, 5, 0.26, size=10.5, valign="middle")
        x += 0.88 + d._width(label, 10.5, False) + 0.35

    y = top
    for cap, rows, h in bands:
        page.box(SIDE, y, width, h, d.ROW)
        page.text(f"{d.pillar_code(data, cap)}  {cap['name']}", SIDE + 0.2, y + 0.13, PANEL_W - 0.4, size=14, bold=True, color=d.DARK)
        full = sum(SIZES.get(r.get("size"), NO_SIZE) for r in rows)
        earned = points(rows, shares)
        got = sum(earned.values())
        page.text(f"{len(rows)} 条需求，共 {full} 分，做完 {number(got)} 分", SIDE + 0.2, y + 0.45, PANEL_W - 0.4, size=10.5, color=d.GRAY)

        # Bar: points of each person
        bar, bx = PANEL_W - 0.5, SIDE + 0.2
        page.rect(bx, y + 0.72, bar, 0.18, d.WHITE, edge=d.LINE, zorder=3)
        for who, value in earned.items():
            page.rect(bx, y + 0.72, bar * value / full, 0.18, colour[who][0], zorder=4)
            bx += bar * value / full
        lines = "，".join(f"{who} {value:.2g}" for who, value in earned.items())
        page.text(lines or "还没有人得分", SIDE + 0.2, y + 0.98, PANEL_W - 0.4, size=10.5, bold=True)

        for i, r in enumerate(rows):
            cx = SIDE + PANEL_W + i % PER_ROW * (CHIP_W + 0.1)
            cy = y + 0.12 + i // PER_ROW * (CHIP_H + 0.1)
            page.box(cx, cy, CHIP_W, CHIP_H, d.WHITE, radius=0.05, edge=d.LINE, lw=0.8)
            size = f"（{r['size']}）" if r.get("size") else ""
            page.text(f"{r['id'].removeprefix('FR-')} {r['name']}{size}", cx + 0.1, cy + 0.05, CHIP_W - 0.35, size=9.5, bold=True, max_lines=1)
            cell = (CHIP_W - 0.2) / len(STAGES)
            for n, stage in enumerate(STAGES):
                draw_cell(page, d, cx + 0.1 + n * cell, cy + 0.33, cell - 0.05, 0.25, stage, state_of(r, stage, shares),
                          shares.get((r["id"], stage), {}), colour)
        y += h + 0.12
    page.text("由 make role-diagram 从各人的 contribution.md 生成；状态、部署和大小取自 requirements.yaml。怎么算见 README 第 4 节。",
              SIDE, y + 0.05, width, size=9.5, color=d.GRAY)
    return page


# %%
# Files

def read_changes(root, people):
    """
    Read and check every draft and every change of the next_update.md files.

    Parameters
    ----------
    root : Path
        Repository root.
    people : list of str
        Short names of roles.csv.

    Returns
    -------
    found : list of tuple
        (file relative to PROJECT, person of the folder, output of parse_change).
    problems : list of str
        Empty if every file follows the template.
    """
    found, problems = [], []
    for who in people:
        for file in sorted((root / PROJECT / "Draft" / who).glob("*.md")):
            if file.name == "contribution.md":
                continue
            where, change = file.relative_to(root / PROJECT), parse_change(file.read_text(encoding="utf-8"), 2)
            wrong = check_change(change, people)
            if not wrong and change["parts"]["代码"]["state"] not in (OPEN, NOT_NEEDED):
                wrong.append("已经开始写代码，要移进写代码的人的 next_update.md")
            if not wrong and who not in change["parts"]["草案"]["谁做"]:
                wrong.append(f"草案不是 {who} 写的，要放在写的人的文件夹")
            problems += [f"{where}: {p}" for p in wrong]
            found.append((where, who, change))

        where = Path("code_next_update") / who / "next_update.md"
        text = (root / PROJECT / where).read_text(encoding="utf-8")
        if [line for line in text.splitlines() if line.startswith("## ")] != PLAN_SECTIONS:
            problems.append(f"{where}: 二级标题要正好是 {'、'.join(PLAN_SECTIONS)}")
            continue
        for block in re.split(r"^(?=### )", text[text.index(PLAN_SECTIONS[1]):], flags=re.M)[1:]:
            change = parse_change(block, 4)
            wrong = check_change(change, people)
            if not wrong and change["parts"]["代码"]["state"] not in ("进行中", "做完"):
                wrong.append(f"“{change['title']}”还没开始写代码，要放在 Draft/")
            if not wrong and who not in change["parts"]["代码"]["谁做"]:
                wrong.append(f"“{change['title']}”的代码不是 {who} 写的，要放在写代码的人的文件夹")
            problems += [f"{where}: {p}" for p in wrong]
            found.append((where, who, change))
    return found, problems


def check_ideas(root, people, found):
    """
    Problems of the idea.md files and their archive: sections, empty cells, links to nowhere, changes without an idea.

    Parameters
    ----------
    root : Path
        Repository root.
    people : list of str
        Short names of roles.csv.
    found : list of tuple
        Output of read_changes.

    Returns
    -------
    problems : list of str
        Empty if every idea is complete.
    """
    problems, owners = [], defaultdict(list)
    for who in people:
        folder = root / PROJECT / "idea" / who
        for file, sections in ((folder / "idea.md", IDEA_SECTIONS), (folder / "archive" / "idea.md", [])):
            where, text = file.relative_to(root), file.read_text(encoding="utf-8")
            if [line for line in text.splitlines() if line.startswith("## ")] != sections:
                problems.append(f"{where}: 二级标题要正好是 {'、'.join(sections)}" if sections else f"{where}: 不要有二级标题")
                continue
            for section in re.split(r"^## ", text, flags=re.M)[1 if sections else 0:]:
                for row in read_table(section, IDEA_HEAD):
                    owners[row["想法"]].append(who)
                    if not all(row[key] for key in IDEA_HEAD):
                        problems.append(f"{where}: “{row['想法'][:30]}”有空的格子")
                    problems += [f"{where}: “{row['想法'][:30]}”的链接 {link} 不存在"
                                 for link in re.findall(r"\]\(([^)#]+)", row["去向"]) if not (file.parent / link).exists()]
    for where, _, change in found:
        proposers = owners.get(change["title"], [])
        if len(proposers) != 1:
            problems.append(f"{where}: “{change['title']}”要在一个人的 idea.md 里正好有一行，现在有 {len(proposers)} 行")
        elif proposers[0] not in change["parts"].get("想法", {}).get("谁做", ""):
            problems.append(f"{where}: “{change['title']}”的想法写的不是 {proposers[0]}，和 idea.md 不一致")
    return problems


def todo_table(who, found):
    """
    Table of what a person has to do in a draft, or in a change somebody else writes.

    Parameters
    ----------
    who : str
        Short name.
    found : list of tuple
        Output of read_changes.

    Returns
    -------
    table : str
        Markdown.

    Examples
    --------
    >>> parts = {"代码": {"谁做": "a 写代码；b 验收", "state": "没开始"}, "部署": {"谁做": "a", "state": "没开始"}}
    >>> change = {"title": "x", "requirement": "无", "parts": parts}
    >>> print(todo_table("b", [(Path("Draft/a/x.md"), "a", change)]).splitlines()[-1])
    | [x](../../Draft/a/x.md) | 无 | 代码：a 写代码；b 验收（没开始） |
    """
    rows = []
    for where, owner, change in found:
        if where.parts[0] == "code_next_update" and owner == who:
            continue
        tasks = [f"{name}：{fields['谁做']}（{fields['state']}）" for name, fields in change["parts"].items()
                 if who in fields.get("谁做", "") and fields["state"] in STATUS[:2]]
        if tasks:
            link = os.path.relpath(where, Path("code_next_update") / who)
            rows.append(f"| [{change['title']}]({link}) | {change['requirement']} | {'<br>'.join(tasks)} |")
    return "\n".join(["| 改动 | 需求编号 | 做什么 |", "| --- | --- | --- |", *rows]) if rows else "现在没有。"


def read_files(root, by_id, people):
    """
    Read and check the contribution.md files.

    Parameters
    ----------
    root : Path
        Repository root.
    by_id : dict
        Requirement id -> requirement.
    people : list of str
        Short names of roles.csv.

    Returns
    -------
    records : list of list of dict
        Contribution rows with their person under 谁, one list per change.
    problems : list of str
        Empty if the rows can be counted.
    """
    records, problems = defaultdict(list), []
    for folder, stages in FOLDERS.items():
        for who in people:
            where = PROJECT / folder / who / "contribution.md"
            text = (root / where).read_text(encoding="utf-8")
            if "| " + " | ".join(TABLE_HEAD) + " |" not in text:
                problems.append(f"{where}: 没有贡献表")
            for row in read_table(text, TABLE_HEAD):
                if row["阶段"] not in stages:
                    problems.append(f"{where}: {row['需求编号']} 的阶段 {row['阶段']} 不能写在 {folder}/")
                records[row["改动"]].append({**row, "谁": who})
    for name, rows in records.items():
        problems += [f"“{name}”: {p}" for p in check_rows(rows, by_id, people)]
    return list(records.values()), problems


# %%
# Command Line

def main(argv=None):
    """
    Check the files, write the tables of section 1 and the SVG.

    Parameters
    ----------
    argv : list of str or None
        Arguments. sys.argv[1:] if None.

    Returns
    -------
    code : int
        0 on success, 1 if a file does not follow the template.
    """
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("root", type=Path, help="repository root")
    parser.add_argument("--preview", type=Path, help="also write the chart as a PNG into this folder")
    args = parser.parse_args(argv)
    d = load_module(args.root / DRAWING)
    data = d.load(args.root)
    with open(args.root / ROLES, encoding="utf-8") as f:
        people = list(dict.fromkeys(row["负责人"] for row in csv.DictReader(f) if row["文件夹"]))

    records, problems = read_files(args.root, data["by_id"], people)
    found, wrong = read_changes(args.root, people)
    problems += wrong + check_ideas(args.root, people, found)
    written = {(row["需求编号"], row["阶段"]) for rows in records for row in rows}
    problems += [f"{r['id']} 已实现，但没有{stage}阶段的贡献记录" for r in data["requirements"] if r["status"] == DONE
                 for stage in weights_of(r) if (r["id"], stage) not in written and not (stage == DEPLOY and r["deploy"] not in DEPLOYED)]
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1

    # Section 1 of every next_update.md
    for who in people:
        file = args.root / PROJECT / "code_next_update" / who / "next_update.md"
        before, rest = file.read_text(encoding="utf-8").split(TODO_START)
        file.write_text(f"{before}{TODO_START}\n{todo_table(who, found)}\n{TODO_END}{rest.split(TODO_END)[1]}", encoding="utf-8")

    if args.preview:
        args.preview.mkdir(parents=True, exist_ok=True)
        d.Page.preview_dir = args.preview
    draw(d, data, people, credit(records)).save_svg(args.root / OUT)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
