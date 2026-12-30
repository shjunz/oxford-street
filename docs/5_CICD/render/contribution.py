"""
contribution.py - Check the next_update files in docs/5_CICD/ and write contribution-overview.svg: the requirements of
each pillar and who did the finished ones.

Nothing is decided here, everything is read, so change the sources and rerun:

    <role>/next_update/history/*.md     table with the columns 需求编号, 谁, 做了什么, 占比, 证据: one record per finished change
    roles.csv                           who holds each role
    requirements.yaml                   pillars, requirements and their status

Run by `make role-diagram`:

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

# Every next_update.md has these sections, and every change in the last two these fields
SECTIONS = ["## 1. 想法", "## 2. 已确认，等着做", "## 3. 进行中"]
FIELDS = ["需求编号", "谁做", "为什么改", "范围和接口", "待决定", "步骤", "验收标准", "大小"]

# Heading of the contribution table in a record, and the text of a confirmation that is still missing
TABLE_HEAD = ["需求编号", "谁", "做了什么", "占比", "证据"]
UNCONFIRMED = "待确认"

# Requirement states that count as finished work
DONE, PARTIAL = "implemented", "partial"

# One colour and one light fill per person, in the order of roles.csv
COLOURS = [("#0F766E", "#D5EBE8"), ("#3A6EA5", "#DAE6F3"), ("#B8741A", "#F6E7CF"), ("#8A4F7D", "#EEDFEA")]

# Side margin, width of the pillar panel, size of a requirement and requirements per row, in inches
SIDE, PANEL_W, CHIP_W, CHIP_H, PER_ROW = 0.5, 4.3, 2.9, 0.56, 5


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


def read_contributions(text):
    """
    Rows of the contribution table of a record.

    Parameters
    ----------
    text : str
        Markdown of the record.

    Returns
    -------
    rows : list of dict
        One per table row, keys TABLE_HEAD. Empty if the record has no such table.

    Examples
    --------
    >>> read_contributions("| 需求编号 | 谁 | 做了什么 | 占比 | 证据 |\\n| --- | --- | --- | --- | --- |\\n| FR-X-001 | a | b | 100% | c |")
    [{'需求编号': 'FR-X-001', '谁': 'a', '做了什么': 'b', '占比': '100%', '证据': 'c'}]
    """
    rows, inside = [], False
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells == TABLE_HEAD:
            inside = True
        elif inside and not line.startswith("|"):
            break
        elif inside and not set(line) <= set("|- "):
            rows.append(dict(zip(TABLE_HEAD, cells)))
    return rows


def check_plan(text):
    """
    Problems in a next_update.md: missing sections, and changes with missing fields.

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
    for block in re.split(r"^### ", text[text.index(SECTIONS[1]):], flags=re.M)[1:]:
        found = re.findall(r"^- \*\*(.+?)\*\*：", block, flags=re.M)
        missing = [field for field in FIELDS if field not in found]
        if missing:
            problems.append(f"“{block.splitlines()[0]}”缺少 {'、'.join(missing)}")
    return problems


def check_record(text, people, requirements):
    """
    Problems in a record of history/.

    Parameters
    ----------
    text : str
        Markdown of the record.
    people : set of str
        Short names of roles.csv.
    requirements : set of str
        Requirement ids.

    Returns
    -------
    problems : list of str
        Empty if the record can be counted.

    Examples
    --------
    >>> head = "| 确认人 | b |\\n\\n| 需求编号 | 谁 | 做了什么 | 占比 | 证据 |\\n| --- | --- | --- | --- | --- |\\n"
    >>> check_record(head + "| FR-X-001 | a | x | 60% | y |", {"a", "b"}, {"FR-X-001"})
    ['FR-X-001 的占比合计 60%，要正好 100%']
    >>> check_record(head + "| FR-X-001 | b | x | 100% | y |", {"a", "b"}, {"FR-X-001"})
    ['确认人 b 也是贡献人，要由别人确认']
    """
    rows = read_contributions(text)
    if not rows:
        return [] if "## 贡献" in text and "2026_12_30_baseline.md" in text else ["没有贡献表"]
    problems, shares = [], defaultdict(int)
    for row in rows:
        if row["谁"] not in people:
            problems.append(f"{row['谁']} 不在 roles.csv 里")
        if row["需求编号"] != "无" and row["需求编号"] not in requirements:
            problems.append(f"需求 {row['需求编号']} 不存在")
        if not row.get("证据"):
            problems.append(f"{row['需求编号']} 没有证据")
        if not re.fullmatch(r"\d+%", row["占比"]):
            problems.append(f"{row['需求编号']} 的占比要写成 60% 这样")
            continue
        shares[row["需求编号"]] += int(row["占比"][:-1])
    problems += [f"{fr} 的占比合计 {total}%，要正好 100%" for fr, total in shares.items() if total != 100]
    confirmed = re.search(r"^\| 确认人 \| (.+?) \|", text, flags=re.M)
    if not confirmed:
        problems.append("没有写确认人")
    elif confirmed[1] != UNCONFIRMED:
        names = [name for name in re.split(r"[、,，\s]+", confirmed[1]) if name in people]
        doers = {row["谁"] for row in rows}
        if not names:
            problems.append(f"确认人 {confirmed[1]} 不在 roles.csv 里")
        problems += [f"确认人 {name} 也是贡献人，要由别人确认" for name in names if name in doers]
    return problems


