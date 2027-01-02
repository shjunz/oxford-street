"""
build.py - Draw what each filter of the dashboards OXS-Infra and OXS-Strategy shows, one SVG per dashboard.
"""

# Run from the repo root by make dashboard-filters, after cdk synth wrote infra/cdk.out. Every mark is worked out from
# the queries and options of infra/dashboards.py; only the sentences in ABOUT, SECTIONS and CARDS are written by hand.

# %%
# Imports
import json
import re
import sys
import unicodedata
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "infra"), str(ROOT / "src")]

import dashboards  # noqa: E402
from oxs.runtime.timing import COMPONENTS  # noqa: E402

# %%
# Text

TEMPLATE = ROOT / "infra/cdk.out/oxs-ops.template.json"
OUT = {"OXS-Infra": ROOT / "docs/6_fund_record/infra/OXS-Infra-filters.svg",
       "OXS-Strategy": ROOT / "docs/6_fund_record/fund/OXS-Strategy-filters.svg"}

# What each dashboard is for
ABOUT = {
    "OXS-Infra": ("系统运行得正常吗", "看 AWS 上的任务有没有跑成功、跑了多久、花了多少钱、哪里出错。默认显示最近 7 天。"),
    "OXS-Strategy": ("策略赚了还是亏了，为什么", "看每个策略的盈亏、持仓、风控、订单，以及和 IBKR 对账。默认显示最近 90 天。"),
}

# The question each section answers
SECTIONS = {
    "OXS-Infra": {
        "Overview": "现在一切正常吗", "Cost Control": "这个月花了多少钱", "Runtime & Scheduling": "任务准时启动了吗，跑了多久",
        "Research": "经济假设这一步跑了多久", "Strategy": "算目标权重跑了多久", "ETL": "行情和新闻下载成功了吗",
        "Simulation": "回测和每日仿真跑了多久", "Live & IBKR Gateway": "IBKR 连得上吗", "Pre-trade Risk": "下单前有没有被风控挡住",
        "Execution": "订单发出去了吗", "Post-trade Risk": "收盘后的评估和结算跑了多久",
        "Storage, Network & Security": "存了多少数据，有没有权限错误", "Alerts & Incidents": "最近出过什么错",
        "Engineering Metrics": "速度、成功率、AI 回答的质量怎么样"},
    "OXS-Strategy": {
        "Overview": "现在赚了还是亏了", "Research": "因子表现（不在 CloudWatch）", "Strategy": "策略想持有什么",
        "ETL & Data Quality": "用的数据是不是最新的", "Simulation": "实盘和仿真差多少", "Live Portfolio": "现在的净值和敞口是多少",
        "Pre-trade Risk": "离风控上限还有多远", "Execution": "成交得好不好，成本多少",
        "Post-trade Risk & Attribution": "赚的钱从哪里来", "IBKR Reconciliation": "我们算的和 IBKR 一样吗",
        "Rebalance & Deployment History": "过去每次调仓发生了什么"},
}

# The question each filter answers, and a note under its options
CARDS = {
    "fund": ("看哪个基金", ["留下这个基金的策略的行。", "行情、新闻、经济假设", "由全部策略共用，", "一直显示。"]),
    "strategy": ("看哪个策略", ["每个策略一个账户，", "选策略就是选账户。", "共用的行一直显示。"]),
    "mode": ("看哪种账户", ["每日仿真跟着它对比的", "账户一起显示。", "共用的行一直显示。"]),
    "workflow": ("看哪个流程", []),
    "container": ("看系统的哪个模块", []),
    "role": ("这张表给谁看", []),
}

