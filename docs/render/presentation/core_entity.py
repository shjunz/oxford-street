"""
core_entity.py - Write docs/7_presentation/core-entity_<date>.pdf, a walk-through of the classification tables in docs/2_Core_Entity/.

Every count, name and example on the pages is read from the files of docs/2_Core_Entity/ (data_registry.md,
workflow_registry.md, data-dictionary.csv, roles.csv, links.iuml) when the PDF is built, so it follows the tables. The
pages use the drawing helpers of build.py (same size, fonts and colours as the oxs-architecture deck; decks.py dates the file name). Run from the
repository root with `make presentation`, which writes both PDFs:

    MPLCONFIGDIR=docs/render/presentation/.mplconfig uv run --no-project python docs/render/presentation/core_entity.py <repo root>
"""

# %%
# Imports
import argparse
import csv
import re
import sys
from pathlib import Path

from build import (AMBER, BLUE, CORE_DIR, DARK, DATA_DICTIONARY, DATA_REGISTRY, GRAY, LIGHT_TEAL, LINE_SPACING, M, RED,
                   TEAL, W, WHITE, WORKFLOW_REGISTRY, Slide, _font, wrap)
from decks import save_deck

# %%
# Constants

# Table of the business owners, relative to the repository root
ROLES = CORE_DIR / "Role_Entity/roles.csv"

# File name of the deck, without the date
DECK_NAME = "core-entity"

# Folder of steps.py (scene names), relative to the repository root
RENDER_DIR = Path("docs/3_architecture/System_architecture/render")

# Step whose sub-steps are drawn as the example tree, and entity whose trace is drawn as the example chain
EXAMPLE_STEP = "RB7"
EXAMPLE_ENTITY = "STR-3"
# Most fields listed for the example entity (4 columns of 6)
FIELDS_SHOWN = 24
# Longest field type shown in full; longer ones are cut and end in "…"
TYPE_CHARS = 18

# One colour per domain, in the order of data_registry.md R1; one per dataset layer, in the order of R3
DOMAIN_COLOURS = [BLUE, TEAL, AMBER, RED, "#6A4C93", GRAY]
LAYER_COLOURS = [GRAY, BLUE, BLUE, TEAL, TEAL, AMBER, AMBER, RED]


# %%
# Reading Core_Entity

