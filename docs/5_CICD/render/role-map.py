"""
role-map.py - Write code.svg in docs/5_CICD/<role>/: the code files a role may change on its own, whom to contact after a
change, and who owns everything else. A role without code files gets the files whose changes it has to confirm.

Nothing is decided here, everything is read, so change the sources and rerun:

    roles.csv                 the roles, who holds them, what they cover and their folders
    workspace.dsl             the owner ("Owner-<role>") and the users ("Collab-<role>") of each code file
    src/, strategy/           the imports between the files (contacts of owners.py)

Files that workspace.dsl does not name, infra/, .github/ and .claude/ belong to Ops, as in .github/scripts/role_scope.py.
The other scripts of this folder load the helpers from here. Run by `make role-diagram`, which
`make functional-requirements` runs too:

    uv run --no-project python docs/5_CICD/render/role-map.py <repo root> [--preview <folder>]
"""

# %%
# Imports
import argparse
import csv
import importlib.util
import sys
from collections import Counter
from pathlib import Path

# %%
# Constants

# Inputs and outputs, relative to the repository root
DRAWING = Path("docs/1_Functional_requirements/render/build.py")
OWNERS = Path("docs/3_architecture/System_architecture/render/owners.py")
WORKSPACE = Path("docs/3_architecture/System_architecture/render/workspace.dsl")
OUT_DIR = Path("docs/5_CICD")
ROLES = Path("docs/2_Core_Entity/Role_Entity/roles.csv")

# Role that owns the code without an owner of its own, and what that is
PLATFORM = "Ops"
PLATFORM_FILES = "infra/、.github/、.claude/、Makefile，以及没有登记负责岗位的代码"

# Side margin, width of the module panel, columns of a file (name, what it does, whom to contact) and height of a row, in inches
SIDE, PANEL_W, ROW_H = 0.5, 2.7, 0.3
COLUMNS = [("文件", 3.9), ("做什么", 5.2), ("改了结果或接口，要联系", 4.6)]
WIDTH = 2 * SIDE + PANEL_W + sum(w for _, w in COLUMNS)

# One colour per role, in the order of roles.csv
COLOURS = ["#6B7B8C", "#0F766E", "#B4483C", "#44566C"]

# How to read the chart: heading and text
RULES = [("自己负责的文件", "直接改。只改内部写法，不用联系别人"),
         ("改了计算规则、输出字段或函数接口", "先告诉右边一列的岗位，他们在用这个文件的结果"),
         ("别人负责的文件", "先找负责人，由他改，或者你改、他批准"),
         ("每个 PR", "都由 llx 批准后合并")]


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


def role_groups(root):
    """
    The roles of roles.csv.

    Parameters
    ----------
    root : Path
        Repository root.

    Returns
    -------
    groups : list of dict
        key, name, folder, person, covers and colour, in the order of roles.csv.
    """
    with open(root / ROLES, encoding="utf-8") as f:
        roles = [row for row in csv.DictReader(f) if row["文件夹"]]
    return [{"key": row["tag 代码"], "name": row["岗位"], "folder": row["文件夹"], "person": row["负责人"],
             "covers": row["管什么"], "colour": colour} for row, colour in zip(roles, COLOURS, strict=True)]


def code_files(root, owners):
    """
    Every code file that workspace.dsl names, with its owner and whom to contact after a change.

    Parameters
    ----------
    root : Path
        Repository root.
    owners : module
        owners.py.

    Returns
    -------
    files : list of dict
        module, name, text (what it does), written (False for a box that has no file yet), owner and contacts (role keys).
    """
    components = owners.parse_components((root / WORKSPACE).read_text(encoding="utf-8"))
    tell = owners.contacts(components, root)
    return [{"module": str(Path(owners.READMES[c["container"]]).parent).removeprefix("src/oxs/"), "name": c["name"],
             "text": c["text"], "written": bool(Path(c["name"]).suffix), "owner": owners.owner_of(c["tags"])[0],
             "contacts": tell[cid]} for cid, c in components.items()]


def by_module(files):
    """
    Files grouped by module.

    Parameters
    ----------
    files : list of dict
        Items of code_files.

    Returns
    -------
    found : dict
        Module name -> list of its files.

    Examples
    --------
    >>> by_module([{"module": "etl", "name": "a"}, {"module": "live", "name": "b"}, {"module": "etl", "name": "c"}])["etl"]
    [{'module': 'etl', 'name': 'a'}, {'module': 'etl', 'name': 'c'}]
    """
    found = {}
    for file in files:
        found.setdefault(file["module"], []).append(file)
    return found


def module_owners(files):
    """
    Roles that own the written files of each module.

    Parameters
    ----------
    files : list of dict
        Output of code_files.

    Returns
    -------
    found : dict
        Module name -> Counter of role key -> number of files, modules with fewer roles first.
    """
    found = {name: Counter(f["owner"] for f in rows if f["written"])
             for name, rows in by_module(files).items()}
    return dict(sorted(found.items(), key=lambda item: len(item[1])))