# What the circles of the column Fund、Strategy mean, with an example per dashboard; a kind without an example is left out
OWNER_LEGEND = [
    ("all", "整张表跟着换：每一行都属于某个策略。", {
        "OXS-Infra": "例如“RB 发出、被拒的订单”，选 S01 后只看到 S01 的订单",
        "OXS-Strategy": "例如“PF 净值”，选 S01 后只看到 S01 的净值"}),
    ("part", "只有一部分行跟着换：表里既有某个策略自己的行，也有全部策略共用的行。", {
        "OXS-Infra": "例如“task 运行结果”，选 S01 后去掉别的策略的 RB、PF、DS，留下 S01 的和共用的 MD、FN、HY"}),
    ("none", "完全不跟着换：选哪个策略，内容都一样。", {
        "OXS-Infra": "例如“HY oxs-research 每次运行”，经济假设全部策略共用一份",
        "OXS-Strategy": "例如“数据新鲜度”，行情全部策略共用一份"}),
]

# Container shown for a table whose lines name their own
BY_LINE = "每行各自的"

# Short names of the role columns, by tag
ROLE_COLUMNS = {"Account": "Account\nOwner", "ResearcherPM": "Researcher\n& PM", "RiskTrader": "Risk &\nTrader", "Ops": "Ops"}

# %%
# Dashboards

# Bodies of the dashboards in a template
def read_bodies(template):
    """
    Bodies of the dashboards in the synthesized oxs-ops template.

    Parameters
    ----------
    template : dict
        CloudFormation template.

    Returns
    -------
    bodies : dict of str to dict
        Dashboard name -> body; references to other resources become "REF".
    """

    bodies = {}
    for resource in template["Resources"].values():
        if resource["Type"] == "AWS::CloudWatch::Dashboard":
            body = resource["Properties"]["DashboardBody"]
            parts = body["Fn::Join"][1] if isinstance(body, dict) else [body]
            bodies[resource["Properties"]["DashboardName"]] = json.loads(
                "".join(x if isinstance(x, str) else "REF" for x in parts))

    return bodies

# Workflows a table can have rows of
def table_workflows(query):
    """
    Workflows whose rows a table can show, from its log groups and its own first filter.

    Parameters
    ----------
    query : str
        Logs Insights query of the widget.

    Returns
    -------
    workflows : list of str
        Keys of dashboards.WORKFLOWS, in order.
    """

    sources = re.findall(r"SOURCE '[^']*/([^/']+)'", query)
    found = [key for key, (_, _, tasks) in dashboards.WORKFLOWS.items() if "oxs-task-stopped" in sources or set(tasks) & set(sources)]
    event = re.search(r'oxs_event = "(\w+)"', query)
    component = re.search(r'component = "([^"]+)"', query)
    if event:
        found = [key for key in found if re.search(dashboards.WORKFLOWS[key][1], f"{event[1]}:-")]
    if component and "TK" not in COMPONENTS[component[1]]:
        found = [key for key in found if key in {step[:2] for step in COMPONENTS[component[1]]}]

    return found

# What the filters do to one table
def table_marks(query):
    """
    What each filter does to one table.

    Parameters
    ----------
    query : str
        Logs Insights query of the widget.

    Returns
    -------
    marks : dict or None
        owner (all: only rows of a strategy, part: shared rows too, none: only shared rows or not filtered),
        workflows, containers (list of str, None if not filtered by container) and roles; None for a table no
        filter changes.
    """

    if "__oxs_" not in query:
        return None
    workflows = table_workflows(query)
    fixed = {key: names.split(", ") for names, key in re.findall(r'coalesce\(oxs_table, "([^"]*)"\) like /__oxs_(\w+?)__/', query)}
    component = re.search(r'component = "([^"]+)"', query)
    containers = fixed.get("container")
    if containers is None and "__oxs_container__" in query:
        containers = [component[1]] if component else [BY_LINE]
    own = [key for key in workflows if key in ("RB", "PF", "DS")]
    owner = "none" if "__oxs_fund__" not in query or not own else "all" if own == workflows else "part"

    return {"owner": owner, "workflows": workflows, "containers": containers, "roles": fixed["role"]}

