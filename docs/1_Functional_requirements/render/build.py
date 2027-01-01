"""
build.py - Write the functional-requirements diagrams and decks from docs/1_Functional_requirements/requirements.yaml.

requirements.yaml is the only source, so change the registry and rerun, do not edit the outputs:

    F1-Requirements/        the capabilities (pillars) on one map
    F2-Pillars/             one table per pillar: what each requirement does, how far it is, who does it, in which code
    docs/7_presentation/    functional-requirements_<date>.pdf and roadmap_<date>.pdf (saved by decks.py), only with --decks

The scripts of docs/5_CICD/render/ use the drawing helpers of this script. The script first validates the registry (unique IDs, one
accountable owner each, dependencies exist and have no cycle, every requirement is in a work package, evidence paths
exist and code paths belong to a module) and stops with a list of problems if any check fails. Run from the repository
root with `make functional-requirements` (the SVGs) or `make presentation` (also the decks), which keeps the matplotlib cache inside the repository:

    MPLCONFIGDIR=docs/1_Functional_requirements/render/.mplconfig uv run --no-project python \\
        docs/1_Functional_requirements/render/build.py <repo root> [--decks] [--preview <folder>]
"""

# %%
# Imports
import argparse
import re
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import yaml
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Circle, Ellipse, FancyArrowPatch, FancyBboxPatch, Rectangle
from matplotlib.textpath import TextToPath

# The dated file names are shared with the other decks
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "render/presentation"))

from decks import save_deck  # noqa: E402

# %%
# Constants

# Inputs and outputs, relative to the repository root
FR_DIR = Path("docs/1_Functional_requirements")
REGISTRY = FR_DIR / "requirements.yaml"
CAPABILITY_SVG = FR_DIR / "F1-Requirements/F1-overview.svg"
# One file per capability, named by pillar_code
PILLAR_DIR = FR_DIR / "F2-Pillars"

# Code modules: folder, short name and part of the repository. src/ has one per C2 container; the first folder that
# holds a path is its module
MODULES = [("src/oxs/etl", "etl", "src"), ("src/oxs/research", "research", "src"),
           ("src/oxs/agent_hypothesis", "agent_hypothesis", "src"), ("src/oxs/strategy_loader", "strategy_loader", "src"),
           ("src/oxs/fund", "fund", "src"),
           ("src/oxs/simulation", "simulation", "src"), ("src/oxs/execution", "execution", "src"),
           ("src/oxs/risk/pre_trade", "risk/pre_trade", "src"), ("src/oxs/risk/post_trade", "risk/post_trade", "src"),
           ("src/oxs/live", "live", "src"), ("src/oxs/broker_interface", "broker_interface", "src"),
           ("src/oxs/runtime", "runtime", "src"), ("strategy", "strategy", "strategy"), ("infra", "infra", "infra"),
           ("tests/1_unit_test", "单元测试", "tests"), ("tests/2_integration_test", "集成测试", "tests"),
           ("tests/3_end_to_end_test", "端到端测试", "tests")]

# Slide size in inches (16:9) and the side margin
W, H, M = 13.333, 7.5, 0.6

# Colours by role; the status colours come from the registry
TEXT = "#1B2430"
DARK = "#0B3C49"
WHITE = "#FFFFFF"
TINT = "#EAF2F3"
ROW = "#F5F8F9"
LINE = "#D5DDE2"
TEAL = "#0F766E"
AMBER = "#D98E2B"
BLUE = "#3A6EA5"
GRAY = "#6B7B8C"
LIGHT_TEAL = "#9CC9CD"

# Fonts: one family that covers Chinese and Latin text; Hiragino Sans GB has the weights 300 (W3) and 600 (W6)
FONT_FAMILY = ["Hiragino Sans GB", "Hiragino Sans"]
FOOTER = "Oxford Street · 功能需求与产品路线图 · 2026-12"
LINE_SPACING = 1.35

# Punctuation that must not start a line
NO_LINE_START = set("，。、；：！？）》」』”’,.;:!?)%")

# A Latin word, number or path is kept on one line
WORD = re.compile(r"[A-Za-z0-9_./$:·+\-–<>]+|\s|.")

# Role names used in the staff text of the work packages, e.g. "1 Developer + 0.2 Risk" -> role code
STAFF_NAMES = {"Researcher": "QR", "Developer": "QD", "Data Engineer": "DE", "Portfolio Manager": "PM", "Risk": "RA",
               "Trader": "TR", "Product Manager": "PDM", "Architect": "ARC", "DevOps": "DEV", "AI / ML Engineer": "AIE",
               "Account Owner": "AO"}

# Bottom of the content area (the footer sits under it)
BOTTOM = 6.85

_TEXT_TO_PATH = TextToPath()

# Same SVG for the same registry: fixed ids (save_svg also leaves out the date)
matplotlib.rcParams["svg.hashsalt"] = "oxs"


# %%
# Text Layout

@lru_cache(maxsize=None)
def _font(size, bold=False):
    return FontProperties(family=FONT_FAMILY, size=size, weight=600 if bold else 300)


@lru_cache(maxsize=None)
def _char_width(char, size, bold):
    if char == " ":
        # A lone space measures as zero, so take it from between two letters
        return _char_width_pair("x x", size, bold) - _char_width_pair("xx", size, bold)
    return _char_width_pair(char, size, bold)


@lru_cache(maxsize=None)
def _char_width_pair(text, size, bold):
    width, _, _ = _TEXT_TO_PATH.get_text_width_height_descent(text, _font(size, bold), ismath=False)
    return width / 72


# Width of a text in inches, as the sum of its characters (close enough for wrapping)
def _width(text, size, bold):
    return sum(_char_width(c, size, bold) for c in text)


def wrap(text, width, size, bold=False):
    """
    Split a text into lines no wider than `width` inches.
    """
    lines = []
    for paragraph in str(text).split("\n"):
        line, line_w = "", 0.0
        tokens = []
        for token in WORD.findall(paragraph):
            # A word wider than the box (a long path) is broken between characters
            tokens.extend(token if len(token) > 14 and _width(token, size, bold) > width else [token])
        for token in tokens:
            if not line and token == " ":
                continue
            token_w = _width(token, size, bold)
            if line_w + token_w <= width or not line or token[0] in NO_LINE_START:
                line, line_w = line + token, line_w + token_w
            else:
                lines.append(line.rstrip())
                line = token.lstrip()
                line_w = _width(line, size, bold)
        lines.append(line.rstrip())
    return lines


def text_height(text, width, size, bold=False):
    return len(wrap(text, width, size, bold)) * size * LINE_SPACING / 72


# %%
# Drawing


