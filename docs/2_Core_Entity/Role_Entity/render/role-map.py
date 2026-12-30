"""
role-map.py - Write role-owner.svg and role-code.svg in docs/2_Core_Entity/Role_Entity/: who answers for each
requirement and which code modules it is in.

Nothing is decided here, everything is read from two places, so change those and rerun:

    requirements.yaml         A (accountable), R (does the work), acceptor and the code and test paths of the evidence
    roles.csv                 the roles, one group of rows each

The roles of requirements.yaml are finer than roles.csv; each one is placed by its `repo` field, so the roles the Quant
Developer also fills (Data Engineer, DevOps, AI / ML) count as Operations / Quant Developer. Code is shown per module,
one per C2 container (MODULES of the functional requirements' build.py), not per file; the role that signs off each file
is in the module READMEs. Run by `make role-diagram`, which `make functional-requirements` runs too:

    uv run --no-project python docs/2_Core_Entity/Role_Entity/render/role-map.py <repo root> [--preview <folder>]
"""

# %%
# Imports
import argparse
import importlib.util
import sys
from pathlib import Path

from matplotlib.patches import Circle, Wedge

# %%
# Constants

# Inputs and outputs, relative to the repository root
DRAWING = Path("docs/1_Functional_requirements/render/build.py")
OWNERS = Path("docs/3_architecture/System_architecture/render/owners.py")
OUT_DIR = Path("docs/2_Core_Entity/Role_Entity")

# Tag of an undecided owner in roles.csv, and `repo` text of the roles the Quant Developer also fills
UNDECIDED = "TBD"
ALSO_QUANT_DEVELOPER = "Quant Developer 兼任"

# Side margin, width of the role panel, of a requirement's name and height of a row, in inches
SIDE, PANEL_W, NAME_W, ROW_H = 0.5, 3.3, 4.6, 0.28

# One colour per role, in the order of roles.csv; the last one is for roles that roles.csv does not list
COLOURS = ["#3A6EA5", "#0F766E", "#B4483C", "#B8741A", "#6A4C93", "#44566C", "#6B7B8C"]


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


def role_keys(requirement_roles, roles):
    """
    Role of roles.csv for each role of requirements.yaml.

    Parameters
    ----------
    requirement_roles : list of dict
        `roles` of requirements.yaml.
    roles : dict
        Tag code -> (name, short name), from roles.csv.

    Returns
    -------
    keys : dict
        Role id -> tag code; the id itself for a role that roles.csv does not list (Account Owner).

    Examples
    --------
    >>> listed = {"ETL": ("ETL / Researcher", "ETL"), "Ops": ("Operations / Quant Developer", "QD")}
    >>> role_keys([{"id": "QR", "repo": "ETL / Researcher"}, {"id": "DE", "repo": "现由 Quant Developer 兼任"},
    ...            {"id": "AO", "repo": "Account Owner"}], listed)
    {'QR': 'ETL', 'DE': 'Ops', 'AO': 'AO'}
    """
    by_name = {name: key for key, (name, _) in roles.items()}
    quant_developer = next(key for name, key in by_name.items() if "Quant Developer" in name)
    return {r["id"]: quant_developer if ALSO_QUANT_DEVELOPER in r["repo"] else by_name.get(r["repo"], r["id"])
            for r in requirement_roles}


def role_groups(data, owners):
    """
    One group per accountable role, in the order of roles.csv.

    Parameters
    ----------
    data : dict
        Registry (load of build.py).
    owners : module
        owners.py.

    Returns
    -------
    groups : list of dict
        key, name, short, colour, focus (what the role covers) and requirements.
    to_key : dict
        Role id of requirements.yaml -> key of its group.
    """
    roles = {key: names for key, names in owners.ROLES.items() if key != UNDECIDED}
    to_key = role_keys(data["roles"], roles)
    for r in data["roles"]:
        if to_key[r["id"]] == r["id"]:
            roles[r["id"]] = (f"{r['name']}（roles.csv 里没有）", r["name"])
    groups = []
    for (key, (name, short)), colour in zip(roles.items(), COLOURS, strict=True):
        groups.append({"key": key, "name": name, "short": short, "colour": colour,
                       "focus": [r["focus"] for r in data["roles"] if to_key[r["id"]] == key],
                       "requirements": [r for r in data["requirements"] if to_key[r["A"]] == key]})
    return groups, to_key


# %%
# Drawing