# Sections of a dashboard with their graphs and tables
def read_sections(body):
    """
    Sections of a dashboard with their graphs, alarms and tables.

    Parameters
    ----------
    body : dict
        Dashboard body.

    Returns
    -------
    sections : list of (str, list of (str, dict or None))
        Section title, then title and marks (table_marks) per widget; None for a widget no filter changes.
    """

    sections = []
    for widget in body["widgets"]:
        properties = widget["properties"]
        if widget["type"] == "text":
            if properties["markdown"].startswith("## "):
                sections.append((properties["markdown"][3:], []))
        else:
            title = re.sub(r"（不(按 [^）]* 筛|跟着 filter 变)）$", "", properties["title"])
            sections[-1][1].append((title, table_marks(properties.get("query", ""))))

    return sections

# %%
# Drawing

WIDTH, MARGIN = 1480, 40
FONT = "'PingFang SC','Hiragino Sans GB','Microsoft YaHei','Noto Sans CJK SC',sans-serif"
INK, MUTED, LINE, PANEL = "#1f2933", "#66727f", "#d5dbe1", "#f5f7f9"
COLOURS = {"owner": "#8a5a00", "workflow": "#1d5fa8", "container": "#4b5563", "role": "#1b7f5c"}
ROW, TITLE_X, TITLE_W = 30, MARGIN + 16, 590

# Centre of the columns right of the widget titles
OWNER_X = 694
WORKFLOW_X = {key: 801 + 48 * i for i, key in enumerate(dashboards.WORKFLOWS)}
CONTAINER_X = 1145
ROLE_X = {tag: 1235 + 62 * i for i, tag in enumerate(dashboards.ROLES)}

# Width of a text in the SVG, a little too wide rather than too narrow
def _width(text, size):
    return sum(1.0 if unicodedata.east_asian_width(c) in "WFA" else 0.58 for c in text) * size

# Text cut to a width, with an ellipsis
def _cut(text, size, width):
    if _width(text, size) <= width:
        return text
    while _width(text + "…", size) > width:
        text = text[:-1]
    return text.rstrip("（，、： ") + "…"

# One line of text
def _text(x, y, text, size=13, colour=INK, bold=False, anchor="start"):
    weight = ' font-weight="600"' if bold else ""
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{colour}" text-anchor="{anchor}"{weight}>{escape(text)}</text>'

# One rectangle
def _box(x, y, width, height, fill, stroke="none", radius=6):
    return f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{radius}" fill="{fill}" stroke="{stroke}"/>'

# Mark of a cell: full = filtered to the option, half = shared rows stay, empty = not filtered
def _mark(x, y, kind, colour):
    ring = f'<circle cx="{x}" cy="{y}" r="6" fill="{colour if kind == "all" else "#fff"}" stroke="{colour}" stroke-width="1.6"/>'
    return ring + (f'<path d="M{x} {y - 6}a6 6 0 0 0 0 12z" fill="{colour}"/>' if kind == "part" else "")

# Options of a filter with what each one shows
def _options(key, marks):
    count = lambda test: sum(1 for m in marks if m and test(m))
    if key == "fund":
        return [("例如 示例基金", "")]
    if key == "strategy":
        return [("例如 S01 期货动量", "")]
    if key == "mode":
        return [(label, "") for label in dashboards.MODES]
    if key == "workflow":
        return [(label, f"{count(lambda m, k=k: k in m['workflows'])} 张表") for k, (label, _, _) in dashboards.WORKFLOWS.items()]
    if key == "container":
        # A table whose lines name their own container has those of its workflows' steps, and the runtime's
        has = lambda m, name: name in m["containers"] if m["containers"] != [BY_LINE] else any(
            step[:2] in (*m["workflows"], "TK") for step in COMPONENTS[name])
        return [(name, f"{count(lambda m, n=name: m['workflows'] and m['containers'] and has(m, n))} 张表") for name in COMPONENTS]
    return [(name, f"{count(lambda m, t=tag: t in m['roles'])} 张表") for tag, name in dashboards.ROLES.items()]

