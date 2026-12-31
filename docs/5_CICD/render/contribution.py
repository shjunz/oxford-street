"""
contribution.py - Check the next_update files in docs/5_CICD/ and write contribution-overview.svg: the four stages of every
requirement, who did each one and the points that gives.

Nothing is decided here except the weights (STAGES), everything is read, so change the sources and rerun:

    <role>/history/*.md         contribution table (TABLE_HEAD) of a finished change
    <role>/next_update.md       the same table under a change that is not finished yet
    roles.csv                   the people
    requirements.yaml           pillars, requirements, their status, deployment and size

Points of a person = size of the requirement x weight of the stage x share in the stage. Run by `make role-diagram`:

    uv run --no-project python docs/5_CICD/render/contribution.py <repo root> [--preview <folder>]
"""

# %%
# Imports
import argparse
import csv
import importlib.util
import re
import sys
from collections import defaultdict
from pathlib import Path

# %%
# Constants

# Inputs and output, relative to the repository root
DRAWING = Path("docs/1_Functional_requirements/render/build.py")
CICD = Path("docs/5_CICD")
ROLES = Path("docs/2_Core_Entity/Role_Entity/roles.csv")
OUT = CICD / "contribution-overview.svg"

# Every next_update.md has these sections, and every change in the last two these parts with these fields
SECTIONS = ["## 1. 想法", "## 2. 已确认，等着做", "## 3. 进行中"]
PARTS = {"想法": ["谁做", "状态", "为什么改"], "草案": ["谁做", "状态", "范围和接口", "待决定", "验收标准"],
         "代码": ["谁做", "状态"], "部署": ["谁做", "状态"]}

# How far a part is; a part that is not needed only says so
STATUS, NOT_NEEDED = ("没开始", "进行中", "做完", "不需要"), "不需要"

# Stages of a requirement and their weights, a proposal until the three people agree (AGREED); a stage that a requirement
# does not have gives its weight to the others in proportion
STAGES = {"想法": 0.10, "草案": 0.25, "代码": 0.40, "部署": 0.25}
AGREED = False
IDEA, CODE, DEPLOY = "想法", "代码", "部署"

# Points of a requirement by its size, and of one whose size is not decided yet
SIZES, NO_SIZE = {"S": 1, "M": 3, "L": 8}, 1

# Heading of the contribution table
TABLE_HEAD = ["需求编号", "阶段", "谁", "占比", "做了什么", "证据"]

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

def check_plan(text):
    """
    Problems in a next_update.md: missing sections, and changes with missing parts, fields or states.

    Parameters
    ----------
    text : str
        Markdown of the file.

    Returns
    -------
    problems : list of str
        Empty if the file follows the template.
    """
    if [line for line in text.splitlines() if line.startswith("## ")] != SECTIONS:
        return [f"二级标题要正好是 {'、'.join(SECTIONS)}"]
    problems = []
    for block in changes(text):
        title, (head, *parts) = block.splitlines()[0], re.split(r"^#### ", block, flags=re.M)
        if "- **需求编号**：" not in head:
            problems.append(f"“{title}”缺少 需求编号")
        names = [part.splitlines()[0] for part in parts]
        if names[:len(PARTS)] != list(PARTS):
            problems.append(f"“{title}”要依次有 {'、'.join(PARTS)} 四段")
            continue
        for name, part in zip(PARTS, parts, strict=False):
            found = dict(re.findall(r"^- \*\*(.+?)\*\*：(.*)", part, flags=re.M))
            state = re.split("[；（]", found.get("状态", ""))[0]
            missing = [field for field in PARTS[name] if field not in found and state != NOT_NEEDED]
            if missing:
                problems.append(f"“{title}”的{name}缺少 {'、'.join(missing)}")
            elif state not in STATUS:
                problems.append(f"“{title}”的{name}：状态要以 {'、'.join(STATUS)} 开头")
    return problems


# The changes of a next_update.md, each from its heading to the next one
def changes(text):
    return re.split(r"^### ", text[text.index(SECTIONS[1]):], flags=re.M)[1:]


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
    page.text("由 make role-diagram 从 history/、next_update.md 的贡献表生成；状态、部署和大小取自 requirements.yaml。怎么记、怎么算见 README 第 3.4 节。",
              SIDE, y + 0.05, width, size=9.5, color=d.GRAY)
    return page


# %%
# Command Line

def read_files(root, folders, by_id, people):
    """
    Read and check every next_update.md and record.

    Parameters
    ----------
    root : Path
        Repository root.
    folders : list of str
        Role folders.
    by_id : dict
        Requirement id -> requirement.
    people : list of str
        Short names of roles.csv.

    Returns
    -------
    records : list of list of dict
        Contribution rows, one list per record or unfinished change that has them.
    problems : list of str
        Empty if every file follows the template.
    """
    records, problems = [], []

    def add(text, where):
        rows = read_table(text, TABLE_HEAD)
        problems.extend(f"{where}: {p}" for p in check_rows(rows, by_id, people))
        if rows:
            records.append(rows)
        return rows

    for folder in folders:
        plan = CICD / folder / "next_update.md"
        text = (root / plan).read_text(encoding="utf-8") if (root / plan).exists() else ""
        found = check_plan(text) if text else ["文件不存在"]
        problems += [f"{plan}: {p}" for p in found]
        for block in changes(text) if not found else []:
            add(block, f"{plan} “{block.splitlines()[0]}”")
        for file in sorted((root / CICD / folder / "history").glob("*.md")):
            text, where = file.read_text(encoding="utf-8"), file.relative_to(root)
            if not add(text, where) and not ("## 贡献" in text and "2026_12_30_baseline.md" in text):
                problems.append(f"{where}: 没有贡献表")
    return records, problems


def main(argv=None):
    """
    Check the files and write the SVG.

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
        roles = [row for row in csv.DictReader(f) if row["文件夹"]]
    people, folders = (list(dict.fromkeys(row[key] for row in roles)) for key in ("负责人", "文件夹"))

    records, problems = read_files(args.root, folders, data["by_id"], people)
    written = {(row["需求编号"], row["阶段"]) for rows in records for row in rows}
    problems += [f"{r['id']} 已实现，但没有{stage}阶段的贡献记录" for r in data["requirements"] if r["status"] == DONE
                 for stage in weights_of(r) if (r["id"], stage) not in written and not (stage == DEPLOY and r["deploy"] not in DEPLOYED)]
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1

    if args.preview:
        args.preview.mkdir(parents=True, exist_ok=True)
        d.Page.preview_dir = args.preview
    draw(d, data, people, credit(records)).save_svg(args.root / OUT)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