class Page:
    """
    One page: an axes covering the figure, measured in inches from the top-left corner.
    """

    # Folder for PNG previews of every page; None writes only the PDF
    preview_dir = None

    def __init__(self, sink=None, title=None, part=None, w=W, h=H, dark=False, subtitle=None):
        self.sink = sink
        self.w, self.h = w, h
        self.fig = plt.figure(figsize=(w, h))
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, w)
        self.ax.set_ylim(h, 0)
        self.ax.axis("off")
        self.dark = dark
        self.fig.patch.set_facecolor(DARK if dark else WHITE)
        self.top = 0.4
        if part and not dark:
            self.text(part, M, 0.22, w - 2 * M, size=10, color=GRAY, bold=True)
        if title and not dark:
            used = self.text(title, M, 0.48, w - 2 * M, size=22, bold=True, color=DARK)
            self.top = 0.48 + used + 0.08
            if subtitle:
                self.top += self.text(subtitle, M, self.top, w - 2 * M, size=12, color=GRAY) + 0.05
            self.top += 0.12

    def text(self, text, x, y, w, h=None, size=12, color=TEXT, bold=False, align="left", valign="top",
             max_lines=None, zorder=5):
        """
        Draw wrapped text in a box and return the height it used in inches.
        """
        lines = wrap(text, w, size, bold)
        if max_lines and len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = lines[-1][:-1] + "…"
        step = size * LINE_SPACING / 72
        used = step * len(lines)
        top = y
        if h is not None and valign == "middle":
            top = y + (h - used) / 2
        elif h is not None and valign == "bottom":
            top = y + h - used
        tx = {"left": x, "center": x + w / 2, "right": x + w}[align]
        font = _font(size, bold)
        for i, line in enumerate(lines):
            self.ax.text(tx, top + step * (i + 0.5), line, fontproperties=font, color=color, ha=align,
                         va="center", parse_math=False, zorder=zorder)
        return used

    def bullets(self, items, x, y, w, size=12, color=TEXT, space=0.06, mark="•", mark_color=None):
        """
        Draw a bulleted list and return the height it used in inches.
        """
        indent = size / 72 * 1.3
        top = y
        for item in items:
            self.text(mark, x, top, indent, size=size, color=mark_color or color, bold=True)
            top += self.text(item, x + indent, top, w - indent, size=size, color=color) + space
        return top - y

    def box(self, x, y, w, h, fill=TINT, radius=0.08, edge="none", lw=1.0, zorder=2):
        r = min(radius, w / 2, h / 2)
        self.ax.add_patch(FancyBboxPatch((x + r, y + r), w - 2 * r, h - 2 * r, boxstyle=f"round,pad={r}",
                                         facecolor=fill, edgecolor=edge, linewidth=lw, zorder=zorder))

    def rect(self, x, y, w, h, fill, edge="none", lw=0.6, zorder=1, alpha=1.0):
        self.ax.add_patch(Rectangle((x, y), w, h, facecolor=fill, edgecolor=edge, linewidth=lw, zorder=zorder,
                                    alpha=alpha))

    def tag(self, x, y, label, fill, size=10, color=WHITE, h=0.26, w=None):
        """
        Draw a small rounded label and return its width.
        """
        w = w or _width(label, size, True) + 0.22
        self.box(x, y, w, h, fill, radius=0.05, zorder=4)
        self.text(label, x, y, w, h, size=size, bold=True, color=color, align="center", valign="middle")
        return w

    def card(self, x, y, w, h, head, fill=TINT, head_color=DARK, head_size=13):
        """
        Draw a card with a bold heading and return the y where its body starts.
        """
        self.box(x, y, w, h, fill)
        used = self.text(head, x + 0.18, y + 0.14, w - 0.36, size=head_size, bold=True, color=head_color)
        return y + 0.14 + used + 0.06

    def arrow(self, x1, y1, x2, y2, color=GRAY, lw=1.3, rad=0.0):
        self.ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=11, color=color,
                                          linewidth=lw, connectionstyle=f"arc3,rad={rad}", zorder=3,
                                          shrinkA=0, shrinkB=0))

    def save(self, number=None):
        """
        Add the footer and page number, then write the page into the PDF.
        """
        if not self.dark:
            self.text(FOOTER, M, 7.05, 6, size=9, color=GRAY)
            if number:
                self.text(str(number), self.w - M - 0.6, 7.05, 0.6, size=9, color=GRAY, align="right")
        self.sink.savefig(self.fig, facecolor=self.fig.get_facecolor())
        if Page.preview_dir:
            page = self.sink.get_pagecount()
            self.fig.savefig(Page.preview_dir / f"page-{page:03d}.png", dpi=70, facecolor=self.fig.get_facecolor())
        plt.close(self.fig)

    def save_svg(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.fig.savefig(path, format="svg", facecolor=WHITE, metadata={"Date": None})
        if Page.preview_dir:
            self.fig.savefig(Page.preview_dir / f"{Path(path).stem}.png", dpi=50, facecolor=WHITE)
        plt.close(self.fig)


# %%
# Tables

class Col:
    """
    One table column: a header, a width in inches and how to fill a cell from a row.

    kind is "text" (wrapped text), "status" (status badge), "deploy" (deployment label) or "raci" (one letter).
    """

    def __init__(self, head, w, get, kind="text", size=None, bold=False, color=TEXT):
        self.head, self.w, self.get, self.kind = head, w, get, kind
        self.size, self.bold, self.color = size, bold, color


def _row_height(cols, row, size, pad):
    heights = [0.3]
    for col in cols:
        if col.kind == "text":
            heights.append(text_height(col.get(row), col.w - 2 * pad, col.size or size, col.bold))
    return max(heights) + 2 * pad


def paginate(cols, rows, top, size=10, pad=0.06, bottom=BOTTOM, head_h=0.34):
    """
    Split rows into pages so that each page's table ends above `bottom`.

    Returns
    -------
    pages : list of list of (row, height)
    """
    pages, page, y = [], [], top + head_h
    for row in rows:
        h = _row_height(cols, row, size, pad)
        if page and y + h > bottom:
            pages.append(page)
            page, y = [], top + head_h
        page.append((row, h))
        y += h
    if page:
        pages.append(page)
    # Move rows onto a last page that would hold only one or two rows
    while len(pages) > 1 and len(pages[-1]) < 3 and len(pages[-2]) > len(pages[-1]) + 1:
        pages[-1].insert(0, pages[-2].pop())
    return pages


def draw_table(p, cols, page, top, x0=M, size=10, pad=0.06, head_h=0.34, ctx=None):
    """
    Draw one page of a table; `page` comes from paginate. Returns the y under the last row.
    """
    width = sum(c.w for c in cols)
    p.rect(x0, top, width, head_h, DARK)
    x = x0
    for col in cols:
        p.text(col.head, x + pad, top, col.w - 2 * pad, head_h, size=size, bold=True, color=WHITE, valign="middle")
        x += col.w
    y = top + head_h
    for i, (row, h) in enumerate(page):
        p.rect(x0, y, width, h, ROW if i % 2 else WHITE)
        p.ax.plot([x0, x0 + width], [y + h, y + h], color=LINE, linewidth=0.6, zorder=2)
        x = x0
        for col in cols:
            value = col.get(row)
            if col.kind == "text":
                p.text(value, x + pad, y + pad, col.w - 2 * pad, size=col.size or size, bold=col.bold,
                       color=col.color)
            elif col.kind == "status":
                st = ctx["statuses"][value]
                p.tag(x + pad, y + pad, st["label"], st["color"], size=size - 0.5, color=st["text"],
                      w=col.w - 2 * pad)
            elif col.kind == "deploy":
                p.text(ctx["deploy"][value]["label"], x + pad, y + pad, col.w - 2 * pad, size=size - 0.5,
                       color=TEAL if value.startswith("prod") else GRAY, bold=value.startswith("prod"))
            elif col.kind == "raci" and value:
                fill = {"A": DARK, "R": TEAL, "C": LIGHT_TEAL, "I": LINE}[value]
                p.tag(x + col.w / 2 - 0.15, y + h / 2 - 0.13, value, fill, size=size - 0.5,
                      color=WHITE if value in "AR" else TEXT, w=0.3)
            x += col.w
        y += h
    return y


def table_pages(pdf, n, title, part, cols, rows, size=10, subtitle=None, ctx=None, note=None):
    """
    Draw a table over as many pages as it needs and return the next page number.
    """
    probe = Page(None, title + "（9/9）", part, subtitle=subtitle)
    top = probe.top
    plt.close(probe.fig)
    bottom = BOTTOM - (0.35 if note else 0)
    pages = paginate(cols, rows, top, size, bottom=bottom)
    for i, page in enumerate(pages):
        t = title if len(pages) == 1 else f"{title}（{i + 1}/{len(pages)}）"
        p = Page(pdf, t, part, subtitle=subtitle)
        draw_table(p, cols, page, top, size=size, ctx=ctx)
        if note:
            p.text(note, M, BOTTOM - 0.28, W - 2 * M, size=9.5, color=GRAY)
        p.save(n)
        n += 1
    return n


# %%
# Registry

def load(root):
    with open(Path(root) / REGISTRY, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    data["by_id"] = {r["id"]: r for r in data["requirements"]}
    data["role"] = {r["id"]: r for r in data["roles"]}
    data["cap"] = {c["id"]: c for c in data["capabilities"]}
    data["wp_of"] = defaultdict(list)
    for wp in data["work_packages"]:
        for fr in wp["frs"]:
            data["wp_of"][fr].append(wp["id"])
    data["dependents"] = defaultdict(list)
    for r in data["requirements"]:
        for dep in r["depends"]:
            data["dependents"][dep].append(r["id"])
    return data


def validate(data, root):
    """
    Check the registry and return a list of problems (empty when it is consistent).
    """
    problems = []
    ids = [r["id"] for r in data["requirements"]]
    for fr_id, count in Counter(ids).items():
        if count > 1:
            problems.append(f"{fr_id}: 编号重复 {count} 次")
    roles, caps = set(data["role"]), set(data["cap"])
    for r in data["requirements"]:
        rid = r["id"]
        if r["cap"] not in caps or not rid.startswith(f"FR-{r['cap']}-"):
            problems.append(f"{rid}: 编号和能力 {r['cap']} 不一致")
        for key, allowed in (("part", "parts"), ("stage", "stages")):
            # Every capability has stages, only some have parts
            choices = data["cap"].get(r["cap"], {}).get(allowed)
            if r.get(key) not in (choices or [None]):
                problems.append(f"{rid}: {key} 是 {r.get(key)!r}，要取能力 {r['cap']} 的 {allowed}：{choices or '不写'}")
        if not isinstance(r["A"], str) or r["A"] not in roles:
            problems.append(f"{rid}: A 必须是一个已登记的岗位，现在是 {r['A']!r}")
        for key in ("R", "C", "I"):
            for role in r[key]:
                if role not in roles:
                    problems.append(f"{rid}: {key} 里的 {role} 不是已登记的岗位")
        if r["A"] in r["C"] + r["I"]:
            problems.append(f"{rid}: {r['A']} 同时是 A 和 C/I")
        if r["acceptor"] not in roles or r["user"] not in roles:
            problems.append(f"{rid}: acceptor 或 user 不是已登记的岗位")
        for key, table in (("status", "statuses"), ("deploy", "deploy"), ("horizon", "horizons"),
                           ("category", "categories")):
            if r[key] not in data[table]:
                problems.append(f"{rid}: {key} {r[key]!r} 不在 {table} 里")
        if r.get("size", "S") not in ("S", "M", "L"):
            problems.append(f"{rid}: size {r['size']!r} 要写 S、M 或 L，没定就不写")
        if not r["behaviour"].startswith("系统应"):
            problems.append(f"{rid}: behaviour 要以「系统应」开头")
        if r["status"] in ("planned", "proposed", "confirm") and not r["acceptance"]:
            problems.append(f"{rid}: 计划、提议和待确认的需求必须有验收标准")
        if not r["actions"]:
            problems.append(f"{rid}: 没有下一步")
        for dep in r["depends"]:
            if dep not in data["by_id"]:
                problems.append(f"{rid}: 依赖的 {dep} 不存在")
        for key in ("docs", "code", "tests"):
            for path in r["evidence"].get(key) or []:
                if not (Path(root) / path).exists():
                    problems.append(f"{rid}: 证据路径不存在 {path}")
                elif key != "docs" and not module_of(path):
                    problems.append(f"{rid}: {path} 不属于任何代码模块（build.py 的 MODULES）")
        if not data["wp_of"].get(rid):
            problems.append(f"{rid}: 没有放进任何工作包")
    for wp in data["work_packages"]:
        if wp["owner"] not in roles:
            problems.append(f"{wp['id']}: owner {wp['owner']} 不是已登记的岗位")
        for fr in wp["frs"]:
            if fr not in data["by_id"]:
                problems.append(f"{wp['id']}: 需求 {fr} 不存在")
    for view in data["dependency_views"]:
        for fr in view["ids"]:
            if fr not in data["by_id"]:
                problems.append(f"依赖图「{view['name']}」: 需求 {fr} 不存在")
    for uc in data["use_cases"]:
        actors = set(uc["left"]) | set(uc["right"])
        for case in uc["cases"]:
            if case["id"] not in data["by_id"]:
                problems.append(f"用例图「{uc['name']}」: 需求 {case['id']} 不存在")
            for a in case["actors"]:
                if a not in actors:
                    problems.append(f"用例图「{uc['name']}」: {case['label']} 的参与者 {a} 不在 left/right 里")
    for c in data["candidates_checked"]:
        if c["id"] not in data["by_id"]:
            problems.append(f"候选「{c['name']}」: 需求 {c['id']} 不存在")
    # Cycles in depends
    state = {}

    def visit(node, path):
        state[node] = 1
        for dep in data["by_id"][node]["depends"]:
            if dep not in data["by_id"]:
                continue
            if state.get(dep) == 1:
                problems.append("依赖有环：" + " → ".join(path + [dep]))
            elif not state.get(dep):
                visit(dep, path + [dep])
        state[node] = 2

    for fr in ids:
        if not state.get(fr):
            visit(fr, [fr])
    return problems


def module_of(path):
    """
    Folder of the code module that holds a path, None outside src/, strategy/, infra/ and tests/.

    Examples
    --------
    >>> module_of("src/oxs/risk/pre_trade/margin_limits.py"), module_of("tests/1_unit_test/etl/test_gold.py")
    ('src/oxs/risk/pre_trade', 'tests/1_unit_test')
    >>> module_of("Makefile") is None
    True
    """
    return next((folder for folder, _, _ in MODULES if path.startswith(f"{folder}/")), None)


def code_modules(r):
    """
    Folders of the code modules of a requirement, from the code and test paths of its evidence, in the order of MODULES.
    """
    paths = (r["evidence"].get("code") or []) + (r["evidence"].get("tests") or [])
    found = {module_of(path) for path in paths}
    return [folder for folder, _, _ in MODULES if folder in found]


def code_text(r):
    """
    Code modules of a requirement as text, one line per part of the repository.
    """
    found = code_modules(r)
    lines = []
    for part in ("src", "strategy", "infra", "tests"):
        names = [name for folder, name, p in MODULES if p == part and folder in found]
        if names:
            lines.append(f"{part}/" if names == [part] else f"{part}/ " + "、".join(names))
    return "\n".join(lines) or "无代码"


def short(r):
    return f"{r['id']} {r['name']}"


def role_name(data, code):
    return data["role"][code]["name"] if code in data["role"] else code


def deployed(r):
    return r["deploy"] in ("prod_paper", "prod", "prod_verify")


# %%
# Diagrams shared by the PDF and the SVGs

GROUP_ORDER = ["数据与研究", "策略与验证", "交易", "评估与平台"]


def pillar_code(data, cap):
    """
    Number and id of a capability, numbered in the order of the registry.

    Parameters
    ----------
    data : dict
        Registry.
    cap : dict
        One item of `capabilities`.

    Returns
    -------
    code : str
        E.g. "1-DATA".

    Examples
    --------
    >>> caps = [{"id": "DATA"}, {"id": "RES"}]
    >>> pillar_code({"capabilities": caps}, caps[1])
    '2-RES'
    """
    return f"{data['capabilities'].index(cap) + 1}-{cap['id']}"


def draw_capability_map(p, data, x0, y0, w, h):
    """
    One tile per capability in four groups, one coloured square per requirement.
    """
    gap = 0.22
    col_w = (w - 3 * gap) / 4
    st = data["statuses"]
    tile_gap = 0.16
    max_tiles = max(sum(c["group"] == g for c in data["capabilities"]) for g in GROUP_ORDER)
    tile_h = (h - 0.45 - (max_tiles - 1) * tile_gap) / max_tiles
    for gi, group in enumerate(GROUP_ORDER):
        x = x0 + gi * (col_w + gap)
        p.box(x, y0, col_w, 0.34, DARK, radius=0.05)
        p.text(group, x, y0, col_w, 0.34, size=12, bold=True, color=WHITE, align="center", valign="middle")
        y = y0 + 0.45
        for cap in [c for c in data["capabilities"] if c["group"] == group]:
            frs = [r for r in data["requirements"] if r["cap"] == cap["id"]]
            p.box(x, y, col_w, tile_h, TINT)
            p.text(f"{pillar_code(data, cap)}：{cap['name']}", x + 0.14, y + 0.1, col_w - 0.28, size=13, bold=True, color=DARK)
            p.text(cap["en"], x + 0.14, y + 0.38, col_w - 0.28, size=8.5, color=GRAY,
                   max_lines=1)
            sq = min(0.24, (col_w - 0.28) / len(frs) - 0.04)
            sy = y + 0.62
            # The summary only fits on tall tiles (the SVG); the deck shows it on the catalogue pages
            if tile_h >= 1.55:
                p.text(cap["summary"], x + 0.14, y + 0.62, col_w - 0.28, size=9, color=TEXT, max_lines=2)
                sy = y + tile_h - sq - 0.32
            for i, r in enumerate(frs):
                sx = x + 0.14 + i * (sq + 0.04)
                p.box(sx, sy, sq, sq, st[r["status"]]["color"], radius=0.03, zorder=4)
                if deployed(r):
                    p.ax.add_patch(Circle((sx + sq / 2, sy + sq / 2), 0.045, facecolor=WHITE, edgecolor="none",
                                          zorder=5))
            n_impl = sum(r["status"] == "implemented" for r in frs)
            p.text(f"{len(frs)} 条需求 · {n_impl} 条已实现 · {sum(deployed(r) for r in frs)} 条已部署",
                   x + 0.14, sy + sq + 0.05, col_w - 0.28, size=8.5, color=GRAY, max_lines=1)
            y += tile_h + tile_gap


def draw_legend(p, data, x, y, size=10, deploy_dot=True):
    for st in data["statuses"].values():
        p.box(x, y + 0.03, 0.2, 0.2, st["color"], radius=0.03, zorder=4)
        label = f"{st['label']} {st['en']}"
        p.text(label, x + 0.28, y, 3, size=size, color=TEXT)
        x += 0.28 + _width(label, size, False) + 0.35
    if deploy_dot:
        p.box(x, y + 0.03, 0.2, 0.2, GRAY, radius=0.03, zorder=4)
        p.ax.add_patch(Circle((x + 0.1, y + 0.13), 0.045, facecolor=WHITE, edgecolor="none", zorder=5))
        p.text("白点：已部署（含待验证）", x + 0.28, y, 2.5, size=size, color=TEXT)


def draw_heatmap(p, data, x0, y0):
    """
    Capability × implementation status and capability × deployment status, as two count grids.
    """
    st_keys = list(data["statuses"])
    dp_keys = list(data["deploy"])
    label_w, cw, rh, gap = 2.25, 0.8, 0.36, 0.35
    counts = {c["id"]: Counter(r["status"] for r in data["requirements"] if r["cap"] == c["id"])
              for c in data["capabilities"]}
    dcounts = {c["id"]: Counter(r["deploy"] for r in data["requirements"] if r["cap"] == c["id"])
               for c in data["capabilities"]}
    vmax = max(max(c.values()) for c in counts.values())
    dmax = max(max(c.values()) for c in dcounts.values())
    head_h = 0.62
    x_st = x0 + label_w
    x_dp = x_st + len(st_keys) * cw + gap
    p.text("实现状态", x_st, y0 - 0.32, len(st_keys) * cw, size=11, bold=True, color=DARK, align="center")
    p.text("部署状态", x_dp, y0 - 0.32, len(dp_keys) * cw, size=11, bold=True, color=DARK, align="center")
    for i, k in enumerate(st_keys):
        p.text(data["statuses"][k]["label"], x_st + i * cw, y0, cw, head_h, size=9.5, bold=True,
               color=TEXT, align="center", valign="middle")
    for i, k in enumerate(dp_keys):
        p.text(data["deploy"][k]["label"], x_dp + i * cw + 0.03, y0, cw - 0.06, head_h, size=9, bold=True,
               color=TEXT, align="center", valign="middle")
    y = y0 + head_h
    for c in data["capabilities"]:
        p.text(c["name"], x0, y, label_w - 0.1, rh, size=10.5, bold=True, color=TEXT, valign="middle")
        for i, k in enumerate(st_keys):
            v = counts[c["id"]][k]
            if v:
                p.rect(x_st + i * cw + 0.02, y + 0.02, cw - 0.04, rh - 0.04, data["statuses"][k]["color"], zorder=2,
                       alpha=0.25 + 0.75 * v / vmax)
                p.text(str(v), x_st + i * cw, y, cw, rh, size=11, bold=True,
                       color=TEXT if v / vmax < 0.5 or k == "partial" else WHITE, align="center", valign="middle")
            else:
                p.rect(x_st + i * cw + 0.02, y + 0.02, cw - 0.04, rh - 0.04, ROW, zorder=2)
        for i, k in enumerate(dp_keys):
            v = dcounts[c["id"]][k]
            if v:
                p.rect(x_dp + i * cw + 0.02, y + 0.02, cw - 0.04, rh - 0.04, DARK, zorder=2,
                       alpha=0.15 + 0.85 * v / dmax)
                p.text(str(v), x_dp + i * cw, y, cw, rh, size=11, bold=True,
                       color=TEXT if v / dmax < 0.5 else WHITE, align="center", valign="middle")
            else:
                p.rect(x_dp + i * cw + 0.02, y + 0.02, cw - 0.04, rh - 0.04, ROW, zorder=2)
        y += rh
    tot = Counter(r["status"] for r in data["requirements"])
    dtot = Counter(r["deploy"] for r in data["requirements"])
    p.ax.plot([x0, x_dp + len(dp_keys) * cw], [y + 0.03, y + 0.03], color=GRAY, linewidth=0.8)
    p.text("合计", x0, y + 0.05, label_w, rh, size=10.5, bold=True, color=DARK, valign="middle")
    for i, k in enumerate(st_keys):
        p.text(str(tot[k]), x_st + i * cw, y + 0.05, cw, rh, size=11, bold=True, color=DARK, align="center",
               valign="middle")
    for i, k in enumerate(dp_keys):
        p.text(str(dtot[k]), x_dp + i * cw, y + 0.05, cw, rh, size=11, bold=True, color=DARK, align="center",
               valign="middle")
    return y + rh + 0.05


def raci_letter(r, code):
    return "A" if r["A"] == code else "R" if code in r["R"] else "C" if code in r["C"] else \
        "I" if code in r["I"] else ""


def raci_cols(data, name_w, extra):
    cols = [Col("需求", name_w, short, size=9.5)]
    for code in [r["id"] for r in data["roles"]]:
        cols.append(Col(code, 0.5, lambda r, code=code: raci_letter(r, code), kind="raci"))
    return cols + extra


def layers_of(data, ids):
    """
    Column of each requirement in a dependency view: the longest chain of in-view dependencies before it.
    """
    in_view = set(ids)
    layer = {}

    def depth(fr):
        if fr not in layer:
            deps = [x for x in data["by_id"][fr]["depends"] if x in in_view]
            layer[fr] = 1 + max((depth(x) for x in deps), default=-1)
        return layer[fr]

    for fr in ids:
        depth(fr)
    return layer


def draw_dependency_view(p, data, view, x0, y0, w, h):
    ids = view["ids"]
    layer = layers_of(data, ids)
    n_layers = max(layer.values()) + 1
    cols = defaultdict(list)
    for fr in ids:
        cols[layer[fr]].append(fr)
    col_w = w / n_layers
    bw = min(2.35, col_w - 0.45)
    max_rows = max(len(v) for v in cols.values())
    bh = min(0.78, (h - (max_rows - 1) * 0.18) / max_rows)
    pos = {}
    for li in range(n_layers):
        frs = cols[li]
        total = len(frs) * bh + (len(frs) - 1) * 0.18
        y = y0 + (h - total) / 2
        for fr in frs:
            pos[fr] = (x0 + li * col_w + (col_w - bw) / 2, y)
            y += bh + 0.18
    for fr in ids:
        for dep in data["by_id"][fr]["depends"]:
            if dep in pos:
                x1, y1 = pos[dep]
                x2, y2 = pos[fr]
                p.arrow(x1 + bw, y1 + bh / 2, x2, y2 + bh / 2, color=GRAY, lw=1.1)
    for fr, (x, y) in pos.items():
        r = data["by_id"][fr]
        st = data["statuses"][r["status"]]
        p.box(x, y, bw, bh, st["color"], radius=0.06, zorder=4)
        p.text(f"{r['id']} · {r['horizon']}", x + 0.1, y + 0.06, bw - 0.2, size=8.5, bold=True, color=st["text"],
               zorder=6)
        p.text(r["name"], x + 0.1, y + 0.27, bw - 0.2, size=9, color=st["text"], max_lines=2, zorder=6)


def draw_roadmap(p, data, x0, y0, w, h):
    """
    Work packages in three Now / Next / Later lanes.
    """
    gap = 0.25
    lane_w = (w - 2 * gap) / 3
    fills = {"Now": TEAL, "Next": BLUE, "Later": GRAY}
    for i, horizon in enumerate(data["horizons"]):
        x = x0 + i * (lane_w + gap)
        p.box(x, y0, lane_w, 0.62, fills[horizon], radius=0.06)
        p.text(horizon, x + 0.15, y0 + 0.05, lane_w - 0.3, size=14, bold=True, color=WHITE)
        p.text(data["horizons"][horizon].split("：", 1)[1], x + 0.15, y0 + 0.33, lane_w - 0.3, size=8.5,
               color=WHITE, max_lines=1)
        wps = [wp for wp in data["work_packages"] if wp["horizon"] == horizon]
        avail = h - 0.75
        ch = min(0.62, (avail - (len(wps) - 1) * 0.08) / max(len(wps), 1))
        y = y0 + 0.75
        for wp in wps:
            p.box(x, y, lane_w, ch, TINT, radius=0.05)
            p.rect(x, y, 0.06, ch, fills[horizon], zorder=3)
            # A lane with many packages has low cards: smaller text, closer to the top edge
            low = ch < 0.46
            p.text(f"{wp['id']}  {wp['name']}", x + 0.15, y + (0.02 if low else 0.04), lane_w - 0.85,
                   size=8.5 if low else 9.5, bold=True, color=DARK, max_lines=1)
            p.text(f"{len(wp['frs'])} 条需求 · {wp['staff']}", x + 0.15, y + (0.19 if low else 0.24), lane_w - 0.85,
                   size=7.5 if low else 8.5, color=GRAY, max_lines=2 if ch > 0.55 else 1)
            p.tag(x + lane_w - 0.62, y + 0.06, wp["owner"], DARK, size=9, w=0.52, h=0.24)
            y += ch + 0.08


def draw_use_case(p, data, uc, x0, y0, w, h):
    """
    UML use case diagram: actors on both sides, use cases as ellipses inside the system boundary.
    """
    st = data["statuses"]
    bx, bw = x0 + 2.1, w - 4.2
    p.box(bx, y0, bw, h, WHITE, radius=0.05, edge=DARK, lw=1.2, zorder=1)
    p.text(f"OXS · {uc['name']}", bx + 0.15, y0 + 0.08, bw - 0.3, size=11, bold=True, color=DARK)
    cases = uc["cases"]
    rows = (len(cases) + 1) // 2
    ew, eh = (bw - 0.9) / 2, min(0.78, (h - 0.6) / rows - 0.15)
    epos = {}
    for i, case in enumerate(cases):
        col, row = i % 2, i // 2
        cx = bx + 0.3 + col * (ew + 0.3) + ew / 2
        cy = y0 + 0.5 + row * ((h - 0.6) / rows) + eh / 2
        epos[case["label"]] = (cx, cy)
    actors = {}

    def place(names, x):
        step = h / (len(names) + 1)
        for i, name in enumerate(names):
            actors[name] = (x, y0 + step * (i + 1))

    place(uc["left"], x0 + 1.0)
    place(uc["right"], x0 + w - 1.0)
    for case in cases:
        cx, cy = epos[case["label"]]
        for a in case["actors"]:
            ax_, ay = actors[a]
            ex = cx - ew / 2 if ax_ < cx else cx + ew / 2
            p.ax.plot([ax_, ex], [ay, cy], color=LIGHT_TEAL, linewidth=1.0, zorder=1.5)
    for case in cases:
        r = data["by_id"][case["id"]]
        cx, cy = epos[case["label"]]
        s = st[r["status"]]
        p.ax.add_patch(Ellipse((cx, cy), ew, eh, facecolor=s["color"], edgecolor="none", zorder=3))
        p.text(case["label"], cx - ew / 2 + 0.3, cy - 0.21, ew - 0.6, size=10.5, bold=True, color=s["text"],
               align="center")
        p.text(f"{r['id']} · {data['deploy'][r['deploy']]['label']}", cx - ew / 2 + 0.3, cy + 0.02, ew - 0.6,
               size=8.5, color=s["text"], align="center")
    for name, (x, y) in actors.items():
        if name in data["role"]:
            p.ax.add_patch(Circle((x, y - 0.32), 0.1, facecolor=WHITE, edgecolor=DARK, linewidth=1.4, zorder=4))
            p.ax.plot([x, x], [y - 0.22, y + 0.02], color=DARK, linewidth=1.4, zorder=4)
            p.ax.plot([x - 0.16, x + 0.16], [y - 0.14, y - 0.14], color=DARK, linewidth=1.4, zorder=4)
            p.ax.plot([x, x - 0.13], [y + 0.02, y + 0.2], color=DARK, linewidth=1.4, zorder=4)
            p.ax.plot([x, x + 0.13], [y + 0.02, y + 0.2], color=DARK, linewidth=1.4, zorder=4)
            p.text(role_name(data, name), x - 0.95, y + 0.24, 1.9, size=9, bold=True, color=DARK, align="center",
                   max_lines=2)
        else:
            p.box(x - 0.8, y - 0.3, 1.6, 0.6, TINT, radius=0.05, edge=GRAY, lw=0.8, zorder=4)
            p.text("«system»", x - 0.8, y - 0.28, 1.6, size=7.5, color=GRAY, align="center")
            p.text(name, x - 0.8, y - 0.1, 1.6, size=9, bold=True, color=DARK, align="center", max_lines=2)


# %%
# Pages: opening and Part 1

def p_title(pdf, d):
    p = Page(pdf, dark=True)
    p.text(d["meta"]["title"], M, 2.0, W - 2 * M, 1.4, size=40, bold=True, color=WHITE, valign="bottom")
    p.text(d["meta"]["subtitle"], M, 3.6, W - 2 * M, size=18, color=LIGHT_TEAL)
    p.text(f"评估基于 commit {d['meta']['assessed_commit']}（分支 {d['meta']['assessed_branch']}，"
           f"{d['meta']['assessed_date']}）· 共 {len(d['requirements'])} 条功能需求、"
           f"{len(d['work_packages'])} 个工作包", M, 4.4, W - 2 * M, size=13, color=LIGHT_TEAL)
    p.text("读者：" + d["meta"]["audience"], M, 6.4, W - 2 * M, size=11, color=LIGHT_TEAL)
    p.save()


def p_guide(pdf, n, d):
    p = Page(pdf, "怎么读这份材料：颜色是实现状态，部署状态单独标出", "阅读说明")
    y = p.top
    p.text("实现状态（代码是否写好；以 commit 上的代码和测试为准）", M, y, 6.4, size=12, bold=True, color=DARK)
    y += 0.4
    meanings = {"implemented": "代码、测试都在，按文档的方式工作", "partial": "核心有了，文档或计划里写的部分还缺",
                "planned": "计划文件里已排好 PR，还没写代码", "proposed": "本文新提议，仓库里没有计划",
                "confirm": "需要管理层先决定，或证据不足"}
    for k, st in d["statuses"].items():
        p.tag(M, y, st["label"], st["color"], size=10, color=st["text"], w=1.1)
        p.text(f"{st['en']}：{meanings[k]}", M + 1.25, y + 0.01, 5.1, size=10.5)
        y += 0.38
    y2 = p.top
    x2 = 7.3
    p.text("部署状态（有没有在运行；没有登录 AWS 核实）", x2, y2, 5.5, size=12, bold=True, color=DARK)
    y2 += 0.4
    for k, dp in d["deploy"].items():
        p.text(dp["label"], x2, y2, 1.5, size=10.5, bold=True, color=TEAL if k.startswith("prod") else GRAY)
        p.text(dp["note"], x2 + 1.55, y2, 3.9, size=10.5)
        y2 += 0.34
    y = max(y, y2) + 0.25
    p.text("需求编号和岗位缩写", M, y, 7, size=12, bold=True, color=DARK)
    y += 0.38
    y += p.text("编号 FR-<能力>-<序号>，例如 FR-DATA-009；编号一旦给出不再改。每条需求只有一个 A（Accountable，负责结果），"
                "R 是做的人，C 是要征求意见的人，I 是要知会的人。", M, y, W - 2 * M, size=10.5) + 0.15
    cw = (W - 2 * M) / 5
    for i, r in enumerate(d["roles"]):
        x = M + (i % 5) * cw
        yy = y + (i // 5) * 0.6
        p.tag(x, yy, r["id"], DARK, size=10, w=0.55)
        p.text(f"{r['name']}\n{r['repo']}", x + 0.62, yy - 0.04, cw - 0.7, size=8.5, max_lines=2)
    p.save(n)


def p_method(pdf, n, d):
    p = Page(pdf, f"评估基于 commit {d['meta']['assessed_commit']}：先看代码和测试，再看文档", "阅读说明")
    p.bullets(d["meta"]["method"] + [d["meta"]["tests"]], M, p.top, 7.2, size=12, space=0.14)
    x2 = 8.2
    body = p.card(x2, p.top, W - M - x2, BOTTOM - p.top, "本文的假设")
    p.bullets(d["assumptions"], x2 + 0.18, body, W - M - x2 - 0.36, size=10, space=0.08)
    p.save(n)


def p_exec_summary(pdf, n, d):
    es = d["exec_summary"]
    p = Page(pdf, es["title"], "第 1 部分 · 管理层摘要")
    y0 = p.top
    lw = 5.5
    body = p.card(M, y0, lw, 2.6, "现在能做什么（已实现、已部署）")
    p.bullets(es["can_do"], M + 0.18, body, lw - 0.36, size=10, space=0.04)
    y1 = y0 + 2.75
    body = p.card(M, y1, lw, BOTTOM - y1, "主要限制", fill="#F7EFE3")
    p.bullets(es["limits"], M + 0.18, body, lw - 0.36, size=10, space=0.04)
    x2 = M + lw + 0.3
    w2 = W - M - x2
    p.text("最优先的 5 件事", x2, y0, w2, size=13, bold=True, color=DARK)
    y = y0 + 0.4
    for i, item in enumerate(es["top5"]):
        p.ax.add_patch(Circle((x2 + 0.17, y + 0.2), 0.17, facecolor=TEAL, edgecolor="none", zorder=4))
        p.text(str(i + 1), x2, y + 0.03, 0.34, 0.34, size=11, bold=True, color=WHITE, align="center",
               valign="middle")
        used = p.text(item["text"], x2 + 0.45, y + 0.05, w2 - 2.0, size=11, bold=True)
        used += p.text(" · ".join(item["ids"]), x2 + 0.45, y + 0.07 + used, w2 - 2.0, size=9, color=GRAY)
        p.tag(x2 + w2 - 1.45, y + 0.06, item["who"], DARK, size=9.5, w=1.4)
        y += max(used + 0.12, 0.5) + 0.04
    y += 0.08
    body = p.card(x2, y, w2, BOTTOM - y, "人员（管理建议）")
    p.bullets(es["staffing"], x2 + 0.18, body, w2 - 0.36, size=10, space=0.03)
    p.save(n)


# %%
# Part 2: existing functional requirements

def p_capability_map(pdf, n, d):
    p = Page(pdf, f"{len(d['capabilities'])} 个业务能力、{len(d['requirements'])} 条需求：交易链路基本已实现，研究和数据是空白最多的地方",
             "第 2 部分 · F1 业务能力地图")
    draw_capability_map(p, d, M, p.top, W - 2 * M, BOTTOM - p.top - 0.45)
    draw_legend(p, d, M, BOTTOM - 0.3, size=9.5)
    p.save(n)


def p_heatmap(pdf, n, d):
    p = Page(pdf, "能力热力图：实现状态和部署状态分开看，已实现不等于已部署", "第 2 部分 · F3 实现情况",
             subtitle="每格是该能力里处于这个状态的需求条数；颜色越深条数越多。左边看代码，右边看是否在 AWS 上运行。")
    draw_heatmap(p, d, M, p.top + 0.35)
    p.save(n)


def fr_catalogue_cols():
    return [Col("编号", 1.18, lambda r: r["id"], size=9, bold=True, color=DARK),
            Col("需求", 2.0, lambda r: f"{r['name']}\n{r['en']}", size=9.5),
            Col("预期行为", 4.1, lambda r: r["behaviour"], size=9.5),
            Col("实现", 0.95, lambda r: r["status"], kind="status"),
            Col("部署", 1.0, lambda r: r["deploy"], kind="deploy"),
            Col("现有限制", 2.9, lambda r: r["limits"], size=9.5)]


def p_catalogue(pdf, n, d):
    for cap in d["capabilities"]:
        frs = [r for r in d["requirements"] if r["cap"] == cap["id"]]
        n_impl = sum(r["status"] == "implemented" for r in frs)
        title = f"{cap['name']}：{len(frs)} 条需求，{n_impl} 条已实现，{sum(deployed(r) for r in frs)} 条已部署"
        n = table_pages(pdf, n, title, f"第 2 部分 · F2 功能需求 · {cap['en']}", fr_catalogue_cols(), frs,
                        size=9.5, subtitle=cap["summary"], ctx=d)
    return n


def p_use_cases(pdf, n, d):
    for uc in d["use_cases"]:
        p = Page(pdf, uc["title"], "第 2 部分 · F2 UML 用例图")
        draw_use_case(p, d, uc, M, p.top, W - 2 * M, BOTTOM - p.top - 0.4)
        draw_legend(p, d, M, BOTTOM - 0.28, size=9, deploy_dot=False)
        p.save(n)
        n += 1
    return n


# %%
# Part 3: gaps and ownership

def p_gap_overview(pdf, n, d):
    cat = Counter(r["category"] for r in d["requirements"])
    title = (f"缺口在哪里：{cat['improve']} 条是改进已有功能，{cat['complete'] + cat['planned']} 条是补完或完成计划，"
             f"{cat['new'] + cat['explore']} 条是新提议")
    p = Page(pdf, title, "第 3 部分 · F3 缺口与下一步",
             subtitle="每格是该能力里属于这一类工作的需求条数；右边是这些需求排在 Now / Next / Later 的条数。")
    cats = list(d["categories"])
    label_w, cw, rh = 2.4, 1.6, 0.36
    x0, y0 = M, p.top + 0.1
    for i, k in enumerate(cats):
        p.text(d["categories"][k], x0 + label_w + i * cw, y0, cw, 0.4, size=10.5, bold=True, align="center",
               valign="middle")
    xh = x0 + label_w + len(cats) * cw + 0.2
    p.text("Now / Next / Later", xh, y0, 2.6, 0.4, size=10.5, bold=True, align="center", valign="middle")
    y = y0 + 0.45
    counts = {c["id"]: Counter(r["category"] for r in d["requirements"] if r["cap"] == c["id"])
              for c in d["capabilities"]}
    vmax = max(max(v.values()) for v in counts.values())
    for c in d["capabilities"]:
        p.text(c["name"], x0, y, label_w, rh, size=10.5, bold=True, valign="middle")
        for i, k in enumerate(cats):
            v = counts[c["id"]][k]
            if v:
                p.rect(x0 + label_w + i * cw + 0.03, y + 0.02, cw - 0.06, rh - 0.04, BLUE, zorder=2,
                       alpha=0.2 + 0.8 * v / vmax)
                p.text(str(v), x0 + label_w + i * cw, y, cw, rh, size=11, bold=True,
                       color=WHITE if v / vmax >= 0.5 else TEXT, align="center", valign="middle")
            else:
                p.rect(x0 + label_w + i * cw + 0.03, y + 0.02, cw - 0.06, rh - 0.04, ROW, zorder=2)
        hz = Counter(r["horizon"] for r in d["requirements"] if r["cap"] == c["id"])
        p.text(f"{hz['Now']} / {hz['Next']} / {hz['Later']}", xh, y, 2.6, rh, size=11, align="center",
               valign="middle")
        y += rh
    tot = Counter(r["category"] for r in d["requirements"])
    htot = Counter(r["horizon"] for r in d["requirements"])
    p.ax.plot([x0, xh + 2.6], [y + 0.03, y + 0.03], color=GRAY, linewidth=0.8)
    p.text("合计", x0, y + 0.05, label_w, rh, size=10.5, bold=True, color=DARK, valign="middle")
    for i, k in enumerate(cats):
        p.text(str(tot[k]), x0 + label_w + i * cw, y + 0.05, cw, rh, size=11, bold=True, color=DARK,
               align="center", valign="middle")
    p.text(f"{htot['Now']} / {htot['Next']} / {htot['Later']}", xh, y + 0.05, 2.6, rh, size=11, bold=True,
           color=DARK, align="center", valign="middle")
    p.save(n)
    return n + 1


def gap_cols():
    return [Col("需求", 2.25, short, size=9.5, bold=True, color=DARK),
            Col("还缺什么", 2.5, lambda r: r["gap"], size=9.5),
            Col("为什么重要", 2.85, lambda r: r["why"], size=9.5),
            Col("下一步", 3.35, lambda r: "；".join(r["actions"]), size=9.5),
            Col("A", 0.55, lambda r: r["A"], size=10, bold=True, color=DARK),
            Col("时段", 0.63, lambda r: r["horizon"], size=9.5)]


def p_gaps(pdf, n, d):
    order = list(d["horizons"])
    for group in GROUP_ORDER:
        caps = [c["id"] for c in d["capabilities"] if c["group"] == group]
        frs = [r for r in d["requirements"] if r["cap"] in caps]
        frs.sort(key=lambda r: (order.index(r["horizon"]), r["id"]))
        n = table_pages(pdf, n, f"{group}：每条需求还缺什么、下一步是什么、由谁负责", "第 3 部分 · F3 缺口与下一步",
                        gap_cols(), frs, size=9.5, ctx=d,
                        subtitle="按 Now、Next、Later 排序；A 是唯一负责结果的岗位。交付物和验收标准见附录 B。")
    return n


def p_raci(pdf, n, d):
    cols = raci_cols(d, 3.0, [Col("业务验收", 0.75, lambda r: r["acceptor"], size=9.5, bold=True, color=TEAL),
                              Col("最低人员（单条需求）", 2.88,
                                  lambda r: "不需新增人员" if str(r["staffing"]) == "0" else r["staffing"], size=9)])
    note = ("A 负责结果（每条只有一个）· R 做 · C 征求意见 · I 知会 · 业务验收是确认结果可以用的岗位。"
            "最低人员只说明这一条需求要什么人，不能相加。")
    return table_pages(pdf, n, "RACI：业务负责、工程实现和业务验收分开",
                       "第 3 部分 · 谁负责（RACI）", cols, d["requirements"], size=9.5, ctx=d, note=note)


def p_owner_balance(pdf, n, d):
    p = Page(pdf, "负责人分布：Developer 是大多数需求的实现者，但不是大多数需求的负责人",
             "第 3 部分 · 谁负责（汇总）",
             subtitle="每个岗位作为 A、R、C 出现的需求条数。R 多说明工作量集中，A 多说明决策集中。")
    roles = [r["id"] for r in d["roles"]]
    cnts = [("A 负责", Counter(r["A"] for r in d["requirements"]), DARK),
            ("R 实现", Counter(x for r in d["requirements"] for x in r["R"]), TEAL),
            ("C 征求意见", Counter(x for r in d["requirements"] for x in r["C"]), LIGHT_TEAL)]
    vmax = max(max(c.values()) for _, c, _ in cnts)
    x0, y0 = M + 3.0, p.top + 0.45
    bar_w = 2.6
    for j, (label, _, _) in enumerate(cnts):
        p.text(label, x0 + j * (bar_w + 0.5), y0 - 0.4, bar_w, size=11, bold=True, color=DARK)
    for i, code in enumerate(roles):
        y = y0 + i * 0.42
        p.text(f"{code} · {role_name(d, code)}", M, y, 2.9, 0.4, size=10.5, bold=True, valign="middle", max_lines=1)
        for j, (_, cnt, color) in enumerate(cnts):
            v = cnt[code]
            bx = x0 + j * (bar_w + 0.5)
            p.rect(bx, y + 0.06, bar_w, 0.28, ROW, zorder=1)
            if v:
                p.rect(bx, y + 0.06, bar_w * v / vmax, 0.28, color, zorder=2)
            p.text(str(v), bx + bar_w * v / vmax + 0.06, y, 0.5, 0.4, size=10, bold=True, valign="middle")
    p.save(n)
    return n + 1


# %%
# Part 4: new functional requirements and the two case studies

def p_candidates(pdf, n, d):
    cols = [Col("候选能力", 2.7, lambda c: c["name"], size=10.5, bold=True, color=DARK),
            Col("仓库里已经有什么", 4.6, lambda c: c["exists"], size=10.5),
            Col("结论", 2.0, lambda c: c["result"], size=10.5, bold=True),
            Col("需求", 1.33, lambda c: c["id"], size=10, color=TEAL, bold=True),
            Col("实现", 1.5, lambda c: d["by_id"][c["id"]]["status"], kind="status")]
    new = sum(c["result"].startswith("新提议") for c in d["candidates_checked"])
    return table_pages(pdf, n, f"新功能先查是否已有：{len(d['candidates_checked'])} 个候选中 {new} 个是全新提议，其余是扩展、补完或已计划",
                       "第 4 部分 · 新功能需求", cols, d["candidates_checked"], size=10.5, ctx=d)


def p_new_frs(pdf, n, d):
    frs = [r for r in d["requirements"] if r["status"] == "proposed"]
    per = 2
    total = (len(frs) + per - 1) // per
    for i in range(0, len(frs), per):
        chunk = frs[i:i + per]
        p = Page(pdf, f"新提议的需求（{i // per + 1}/{total}）：" + "；".join(r["name"] for r in chunk),
                 "第 4 部分 · 新功能需求")
        cw = (W - 2 * M - 0.3) / 2
        for j, r in enumerate(chunk):
            x = M + j * (cw + 0.3)
            y = p.top
            p.box(x, y, cw, BOTTOM - y, TINT)
            p.tag(x + 0.15, y + 0.15, r["id"], d["statuses"]["proposed"]["color"], size=10)
            p.tag(x + cw - 1.75, y + 0.15, f"A {r['A']} · {r['horizon']}", DARK, size=10, w=1.6)
            yy = y + 0.52
            yy += p.text(f"{r['name']} · {r['en']}", x + 0.15, yy, cw - 0.3, size=14, bold=True, color=DARK) + 0.12
            for head, body in (("目标", r["objective"]), ("预期行为", r["behaviour"]), ("为什么", r["reason"]),
                               ("最低人员", f"{r['staffing']}；需要 {r['expertise']}"),
                               ("依赖", "、".join(r["depends"]) or "无")):
                p.text(head, x + 0.15, yy, 1.1, size=11, bold=True, color=TEAL)
                yy += max(p.text(body, x + 1.15, yy, cw - 1.3, size=11), 0.2) + 0.1
            p.text("验收标准", x + 0.15, yy, 1.1, size=11, bold=True, color=TEAL)
            p.bullets(r["acceptance"], x + 1.15, yy, cw - 1.3, size=11, space=0.05, mark="✓", mark_color=TEAL)
        p.save(n)
        n += 1
    return n


def deliverable_cards(p, d, ex, who_w):
    body = p.card(M, p.top, 5.6, BOTTOM - p.top, "交付物")
    yy = body
    for item in ex["deliverables"]:
        p.tag(M + 0.18, yy, item["who"], DARK, size=10.5, w=who_w, h=0.3)
        yy += max(p.text(item["what"], M + 0.3 + who_w, yy + 0.02, 5.6 - 0.5 - who_w, size=12.5), 0.3) + 0.2
    x2 = M + 5.9
    body = p.card(x2, p.top, W - M - x2, BOTTOM - p.top, "验收标准")
    p.bullets(ex["acceptance"], x2 + 0.18, body, W - M - x2 - 0.36, size=12.5, space=0.16, mark="✓",
              mark_color=TEAL)


def p_example_a(pdf, n, d):
    ex = d["examples"]["A"]
    r = d["by_id"][ex["id"]]
    p = Page(pdf, f"{ex['title']}：OXS 已有窄版本，扩展前先看证据", "第 4 部分 · 案例 A", subtitle=ex["question"])
    y = p.top
    y += p.text(ex["finding"], M, y, W - 2 * M, size=11) + 0.2
    cw = (W - 2 * M - 3 * 0.3) / 4
    fills = [d["statuses"]["implemented"]["color"], d["statuses"]["partial"]["color"],
             d["statuses"]["proposed"]["color"], GRAY]
    bottom = y
    for i, stage in enumerate(ex["stages"]):
        x = M + i * (cw + 0.3)
        p.box(x, y, cw, 0.62, fills[i], radius=0.06)
        p.text(f"{i + 1}. {stage['name']}", x + 0.15, y + 0.05, cw - 0.3, size=13, bold=True,
               color=TEXT if i == 1 else WHITE)
        p.text(stage["en"], x + 0.15, y + 0.35, cw - 0.3, size=9, color=TEXT if i == 1 else WHITE)
        if i < 3:
            p.arrow(x + cw + 0.03, y + 0.31, x + cw + 0.27, y + 0.31)
        yy = y + 0.75
        for head, key in (("现在", "now"), ("产出", "output"), ("谁决定", "decides")):
            p.text(head, x, yy, 0.7, size=9.5, bold=True, color=TEAL)
            yy += max(p.text(stage[key], x + 0.65, yy, cw - 0.65, size=9.5), 0.2) + 0.1
        bottom = max(bottom, yy)
    y = bottom + 0.15
    body = p.card(M, y, W - 2 * M, BOTTOM - y, "建议", fill="#F1ECF7")
    p.text(ex["recommendation"] + " " + ex["not_assumed"], M + 0.18, body, W - 2 * M - 0.36, size=12.5)
    p.save(n)
    n += 1

    p = Page(pdf, "案例 A：最少 1 Researcher + 1 Developer，研究判断和工程实现分开负责",
             "第 4 部分 · 案例 A",
             subtitle=f"{r['id']} 的 A 是 {role_name(d, r['A'])}；研究信号和交易决策之间隔着策略包、回测和上线评审。")
    cw = (W - 2 * M - 0.3) / 2
    for j, role in enumerate(("QR", "QD")):
        x = M + j * (cw + 0.3)
        body = p.card(x, p.top, cw, BOTTOM - p.top, f"{role} · {role_name(d, role)} 负责")
        p.bullets(ex[role], x + 0.18, body, cw - 0.36, size=12.5, space=0.16)
    p.save(n)
    n += 1

    p = Page(pdf, "案例 A：交付物和可测的验收标准", "第 4 部分 · 案例 A")
    deliverable_cards(p, d, ex, 0.55)
    p.save(n)
    return n + 1


def p_example_b(pdf, n, d):
    ex = d["examples"]["B"]
    p = Page(pdf, f"{ex['title']}：Researcher 负责数据决策，工程只评估接入", "第 4 部分 · 案例 B",
             subtitle=ex["question"])
    y = p.top
    y += p.text(ex["finding"], M, y, W - 2 * M, size=11) + 0.15
    cw = (W - 2 * M - 0.3) / 2
    body = p.card(M, y, cw, BOTTOM - y, "Researcher 要回答的问题")
    half = (len(ex["QR"]) + 1) // 2
    p.bullets(ex["QR"][:half], M + 0.18, body, cw / 2 - 0.25, size=12, space=0.12)
    p.bullets(ex["QR"][half:], M + cw / 2, body, cw / 2 - 0.2, size=12, space=0.12)
    x2 = M + cw + 0.3
    body = p.card(x2, y, cw, 1.9, "Developer 在研究需求定下来以后")
    p.bullets(ex["QD"], x2 + 0.18, body, cw - 0.36, size=12, space=0.1)
    y2 = y + 2.05
    body = p.card(x2, y2, cw, BOTTOM - y2, "建议", fill="#F1ECF7")
    p.text(ex["recommendation"], x2 + 0.18, body, cw - 0.36, size=12)
    p.save(n)
    n += 1

    known = {"IBKR 免费期货数据": ["期货", "6 个 CME 微型期货", "约 1 年", "日线、30 分钟", "是（OXS 自己的版本）", "待确认",
                                "IBKR 连续合约", "IBKR", "待确认", "$0", "低", "—"]}
    p = Page(pdf, "案例 B：数据集评估矩阵，每个候选一行，由 Researcher 填完后给出采购建议", "第 4 部分 · 案例 B",
             subtitle="第一行按仓库里的事实填写；其他行留给 Researcher 调研（「?」表示待填）。")
    widths = [1.75, 0.72, 1.2, 0.8, 0.95, 1.05, 0.8, 0.95, 0.7, 0.7, 0.6, 0.75, 0.66]
    rows = [[c["name"]] + known.get(c["name"], ["?"] * (len(ex["matrix_columns"]) - 1)) for c in ex["candidates"]]
    cols = [Col(h, w, lambda row, i=i: row[i], size=9, bold=(i == 0))
            for i, (h, w) in enumerate(zip(ex["matrix_columns"], widths))]
    y = draw_table(p, cols, paginate(cols, rows, p.top, 9)[0], p.top, size=9)
    y += 0.25
    p.text("候选来源", M, y, 2, size=11, bold=True, color=DARK)
    y += 0.32
    p.bullets([f"{c['name']}：{c['source']}；{c['note']}" for c in ex["candidates"]], M, y, W - 2 * M, size=10,
              space=0.03)
    p.save(n)
    n += 1

    p = Page(pdf, "案例 B：交付物和验收标准", "第 4 部分 · 案例 B")
    deliverable_cards(p, d, ex, 0.75)
    p.save(n)
    return n + 1


# %%
# Part 5: contribution opportunities by role

def staff_roles(wp):
    return {code for name, code in STAFF_NAMES.items() if name in wp["staff"]} | {wp["owner"]}


def p_roles(pdf, n, d):
    order = {"Now": 0, "Next": 1, "Later": 2}
    for role in d["roles"]:
        code = role["id"]
        if code == "AO":
            continue
        mine = sorted([r for r in d["requirements"] if r["A"] == code or code in r["R"]],
                      key=lambda r: order[r["horizon"]])
        # A role without requirements (Product Manager) keeps the registry itself
        if not mine:
            continue
        existing = [r for r in mine if r["status"] in ("implemented", "partial")]
        new = [r for r in mine if r["status"] not in ("implemented", "partial")]
        wps = [wp for wp in d["work_packages"] if code in staff_roles(wp)]
        now = [wp for wp in wps if wp["horizon"] == "Now"] or [wp for wp in wps if wp["horizon"] == "Next"][:3]
        collab = Counter()
        for r in mine:
            collab.update(x for x in [r["A"]] + r["R"] + r["C"] if x != code)
        # Deliverables of the requirements the role owns, then of those it works on; "无…" means none
        soon = [r for r in mine if r["horizon"] in ("Now", "Next")]
        delivers = [x for r in sorted(soon, key=lambda r: r["A"] != code) for x in r["deliverables"]
                    if not x.startswith("无")][:5]
        p = Page(pdf, role["headline"], f"第 5 部分 · 按岗位的贡献机会 · {code} {role['name']}",
                 subtitle=f"仓库验收岗位：{role['repo']}；关注：{role['focus']}")
        top = p.top
        cw = (W - 2 * M - 2 * 0.22) / 3
        ch = (BOTTOM - top - 0.2) / 2

        def lst(items, n_max=6):
            out = items[:n_max]
            if len(items) > n_max:
                out.append(f"另有 {len(items) - n_max} 条，见第 3 部分的 RACI")
            return out

        cards = [(f"改进已有功能（{len(existing)} 条）", lst([short(r) for r in existing]) or ["暂无"]),
                 (f"新功能和计划（{len(new)} 条）", lst([short(r) for r in new]) or ["暂无"]),
                 ("现在就能做", [f"{wp['id']} {wp['name']}（{wp['horizon']}）" for wp in now] or ["暂无排进的工作包"]),
                 ("需要的技能", role["skills"]),
                 ("交付物", delivers or ["见所参与需求的交付物（附录 B）"]),
                 ("合作者和评价方式",
                  ["常合作：" + "、".join(f"{c} {role_name(d, c)}" for c, _ in collab.most_common(4))]
                  + role["evaluation"])]
        for i, (head, items) in enumerate(cards):
            x = M + (i % 3) * (cw + 0.22)
            y = top + (i // 3) * (ch + 0.2)
            body = p.card(x, y, cw, ch, head, head_size=13)
            p.bullets(items, x + 0.18, body, cw - 0.36, size=10.5, space=0.06)
        p.save(n)
        n += 1
    return n


# %%
# Part 6: resource allocation and hiring

def p_team_models(pdf, n, d):
    p = Page(pdf, "人员有四种算法，不能把每条需求的最低人员相加", "第 6 部分 · 资源分配与招聘",
             subtitle="以下都是管理建议。仓库里没有现有人员和人数的信息，本文不判断哪个岗位已经有人。")
    cw = (W - 2 * M - 0.3) / 2
    ch = (BOTTOM - p.top - 0.25) / 2
    for i, m in enumerate(d["team_models"]):
        x = M + (i % 2) * (cw + 0.3)
        y = p.top + (i // 2) * (ch + 0.25)
        body = p.card(x, y, cw, ch, f"{i + 1}. {m['name']}", fill=TINT if i < 2 else "#E6EEF6")
        p.text(m["text"], x + 0.18, body + 0.05, cw - 0.4, size=13.5)
    p.save(n)
    return n + 1


def p_resource_matrix(pdf, n, d):
    cols = [Col("工作包", 3.2, lambda wp: f"{wp['id']} {wp['name']}", size=9.5, bold=True, color=DARK),
            Col("时段", 0.62, lambda wp: wp["horizon"], size=9.5)]
    for code in [r["id"] for r in d["roles"]]:
        cols.append(Col(code, 0.5, lambda wp, code=code: ("A" if wp["owner"] == code else
                                                           "R" if code in staff_roles(wp) else ""), kind="raci"))
    cols.append(Col("人员（这个工作包）", 2.81, lambda wp: wp["staff"], size=9.5))
    note = "A 是工作包的负责岗位，R 是工作包要用到的岗位。同一岗位在多个工作包里出现时由同一个人排队做，不是多个人。"
    return table_pages(pdf, n, "资源分配矩阵：每个工作包要哪些岗位", "第 6 部分 · 资源分配与招聘", cols,
                       d["work_packages"], size=9.5, ctx=d, note=note)


def p_hiring(pdf, n, d):
    cols = [Col("岗位", 2.4, lambda r: f"{r['id']} {r['name']}", size=10, bold=True, color=DARK),
            Col("顺序交付最少", 1.75, lambda r: str(r["staffing_min"]), size=10),
            Col("并行交付建议", 2.4, lambda r: str(r["staffing_parallel"]), size=10),
            Col("招聘优先级", 1.5, lambda r: r["hiring"], size=10, bold=True, color=TEAL),
            Col("理由", 4.08, lambda r: r["hiring_reason"], size=10)]
    return table_pages(pdf, n, "招聘优先级：先 Researcher，再 Developer；AI / ML Engineer 等证据",
                       "第 6 部分 · 资源分配与招聘", cols, d["roles"], size=10, ctx=d,
                       note="管理建议：人数是全职当量（0.3 = 约三成时间），优先级按关键路径和可替代性判断，不是对现有团队的评价。")


# %%
# Part 7: roadmap and dependencies

def p_roadmap(pdf, n, d, part="第 7 部分 · "):
    hz = Counter(r["horizon"] for r in d["requirements"])
    wz = Counter(wp["horizon"] for wp in d["work_packages"])
    p = Page(pdf, f"路线图：Now {wz['Now']} 个工作包解除阻塞，Next 做已有计划和研究基础，Later 留给真实资金和多策略",
             part + "产品路线图",
             subtitle=f"按需求条数：Now {hz['Now']}、Next {hz['Next']}、Later {hz['Later']}。右上角是负责岗位；不写交付日期。")
    draw_roadmap(p, d, M, p.top, W - 2 * M, BOTTOM - p.top)
    p.save(n)
    return n + 1


def p_priority(pdf, n, d):
    def unblocks(wp):
        inside = set(wp["frs"])
        return len({x for fr in wp["frs"] for x in d["dependents"].get(fr, []) if x not in inside})

    cols = [Col("工作包", 3.0, lambda wp: f"{wp['id']} {wp['name']}", size=10, bold=True, color=DARK),
            Col("时段", 0.65, lambda wp: wp["horizon"], size=10),
            Col("负责", 0.6, lambda wp: wp["owner"], size=10, bold=True),
            Col("后续需求", 0.9, lambda wp: str(unblocks(wp)), size=10, bold=True, color=TEAL),
            Col("为什么排在这里", 6.98, lambda wp: d["by_id"][wp["frs"][0]]["reason"], size=10)]
    note = ("排序依据：业务和研究价值、运营风险、依赖关系、工作量、数据是否可得、人员、成本。「后续需求」是依赖这个工作包里需求的其他需求条数，"
            "由 depends 算出；理由取工作包第一条需求的 reason。")
    return table_pages(pdf, n, "为什么这样排：先做解除阻塞最多、风险最大的事", "第 7 部分 · 产品路线图", cols,
                       d["work_packages"], size=10, ctx=d, note=note)


def p_dependencies(pdf, n, d, part="第 7 部分 · "):
    for view in d["dependency_views"]:
        p = Page(pdf, f"依赖图 · {view['name']}", part + "依赖关系",
                 subtitle="箭头从被依赖的需求指向依赖它的需求；颜色是实现状态，方框里写时段。")
        draw_dependency_view(p, d, view, M, p.top, W - 2 * M, BOTTOM - p.top - 0.4)
        draw_legend(p, d, M, BOTTOM - 0.28, size=9, deploy_dot=False)
        p.save(n)
        n += 1
    return n


def p_work_packages(pdf, n, d):
    cols = [Col("工作包", 2.6, lambda wp: f"{wp['id']} {wp['name']}", size=10, bold=True, color=DARK),
            Col("负责", 0.6, lambda wp: wp["owner"], size=10, bold=True),
            Col("需求", 3.6, lambda wp: "、".join(wp["frs"]), size=9.5, color=TEAL),
            Col("人员", 2.0, lambda wp: wp["staff"], size=10),
            Col("交付物", 3.33, lambda wp: wp["deliver"], size=10)]
    return table_pages(pdf, n, "可以直接开工的工作包：每个都有负责人、需求和交付物", "第 7 部分 · 工作包", cols,
                       d["work_packages"], size=10, ctx=d)


# %%
# Appendix

def p_traceability(pdf, n, d):
    def ev(r, key, n_max=2):
        paths = r["evidence"].get(key) or []
        if not paths:
            return "缺"
        shown = [Path(x).name if key != "docs" else "/".join(Path(x).parts[-2:]) for x in paths[:n_max]]
        return "\n".join(shown) + (f"\n等 {len(paths)} 个" if len(paths) > n_max else "")

    cols = [Col("编号", 1.0, lambda r: r["id"], size=8.5, bold=True, color=DARK),
            Col("实现", 0.9, lambda r: r["status"], kind="status"),
            Col("部署", 0.85, lambda r: r["deploy"], kind="deploy"),
            Col("代码", 1.9, lambda r: ev(r, "code"), size=8.5),
            Col("来源文档", 2.0, lambda r: ev(r, "docs"), size=8.5),
            Col("C4 component", 1.5, lambda r: r["evidence"].get("c4") or "缺", size=8.5),
            Col("数据架构", 1.25, lambda r: r["evidence"].get("data") or "缺", size=8.5),
            Col("测试", 1.6, lambda r: ev(r, "tests"), size=8.5),
            Col("A", 0.4, lambda r: r["A"], size=8.5, bold=True),
            Col("下一步", 0.73, lambda r: " ".join(d["wp_of"][r["id"]]), size=8.5, color=TEAL)]
    note = "「缺」表示仓库里没有这类证据（多为计划或提议的需求）。下一步是这条需求所在的工作包。"
    return table_pages(pdf, n, "附录 A · 追溯矩阵：每条需求的代码、文档、架构、测试和负责人", "附录", cols,
                       d["requirements"], size=8.5, ctx=d, note=note)


def p_deliver_accept(pdf, n, d):
    cols = [Col("需求", 2.3, short, size=9, bold=True, color=DARK),
            Col("交付物", 2.9, lambda r: "；".join(r["deliverables"]) or "—", size=9),
            Col("验收标准", 3.9, lambda r: "；".join(r["acceptance"]) or "—", size=9),
            Col("依赖", 1.35, lambda r: "、".join(r["depends"]) or "无", size=8.5, color=TEAL),
            Col("需要的专业", 1.68, lambda r: r["expertise"], size=9)]
    return table_pages(pdf, n, "附录 B · 交付物、验收标准、依赖和专业", "附录", cols, d["requirements"], size=9, ctx=d)


def p_discrepancies(pdf, n, d):
    cols = [Col("主题", 2.0, lambda x: x["topic"], size=10, bold=True, color=DARK),
            Col("文档写的", 3.9, lambda x: x["doc"], size=10),
            Col("实际情况", 4.3, lambda x: x["fact"], size=10),
            Col("处理", 1.93, lambda x: x["fix"], size=10, bold=True, color=TEAL)]
    return table_pages(pdf, n, f"附录 C · 文档和代码的 {len(d['discrepancies'])} 处不一致（本文没有修改）", "附录",
                       cols, d["discrepancies"], size=10, ctx=d)


def p_questions(pdf, n, d):
    p = Page(pdf, "附录 D · 需要管理层回答的问题", "附录")
    p.bullets(d["questions"], M, p.top, W - 2 * M, size=13, space=0.2, mark="?", mark_color=AMBER)
    p.save(n)
    return n + 1


# %%
# SVG diagrams

def save_table_svg(d, path, title, note, cols, parts):
    """
    Write one table per part, below each other, with every requirement on one row.

    Parameters
    ----------
    d : dict
        Registry (load).
    path : Path
        SVG file.
    title, note : str
        Heading and the grey line under it.
    cols : list of Col
        Columns.
    parts : list of tuple
        Heading of the part, None for no heading, and its requirements.
    """
    size, top, band = 10, 1.55, 0.45
    pages = [(head, paginate(cols, rows, 0, size, bottom=10 ** 6)[0]) for head, rows in parts]
    width = sum(c.w for c in cols) + 2 * M
    height = top + sum((band if head else 0) + 0.34 + sum(h for _, h in page) + 0.25 for head, page in pages) + 0.1
    p = Page(None, w=width, h=height)
    p.text(title, M, 0.25, width - 2 * M, size=20, bold=True, color=DARK)
    p.text(note, M, 0.72, width - 2 * M, size=11, color=GRAY)
    draw_legend(p, d, M, 1.08, size=10, deploy_dot=False)
    y = top
    for head, page in pages:
        if head:
            p.text(f"{head} · {len(page)} 条", M, y, width - 2 * M, band, size=14, bold=True, color=TEAL, valign="middle")
            y += band
        y = draw_table(p, cols, page, y, size=size, ctx=d) + 0.25
    p.save_svg(path)


def pillar_parts(cap, rows):
    """
    Requirements of a capability by part, each part in the order of its stages.

    Parameters
    ----------
    cap : dict
        One item of `capabilities`; `parts` is optional.
    rows : list of dict
        Its requirements.

    Returns
    -------
    parts : list of tuple
        Heading and requirements; one part without heading if the capability has no `parts`.

    Examples
    --------
    >>> rows = [{"id": 1, "part": "a", "stage": "load"}, {"id": 2, "part": "b", "stage": "load"},
    ...         {"id": 3, "part": "a", "stage": "extract"}]
    >>> [(head, [r["id"] for r in found]) for head, found in
    ...  pillar_parts({"parts": ["a", "b"], "stages": ["extract", "load"]}, rows)]
    [('a', [3, 1]), ('b', [2])]
    """
    return [(part, sorted((r for r in rows if r.get("part") == part), key=lambda r: cap["stages"].index(r["stage"])))
            for part in cap.get("parts", [None])]


def write_svgs(d, root):
    """
    Write the capability map and one table per capability.
    """
    root = Path(root)

    def names(codes):
        # Several roles of requirements.yaml can be one role of roles.csv
        return "、".join(dict.fromkeys(d["role"][code]["repo"] for code in codes))

    p = Page(None, w=W, h=8.9)
    p.text(f"F1 · 业务能力地图：{len(d['capabilities'])} 个 pillar，每条需求一个色块", M, 0.25, 12, size=20, bold=True, color=DARK)
    draw_capability_map(p, d, M, 0.85, W - 2 * M, 7.4)
    draw_legend(p, d, M, 8.45, size=9.5)
    p.save_svg(root / CAPABILITY_SVG)

    cols = [Col("需求", 2.5, lambda r: f"{r['id'].removeprefix('FR-')}\n{r['name']}", bold=True, color=DARK),
            Col("要做什么", 5.2, lambda r: f"目标：{r['objective']}\n{r['behaviour']}"),
            Col("实现", 1.0, lambda r: r["status"], kind="status"),
            Col("部署", 1.15, lambda r: r["deploy"], kind="deploy"),
            Col("限制和缺口", 4.4, lambda r: f"限制：{r['limits']}\n缺口：{r['gap']}"),
            Col("下一步", 4.2, lambda r: f"{r['horizon']}：{'；'.join(r['actions'])}"),
            Col("谁负责", 1.5, lambda r: names([r["A"]]), bold=True),
            Col("谁动手做", 1.5, lambda r: names(r["R"])),
            Col("对应代码", 3.0, code_text)]
    for cap in d["capabilities"]:
        code = pillar_code(d, cap)
        rows = [r for r in d["requirements"] if r["cap"] == cap["id"]]
        parts = pillar_parts(cap, rows)
        # The stage is written once, on the first of the requirements that share it
        first = {rs[i]["id"] for _, rs in parts for i in range(len(rs)) if i == 0 or rs[i].get("stage") != rs[i - 1].get("stage")}
        stage = [Col(cap["stage_name"], 1.75, lambda r, first=first: r["stage"].replace(" ", "\n", 1) if r["id"] in first else "",
                     size=11, bold=True, color=TEAL)]
        save_table_svg(d, root / PILLAR_DIR / f"F2-{code}.svg", f"F2-{code}：{cap['name']}，{len(rows)} 条需求",
                       f"{cap['summary']}。下一步的 Now 是现在做，Next 接着做，Later 以后做；还没实现的需求，写的是做完以后的行为和以后要改的代码。",
                       stage + cols, parts)


# %%
# Main

PAGES = [p_catalogue, p_use_cases, p_gap_overview, p_gaps, p_raci, p_owner_balance, p_candidates, p_new_frs,
         p_example_a, p_example_b, p_roles, p_team_models, p_resource_matrix, p_hiring, p_roadmap, p_priority,
         p_dependencies, p_work_packages, p_traceability, p_deliver_accept, p_discrepancies, p_questions]


def draw_requirements(pdf, d):
    p_title(pdf, d)
    n = 2
    for draw in (p_guide, p_method, p_exec_summary, p_capability_map, p_heatmap):
        draw(pdf, n, d)
        n += 1
    for draw in PAGES:
        n = draw(pdf, n, d)


def draw_roadmap_deck(pdf, d):
    n = 1
    for draw in (p_roadmap, p_dependencies):
        n = draw(pdf, n, d, part="")


def build(root, preview_dir=None, with_decks=False):
    """
    Validate the registry, then write the SVGs and, if `with_decks`, the two decks under `root`.

    Returns
    -------
    decks : list of (Path, bool, int)
        Path, True if its content changed, and number of pages of each deck; empty without `with_decks`.
    """
    d = load(root)
    problems = validate(d, root)
    if problems:
        sys.exit("requirements.yaml 校验没通过：\n" + "\n".join(f"  - {x}" for x in problems))

    def preview(folder):
        if not preview_dir:
            return
        folder = preview_dir / folder
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("*.png"):
            old.unlink()
        Page.preview_dir = folder

    preview("svg")
    write_svgs(d, root)
    if not with_decks:
        return []
    preview("functional-requirements")
    requirements = save_deck(root, "functional-requirements", d["meta"]["title"], lambda pdf: draw_requirements(pdf, d))
    preview("roadmap")
    roadmap = save_deck(root, "roadmap", "Oxford Street 产品路线图", lambda pdf: draw_roadmap_deck(pdf, d))
    return [requirements, roadmap]


def main():
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("root", nargs="?", default=".", help="repository root")
    parser.add_argument("--preview", type=Path, help="also write one PNG per page and per SVG into this folder")
    parser.add_argument("--decks", action="store_true", help="also write the two decks in docs/7_presentation/")
    args = parser.parse_args()
    for path, changed, pages in build(args.root, args.preview, args.decks):
        print(f"{'wrote' if changed else 'unchanged'} {path} ({pages} pages)")
    print(f"wrote the F1 and F2 SVGs in {FR_DIR}")


if __name__ == "__main__":
    main()