def credit(records):
    """
    Share of each person in each requirement: the mean over the records that name the requirement.

    Parameters
    ----------
    records : list of list of dict
        Output of read_contributions, one per record.

    Returns
    -------
    found : dict
        Requirement id -> person -> share between 0 and 1.

    Examples
    --------
    >>> a = [{"需求编号": "FR-X-001", "谁": "a", "占比": "100%"}]
    >>> b = [{"需求编号": "FR-X-001", "谁": "a", "占比": "50%"}, {"需求编号": "FR-X-001", "谁": "b", "占比": "50%"}]
    >>> credit([a, b])
    {'FR-X-001': {'a': 0.75, 'b': 0.25}}
    """
    sums, count = defaultdict(lambda: defaultdict(float)), defaultdict(int)
    for rows in records:
        for fr in dict.fromkeys(row["需求编号"] for row in rows):
            count[fr] += 1
        for row in rows:
            sums[row["需求编号"]][row["谁"]] += int(row["占比"][:-1]) / 100
    return {fr: {who: share / count[fr] for who, share in found.items()} for fr, found in sums.items()}


# %%
# Drawing

def draw(d, data, people, shares, unconfirmed):
    """
    One band per pillar: how much of it is finished and by whom, and one box per requirement.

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
    unconfirmed : list of str
        Names of the records nobody has confirmed yet.

    Returns
    -------
    page : build.Page
        The drawn page.
    """
    colour = dict(zip(people, COLOURS, strict=False))
    bands = []
    for cap in data["capabilities"]:
        rows = [r for r in data["requirements"] if r["cap"] == cap["id"]]
        bands.append((cap, rows, max(1.5, -(-len(rows) // PER_ROW) * (CHIP_H + 0.1) + 0.24)))
    top = 2.5
    page = d.Page(w=2 * SIDE + PANEL_W + PER_ROW * (CHIP_W + 0.1), h=top + sum(h + 0.12 for *_, h in bands) + 0.75)
    width = page.w - 2 * SIDE

    def total(who, rows, status):
        return sum(shares.get(r["id"], {}).get(who, 0) for r in rows if r["status"] == status)

    def count(value):
        return f"{value:.1f}".removesuffix(".0")

    # Title, one card per person and the key
    page.text("每个 pillar 完成了哪些功能目标，是谁完成的", SIDE, 0.3, width, size=22, bold=True, color=d.DARK)
    note = "一条需求由几个人完成时，按占比分。"
    if unconfirmed:
        note += f"还没有别人确认的记录：{'、'.join(unconfirmed)}，确认后才能用于结算。"
    page.text(note, SIDE, 0.85, width, size=12, color=d.GRAY)
    x = SIDE
    for who in people:
        done, part = (total(who, data["requirements"], status) for status in (DONE, PARTIAL))
        page.box(x, 1.25, 3.7, 0.62, colour[who][1])
        page.text(who, x + 0.15, 1.25, 0.7, 0.62, size=17, bold=True, color=colour[who][0], valign="middle")
        page.text(f"已实现 {count(done)} 条，部分实现 {count(part)} 条", x + 0.85, 1.25, 2.8, 0.62, size=11, bold=True, valign="middle")
        x += 3.85
    x = SIDE
    for fill, edge, label in [(d.GRAY, d.GRAY, "实心：已实现"), (d.LINE, d.GRAY, "浅色：部分实现，颜色是做完那部分的人"), (d.WHITE, d.LINE, "白框：还没做")]:
        page.box(x, 2.08, 0.3, 0.2, fill, radius=0.04, edge=edge)
        page.text(label, x + 0.38, 2.05, 5, size=10.5)
        x += 0.38 + d._width(label, 10.5, False) + 0.35

    y = top
    for cap, rows, h in bands:
        page.box(SIDE, y, width, h, d.ROW)
        finished = sum(r["status"] == DONE for r in rows)
        partial = sum(r["status"] == PARTIAL for r in rows)
        page.text(f"{d.pillar_code(data, cap)}  {cap['name']}", SIDE + 0.2, y + 0.13, PANEL_W - 0.4, size=14, bold=True, color=d.DARK)
        page.text(f"共 {len(rows)} 条：已实现 {finished}，部分实现 {partial}，还没做 {len(rows) - finished - partial}", SIDE + 0.2, y + 0.45,
                  PANEL_W - 0.4, size=10.5, color=d.GRAY)

        # Bar: finished, partly finished, open, in the colours of the people
        bar, bx = PANEL_W - 0.5, SIDE + 0.2
        page.rect(bx, y + 0.76, bar, 0.2, d.WHITE, edge=d.LINE, zorder=3)
        for status, tone in ((DONE, 0), (PARTIAL, 1)):
            for who in people:
                w = bar * total(who, rows, status) / len(rows)
                if w:
                    page.rect(bx, y + 0.76, w, 0.2, colour[who][tone], edge=colour[who][0], zorder=4)
                    bx += w
        lines = [f"{who}：{count(total(who, rows, DONE))} 条已实现，{count(total(who, rows, PARTIAL))} 条部分实现" for who in people
                 if total(who, rows, DONE) + total(who, rows, PARTIAL)]
        page.text("\n".join(lines) or "还没有人完成", SIDE + 0.2, y + 1.06, PANEL_W - 0.4, size=10.5, bold=True)

        for i, r in enumerate(rows):
            cx = SIDE + PANEL_W + i % PER_ROW * (CHIP_W + 0.1)
            cy = y + 0.12 + i // PER_ROW * (CHIP_H + 0.1)
            found = sorted(shares.get(r["id"], {}).items(), key=lambda item: -item[1])
            fill, edge, text = d.WHITE, d.LINE, d.GRAY
            if found and r["status"] in (DONE, PARTIAL):
                strong, light = colour[found[0][0]]
                fill, edge, text = (strong, strong, d.WHITE) if r["status"] == DONE else (light, strong, d.TEXT)
            page.box(cx, cy, CHIP_W, CHIP_H, fill, radius=0.05, edge=edge, lw=1.0)
            names = found[0][0] if len(found) == 1 else "、".join(f"{who} {share:.0%}" for who, share in found)
            label = names if r["status"] in (DONE, PARTIAL) and found else data["statuses"][r["status"]]["label"]
            page.text(r["id"].removeprefix("FR-"), cx + 0.1, cy + 0.05, 1.2, size=9.5, bold=True, color=text)
            page.text(label, cx + 1.2, cy + 0.05, CHIP_W - 1.3, size=9.5, bold=True, color=text, align="right", max_lines=1)
            page.text(r["name"], cx + 0.1, cy + 0.28, CHIP_W - 0.2, size=9.5, color=text, max_lines=1)
        y += h + 0.12
    page.text("由 make role-diagram 从各岗位 next_update/history/ 的贡献表生成；实现状态取自 requirements.yaml。没有贡献记录的需求不算在任何人名下。",
              SIDE, y + 0.05, width, size=9.5, color=d.GRAY)
    return page


# %%
# Command Line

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
        people = list(dict.fromkeys(row["负责人"] for row in csv.DictReader(f) if row["负责人"]))

    problems, records, unconfirmed = [], [], []
    for folder in sorted((args.root / CICD).glob("[0-9]_*")):
        plan = folder / "next_update/next_update.md"
        found = check_plan(plan.read_text(encoding="utf-8")) if plan.exists() else ["文件不存在"]
        problems += [f"{plan.relative_to(args.root)}: {p}" for p in found]
        for file in sorted((folder / "next_update/history").glob("*.md")):
            text = file.read_text(encoding="utf-8")
            problems += [f"{file.relative_to(args.root)}: {p}" for p in check_record(text, set(people), set(data["by_id"]))]
            rows = read_contributions(text)
            if rows:
                records.append(rows)
                if f"| 确认人 | {UNCONFIRMED} |" in text:
                    unconfirmed.append(file.stem)
    finished = {row["需求编号"] for rows in records for row in rows}
    problems += [f"{r['id']} 已实现，但 history/ 里没有贡献记录" for r in data["requirements"] if r["status"] == DONE and r["id"] not in finished]
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1

    if args.preview:
        args.preview.mkdir(parents=True, exist_ok=True)
        d.Page.preview_dir = args.preview
    draw(d, data, people, credit(records), unconfirmed).save_svg(args.root / OUT)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
