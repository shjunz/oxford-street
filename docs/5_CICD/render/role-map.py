"""
role-map.py - Write owner.svg and code.svg in docs/5_CICD/<role>/: the requirements each role takes part in, who else is
on them and which code modules they are in. Roles that share a folder in roles.csv (5_Ops) share one pair of files, one
section per role.

Two roles have no such requirements of their own and get other content: the Product Manager all requirements by horizon
and what is unfinished in each module, the Architect which module uses which.

Nothing is decided here, everything is read, so change the sources and rerun:

    requirements.yaml         A (accountable), R (does the work), acceptor and the code and test paths of the evidence
    roles.csv                 the roles, their short names and folders
    workspace.dsl             the role that signs off each code file
    src/, strategy/           the imports between the modules

The roles of requirements.yaml are finer than roles.csv; each one is placed by its `repo` field, so Data Engineer, DevOps
and AI / ML Engineer count as Developer. Code is shown per module, one per C2 container (MODULES of the functional
requirements' build.py), not per file; the role that signs off each file is in the module READMEs. Run by
`make role-diagram`, which `make functional-requirements` runs too:

    uv run --no-project python docs/5_CICD/render/role-map.py <repo root> [--preview <folder>]
"""

# %%
# Imports
import argparse
import ast
import csv
import importlib.util
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path

from matplotlib.patches import Circle, Wedge

# %%
# Constants

# Inputs and outputs, relative to the repository root
DRAWING = Path("docs/1_Functional_requirements/render/build.py")
OWNERS = Path("docs/3_architecture/System_architecture/render/owners.py")
WORKSPACE = Path("docs/3_architecture/System_architecture/render/workspace.dsl")
OUT_DIR = Path("docs/5_CICD")
ROLES = Path("docs/2_Core_Entity/Role_Entity/roles.csv")

# Tags in roles.csv of the two roles with their own charts
PRODUCT, ARCHITECT = "Product", "Architect"

# Requirement states with nothing left to build
DONE = "implemented"

# Side margin, width of the role panel, of a requirement's name and height of a row, in inches
SIDE, PANEL_W, NAME_W, ROW_H = 0.5, 3.3, 4.6, 0.28

# What a role does on a requirement: heading and note of its rows. A requirement is listed once, under the first that fits
PARTS = [("负责", "对结果负责；动手做的可能是别人"), ("动手做", "由别的岗位负责，本岗位写代码或做研究"),
         ("只验收", "别的岗位负责和动手做，本岗位确认")]

# One colour per role, in the order of roles.csv
COLOURS = ["#6B7B8C", "#3A6EA5", "#0F766E", "#B4483C", "#B8741A", "#8A4F7D", "#6A4C93", "#44566C"]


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


def role_groups(data, root):
    """
    The roles of roles.csv with what they are accountable for.

    Parameters
    ----------
    data : dict
        Registry (load of build.py).
    root : Path
        Repository root.

    Returns
    -------
    groups : list of dict
        key, name, short, folder, colour, focus (what the role covers) and requirements, in the order of roles.csv.
    to_key : dict
        Role id of requirements.yaml -> key of its role.
    """
    with open(root / ROLES, encoding="utf-8") as f:
        roles = [row for row in csv.DictReader(f) if row["文件夹"]]
    by_name = {row["岗位"]: row["tag 代码"] for row in roles}
    to_key = {r["id"]: by_name[r["repo"]] for r in data["roles"]}
    groups = [{"key": row["tag 代码"], "name": row["岗位"], "short": row["C3 简称"], "folder": row["文件夹"], "colour": colour,
               "focus": [r["focus"] for r in data["roles"] if to_key[r["id"]] == row["tag 代码"]],
               "requirements": [r for r in data["requirements"] if to_key[r["A"]] == row["tag 代码"]]}
              for row, colour in zip(roles, COLOURS, strict=True)]
    return groups, to_key


def module_owners(root, owners):
    """
    Roles that sign off the written code files of each module.

    Parameters
    ----------
    root : Path
        Repository root.
    owners : module
        owners.py.

    Returns
    -------
    found : dict
        Module name -> Counter of role key -> number of files.
    """
    components = owners.parse_components((root / WORKSPACE).read_text(encoding="utf-8"))
    found = {}
    for container, readme in owners.READMES.items():
        name = str(Path(readme).parent).removeprefix("src/oxs/")
        found[name] = Counter(owners.acceptor_of(c["tags"]) for c in components.values() if c["container"] == container
                              and owners.status_of(c["tags"]) in ("已实现", "部分实现"))
    return found