# The picture of one dashboard
def draw(name, body):
    """
    SVG that explains one dashboard: its purpose, its filters, and what each option shows of every widget.

    Parameters
    ----------
    name : str
        Dashboard name, a key of ABOUT.
    body : dict
        Dashboard body.

    Returns
    -------
    svg : str
        The SVG document.

    Raises
    ------
    ValueError
        If the sections or filters of the dashboard differ from SECTIONS or CARDS, or its circles from OWNER_LEGEND.
    """

    sections = read_sections(body)
    if [title[4:] for title, _ in sections] != list(SECTIONS[name]) or [v["id"] for v in body["variables"]] != list(CARDS):
        raise ValueError(f"{name}: sections or filters changed, update SECTIONS and CARDS in {Path(__file__).name}")
    marks = [m for _, widgets in sections for _, m in widgets]
    if {m["owner"] for m in marks if m} != {kind for kind, _, examples in OWNER_LEGEND if name in examples}:
        raise ValueError(f"{name}: kinds of circles changed, update OWNER_LEGEND in {Path(__file__).name}")
    filtered = sum(1 for m in marks if m)
    question, purpose = ABOUT[name]
    out = [_text(MARGIN, 58, f"{name}：{question}？", 28, bold=True), _text(MARGIN, 88, purpose, 15, MUTED)]

    # Filter cards
    out.append(_text(MARGIN, 128, f"1. 顶部 {len(CARDS)} 个下拉框分别是什么", 18, bold=True))
    out.append(_text(MARGIN + 290, 128, "平时都保持“全部”；选了几个时，只留同时符合的行。“N 张表”= 选它以后还可能有内容的表", 13, MUTED))
    gap, top, height = 14, 146, 262
    card = (WIDTH - 2 * MARGIN - (len(CARDS) - 1) * gap) / len(CARDS)
    for i, (key, (asks, notes)) in enumerate(CARDS.items()):
        x = MARGIN + i * (card + gap)
        colour = COLOURS.get(key, COLOURS["owner"])
        out += [_box(x, top, card, height, PANEL, LINE), _box(x, top, card, 4, colour, radius=2),
                _text(x + 14, top + 30, dashboards.VARIABLES[key], 16, colour, True),
                _text(x + card - 14, top + 30, asks, 13, MUTED, anchor="end")]
        y = top + 56
        for label, shown in _options(key, marks):
            empty = shown == "0 张表"
            out.append(_text(x + 14, y, label, 13, MUTED if empty else INK))
            out.append(_text(x + card - 14, y, shown, 12, MUTED, anchor="end"))
            y += 22
        for note in notes:
            out.append(_text(x + 14, y + 8, note, 13, MUTED))
            y += 20
        if key == "workflow":
            for j, line in enumerate(("RB、PF、DS 每个策略各跑各的；", "MD、FN、HY 全部策略共用")):
                out.append(_text(x + 14, y + 8 + 20 * j, line, 13, MUTED))

    # Column heads
    y = top + height + 42
    out.append(_text(MARGIN, y, "2. 每张表、每张图跟着哪个下拉框变", 18, bold=True))
    out.append(_text(MARGIN + 330, y, f"{len(marks)} 个里有 {filtered} 个会变。想知道一个选项包含什么，就从它那一列往下看", 13, MUTED))
    y += 24
    out.append(_text(MARGIN, y, "Fund、Strategy、Mode 一列的圆圈：换一个策略或账户种类，这张表变不变", 13, bold=True))
    for kind, meaning, examples in OWNER_LEGEND:
        if name in examples:
            y += 22
            out += [_mark(MARGIN + 7, y - 4, kind, COLOURS["owner"]), _text(MARGIN + 21, y, f"{meaning}{examples[name]}", 13, MUTED)]
    y += 28
    out += [_text(MARGIN, y, "Workflow、Role 两列的圆圈：", 13, bold=True),
            _text(MARGIN + 180, y, "有圆圈 = 选它以后这张表可能有内容；没有圆圈 = 选它以后这张表是空的", 13, MUTED)]
    y += 18
    head = y
    for x, width, key, text in ((OWNER_X - 74, 148, "owner", "Fund、Strategy、Mode"), (776, 290, "workflow", "Workflow"),
                                (1079, 132, "container", "Container"), (1218, 222, "role", "Role")):
        out += [_box(x, head, width, 22, COLOURS[key], radius=4), _text(x + width / 2, head + 15, text, 12, "#fff", True, "middle")]
    for key, x in WORKFLOW_X.items():
        out.append(_text(x, head + 46, key, 13, COLOURS["workflow"], True, "middle"))
    for tag, x in ROLE_X.items():
        for j, line in enumerate(ROLE_COLUMNS[tag].split("\n")):
            out.append(_text(x, head + 38 + 13 * j, line, 11, COLOURS["role"], True, "middle"))
    y = head + 62

    # A band per section, a row per widget
    for title, widgets in sections:
        out += [_box(MARGIN, y, WIDTH - 2 * MARGIN, 28, "#e6ebf0", radius=4), _text(MARGIN + 12, y + 19, title, 14, bold=True),
                _text(MARGIN + 330, y + 19, SECTIONS[name][title[4:]], 13, MUTED)]
        y += 28
        if not widgets:
            out.append(_text(TITLE_X, y + 20, "只有文字说明，没有数据", 13, MUTED))
            y += ROW
        for widget, m in widgets:
            middle = y + ROW / 2
            out.append(_text(TITLE_X, middle + 5, _cut(widget, 13, TITLE_W), 13, INK if m else MUTED))
            if m is None:
                out.append(_text(OWNER_X - 48, middle + 5, "不跟着任何下拉框变，一直显示全部", 13, MUTED))
            else:
                out.append(_mark(OWNER_X, middle, m["owner"], COLOURS["owner"]))
                out += [_mark(WORKFLOW_X[key], middle, "all", COLOURS["workflow"]) for key in m["workflows"]]
                if not m["workflows"]:
                    out.append(_text(921, middle + 5, "在本机运行，AWS 上没有数据", 12, MUTED, anchor="middle"))
                names = m["containers"] or ["不筛"]
                for j, line in enumerate(names):
                    at = middle + 4 + (j - (len(names) - 1) / 2) * 13
                    out.append(_text(CONTAINER_X, at, line, 12 if len(names) == 1 else 11,
                                     COLOURS["container"] if m["containers"] else MUTED, anchor="middle"))
                out += [_mark(ROLE_X[tag], middle, "all", COLOURS["role"]) for tag in m["roles"]]
            out.append(f'<line x1="{MARGIN}" y1="{y + ROW}" x2="{WIDTH - MARGIN}" y2="{y + ROW}" stroke="{LINE}" stroke-width="0.7"/>')
            y += ROW
        y += 6
    y += 26
    out.append(_text(MARGIN, y, "RB 调仓 · PF 表现评估 · MD 行情数据更新 · FN Fed 新闻下载 · HY 经济假设 · DS 每日仿真。"
                     "由 docs/render/dashboard_filters/build.py 从 infra/dashboards.py 生成，不手改。", 12, MUTED))
    height = y + 26

    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" '
            f'font-family="{FONT}">\n<title>{name} 的 filter</title>\n' + _box(0, 0, WIDTH, height, "#ffffff", radius=0)
            + "\n" + "\n".join(out) + "\n</svg>\n")

# %%
# Command line

# Write both pictures
def main():
    """
    Write both SVGs from the synthesized template.
    """

    for name, body in read_bodies(json.loads(TEMPLATE.read_text())).items():
        OUT[name].write_text(draw(name, body), encoding="utf-8")
        print(f"wrote {OUT[name].relative_to(ROOT)}")

if __name__ == "__main__":
    main()