def owned_by(role, files):
    """
    What a role owns, as short lines for the people of the other roles.

    Parameters
    ----------
    role : str
        Role key.
    files : list of dict
        Output of code_files.

    Returns
    -------
    whole : list of str
        Modules in which every file belongs to the role.
    partly : dict
        Other modules with files of the role -> names of those files.

    Examples
    --------
    >>> rows = [("etl", "a.py", "R"), ("live", "b.py", "R"), ("live", "c.py", "Ops")]
    >>> owned_by("R", [{"module": m, "name": n, "owner": o} for m, n, o in rows])
    (['etl'], {'live': ['b.py']})
    """
    whole, partly = [], {}
    for name, rows in by_module(files).items():
        mine = [f["name"] for f in rows if f["owner"] == role]
        if len(mine) == len(rows):
            whole.append(name)
        elif mine:
            partly[name] = mine
    return whole, partly


# %%
# Drawing

def draw_title(page, d, role, what, subtitle):
    """
    Heading of a chart: role and person, what the chart shows, what the role covers and a note.
    """
    page.rect(SIDE, 0.34, 0.09, 0.42, role["colour"], zorder=3)
    page.text(f"{role['name']}（{role['person']}）：{what}", SIDE + 0.22, 0.3, page.w - 2 * SIDE, size=21, bold=True, color=d.DARK)
    page.text("职责范围：" + role["covers"], SIDE, 0.85, page.w - 2 * SIDE, size=12, max_lines=1)
    page.text(subtitle, SIDE, 1.13, page.w - 2 * SIDE, size=12, color=d.GRAY)


def draw_files(page, d, files, roles, y, colour):
    """
    One band per module, one row per file: name, what it does and whom to contact.

    Parameters
    ----------
    page : build.Page
        Page to draw on.
    d : module
        build.py.
    files : list of dict
        Items of code_files.
    roles : dict
        Role key -> item of role_groups.
    y : float
        Top of the first band.
    colour : str
        Colour of the bands.

    Returns
    -------
    y : float
        Bottom of the last band.
    """
    width, x0 = page.w - 2 * SIDE, SIDE + PANEL_W
    for name, rows in by_module(files).items():
        h = band_height(rows)
        page.box(SIDE, y, width, h, d.ROW)
        page.rect(SIDE, y, 0.09, h, colour, zorder=3)
        page.text(name, SIDE + 0.25, y + 0.12, PANEL_W - 0.4, size=13, bold=True, color=colour)
        page.text(f"{len(rows)} 个文件", SIDE + 0.25, y + 0.38, PANEL_W - 0.4, size=9.5, color=d.GRAY)
        cy = y + 0.1
        for i, file in enumerate(rows):
            if i:
                page.ax.plot([x0, page.w - SIDE - 0.1], [cy] * 2, color=d.LINE, linewidth=0.5, zorder=2)
            x = x0
            written = file["written"]
            page.text(file["name"], x, cy, COLUMNS[0][1] - 0.15, ROW_H, size=10, bold=written, valign="middle", max_lines=1,
                      color=d.TEXT if written else d.GRAY)
            x += COLUMNS[0][1]
            page.text(file["text"] if written else f"还没写：{file['text']}", x, cy, COLUMNS[1][1] - 0.4, ROW_H, size=10, valign="middle",
                      max_lines=1, color=d.TEXT if written else d.GRAY)
            x += COLUMNS[1][1]
            for key in file["contacts"]:
                x += page.tag(x, cy + 0.035, f"{roles[key]['name']}（{roles[key]['person']}）", roles[key]["colour"], size=9, h=0.23) + 0.07
            if not file["contacts"]:
                page.text("不用", x, cy, 1, ROW_H, size=10, color=d.GRAY, valign="middle")
            cy += ROW_H
        y += h + 0.1
    return y


# Height of a module's band
def band_height(rows):
    return max(len(rows) * ROW_H, 0.5) + 0.2


# Heading of a section: number, text and a note
def draw_section(page, d, y, number, head, note):
    page.box(SIDE, y, 0.36, 0.36, d.DARK)
    page.text(number, SIDE, y, 0.36, 0.36, size=13, bold=True, color=d.WHITE, align="center", valign="middle")
    page.text(head, SIDE + 0.5, y, 9, 0.36, size=15, bold=True, color=d.DARK, valign="middle")
    page.text(note, SIDE + 0.5, y + 0.38, page.w - 2 * SIDE - 0.5, size=10.5, color=d.GRAY)