def imported_modules(source, packages, exports):
    """
    Modules a Python file imports.

    Parameters
    ----------
    source : str
        Text of the file.
    packages : dict
        Package, e.g. "oxs.risk.pre_trade" -> module name.
    exports : dict
        Name a parent package passes on, e.g. "oxs.risk.risk_margin" -> package it comes from.

    Returns
    -------
    names : set of str
        Module names.

    Examples
    --------
    >>> sorted(imported_modules("from oxs.risk import pre_trade\\nimport oxs.etl.gold",
    ...                         {"oxs.risk.pre_trade": "risk/pre_trade", "oxs.etl": "etl", "oxs.live": "live"}, {}))
    ['etl', 'risk/pre_trade']
    >>> imported_modules("from oxs import risk\\nrisk.risk_margin(1)", {"oxs.risk.pre_trade": "risk/pre_trade"},
    ...                  {"oxs.risk.risk_margin": "oxs.risk.pre_trade"})
    {'risk/pre_trade'}
    """
    tree, targets, local = ast.parse(source), set(), {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            targets |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            found = {alias.asname or alias.name: f"{node.module}.{alias.name}" for alias in node.names}
            local |= found
            targets |= set(found.values())
    # "from oxs import risk" then risk.risk_margin: the name comes from the package oxs.risk passes it on from
    targets |= {f"{local[node.value.id]}.{node.attr}" for node in ast.walk(tree) if isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name) and node.value.id in local}
    targets = {exports.get(t, t) for t in targets}
    return {name for package, name in packages.items() for t in targets if t == package or t.startswith(package + ".")}