def draw_groups(page, d, data, groups, top, draw_row):
    """
    The role panels on the left and one row per requirement: code, name, status, then what `draw_row` adds.

    Parameters
    ----------
    page : build.Page
        Page to draw on.
    d : module
        build.py.
    data : dict
        Registry.
    groups : list of dict
        Output of role_groups.
    top : float
        Top of the first group.
    draw_row : callable
        Receives (requirement, x, y): left edge of the free part of the row and its top.

    Returns
    -------
    y : float
        Bottom of the last group.
    """
    y, x = top, SIDE + PANEL_W
    for g in groups:
        h = group_height(d, g)
        page.box(SIDE, y, page.w - 2 * SIDE, h, d.ROW)
        page.rect(SIDE, y, 0.09, h, g["colour"], zorder=3)
        cy = y + 0.14
        cy += page.text(g["short"], SIDE + 0.25, cy, PANEL_W - 0.4, size=15, bold=True, color=g["colour"])
        cy += page.text(g["name"], SIDE + 0.25, cy, PANEL_W - 0.4, size=9.5, color=d.GRAY) + 0.05
        for text in g["focus"]:
            cy += page.text(f"• {text}", SIDE + 0.25, cy, PANEL_W - 0.45, size=9.5) + 0.02
        page.text(f"负责 {len(g['requirements'])} 条需求", SIDE + 0.25, cy + 0.03, PANEL_W - 0.4, size=10, bold=True,
                  color=g["colour"])
        cy = y + 0.14
        for r in g["requirements"]:
            status = data["statuses"][r["status"]]
            page.text(r["id"].removeprefix("FR-"), x, cy, 1.0, ROW_H, size=9, bold=True, color=g["colour"],
                      valign="middle")
            page.text(r["name"], x + 0.95, cy, NAME_W - 1.9, ROW_H, size=10, valign="middle", max_lines=1)
            page.tag(x + NAME_W - 0.9, cy + 0.03, status["label"], status["color"], size=8.5, color=status["text"],
                     h=0.22, w=0.78)
            draw_row(r, x + NAME_W, cy)
            page.ax.plot([x, page.w - SIDE - 0.1], [cy + ROW_H] * 2, color=d.LINE, linewidth=0.5, zorder=2)
            cy += ROW_H
        y += h + 0.12
    return y


# Height of a role's group: its rows or its panel text
def group_height(d, g):
    panel = 1.0 + sum(d.text_height(f"• {x}", PANEL_W - 0.45, 9.5) + 0.02 for x in g["focus"])
    return max(len(g["requirements"]) * ROW_H, panel) + 0.28


def new_page(d, groups, width, top):
    return d.Page(w=width, h=top + sum(group_height(d, g) + 0.12 for g in groups) + 0.75)


def draw_owner(d, data, groups, to_key):
    """
    role-owner.svg: the accountable role, the roles that do the work and the role that accepts each requirement.

    Returns
    -------
    page : build.Page
        The drawn page.
    """
    short = {g["key"]: g["short"] for g in groups}
    widths = [("负责", "对结果负责", 1.7), ("动手做", "写代码或做研究", 3.0), ("验收", "确认结果可以用", 1.7)]
    top = 1.95
    page = new_page(d, groups, 2 * SIDE + PANEL_W + NAME_W + sum(w for *_, w in widths), top)
    writers = {r["id"]: list(dict.fromkeys(to_key[x] for x in r["R"])) for r in data["requirements"]}
    count = {key: sum(key in w for w in writers.values()) for key in short}
    most = max(count, key=count.get)
    page.text("每条需求由谁负责、谁动手做、谁验收", SIDE, 0.3, page.w - 2 * SIDE, size=21, bold=True, color=d.DARK)
    page.text(f"{len(writers)} 条需求各有一个负责岗位；其中 {count[most]} 条由 {short[most]} 动手做或参与做",
              SIDE, 0.83, page.w - 2 * SIDE, size=12, color=d.GRAY)
    x = SIDE + PANEL_W
    page.text("需求和实现状态", x, 1.33, NAME_W, size=12, bold=True, color=d.DARK)
    page.text("岗位和职责范围", SIDE + 0.25, 1.33, PANEL_W, size=12, bold=True, color=d.DARK)
    x += NAME_W
    for head, note, w in widths:
        page.text(head, x, 1.33, w, size=12, bold=True, color=d.DARK)
        page.text(note, x, 1.59, w, size=9.5, color=d.GRAY)
        x += w

    def row(r, x, y):
        cells = [short[to_key[r["A"]]], "、".join(short[k] for k in writers[r["id"]]), short[to_key[r["acceptor"]]]]
        for i, (text, (*_, w)) in enumerate(zip(cells, widths, strict=True)):
            page.text(text, x, y, w - 0.1, ROW_H, size=10, bold=i == 0, valign="middle", max_lines=1)
            x += w

    y = draw_groups(page, d, data, groups, top, row)
    page.text("Data Engineer、DevOps、AI / ML Engineer 现在由 Quant Developer 兼任，都算在它名下。征求意见（C）和知会（I）的岗位见 "
              "requirements.yaml。由 make role-diagram 生成，改负责人时改 requirements.yaml 的 A、R、acceptor。",
              SIDE, y + 0.02, page.w - 2 * SIDE, size=9.5, color=d.GRAY)
    return page