def draw_code(d, role, groups, files):
    """
    code.svg of one role.

    Parameters
    ----------
    d : module
        build.py.
    role : dict
        One item of role_groups.
    groups : list of dict
        Output of role_groups.
    files : list of dict
        Output of code_files.

    Returns
    -------
    page : build.Page
        The drawn page.
    """
    roles = {g["key"]: g for g in groups}
    mine = [f for f in files if f["owner"] == role["key"]]
    shown = mine or [f for f in files if role["key"] in f["contacts"]]
    platform = role["key"] == PLATFORM

    # What the other roles own: text of each, wrapped, so the page height is known before drawing
    others, text_w = [], WIDTH - 2 * SIDE - 3.4
    for g in groups:
        whole, partly = owned_by(g["key"], files)
        lines = ["整个模块：" + "、".join(whole)] if whole else []
        lines += [f"{name} 里的：{'、'.join(names)}" for name, names in partly.items()]
        lines += ["其他：" + PLATFORM_FILES] if g["key"] == PLATFORM else []
        if g is not role and lines:
            others.append((g, lines, sum(d.text_height(line, text_w, 10.5) + 0.05 for line in lines) + 0.24))

    top = 3.6
    bands = sum(band_height(rows) + 0.1 for rows in by_module(shown).values())
    page = d.Page(w=WIDTH, h=top + bands + (0.65 if platform else 0) + 0.95 + sum(h + 0.1 for *_, h in others) + 0.65)
    draw_title(page, d, role, "能改哪些代码，改了找谁",
               f"负责 {len(mine)} 个文件，分在 {len(by_module(mine))} 个模块" if mine else "不负责代码；下面这些文件改了，负责人会来找你确认")

    w = (WIDTH - 2 * SIDE + 0.12) / len(RULES)
    for i, (head, text) in enumerate(RULES):
        x = SIDE + i * w
        page.box(x, 1.5, w - 0.12, 0.88, d.TINT)
        page.text(head, x + 0.15, 1.6, w - 0.4, size=11, bold=True, color=d.TEAL)
        page.text(text, x + 0.15, 1.86, w - 0.4, size=10)

    if mine:
        draw_section(page, d, 2.55, "1", "你可以直接改", "对应的 tests/3_unit_test/ 也归你。灰色是已经决定、还没写的")
    else:
        draw_section(page, d, 2.55, "1", "改了要找你确认", "这些文件由别的岗位负责，你不用改代码，只看结果对不对")
    x = SIDE + PANEL_W
    for i, (head, col) in enumerate(COLUMNS):
        page.text("谁负责，还有谁要确认" if i == 2 and not mine else head, x, 3.27, col, size=11.5, bold=True, color=d.DARK)
        x += col
    if not mine:  # the owner is the first person to contact, the reader is not
        shown = [{**f, "contacts": [k for k in (f["owner"], *f["contacts"]) if k != role["key"]]} for f in shown]
    y = draw_files(page, d, shown, roles, top, role["colour"])
    if platform:
        page.box(SIDE, y, WIDTH - 2 * SIDE, 0.5, d.ROW)
        page.rect(SIDE, y, 0.09, 0.5, role["colour"], zorder=3)
        page.text(f"其他：{PLATFORM_FILES}", SIDE + 0.25, y, WIDTH - 2 * SIDE - 0.4, 0.5, size=11, bold=True, valign="middle")
        y += 0.65

    draw_section(page, d, y + 0.1, "2", "不归你，要改先找负责人", "README 和 docs/ 谁都可以改；docs/8_Project_Management/ 里每个人的文件夹归那个人")
    y += 0.95
    for g, lines, h in others:
        page.box(SIDE, y, WIDTH - 2 * SIDE, h, d.ROW)
        page.rect(SIDE, y, 0.09, h, g["colour"], zorder=3)
        page.tag(SIDE + 0.25, y + 0.13, f"{g['name']}（{g['person']}）", g["colour"], size=11, h=0.3)
        cy = y + 0.12
        for line in lines:
            cy += page.text(line, SIDE + 3.2, cy, text_w, size=10.5) + 0.05
        y += h + 0.1
    page.text("由 make role-diagram 生成。负责人和用到结果的岗位改 workspace.dsl 的 Owner-、Collab- tag；import 这个文件的岗位自动算出，"
              "只有 Ops 例外：它批准每个 PR，不单独列出。", SIDE, y + 0.05, WIDTH - 2 * SIDE, size=9.5, color=d.GRAY)
    return page


# %%
# Command Line

def main(argv=None):
    """
    Write code.svg of every role folder.

    Parameters
    ----------
    argv : list of str or None
        Arguments. sys.argv[1:] if None.

    Returns
    -------
    code : int
        0 on success.
    """
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("root", type=Path, help="repository root")
    parser.add_argument("--preview", type=Path, help="also write each chart as a PNG into this folder")
    args = parser.parse_args(argv)
    d, owners = load_module(args.root / DRAWING), load_module(args.root / OWNERS)
    groups, files = role_groups(args.root), code_files(args.root, owners)
    for role in groups:
        if args.preview:
            d.Page.preview_dir = args.preview / role["folder"]
            d.Page.preview_dir.mkdir(parents=True, exist_ok=True)
        draw_code(d, role, groups, files).save_svg(args.root / OUT_DIR / role["folder"] / "code.svg")
        print(f"wrote {OUT_DIR / role['folder']}/code.svg")
    return 0


if __name__ == "__main__":
    sys.exit(main())