# Body of each "## R<n> ..." section of the two registries
def registry_sections(root):
    """
    Sections of data_registry.md and workflow_registry.md, which share one numbering.

    Parameters
    ----------
    root : Path
        Repository root.

    Returns
    -------
    sections : dict of str to str
        Section text per section number ("R1" … "R8").
    """
    out = {}
    for file in (DATA_REGISTRY, WORKFLOW_REGISTRY):
        text = (root / file).read_text(encoding="utf-8")
        for m in re.finditer(r"^## (R\d) [^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S):
            out[m.group(1)] = m.group(2)
    return out


# Rows of the n-th Markdown table in a text
def md_table(text, n=0):
    """
    Rows of one Markdown table.

    Parameters
    ----------
    text : str
        Text holding one or more tables.
    n : int
        Which table, counted from 0.

    Returns
    -------
    rows : list of dict
        One dict per row, keyed by the header cells; backticks are removed and <br> becomes "；".
    """
    tables = re.findall(r"((?:^\|.*\|[ \t]*\n?)+)", text, re.M)
    lines = [line for line in tables[n].strip().split("\n") if not re.match(r"^\|[-| :]+\|$", line)]
    cells = [[c.strip().replace("`", "").replace("<br>", "；") for c in line.strip("|").split(" | ")] for line in lines]
    return [dict(zip(cells[0], row)) for row in cells[1:]]


# Rows of a CSV file in docs/2_Core_Entity/
def core_csv(root, file):
    """
    Rows of one CSV table of Core_Entity.

    Parameters
    ----------
    root : Path
        Repository root.
    file : Path
        File, relative to the repository root, e.g. ROLES.

    Returns
    -------
    rows : list of dict
        One dict per row, keyed by the header.
    """
    with open(root / file, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


# Rows of the link table in links.iuml, with the colour functions taken out
def link_rows(root):
    """
    Network links of links.iuml.

    Parameters
    ----------
    root : Path
        Repository root.

    Returns
    -------
    links : list of tuple
        (label, what the link does, from → to) per link, in file order.
    """
    out = []
    for line in (root / CORE_DIR / "links.iuml").read_text(encoding="utf-8").split("\n"):
        m = re.match(r'^!\$LINK_[A-Z] = "(.*)"$', line)
        if not m:
            continue
        plain = re.sub(r'" \+ \$\w+\("([^"]*)"\) \+ "', r"\1", m.group(1))
        cells = [c.strip() for c in plain.strip("|").split("|")]
        out.append((cells[0], cells[1], cells[2]))
    return out


# Scene prefix -> (name, when it runs), from steps.py
def scenes(root):
    """
    Scenes of the step numbers, in reading order.

    Parameters
    ----------
    root : Path
        Repository root.

    Returns
    -------
    scenes : dict of str to tuple
        (name, when it runs) per scene prefix.
    """
    sys.path.insert(0, str(root / RENDER_DIR))
    from steps import SCENES
    return SCENES


# Number of rows of each file in Core_Entity
def file_counts(root, sections):
    """
    Size of each classification table.

    Parameters
    ----------
    root : Path
        Repository root.
    sections : dict of str to str
        Sections of the two registries (registry_sections).

    Returns
    -------
    counts : dict of str to int
        Rows per file name; data_registry.md counts its sections, workflow_registry.md its steps.
    """
    return {"data_registry.md": len(sections.keys() - {"R4", "R5"}),
            "workflow_registry.md": len(md_table(sections["R4"])),
            "data-dictionary.csv": len(core_csv(root, DATA_DICTIONARY)),
            "roles.csv": len(core_csv(root, ROLES)), "links.iuml": len(link_rows(root))}


# Height in inches of a text wrapped to `width` inches
def text_height(text, width, size):
    return len(wrap(text, width, _font(size))) * size * LINE_SPACING / 72


# %%
# Pages

def page_title(pdf):
    s = Slide(pdf, dark=True)
    s.text("Core Entity", M, 1.9, W - 2 * M, 1.4, size=44, bold=True, color=WHITE, valign="bottom")
    s.text("系统里的每样东西叫什么、编号是什么、属于哪一类\ndocs/2_Core_Entity/ 的归类表 · 2026-12", M, 3.6,
           W - 2 * M, size=20, color=LIGHT_TEAL)
    s.save()


def page_files(pdf, n, root, sections):
    s = Slide(pdf, "Core_Entity 放 5 张归类表")
    s.text("图、文档和代码注释里的名字、编号都以这里为准：改名或改编号时先改这里，再改图", M, 1.3, W - 2 * M, size=14,
           color=GRAY)
    counts = file_counts(root, sections)
    cards = [("data_registry.md", "部分", "域、实体、数据集、追溯矩阵、术语、未定义的信息各一部分（R1–R3、R6–R8）", BLUE),
             ("workflow_registry.md", "个步骤", "每一步的编号、转移数据、作用、代码位置、用到它的 D4 图（R4）；还有每个任务跑哪些步骤（R5）", TEAL),
             ("data-dictionary.csv", "个字段", "每个实体的每个字段：类型、是不是键、必填、说明", BLUE),
             ("roles.csv", "个岗位", "谁验收哪个 C3 框的业务规则；C3 框上的「验收」从这里来", AMBER),
             ("links.iuml", "种连接", "I 图线上的圈字母：从谁到谁、走哪个出口、什么协议", GRAY)]
    gap = 0.25
    cw = (W - 2 * M - 4 * gap) / 5
    for i, (name, unit, body, colour) in enumerate(cards):
        x, y = M + i * (cw + gap), 2.0
        s.box(x, y, cw, 4.2)
        s.box(x, y, cw, 0.55, colour, radius=0.08)
        s.text(name, x, y, cw, 0.55, size=13, bold=True, color=WHITE, align="center", valign="middle")
        s.text(str(counts[name]), x, y + 0.8, cw, size=40, bold=True, color=colour, align="center")
        s.text(unit, x, y + 1.75, cw, size=13, color=GRAY, align="center")
        s.text(body, x + 0.2, y + 2.3, cw - 0.4, size=13)
    s.text("同一个文件夹里的 README.md 写这 5 张表的层级和检查。", M, 6.45, W - 2 * M, size=13, italic=True, color=GRAY)
    s.save(n)


def page_domains(pdf, n, root, sections):
    domains = md_table(sections["R1"], 0)
    entities = md_table(sections["R2"], 0)
    fields = {}
    for row in core_csv(root, DATA_DICTIONARY):
        fields[row["实体编号"]] = fields.get(row["实体编号"], 0) + 1
    s = Slide(pdf, f"数据第 1、2 级：{len(domains)} 个域，{len(entities)} 个实体")
    s.text("实体编号 = 域-序号；括号里是 data-dictionary.csv 里这个实体的字段数", M, 1.3, W - 2 * M, size=14, color=GRAY)
    head_w = 2.7
    body_w = W - 2 * M - head_w - 0.4
    y = 1.8
    for i, d in enumerate(domains):
        names = "、".join(f"{e['编号']} {e['实体']}（{fields.get(e['编号'], 0)}）" for e in entities if e["域"] == d["ID"])
        h = max(text_height(names, body_w, 11), 0.45) + 0.2
        s.box(M, y, W - 2 * M, h)
        s.box(M + 0.1, y + 0.1, head_w - 0.1, h - 0.2, DOMAIN_COLOURS[i % len(DOMAIN_COLOURS)], radius=0.06)
        s.text(f"{d['ID']} · {d['域']}", M + 0.1, y + 0.1, head_w - 0.1, h - 0.2, size=12, bold=True, color=WHITE,
               align="center", valign="middle")
        s.text(names, M + head_w + 0.25, y, body_w, h, size=11, valign="middle")
        y += h + 0.08
    s.save(n)


def page_datasets(pdf, n, sections):
    rows = md_table(sections["R3"], 0)
    layers = list(dict.fromkeys(r["层"] for r in rows))
    s = Slide(pdf, f"数据第 3、4 级：{len(rows)} 个数据集，分 {len(layers)} 层")
    s.text("数据集 ID = 层.名字，和它实现的实体同名；每个数据集在 S3 上的 key（存放对象）写在 data_registry.md R6", M, 1.3,
           W - 2 * M, size=14, color=GRAY)
    body_w = W - 2 * M - 2.0
    y = 1.85
    for i, layer in enumerate(layers):
        names = "、".join(r["数据集"].split(".", 1)[-1] for r in rows if r["层"] == layer)
        h = max(text_height(names, body_w, 11) + 0.16, 0.52)
        s.box(M, y, W - 2 * M, h)
        s.box(M + 0.1, y + (h - 0.36) / 2, 1.5, 0.36, LAYER_COLOURS[i % len(LAYER_COLOURS)], radius=0.06)
        s.text(f"{layer} · {sum(1 for r in rows if r['层'] == layer)}", M + 0.1, y + (h - 0.36) / 2, 1.5, 0.36, size=12,
               bold=True, color=WHITE, align="center", valign="middle")
        s.text(names, M + 1.8, y, body_w, h, size=11, valign="middle")
        y += h + 0.08
    s.save(n)


def page_scenes(pdf, n, root):
    steps = md_table(registry_sections(root)["R4"])
    names = scenes(root)
    s = Slide(pdf, f"步骤分 3 级：{len(names)} 个场景 → 步骤 → 子步骤")
    s.text("编号 = 场景前缀 + 序号（RB7），子步骤再加小数点（RB7.1、RB7.1.1）；全表在 workflow_registry.md", M, 1.3,
           W - 2 * M, size=14, color=GRAY)
    for text, dx in [("场景", 0.85), ("什么时候运行", 3.6), ("步骤", 8.7), ("子步骤", 9.9), ("编号", 11.1)]:
        s.text(text, M + dx, 1.8, 2.5, size=12, bold=True, color=GRAY)
    y = 2.15
    for prefix, (name, when) in names.items():
        mine = [r["编号"] for r in steps if r["编号"].startswith(prefix)]
        tops = [k for k in mine if "." not in k]
        s.box(M, y, W - 2 * M, 0.46)
        s.box(M + 0.08, y + 0.06, 0.6, 0.34, TEAL, radius=0.06)
        s.text(prefix, M + 0.08, y + 0.06, 0.6, 0.34, size=12, bold=True, color=WHITE, align="center", valign="middle")
        s.text(name, M + 0.85, y, 2.7, 0.46, size=12, bold=True, color=DARK, valign="middle")
        s.text(when, M + 3.6, y, 5.0, 0.46, size=11, valign="middle")
        s.text(str(len(tops)), M + 8.7, y, 1.0, 0.46, size=12, valign="middle")
        s.text(str(len(mine) - len(tops)), M + 9.9, y, 1.0, 0.46, size=12, valign="middle")
        s.text(f"{tops[0]}–{tops[-1]}" if len(tops) > 1 else tops[0], M + 11.1, y, 1.1, 0.46, size=12, valign="middle")
        y += 0.5
    s.save(n)


def page_step_tree(pdf, n, root):
    rows = [r for r in md_table(registry_sections(root)["R4"])
            if r["编号"] == EXAMPLE_STEP or r["编号"].startswith(EXAMPLE_STEP + ".")]
    s = Slide(pdf, f"一个步骤怎么拆：{EXAMPLE_STEP} 和它的子步骤")
    s.text("每一行是 workflow_registry.md 的一行：编号、转移数据（这一步传什么）、作用（这一步做什么）、代码位置", M, 1.3,
           W - 2 * M, size=14, color=GRAY)
    data_w, code_w = 3.3, 1.7
    y = 1.85
    for r in rows:
        depth = r["编号"].count(".")
        x = M + depth * 0.6
        s.step_tag(x, y, r["编号"], fill=[DARK, TEAL, LIGHT_TEAL][depth], size=12)
        data_x = M + 2.6
        effect_x = data_x + data_w + 0.2
        effect_w = W - M - code_w - 0.2 - effect_x
        used = max(s.text(r["转移数据"], data_x, y + 0.05, data_w, size=12, bold=True, color=DARK),
                   s.text(r["作用"], effect_x, y + 0.05, effect_w, size=11))
        s.text(r["代码位置"], W - M - code_w, y + 0.05, code_w, size=11, color=GRAY)
        y += max(used, 0.5) + 0.12
    s.save(n)


def page_tasks(pdf, n, sections):
    tasks = md_table(sections["R5"], 0)
    s = Slide(pdf, f"任务把步骤串起来：{len(tasks)} 种任务（workflow_registry.md R5）")
    s.text("任务是一次被调度、作为整体成功或失败的执行单元；步骤列按执行顺序写", M, 1.3, W - 2 * M, size=14, color=GRAY)
    trigger_w = W - 2 * M - 7.5
    for text, dx in [("任务", 0.15), ("步骤", 3.65), ("触发", 7.35)]:
        s.text(text, M + dx, 1.8, 2.0, size=12, bold=True, color=GRAY)
    y = 2.15
    for t in tasks:
        trigger = t["触发"].split("；")[0]
        h = max(text_height(t["任务"], 3.2, 12), text_height(t["步骤"], 3.4, 12), text_height(trigger, trigger_w, 11)) + 0.2
        s.box(M, y, W - 2 * M, h)
        s.text(t["任务"], M + 0.15, y + 0.1, 3.2, size=12, bold=True, color=DARK)
        s.text(t["步骤"], M + 3.65, y + 0.1, 3.4, size=12, bold=True, color=TEAL)
        s.text(trigger, M + 7.35, y + 0.1, trigger_w, size=11)
        y += h + 0.08
    s.save(n)


def page_trace(pdf, n, root, sections):
    entity = next(r for r in md_table(sections["R2"], 0) if r["编号"] == EXAMPLE_ENTITY)
    trace = next(r for r in md_table(sections["R6"], 0) if r["实体"].startswith(EXAMPLE_ENTITY + " "))
    domain = next(r for r in md_table(sections["R1"], 0) if r["ID"] == entity["域"])
    fields = [r for r in core_csv(root, DATA_DICTIONARY) if r["实体编号"] == EXAMPLE_ENTITY]
    s = Slide(pdf, f"从一个实体找到它的一切：{EXAMPLE_ENTITY} {entity['实体']}")
    s.text("同一个编号把几张表连起来：域（R1）→ 实体（R2）→ 字段（data-dictionary.csv）→ 数据集和存放对象（R6）→ 写它、读它的步骤",
           M, 1.3, W - 2 * M, size=14, color=GRAY)
    chain = [("域", f"{domain['ID']} {domain['域']}", BLUE), ("实体", f"{EXAMPLE_ENTITY} {entity['实体']}", BLUE),
             ("数据集", trace["数据集（D4.2）"], TEAL), ("存放对象", trace["存放对象（D3.1）"], TEAL),
             ("写 / 读", f"写 {trace['写']}；读 {trace['读']}", AMBER)]
    gap = 0.3
    bw = (W - 2 * M - 4 * gap) / 5
    for i, (head, body, colour) in enumerate(chain):
        x = M + i * (bw + gap)
        s.card(x, 1.95, bw, 1.7, head, body, fill=colour, head_color=WHITE, body_color=WHITE, head_size=14, body_size=12)
        if i < len(chain) - 1:
            s.arrow(x + bw + 0.03, 2.8, x + bw + gap - 0.03, 2.8)
    shown = fields[:FIELDS_SHOWN]
    more = f"，下面是前 {len(shown)} 个" if len(fields) > len(shown) else ""
    s.text(f"它的 {len(fields)} 个字段（data-dictionary.csv）{more}", M, 3.95, W - 2 * M, size=15, bold=True, color=DARK)
    per_col = (len(shown) + 3) // 4
    cw = (W - 2 * M - 3 * 0.25) / 4
    for i, f in enumerate(shown):
        col, row = divmod(i, per_col)
        key = f"（{f['键']}）" if f["键"] else ""
        kind = f["类型"] if len(f["类型"]) <= TYPE_CHARS else f["类型"][:TYPE_CHARS] + "…"
        s.text(f"{f['字段']}{key} · {kind}", M + col * (cw + 0.25), 4.4 + row * 0.3, cw, size=11)
    s.save(n)


def page_roles_links(pdf, n, root):
    roles = core_csv(root, ROLES)
    links = link_rows(root)
    s = Slide(pdf, f"{sum(bool(r['文件夹']) for r in roles)} 个岗位，{len(links)} 种网络连接")
    half = (W - 2 * M - 0.5) / 2
    s.text("roles.csv：谁验收哪个 C3 框", M, 1.35, half, size=15, bold=True, color=AMBER)
    s.text("workspace.dsl 给每个 C3 框打一个 Owner-<tag 代码>，C3 框上显示简称", M, 1.75, half, size=11, color=GRAY)
    y = 2.2
    for r in roles:
        s.box(M, y, half, 0.44)
        s.text(r["岗位"], M + 0.15, y, half * 0.5, 0.44, size=12, bold=True, color=DARK, valign="middle")
        s.text(r["C3 简称"], M + half * 0.55, y, half * 0.22, 0.44, size=12, valign="middle")
        s.text(r["tag 代码"], M + half * 0.78, y, half * 0.22, 0.44, size=12, color=GRAY, valign="middle")
        y += 0.5
    x = M + half + 0.5
    s.text("links.iuml：I 图线上的圈字母", x, 1.35, half, size=15, bold=True, color=GRAY)
    s.text("每种连接定义一次；各 I 图的线上只写标号，图上方的表只列用到的行", x, 1.75, half, size=11, color=GRAY)
    y = 2.2
    for label, what, _ in links:
        what = re.split(r"[，：；]", re.sub(r"（[^）]*）", "", what))[0]
        s.text(label, x, y, 0.35, size=11, bold=True, color=DARK)
        y += max(s.text(what, x + 0.4, y, half - 0.4, size=10), 0.2) + 0.02
    s.save(n)


def page_rules(pdf, n):
    s = Slide(pdf, "改名或改编号：先改 Core_Entity，再改图")
    steps = [("1", "改归类表", "在 Core_Entity 里改名字、编号或加一行：实体和数据集改 data_registry.md，步骤和任务改 workflow_registry.md，"
              "字段改 data-dictionary.csv，岗位改 roles.csv，连接改 links.iuml"),
             ("2", "改图和文档", "按新的名字、编号改用到它的 C、D、I、T 图和模块 README"),
             ("3", "生成图时自动核对", "make diagrams 等命令先运行 steps.py：编号不在 workflow_registry.md 里、R4 的 D4 列和图不一致、"
              "某一步没画在任何图上，都会报错停下")]
    y = 1.6
    for num, head, body in steps:
        s.box(M, y, W - 2 * M, 1.25)
        s.badge(M + 0.25, y + 0.33, num, d=0.6, size=18, fill=TEAL)
        s.text(head, M + 1.1, y, 3.0, 1.25, size=18, bold=True, color=DARK, valign="middle")
        s.text(body, M + 4.2, y, W - 2 * M - 4.4, 1.25, size=14, valign="middle")
        y += 1.45
    s.text("还没决定的信息不猜，写进 data_registry.md R8，图上用橙色点线框标出。", M, 6.1, W - 2 * M, size=13, italic=True,
           color=GRAY)
    s.save(n)


# %%
# Main

def build(root, preview_dir=None):
    """
    Write the deck to docs/7_presentation/ under `root`.

    Parameters
    ----------
    root : str
        Repository root.
    preview_dir : Path or None
        Folder to also write one PNG per page into, for checking the layout; None to skip.

    Returns
    -------
    path : Path
        The deck.
    changed : bool
        True if its content changed.
    pages : int
        Number of pages.
    """
    root = Path(root)
    if preview_dir:
        preview_dir.mkdir(parents=True, exist_ok=True)
    Slide.preview_dir = preview_dir
    Slide.root = root
    sections = registry_sections(root)

    def draw(pdf):
        page_title(pdf)
        page_files(pdf, 2, root, sections)
        page_domains(pdf, 3, root, sections)
        page_datasets(pdf, 4, sections)
        page_scenes(pdf, 5, root)
        page_step_tree(pdf, 6, root)
        page_tasks(pdf, 7, sections)
        page_trace(pdf, 8, root, sections)
        page_roles_links(pdf, 9, root)
        page_rules(pdf, 10)

    return save_deck(root, DECK_NAME, "Oxford Street Core Entity", draw)


def main():
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("root", nargs="?", default=".", help="repository root")
    parser.add_argument("--preview", type=Path, help="also write one PNG per page into this folder")
    args = parser.parse_args()
    path, changed, pages = build(args.root, args.preview)
    print(f"{'wrote' if changed else 'unchanged'} {path} ({pages} pages)")


if __name__ == "__main__":
    main()