def draw_code(d, data, groups):
    """
    role-code.svg: requirement by code module, full circle = built, half = partly built, ring = still to be changed.

    Returns
    -------
    page : build.Page
        The drawn page.
    """
    cell, top = 0.82, 2.75
    page = new_page(d, groups, 2 * SIDE + PANEL_W + NAME_W + cell * len(d.MODULES) + 0.1, top)
    found = {r["id"]: d.code_modules(r) for r in data["requirements"]}
    x0 = SIDE + PANEL_W + NAME_W

    def mark(x, y, status):
        radius = 0.085
        full = status == "implemented"
        page.ax.add_patch(Circle((x, y), radius, facecolor=d.TEAL if full else d.WHITE, edgecolor=d.TEAL, linewidth=1.3,
                                 zorder=4))
        if status == "partial":
            page.ax.add_patch(Wedge((x, y), radius, 90, 270, facecolor=d.TEAL, edgecolor="none", zorder=5))

    # Title and key
    missing = sum(not modules for modules in found.values())
    page.text("每条需求对应哪些代码模块", SIDE, 0.3, page.w - 2 * SIDE, size=21, bold=True, color=d.DARK)
    page.text(f"{len(found)} 条需求里 {len(found) - missing} 条有对应的代码，{missing} 条没有代码（还没做，或者只有文档和流程）；按负责岗位分组",
              SIDE, 0.83, page.w - 2 * SIDE, size=12, color=d.GRAY)
    x = SIDE + 0.1
    for status, label in [("implemented", "已实现"), ("partial", "部分实现"),
                          ("planned", "还没做：计划、提议、待确认的需求以后要改这里")]:
        mark(x, 1.37, status)
        page.text(label, x + 0.18, 1.25, 6, size=10.5)
        x += 0.18 + d._width(label, 10.5, False) + 0.35

    # Column heads: part of the repository, module and number of requirements in it
    x = x0
    for part, colour in [("src", d.DARK), ("strategy", d.AMBER), ("infra", d.BLUE), ("tests", d.GRAY)]:
        w = cell * sum(p == part for *_, p in d.MODULES)
        page.box(x + 0.02, 1.72, w - 0.04, 0.26, colour, radius=0.04)
        page.text(f"{part}/", x, 1.72, w, 0.26, size=10, bold=True, color=d.WHITE, align="center", valign="middle")
        x += w
    for i, (folder, name, part) in enumerate(d.MODULES):
        x = x0 + i * cell
        label = {"strategy": "策略包", "infra": "基础设施"}.get(name, name.replace("_", "_\n", 1) if "/" not in name
                                                            else name.replace("/", "/\n"))
        page.text(label, x, 2.02, cell, 0.42, size=8.5, bold=True, color=d.DARK, align="center", valign="middle")
        page.text(f"{sum(folder in modules for modules in found.values())} 条", x, 2.46, cell, size=9, color=d.GRAY,
                  align="center")
    page.text("岗位和职责范围", SIDE + 0.25, 2.4, PANEL_W, size=12, bold=True, color=d.DARK)
    page.text("需求和实现状态", SIDE + PANEL_W, 2.4, NAME_W, size=12, bold=True, color=d.DARK)

    def row(r, x, y):
        if not found[r["id"]]:
            page.text("无代码", x + 0.15, y, 3, ROW_H, size=9.5, color=d.GRAY, valign="middle")
        for i, (folder, *_) in enumerate(d.MODULES):
            if folder in found[r["id"]]:
                mark(x + (i + 0.5) * cell, y + ROW_H / 2, r["status"])

    y = draw_groups(page, d, data, groups, top, row)
    page.text("模块按 C2 container 分，不写到文件；每个文件由谁验收见各模块 README 的“谁验收哪个 component”表。"
              "由 make role-diagram 生成，改对应代码时改 requirements.yaml 的 evidence（code、tests）。",
              SIDE, y + 0.02, page.w - 2 * SIDE, size=9.5, color=d.GRAY)
    return page


# %%
# Command Line

def main(argv=None):
    """
    Write the two SVGs.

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
    data = d.load(args.root)
    groups, to_key = role_groups(data, owners)
    if args.preview:
        args.preview.mkdir(parents=True, exist_ok=True)
        d.Page.preview_dir = args.preview
    for name, page in [("role-owner", draw_owner(d, data, groups, to_key)), ("role-code", draw_code(d, data, groups))]:
        page.save_svg(args.root / OUT_DIR / f"{name}.svg")
        print(f"wrote {OUT_DIR / name}.svg")
    return 0


if __name__ == "__main__":
    sys.exit(main())