def module_uses(root, modules):
    """
    Number of files of each module that import each other module.

    Parameters
    ----------
    root : Path
        Repository root.
    modules : list of tuple
        MODULES of build.py: folder, name and part of the repository.

    Returns
    -------
    uses : dict
        Used module -> Counter of the using module -> number of files.
    """
    code = [(folder, name) for folder, name, part in modules if part in ("src", "strategy")]
    packages = {folder.removeprefix("src/").replace("/", "."): name for folder, name in code}
    exports = {}
    for parent in {package.rpartition(".")[0] for package in packages} - {"", "oxs"}:
        for node in ast.walk(ast.parse((root / "src" / parent.replace(".", "/") / "__init__.py").read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                exports |= {f"{parent}.{alias.asname or alias.name}": node.module for alias in node.names}
    uses = {name: Counter() for _, name in code}
    for folder, name in code:
        for file in sorted((root / folder).rglob("*.py")):
            for used in imported_modules(file.read_text(encoding="utf-8"), packages, exports) - {name}:
                uses[used][name] += 1
    return uses


def role_parts(role, requirements, to_key):
    """
    Requirements a role takes part in, split by what it does on them.

    Parameters
    ----------
    role : dict
        One item of role_groups.
    requirements : list of dict
        `requirements` of requirements.yaml.
    to_key : dict
        Role id of requirements.yaml -> key of its group.

    Returns
    -------
    parts : list of dict
        One per item of PARTS that has requirements: short, name, colour, focus and requirements.

    Examples
    --------
    >>> rows = [{"id": 1, "A": "QR", "R": ["QD"], "acceptor": "QR"}, {"id": 2, "A": "PM", "R": ["QR"], "acceptor": "PM"},
    ...         {"id": 3, "A": "PM", "R": ["QD"], "acceptor": "QR"}, {"id": 4, "A": "PM", "R": ["QD"], "acceptor": "PM"}]
    >>> parts = role_parts({"key": "Researcher", "colour": "#000000"}, rows, {"QR": "Researcher", "QD": "Developer", "PM": "PM"})
    >>> [(p["short"], [r["id"] for r in p["requirements"]]) for p in parts]
    [('负责', [1]), ('动手做', [2]), ('只验收', [3])]
    """
    found = [[] for _ in PARTS]
    for r in requirements:
        on_it = [to_key[r["A"]] == role["key"], role["key"] in [to_key[x] for x in r["R"]],
                 to_key[r["acceptor"]] == role["key"]]
        if any(on_it):
            found[on_it.index(True)].append(r)
    return [{"short": short, "name": note, "colour": role["colour"], "focus": [], "requirements": rows}
            for (short, note), rows in zip(PARTS, found, strict=True) if rows]


def horizon_parts(role, data, unfinished=False):
    """
    All requirements by horizon, for the Product Manager.

    Parameters
    ----------
    role : dict
        One item of role_groups.
    data : dict
        Registry.
    unfinished : bool
        True to leave out the implemented requirements.

    Returns
    -------
    parts : list of dict
        One per horizon, with the keys of role_parts.
    """
    parts = [{"short": key, "name": note, "colour": role["colour"], "focus": [],
              "requirements": [r for r in data["requirements"] if r["horizon"] == key
                               and not (unfinished and r["status"] == DONE)]} for key, note in data["horizons"].items()]
    return [p for p in parts if p["requirements"]]


# Subtitle: how many requirements the chart lists, per part
def summary(parts, lead="一共参与"):
    counts = "，".join(f"{p['short']} {len(p['requirements'])} 条" for p in parts)
    return f"{lead} {sum(len(p['requirements']) for p in parts)} 条需求：{counts}；每条只列一次"


# %%
# Drawing

def draw_groups(page, d, data, groups, top, draw_row):
    """
    The panels on the left (what the role does) and one row per requirement: code, name, status, then what `draw_row` adds.

    Parameters
    ----------
    page : build.Page
        Page to draw on.
    d : module
        build.py.
    data : dict
        Registry.
    groups : list of dict
        Output of role_parts.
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
        page.text(f"{len(g['requirements'])} 条需求", SIDE + 0.25, cy + 0.03, PANEL_W - 0.4, size=10, bold=True,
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


# Role, what the chart shows, what the role covers and the subtitle
def draw_title(page, d, role, what, subtitle):
    page.rect(SIDE, 0.34, 0.09, 0.42, role["colour"], zorder=3)
    page.text(f"{role['name']}：{what}", SIDE + 0.22, 0.3, page.w - 2 * SIDE, size=21, bold=True, color=d.DARK)
    page.text("职责范围：" + "；".join(role["focus"]), SIDE, 0.85, page.w - 2 * SIDE, size=12, max_lines=1)
    page.text(subtitle, SIDE, 1.13, page.w - 2 * SIDE, size=12, color=d.GRAY)


def new_page(d, groups, width, top):
    return d.Page(w=width, h=top + sum(group_height(d, g) + 0.12 for g in groups) + 0.75)


def draw_owner(d, data, role, parts, short, to_key):
    """
    owner.svg of one role: who is accountable, who does the work and who accepts each requirement it takes part in.

    Returns
    -------
    page : build.Page
        The drawn page.
    """
    widths = [("负责", "对结果负责", 1.7), ("动手做", "写代码或做研究", 3.0), ("验收", "确认结果可以用", 1.7)]
    top = 2.2
    page = new_page(d, parts, 2 * SIDE + PANEL_W + NAME_W + sum(w for *_, w in widths), top)
    draw_title(page, d, role, "每条需求和谁一起做", summary(parts))
    x = SIDE + PANEL_W
    page.text("需求和实现状态", x, 1.58, NAME_W, size=12, bold=True, color=d.DARK)
    page.text("本岗位做什么", SIDE + 0.25, 1.58, PANEL_W, size=12, bold=True, color=d.DARK)
    x += NAME_W
    for head, note, w in widths:
        page.text(head, x, 1.58, w, size=12, bold=True, color=d.DARK)
        page.text(note, x, 1.84, w, size=9.5, color=d.GRAY)
        x += w

    def row(r, x, y):
        cells = [[to_key[r["A"]]], list(dict.fromkeys(to_key[k] for k in r["R"])), [to_key[r["acceptor"]]]]
        for keys, (*_, w) in zip(cells, widths, strict=True):
            mine = role["key"] in keys
            page.text("、".join(short[k] for k in keys), x, y, w - 0.1, ROW_H, size=10, bold=mine, valign="middle",
                      color=role["colour"] if mine else d.TEXT, max_lines=1)
            x += w

    y = draw_groups(page, d, data, parts, top, row)
    page.text("彩色粗体是本岗位。Data Engineer、DevOps、AI / ML Engineer 都算 Developer。征求意见（C）和"
              "知会（I）的岗位见 requirements.yaml。由 make role-diagram 生成，改负责人时改 requirements.yaml 的 A、R、acceptor。",
              SIDE, y + 0.02, page.w - 2 * SIDE, size=9.5, color=d.GRAY)
    return page


def draw_code(d, data, role, parts, what="每条需求在哪些代码模块里", head="本岗位做什么", lead="一共参与"):
    """
    code.svg of one role: requirement by code module, full circle = built, half = partly built, ring = still to be
    changed. The Product Manager's lists what is unfinished, by horizon.

    Returns
    -------
    page : build.Page
        The drawn page.
    """
    cell, top = 0.82, 3.1
    page = new_page(d, parts, 2 * SIDE + PANEL_W + NAME_W + cell * len(d.MODULES) + 0.1, top)
    found = {r["id"]: d.code_modules(r) for p in parts for r in p["requirements"]}
    x0 = SIDE + PANEL_W + NAME_W

    def mark(x, y, status):
        radius = 0.085
        full = status == "implemented"
        page.ax.add_patch(Circle((x, y), radius, facecolor=d.TEAL if full else d.WHITE, edgecolor=d.TEAL, linewidth=1.3,
                                 zorder=4))
        if status == "partial":
            page.ax.add_patch(Wedge((x, y), radius, 90, 270, facecolor=d.TEAL, edgecolor="none", zorder=5))

    # Title and key
    draw_title(page, d, role, what, summary(parts, lead))
    x = SIDE + 0.1
    for status, label in [("implemented", "已实现"), ("partial", "部分实现"),
                          ("planned", "还没做：计划、提议、待确认的需求以后要改这里")]:
        mark(x, 1.65, status)
        page.text(label, x + 0.18, 1.53, 6, size=10.5)
        x += 0.18 + d._width(label, 10.5, False) + 0.35

    # Column heads: part of the repository, module and number of requirements in it
    x = x0
    for part, colour in [("src", d.DARK), ("strategy", d.AMBER), ("infra", d.BLUE), ("tests", d.GRAY)]:
        w = cell * sum(p == part for *_, p in d.MODULES)
        page.box(x + 0.02, 2.05, w - 0.04, 0.26, colour, radius=0.04)
        page.text(f"{part}/", x, 2.05, w, 0.26, size=10, bold=True, color=d.WHITE, align="center", valign="middle")
        x += w
    for i, (folder, name, part) in enumerate(d.MODULES):
        x = x0 + i * cell
        label = {"strategy": "策略包", "infra": "基础设施"}.get(name, name.replace("_", "_\n", 1) if "/" not in name
                                                            else name.replace("/", "/\n"))
        page.text(label, x, 2.35, cell, 0.42, size=8.5, bold=True, color=d.DARK, align="center", valign="middle")
        page.text(f"{sum(folder in modules for modules in found.values())} 条", x, 2.79, cell, size=9, color=d.GRAY,
                  align="center")
    page.text(head, SIDE + 0.25, 2.73, PANEL_W, size=12, bold=True, color=d.DARK)
    page.text("需求和实现状态", SIDE + PANEL_W, 2.73, NAME_W, size=12, bold=True, color=d.DARK)

    def row(r, x, y):
        if not found[r["id"]]:
            page.text("无代码", x + 0.15, y, 3, ROW_H, size=9.5, color=d.GRAY, valign="middle")
        for i, (folder, *_) in enumerate(d.MODULES):
            if folder in found[r["id"]]:
                mark(x + (i + 0.5) * cell, y + ROW_H / 2, r["status"])

    y = draw_groups(page, d, data, parts, top, row)
    page.text("模块按 C2 container 分，不写到文件；每个文件由谁验收见各模块 README 的“谁验收哪个 component”表。"
              "由 make role-diagram 生成，改对应代码时改 requirements.yaml 的 evidence（code、tests）。",
              SIDE, y + 0.02, page.w - 2 * SIDE, size=9.5, color=d.GRAY)
    return page


def draw_priorities(d, data, role, parts, short, to_key):
    """
    owner.svg of the Product Manager: every requirement by horizon, its kind of work and its three roles.

    Returns
    -------
    page : build.Page
        The drawn page.
    """
    widths = [("工作类别", 1.7), ("负责", 1.8), ("动手做", 2.3), ("验收", 1.8)]
    top = 2.0
    page = new_page(d, parts, 2 * SIDE + PANEL_W + NAME_W + sum(w for _, w in widths), top)
    draw_title(page, d, role, "所有需求的优先级和负责岗位", summary(parts, "登记表里一共"))
    page.text("时段", SIDE + 0.25, 1.58, PANEL_W, size=12, bold=True, color=d.DARK)
    page.text("需求和实现状态", SIDE + PANEL_W, 1.58, NAME_W, size=12, bold=True, color=d.DARK)
    x = SIDE + PANEL_W + NAME_W
    for head, w in widths:
        page.text(head, x, 1.58, w, size=12, bold=True, color=d.DARK)
        x += w

    def row(r, x, y):
        cells = [data["categories"][r["category"]], short[to_key[r["A"]]],
                 "、".join(dict.fromkeys(short[to_key[k]] for k in r["R"])), short[to_key[r["acceptor"]]]]
        for i, (text, (_, w)) in enumerate(zip(cells, widths, strict=True)):
            page.text(text, x, y, w - 0.1, ROW_H, size=10, bold=i == 1, valign="middle", max_lines=1)
            x += w

    y = draw_groups(page, d, data, parts, top, row)
    page.text("Product Manager 维护整张需求登记表，自己不负责单条需求。由 make role-diagram 生成，改优先级时改 requirements.yaml 的 "
              "horizon、category。", SIDE, y + 0.02, page.w - 2 * SIDE, size=9.5, color=d.GRAY)
    return page


def draw_interfaces(d, role, uses, signs, groups):
    """
    code.svg of the Architect: which modules use each module, and the roles to tell before changing its interface.

    Parameters
    ----------
    d : module
        build.py.
    role : dict
        The Architect.
    uses : dict
        Output of module_uses.
    signs : dict
        Output of module_owners.
    groups : list of dict
        Output of role_groups.

    Returns
    -------
    page : build.Page
        The drawn page.
    """
    first, count, cell, tell, own, h, top = 2.2, 1.2, 0.95, 4.8, 3.8, 0.5, 2.6
    names = sorted(uses, key=lambda name: (-len(uses[name]), name))
    page = d.Page(w=2 * SIDE + first + count + cell * len(names) + own + tell, h=top + h * len(names) + 0.75)
    draw_title(page, d, role, "改一个模块的接口，会影响谁",
               f"被用得最多的是 {names[0]}（{len(uses[names[0]])} 个模块）；数字是有几个文件 import 它")
    xs = [SIDE + 0.15, SIDE + first, SIDE + first + count]
    x_own = xs[2] + cell * len(names) + 0.1
    page.text("改这个模块", xs[0], 2.1, first, size=12, bold=True, color=d.DARK)
    page.text("影响几个", xs[1], 2.1, count, size=12, bold=True, color=d.DARK)
    page.text("用到它的模块", xs[2], 1.65, 4, size=12, bold=True, color=d.DARK)
    page.text("谁验收这个模块", x_own, 2.1, own, size=12, bold=True, color=d.DARK)
    page.text("改接口前还要告诉谁", x_own + own, 2.1, tell, size=12, bold=True, color=d.DARK)
    for i, name in enumerate(names):
        page.text(name.replace("/", "/\n") if "/" in name else name.replace("_", "_\n", 1), xs[2] + i * cell, 2.05, cell, 0.45,
                  size=8.5, bold=True, color=d.DARK, align="center", valign="middle")

    def tags(keys, x, y):
        for g in groups:
            if g["key"] in keys:
                x += page.tag(x, y + 0.12, g["short"], g["colour"], size=9, h=0.25) + 0.07

    for n, name in enumerate(names):
        y = top + n * h
        page.rect(SIDE, y, page.w - 2 * SIDE, h, d.ROW if n % 2 == 0 else d.WHITE)
        page.text(name, xs[0], y, first, h, size=11, bold=True, valign="middle")
        page.text(f"{len(uses[name])} 个", xs[1], y, count, h, size=11, bold=True, color=role["colour"], valign="middle")
        for i, user in enumerate(names):
            if uses[name][user]:
                page.box(xs[2] + i * cell + 0.2, y + 0.09, cell - 0.4, h - 0.18, d.TEAL)
                page.text(str(uses[name][user]), xs[2] + i * cell, y, cell, h, size=10, bold=True, color=d.WHITE,
                          align="center", valign="middle")
            elif user == name:
                page.box(xs[2] + i * cell + 0.2, y + 0.09, cell - 0.4, h - 0.18, d.LINE)
        tags(signs[name], x_own, y)
        others = {key for user in uses[name] for key in signs[user]} - set(signs[name])
        if others:
            tags(others, x_own + own, y)
        else:
            page.text("不用" if uses[name] else "没有别的模块用它", x_own + own, y, tell, h, size=10, color=d.GRAY, valign="middle")
    page.text("“还要告诉谁”是用到它的模块的验收岗位，去掉已经验收这个模块的。只看 import，读写同一个文件的关系见 D4 图。灰格是模块自己。"
              "由 make role-diagram 从 src/、strategy/ 的代码和 workspace.dsl 生成。",
              SIDE, top + h * len(names) + 0.15, page.w - 2 * SIDE, size=9.5, color=d.GRAY)
    return page


def draw_cover(d, folder, roles, width):
    """
    Heading of a file that holds several roles: the folder and its sections in order.

    Parameters
    ----------
    d : module
        build.py.
    folder : str
        Folder name.
    roles : list of dict
        Items of role_groups in the file.
    width : float
        Width of the page in inches.

    Returns
    -------
    page : build.Page
        The drawn page.
    """
    page = d.Page(w=width, h=1.35)
    page.text(f"{folder}：{len(roles)} 个岗位，从上到下各一个 section", SIDE, 0.25, width - 2 * SIDE, size=24, bold=True, color=d.DARK)
    x = SIDE
    for n, role in enumerate(roles, 1):
        x += page.tag(x, 0.88, f"Section {n} · {role['name']}", role["colour"], size=12, h=0.34) + 0.15
    return page


def save_pages(pages, path):
    """
    Write the pages below each other into one SVG.

    Parameters
    ----------
    pages : list of build.Page
        Drawn pages, closed afterwards.
    path : Path
        SVG file.
    """
    if len(pages) == 1:
        pages[0].save_svg(path)
        return
    parts, top, width = [], 0.0, max(page.w for page in pages) * 72
    for page in pages:
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "page.svg"
            page.save_svg(file)
            text = file.read_text(encoding="utf-8")
        body = text[text.index(">", text.index("<svg")) + 1:text.rindex("</svg>")]
        body = re.sub(r"<metadata>.*?</metadata>", "", body, flags=re.S)
        w, h = page.w * 72, page.h * 72
        parts.append(f'<svg x="0" y="{top:g}" width="{w:g}" height="{h:g}" viewBox="0 0 {w:g} {h:g}">{body}</svg>')
        top += h
    path.write_text('<?xml version="1.0" encoding="utf-8" standalone="no"?>\n<svg xmlns="http://www.w3.org/2000/svg" '
                    f'xmlns:xlink="http://www.w3.org/1999/xlink" width="{width:g}pt" height="{top:g}pt" '
                    f'viewBox="0 0 {width:g} {top:g}" version="1.1">\n<rect width="100%" height="100%" fill="#FFFFFF"/>\n'
                    + "\n".join(parts) + "\n</svg>\n", encoding="utf-8")


# %%
# Command Line

def main(argv=None):
    """
    Write the two SVGs of every role folder.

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
    groups, to_key = role_groups(data, args.root)
    short = {g["key"]: g["short"] for g in groups}
    pages = {}
    for role in groups:
        if args.preview:
            d.Page.preview_dir = args.preview / role["folder"] / role["key"]
            d.Page.preview_dir.mkdir(parents=True, exist_ok=True)
        parts = role_parts(role, data["requirements"], to_key)
        if role["key"] == PRODUCT:
            owner = draw_priorities(d, data, role, horizon_parts(role, data), short, to_key)
            code = draw_code(d, data, role, horizon_parts(role, data, unfinished=True), "每个模块还有哪些需求没做完", "时段",
                             "没做完的一共")
        else:
            owner = draw_owner(d, data, role, parts, short, to_key)
            code = draw_interfaces(d, role, module_uses(args.root, d.MODULES), module_owners(args.root, owners), groups) \
                if role["key"] == ARCHITECT else draw_code(d, data, role, parts)
        pages.setdefault(role["folder"], []).append((role, owner, code))
    for folder, drawn in pages.items():
        roles = [role for role, *_ in drawn]
        for name, charts in [("owner.svg", [owner for _, owner, _ in drawn]), ("code.svg", [code for *_, code in drawn])]:
            cover = [draw_cover(d, folder, roles, max(page.w for page in charts))] if len(roles) > 1 else []
            save_pages(cover + charts, args.root / OUT_DIR / folder / name)
        print(f"wrote {OUT_DIR / folder}/{{owner,code}}.svg")
    return 0


if __name__ == "__main__":
    sys.exit(main())
