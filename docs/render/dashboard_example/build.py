"""
build.py - Write the sample PDFs of the CloudWatch dashboards OXS-Infra and OXS-Strategy, section by section.

The widgets come from the dashboards deployed in prod (`aws cloudwatch get-dashboard`), so the samples follow
infra/dashboards.py as deployed. Every Logs Insights table runs its own query and every graph reads its own
metrics over the time range the dashboard opens with; a widget with no data there is filled with the example
values of this file and marked 示例数字 on the page. Per dashboard it writes

    {OUT_DIRS}/{dashboard}.json   what was read (no AWS account ids, ARNs or IBKR accounts, AD-42)
    {OUT_DIRS}/{dashboard}.pdf    the sample, drawn from the .json only

After each section comes a reading page («怎么看») with the text of reading-guide.md next to this file, for each
dashboard that has a # part there; a section or titled widget that is only in one of the two stops the script.
A table column or a metric line without an example value, or an example value no widget uses, stops the script:
add or remove the example here when a dashboard changes (tests/3_unit_test/infra/test_dashboard_example.py checks
the same against infra/dashboards.py). Run from the repository root with an AWS login by `make dashboard-examples`,
or redraw only with `make dashboard-examples FROM_JSON=1`:

    MPLCONFIGDIR=docs/render/dashboard_example/.mplconfig .venv/bin/python docs/render/dashboard_example/build.py <repo root> [--from-json]
"""

# %%
# Imports
import argparse
import csv
import json
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import FancyBboxPatch

# %%
# Constants

# Dashboards and the Region they are in (infra/alert_messages.py DASHBOARD, STRATEGY_DASHBOARD; AD-41)
DASHBOARDS = ["OXS-Infra", "OXS-Strategy"]
REGION = "eu-west-2"

# Output folder, the strategy_example replay whose daily P&L stands in for the strategy metrics, and the text of
# the reading page after each section, relative to the repository root
OUT_DIRS = {"OXS-Infra": Path("docs/6_fund_record/infra"),
            "OXS-Strategy": Path("docs/6_fund_record/fund/fund_example/S01_futures_momentum/aws_dashboard")}
REPLAY_PNL = Path("docs/6_fund_record/fund/fund_example/S01_futures_momentum/live_report/strategy-pnl.csv")
GUIDE = Path("docs/render/dashboard_example/reading-guide.md")

# What the sample of a strategy dashboard is about, first thing on its cover: the fund, the strategy, the id of its
# deployment in strategy/deployments.yaml, and the option to choose in each filter (infra/dashboards.py CHOICES)
SUBJECTS = {"OXS-Strategy": {
    "fund": "Oxford Street 示例基金（fund_example）", "strategy": "S01 期货动量（futures_momentum）",
    "deployment": "strategy_example",
    "filters": {"Fund": "Oxford Street 示例基金", "Strategy": "S01 期货动量", "Mode": "Paper 和每日仿真",
                "Workflow": "全部", "Container": "全部", "Role": "全部"}}}

# The ### headings of every section of the reading guide, in order, and the key of a dashboard's cover text
GUIDE_HEADINGS = ["这一节回答什么问题", "每个 widget 怎么看", "异常时做什么"]
COVER = ""

# Filter tokens of the dashboard variables (infra/dashboards.py TOKEN): a sample shows everything
TOKEN = re.compile(r"__oxs_[a-z]+__")

# Seconds between two polls of the Logs Insights queries, and how long to wait for all of them
POLL_SECONDS = 1
QUERY_TIMEOUT = 300

# Characters kept of one value in the .json
MAX_TEXT = 300

# Example value per table column: a widget whose query returns no rows shows one row of these
COLUMN_EXAMPLES = {
    "@log": "/ecs/oxs-live",
    "@message": "ERROR connection to ib-gateway.oxs.local:4004 refused",
    "@timestamp": "2026-12-24 21:00:49.357",
    "accepts": 2,
    "account": "STRATEGY_EXAMPLE",
    "adopted_now": 3,
    "adoption_pct": 42.86,
    "agent": "hypothesis",
    "agreement_pct": 71.43,
    "attribution_diff": -0.0015,
    "attribution_residual": -0.0002,
    "avg_run_s": 61.7,
    "avg_s": 3.42,
    "avg_wait_s": 38.5,
    "bin(1d)": "2026-12-24 00:00:00.000",
    "calls": 9,
    "capital": 350000,
    "command": "rebalance",
    "component": "Live",
    "config_version": "a1b2c3d",
    "corrected": 1,
    "cost_estimate": 9.3,
    "deployment": "strategy_example",
    "detail.containers.0.exitCode": 1,
    "detail.group": "family:oxs-live",
    "detail.stopCode": "EssentialContainerExited",
    "detail.stoppedReason": "Essential container in task exited",
    "difference": 5.7,
    "drawdown": 0.012,
    "drawdown_scale": 1.0,
    "end_at": "-",
    "estimated_usd": 0.0061,
    "engine": "langgraph",
    "exec_session": "2026-12-24",
    "exit_code": 0,
    "failures.0": "-",
    "failures.1": "-",
    "first_run": "2026-12-01 14:30:31.673",
    "gross": 1.35,
    "hypothesis_checks": 4,
    "hypothesis_invalid_pct": 0.0,
    "ibkr_change": 1849.3,
    "input_total": 61840,
    "last": "2026-12-24",
    "last_run": "2026-12-24 21:00:48.619",
    "last_session": "2026-12-24",
    "last_account": "STRATEGY_EXAMPLE",
    "last_cumulative_return": 0.0035,
    "last_drawdown": 0.012,
    "last_exit_code": 0,
    "last_nav": 351234.5,
    "last_pnl": 1855.0,
    "last_success": "2026-12-24 22:48:18.018",
    "last_seconds": 41.2,
    "last_sharpe": 1.12,
    "last_status": "active",
    "last_strategy": "strategy_example",
    "margin_change": 0.08,
    "max_s": 7.85,
    "max_wait_s": 52.1,
    "missing": 0,
    "mode": "paper",
    "model": "amazon.nova-micro-v1:0",
    "nav": 351234.5,
    "not_filled": 0,
    "ok": True,
    "orders": 3,
    "outside_steps_s": 6.3,
    "output_total": 7215,
    "owner": "strategy_example",
    "oxs_pnl": 1855.0,
    "oxs_run": "rebalance",
    "oxs_step": "RB8 account snapshot",
    "p95_s": 6.91,
    "pending_now": 2,
    "pnl": 1855.0,
    "previous_unfilled": 0,
    "provider": "ibkr",
    "rejected": 0,
    "rejected_now": 4,
    "rejects": 1,
    "reviewed_now": 7,
    "revised": 1,
    "revises": 1,
    "runs": 14,
    "seconds": 41.2,
    "session": "2026-12-24",
    "sessions_without_equity": 0,
    "sharpe": 1.12,
    "slippage_bps": 1.8,
    "slot": "15:00",
    "start_at": "2026-12-01T00:00:00",
    "status": "submitted",
    "steps_s": 34.9,
    "steps_seconds": 34.9,
    "strategy": "strategy_example",
    "submitted": 3,
    "succeeded": 14,
    "success_pct": 100.0,
    "summary_checks": 37,
    "summary_invalid_pct": 2.7,
    "targets": 4,
    "task": "family:oxs-live",
    "tasks": 14,
    "times": 1,
    "total_s": 41.2,
    "tracking_error": 0.0021,
    "turnover": 0.12,
    "usd": 0.0068,
    "volatility": 0.093,
    "commission": -0.00001,
    "daily_sim_s": 9.4,
    "diff": -0.0004,
    "fill_price": -0.0002,
    "live_line": 0.0121,
    "live_qty": 2.0,
    "live_return": 0.0053,
    "peak_mb": 412.5,
    "performance_s": 17.9,
    "product": "CONTFUT:MES:CME",
    "qty_gap": 0.31,
    "rebalance_s": 13.2,
    "residual": -0.00004,
    "roll_basis": 0.00001,
    "rounding": -0.00015,
    "sim_line": 0.0129,
    "sim_qty": 1.69,
    "sim_return": 0.0057,
    "slippage": 12.5,
    "trading_mode": "paper",
    "unfilled": 0.0,
}

# Example values per metric line, one per trading day of the range and repeated; a SEARCH line has one list per
# series it finds. "replay" lines come from REPLAY_PNL. The key of a line is its metric name, the metric name in
# its SEARCH, or the label of another expression
LINE_EXAMPLES = {
    "EstimatedCharges": {"AmazonECS": [0.8, 1.1, 1.4, 1.7, 2.0], "AmazonS3": [0.01, 0.01, 0.02, 0.02, 0.02],
                         "AmazonCloudWatch": [0.0, 0.0, 0.0, 0.0, 0.0]},
    "ib-gateway（USD）": [0.31],
    "InvocationAttemptCount": {"InvocationAttemptCount": [1, 2, 1, 0, 1, 2]},
    "TargetErrorCount": {"TargetErrorCount": [0]},
    "LlmCost": [0.0065, 0.0071, 0.0058, 0.0069],
    "LlmCapped": [0],
    "NewsBytes": {"fed": [182000, 96400, 0, 143500, 210300]},
    "CPUUtilization": [12.5, 18.0, 15.2, 9.8],
    "MemoryUtilization": [41.0, 43.5, 42.2, 40.8],
    "BucketSizeBytes": [5.2e8, 5.3e8, 5.3e8, 5.4e8],
    "NumberOfObjects": [1820, 1846, 1871, 1903],
    "DataUpdateSucceeded": [1],
    "RebalanceSucceeded": [14],
    "CumulativeReturn": "replay",
    "Drawdown": "replay",
    "DailyPnl": "replay",
}

# What is taken out of the .json: AWS account ids and ARN prefixes, IBKR accounts, e-mail addresses
REDACTIONS = [
    (re.compile(r"arn:aws:[a-z0-9-]+:[a-z0-9-]*:\d{12}:(?:[a-z-]+[:/])?"), ""),
    (re.compile(r"\b\d{12}:(?=/)"), ""),
    (re.compile(r"\b\d{12}\b"), "<AWS account>"),
    (re.compile(r"\b(?:DU|DF|U)\d{5,}\b"), "<IBKR account>"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "<e-mail>"),
]

# Page: grid units of a dashboard (24 across), inches per unit, margins
COLUMNS, UNIT_W, UNIT_H, MARGIN = 24, 0.66, 0.42, 0.5
FILTER_BOX = 1.0  # height of the row of filter boxes on the cover, inches

# Colours by role
TEXT, MUTED, GRID, PANEL = "#1B2430", "#6B7B8C", "#E3E8EC", "#F7F9FA"
SERIES = ["#3A6EA5", "#D98E2B", "#0F766E", "#A23B3B", "#7A5BA6", "#6B7B8C"]
EXAMPLE = "#D98E2B"
ALARM_STATES = {"OK": "#0F766E", "ALARM": "#A23B3B", "INSUFFICIENT_DATA": "#6B7B8C"}

# Fonts: one family that covers Chinese and Latin text
FONT_FAMILY = ["Hiragino Sans GB", "Hiragino Sans"]  # Hiragino Sans GB for the Chinese text, Hiragino Sans for the rest

# Table rows drawn per widget, and Latin characters of 6-point text per grid unit
TABLE_ROWS = 8
CHARS_PER_UNIT = 9

# Reading page: font size, colour and indent (inches) per block kind, width of the text column (inches), and the
# width of one Latin character as a share of the font size
GUIDE_STYLE = {"h3": (10.5, SERIES[0], 0.0), "h4": (8.5, TEXT, 0.15), "bullet": (8, TEXT, 0.3),
               "sub": (7.5, TEXT, 0.55), "text": (8, TEXT, 0.15)}
GUIDE_WIDTH = 11.0
CHAR_EM = 0.6

# %%
# Dashboard Body

# Top-level comma-separated items of a query clause
def _items(text):
    out, depth, current = [], 0, ""
    for ch in text:
        depth += (ch in "([") - (ch in ")]")
        if ch == "," and depth == 0:
            out.append(current.strip())
            current = ""
        else:
            current += ch

    return [x for x in [*out, current.strip()] if x]

# Name of one fields or stats item: its alias, or the item itself
def _name(item):
    alias = re.search(r"\s+as\s+(\S+)$", item)
    return alias.group(1) if alias else item.strip()

# Log groups and the query lines of a log widget
def query_parts(query):
    """
    Split a log widget query into its log groups and its lines.

    Parameters
    ----------
    query : str
        "SOURCE 'group' | SOURCE 'group' | first line\\n| next line ...".

    Returns
    -------
    groups : list of str
        Log groups.
    lines : list of str
        Query lines without the leading "| ".
    """

    groups = re.findall(r"SOURCE '([^']+)'", query)
    rest = re.sub(r"^(?:SOURCE '[^']+' \| )+", "", query)

    return groups, [line.lstrip("| ").strip() for line in rest.split("\n")]

# Columns of the rows a query returns
def query_columns(lines):
    """
    Columns of a Logs Insights query result: the fields of its display line,
    or the group-by fields and the aggregates of its last stats line, or the
    fields of its fields lines.

    Parameters
    ----------
    lines : list of str
        Query lines, as query_parts gives them.

    Returns
    -------
    columns : list of str
        Column names, in order.

    Raises
    ------
    ValueError
        If the query has neither a stats nor a fields line.

    Examples
    --------
    >>> query_columns(["filter x", "stats count(*) as runs, max(s) as max_s by task, coalesce(a, b) as owner"])
    ['task', 'owner', 'runs', 'max_s']
    >>> query_columns(["fields @timestamp, exit_code", "sort @timestamp desc"])
    ['@timestamp', 'exit_code']
    >>> query_columns(["stats latest(@timestamp) as t_ms by p", "fields fromMillis(t_ms) as t", "display p, t"])
    ['p', 't']
    """

    display = [line[8:] for line in lines if line.startswith("display ")]
    if display:
        return [_name(x) for x in _items(display[-1])]

    stats = [line[6:] for line in lines if line.startswith("stats ")]
    if stats:
        aggregates, _, by = stats[-1].partition(" by ")
        return [_name(x) for x in _items(by)] + [_name(x) for x in _items(aggregates)]

    fields = [_name(x) for line in lines if line.startswith("fields ") for x in _items(line[7:])]
    if not fields:
        raise ValueError(f"no stats or fields line: {lines}")

    return fields

# Options of a metric entry: the expression itself, or the dict at the end of a metric
def _options(entry):
    if isinstance(entry[0], dict):
        return entry[0]

    return entry[-1] if isinstance(entry[-1], dict) else {}

# Key of a metric line: metric name, metric name in a SEARCH, or the label of another expression
def line_key(entry):
    """
    Key of one entry of a metric widget's metrics.

    Parameters
    ----------
    entry : list
        [namespace, name, dimension, value, ..., options] or [{"expression": ...}].

    Returns
    -------
    key : str
        Key in LINE_EXAMPLES.
    """

    if isinstance(entry[0], dict):
        search = re.search(r'MetricName="([^"]+)"', entry[0]["expression"])
        return search.group(1) if search else entry[0].get("label", entry[0]["expression"])

    return entry[1]

# Lines a metric widget draws
def drawn(widget):
    """
    Entries of a metric widget that are drawn; hidden inputs of an expression are not.

    Parameters
    ----------
    widget : dict
        Metric widget of a dashboard body.

    Returns
    -------
    entries : list of list
        Its metrics entries that are visible.
    """

    return [e for e in widget["properties"]["metrics"] if _options(e).get("visible", True)]

# Sections of a dashboard body
def sections(body):
    """
    Widgets of a dashboard body, section by section.

    Parameters
    ----------
    body : dict
        Dashboard body as CloudWatch keeps it.

    Returns
    -------
    sections : list of (str, list of dict)
        Section title and its widgets, y counted from the section's first row.

    Raises
    ------
    ValueError
        If a widget comes before the first section title.
    """

    out = []
    for widget in sorted(body["widgets"], key=lambda w: (w["y"], w["x"])):
        markdown = widget["properties"].get("markdown", "") if widget["type"] == "text" else ""
        if markdown.startswith("## "):
            out.append((markdown[3:], widget["y"] + widget["height"], []))
        elif not out:
            raise ValueError(f"widget before the first section: {widget}")
        else:
            out[-1][2].append({**widget, "y": widget["y"] - out[-1][1]})

    return [(title, widgets) for title, _, widgets in out]

# Example values the dashboards need and lack, and those no widget uses
def check(bodies):
    """
    Compare the example values with the widgets of the dashboards.

    Parameters
    ----------
    bodies : list of dict
        Dashboard bodies of OXS-Infra and OXS-Strategy.

    Raises
    ------
    ValueError
        If a table column or a metric line has no example value.
        If an example value is used by no widget.
        If a widget is of a type that is not drawn.
    """

    columns, lines, errors = set(), set(), []
    for body in bodies:
        for widget in body["widgets"]:
            if widget["type"] == "log":
                columns |= set(query_columns(query_parts(widget["properties"]["query"])[1]))
            elif widget["type"] == "metric":
                lines |= {line_key(e) for e in drawn(widget)}
            elif widget["type"] not in ("text", "alarm"):
                errors.append(f"widget type {widget['type']}: not drawn by build.py")

    errors += [f"column {c}: no example in COLUMN_EXAMPLES" for c in sorted(columns - set(COLUMN_EXAMPLES))]
    errors += [f"metric line {k}: no example in LINE_EXAMPLES" for k in sorted(lines - set(LINE_EXAMPLES))]
    errors += [f"COLUMN_EXAMPLES {c}: no widget has this column" for c in sorted(set(COLUMN_EXAMPLES) - columns)]
    errors += [f"LINE_EXAMPLES {k}: no widget draws this line" for k in sorted(set(LINE_EXAMPLES) - lines)]
    if errors:
        raise ValueError("the dashboards changed, update docs/render/dashboard_example/build.py:\n  "
                         + "\n  ".join(errors))

# %%
# Reading Guide

# Blocks of the reading guide, per dashboard and section
def reading_guide(text):
    """
    Read the reading guide: the text before the first dashboard is about the
    file itself and is skipped.

    Parameters
    ----------
    text : str
        reading-guide.md: "# {dashboard}", "## {section}", "### {heading}",
        "#### {widget title}", "- " bullets, "  - " sub-bullets and lines of text.

    Returns
    -------
    guide : dict of str to dict of str to list of (str, str)
        Per dashboard, per section title: (kind, text) blocks in order, kind
        one of h3, h4, bullet, sub, text. The blocks between the dashboard's
        # heading and its first section are the cover text, under COVER.

    Raises
    ------
    ValueError
        If a # heading after the first is not a dashboard of DASHBOARDS.

    Examples
    --------
    >>> reading_guide("# About\\nskipped\\n# OXS-Strategy\\ncover\\n## 01. Overview\\n### 异常时做什么\\n- look\\n  further\\n  - `a`：b")
    {'OXS-Strategy': {'': [('text', 'cover')], '01. Overview': [('h3', '异常时做什么'), ('bullet', 'look further'), ('sub', '`a`：b')]}}
    """

    guide, dashboard, section, blocks, first = {}, None, None, None, True
    for line in text.splitlines():
        stripped = line.strip()
        if line.startswith("# "):
            if not first and stripped[2:] not in DASHBOARDS:
                raise ValueError(f"reading guide: # {stripped[2:]} is not one of {DASHBOARDS}")
            dashboard, section, first = (None if first else stripped[2:]), COVER, False
            if dashboard:
                blocks = []
                guide[dashboard] = {COVER: blocks}
        elif dashboard is None:
            continue
        elif line.startswith("## "):
            section, blocks = stripped[3:], []
            guide[dashboard][section] = blocks
        elif not stripped:
            continue
        elif line.startswith("#### "):
            blocks.append(("h4", stripped[5:]))
        elif line.startswith("### "):
            blocks.append(("h3", stripped[4:]))
        elif line.startswith("- "):
            blocks.append(("bullet", stripped[2:]))
        elif line.startswith(" ") and stripped.startswith("- "):
            blocks.append(("sub", stripped[2:]))
        elif blocks and blocks[-1][0] in ("bullet", "sub", "text") and line.startswith(" "):
            blocks[-1] = (blocks[-1][0], f"{blocks[-1][1]} {stripped}")
        else:
            blocks.append(("text", stripped))

    return guide

# Columns a sub-bullet explains: the `names` before its first ：
def _explained(text):
    return re.findall(r"`([^`]+)`", text.split("：")[0])

# Sections, widget titles and table columns the reading guide has and the dashboard lacks, and the other way round
def check_guide(name, guide, titles):
    """
    Compare the reading guide of one dashboard with its sections, widgets and
    table columns. A column is explained by a sub-bullet under its widget that
    starts with the column name in backticks, e.g. "  - `runs`：次数".

    Parameters
    ----------
    name : str
        Dashboard name.
    guide : dict of str to list of (str, str)
        reading_guide()[name].
    titles : list of (str, list of (str, list of str))
        Section title and per widget its title and table columns (empty for
        a graph or alarm widget); widgets without a title (the N/A texts) are
        left out.

    Raises
    ------
    ValueError
        If a section or a widget is in only one of the two.
        If a table column has no sub-bullet, or a sub-bullet names a column the table does not have.
        If a section's ### headings are not GUIDE_HEADINGS.
        If a #### widget is outside the ### 每个 widget 怎么看 part.
    """

    errors, sections = [], {s: dict(widgets) for s, widgets in titles}
    errors += [f"section {s}: not in the reading guide" for s in sections if s not in guide]
    errors += [f"section {s}: in the reading guide, not on the dashboard" for s in guide
               if s not in sections and s != COVER]
    for section, blocks in guide.items():
        if section == COVER:
            continue
        headings = [t for kind, t in blocks if kind == "h3"]
        if headings != GUIDE_HEADINGS:
            errors.append(f"section {section}: ### headings are {headings}, not {GUIDE_HEADINGS}")
        part, written = None, {}
        for kind, text in blocks:
            if kind == "h3":
                part, widget = text, None
            elif kind == "h4":
                if part != GUIDE_HEADINGS[1]:
                    errors.append(f"section {section}: #### {text} is not under ### {GUIDE_HEADINGS[1]}")
                widget = text
                written[widget] = []
            elif kind == "sub" and widget is not None:
                written[widget] += _explained(text)
        if section not in sections:
            continue
        widgets = sections[section]
        errors += [f"section {section}, widget {w}: not in the reading guide" for w in widgets if w not in written]
        errors += [f"section {section}, widget {w}: in the reading guide, not on the dashboard"
                   for w in written if w not in widgets]
        for w, columns in widgets.items():
            if w in written:
                errors += [f"section {section}, widget {w}, column {c}: no `{c}`： sub-bullet"
                           for c in columns if c not in written[w]]
                errors += [f"section {section}, widget {w}, column {c}: explained, not in the table"
                           for c in written[w] if columns and c not in columns]
    if errors:
        raise ValueError(f"{name} and {GUIDE} differ:\n  " + "\n  ".join(errors))

# %%
# Examples

# Trading days (Mon-Fri) of a range, at 22:00 UTC, after the close
def _trading_days(start, end):
    day, out = start.replace(hour=22, minute=0, second=0, microsecond=0), []
    while day <= end:
        if day.weekday() < 5 and day >= start:
            out.append(day)
        day += timedelta(days=1)

    return out

# Cumulative return, drawdown and P&L of the strategy_example replay
def replay_lines(root):
    """
    Daily strategy metrics of the strategy_example replay, as the performance
    task pushes them: cumulative return compounds the daily returns, drawdown
    is the fall from the highest growth so far.

    Parameters
    ----------
    root : Path
        Repository root.

    Returns
    -------
    lines : dict of str to list of (str, float)
        CumulativeReturn, Drawdown and DailyPnl: (ISO time, value) per session.
    """

    lines = {"CumulativeReturn": [], "Drawdown": [], "DailyPnl": []}
    growth, peak = 1.0, 1.0
    with open(root / REPLAY_PNL, newline="") as f:
        for row in csv.DictReader(f):
            at = f"{row['session']}T22:00:00+00:00"
            growth *= 1 + float(row["return"])
            peak = max(peak, growth)
            lines["CumulativeReturn"].append((at, growth - 1))
            lines["Drawdown"].append((at, 1 - growth / peak))
            lines["DailyPnl"].append((at, float(row["pnl"])))

    return lines

# Example series of one metric line
def example_series(key, start, end, replay):
    """
    Example series of a metric line over a range.

    Parameters
    ----------
    key : str
        Key in LINE_EXAMPLES.
    start, end : datetime
        Range of the dashboard.
    replay : dict
        replay_lines.

    Returns
    -------
    series : list of dict
        {"label", "points"} per series; points are (ISO time, value).
    """

    spec = LINE_EXAMPLES[key]
    if spec == "replay":
        return [{"label": key, "points": replay[key]}]

    days = _trading_days(start, end)
    named = spec if isinstance(spec, dict) else {key: spec}

    return [{"label": label, "points": [(d.isoformat(), values[i % len(values)]) for i, d in enumerate(days)]}
            for label, values in named.items()]

# %%
# Reading

# Time range a dashboard opens with, e.g. -P7D
def _range(start, now):
    days = re.fullmatch(r"-P(\d+)D", start)
    if not days:
        raise ValueError(f"start {start}: only -P{{n}}D is read")

    return now - timedelta(days=int(days.group(1))), now

# Value of one Logs Insights cell: a number if it is one
def _cell(text):
    try:
        number = float(text)
    except (TypeError, ValueError):
        return text[:MAX_TEXT] if isinstance(text, str) else text

    return int(number) if number.is_integer() and "." not in text else number

# Rows of every log widget; the queries run together
def _run_queries(logs, jobs, start, end):
    started, out = {}, {}
    for key, (groups, lines) in jobs.items():
        try:
            started[key] = logs.start_query(logGroupNames=groups, startTime=int(start.timestamp()),
                                            endTime=int(end.timestamp()),
                                            queryString=TOKEN.sub(".*", "\n| ".join(lines)))["queryId"]
        except logs.exceptions.ClientError as e:
            out[key] = str(e)

    deadline = time.monotonic() + QUERY_TIMEOUT
    while len(out) < len(jobs):
        for key, query in started.items():
            if key in out:
                continue
            result = logs.get_query_results(queryId=query)
            if result["status"] in ("Complete", "Failed", "Cancelled", "Timeout"):
                out[key] = ([{c["field"]: c["value"] for c in row} for row in result["results"]]
                            if result["status"] == "Complete" else f"query {result['status']}")
        if len(out) < len(jobs):
            if time.monotonic() > deadline:
                raise TimeoutError("Logs Insights queries did not finish")
            time.sleep(POLL_SECONDS)

    return out

# Metric data queries of one widget, per Region
def _metric_queries(widget):
    properties = widget["properties"]
    by_region = {}
    for i, entry in enumerate(properties["metrics"]):
        options = _options(entry)
        query = {"Id": options.get("id", f"q{i}"), "ReturnData": options.get("visible", True)}
        period = options.get("period", properties.get("period", 300))
        if isinstance(entry[0], dict):
            # SUM(m) of one series is a number, which GetMetricData does not return: a single value reads m per
            # period instead and adds the periods up (read_dashboard), which gives the same number
            expression = options["expression"]
            if properties.get("view") == "singleValue":
                expression = re.sub(r"\bSUM\((\w+)\)", r"\1", expression)
            query |= {"Expression": expression, "Period": period}
        else:
            names = [x for x in entry[2:] if not isinstance(x, dict)]
            dimensions = [{"Name": n, "Value": v} for n, v in zip(names[::2], names[1::2])]
            query["MetricStat"] = {"Metric": {"Namespace": entry[0], "MetricName": entry[1],
                                              "Dimensions": dimensions},
                                   "Period": period, "Stat": options.get("stat", "Average")}
        if options.get("label"):
            query["Label"] = options["label"]
        by_region.setdefault(options.get("region", properties.get("region", REGION)), []).append((i, query))

    return by_region

# Series of the drawn lines of one metric widget
def _read_metric(cloudwatch, widget, start, end, replay):
    found = {}
    for region, queries in _metric_queries(widget).items():
        token, results = None, []
        while True:
            page = cloudwatch(region).get_metric_data(MetricDataQueries=[q for _, q in queries], StartTime=start,
                                                      EndTime=end, **({"NextToken": token} if token else {}))
            results += page["MetricDataResults"]
            token = page.get("NextToken")
            if not token:
                break
        ids = {q["Id"]: i for i, q in queries}
        for r in results:
            points = sorted((t.astimezone(timezone.utc).isoformat(), v) for t, v in zip(r["Timestamps"], r["Values"]))
            found.setdefault(ids[r["Id"]], []).append({"label": r.get("Label") or r["Id"], "points": points})

    lines = []
    for i, entry in enumerate(widget["properties"]["metrics"]):
        options = _options(entry)
        if not options.get("visible", True):
            continue
        key = line_key(entry)
        series = [s for s in found.get(i, []) if s["points"]]
        lines.append({"key": key, "axis": options.get("yAxis", "left"), "example": not series,
                      "series": series or example_series(key, start, end, replay)})

    return lines

# Everything one dashboard shows, read from AWS
def read_dashboard(name, body, session, now, root):
    """
    Read the data of each widget of a deployed dashboard.

    Parameters
    ----------
    name : str
        Dashboard name.
    body : dict
        Its body, as get-dashboard gives it.
    session : boto3.Session
        Session of the AWS login.
    now : datetime
        End of the range, UTC.
    root : Path
        Repository root.

    Returns
    -------
    doc : dict
        dashboard, read_at, start, from, to and sections: title and widgets
        with their data; example marks a widget or line without data.
    """

    clients = {}
    def client(service, region=REGION):
        return clients.setdefault((service, region), session.client(service, region_name=region))

    start, end = _range(body["start"], now)
    replay = replay_lines(root)
    parts = sections(body)
    jobs = {(s, w): query_parts(widget["properties"]["query"])
            for s, (_, widgets) in enumerate(parts) for w, widget in enumerate(widgets) if widget["type"] == "log"}
    rows = _run_queries(client("logs"), jobs, start, end)

    out = []
    for s, (title, widgets) in enumerate(parts):
        items = []
        for w, widget in enumerate(widgets):
            properties = widget["properties"]
            item = {"type": widget["type"], "title": properties.get("title", ""), "x": widget["x"], "y": widget["y"],
                    "width": widget["width"], "height": widget["height"]}
            if widget["type"] == "text":
                item["markdown"] = properties["markdown"]
            elif widget["type"] == "log":
                columns = query_columns(jobs[(s, w)][1])
                result = rows[(s, w)]
                found = result if isinstance(result, list) else []
                item |= {"columns": columns, "example": not found,
                         "rows": ([[_cell(r.get(c)) for c in columns] for r in found] if found
                                  else [[COLUMN_EXAMPLES[c] for c in columns]])}
                if isinstance(result, str):
                    item["error"] = result[:MAX_TEXT]
            elif widget["type"] == "metric":
                lines = _read_metric(lambda region: client("cloudwatch", region), widget, start, end, replay)
                item |= {"view": properties.get("view", "timeSeries"), "lines": lines,
                         "example": all(line["example"] for line in lines),
                         "annotations": [{"value": a["value"], "label": a.get("label", "")}
                                         for a in properties.get("annotations", {}).get("horizontal", [])]}
                if item["view"] == "singleValue":
                    # A single value's expressions are per period: their sum is the value of the whole range
                    item["values"] = [{"label": x["label"], "value": sum(v for _, v in x["points"])}
                                      for line in lines for x in line["series"]]
                    for line in lines:
                        line["series"] = [{"label": x["label"], "points": []} for x in line["series"]]
            elif widget["type"] == "alarm":
                names = [arn.split(":alarm:")[-1] for arn in properties["alarms"]]
                states = {a["AlarmName"]: a["StateValue"]
                          for a in client("cloudwatch").describe_alarms(AlarmNames=names)["MetricAlarms"]}
                item["alarms"] = [{"name": n, "state": states.get(n, "INSUFFICIENT_DATA")} for n in names]
            items.append(item)
        out.append({"title": title, "widgets": items})

    return {"dashboard": name, "read_at": now.isoformat(timespec="seconds"), "start": body["start"],
            "from": start.isoformat(timespec="seconds"), "to": end.isoformat(timespec="seconds"), "sections": out}

# Every string of a value without AWS account ids, ARN prefixes, IBKR accounts and e-mails; floats rounded
def redact(value):
    """
    Remove AWS account ids, ARN prefixes, IBKR accounts and e-mail addresses
    from every string of a value, and keep 6 significant digits of every float.

    Parameters
    ----------
    value : str, list, dict or other
        What read_dashboard gave, or a part of it.

    Returns
    -------
    value : same type
        The value with those texts removed.

    Examples
    --------
    >>> redact({"a": ["arn:aws:cloudwatch:eu-west-2:123456789012:alarm:oxs-x", "123456789012:/ecs/oxs-live"]})
    {'a': ['oxs-x', '/ecs/oxs-live']}
    >>> redact("DU1234567 at 123456789012")
    '<IBKR account> at <AWS account>'
    """

    if isinstance(value, str):
        for pattern, replacement in REDACTIONS:
            value = pattern.sub(replacement, value)
        return value
    if isinstance(value, float):
        return float(f"{value:.6g}")
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, dict):
        return {k: redact(v) for k, v in value.items()}

    return value

# %%
# Drawing

# Width of a text in Latin characters: a Chinese character is two
def _width(text):
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)

# Text cut to a width, with … at the end when cut
def _cut(text, width):
    if _width(text) <= width:
        return text
    out = ""
    for ch in text:
        if _width(out + ch) > width - 1:
            break
        out += ch

    return out + "…"

# Text broken into lines of a width; closing punctuation stays at the end of its line
def _wrap(text, width):
    lines, line = [], ""
    for word in re.findall(r"[A-Za-z0-9_./$:·+\-–()=%]+|\s|.", text):
        if _width(line + word) > width and line and word not in "、，。；：）」":
            lines.append(line.rstrip())
            line = word.lstrip()
        else:
            line += word
    lines.append(line.rstrip())

    return "\n".join(lines)

# Value as it is shown in a table cell
def _format(value):
    if value is None:
        return "-"
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, float):
        return f"{value:,.0f}" if abs(value) >= 1000 else f"{value:.4g}"
    if isinstance(value, int):
        return f"{value:,}" if abs(value) >= 10000 else str(value)

    return str(value)

# Panel of one widget with its title and the example mark; returns the area under the title, in figure fractions
def _panel(fig, page_h, widget, top):
    fig_w = fig.get_figwidth()
    x0, y0 = MARGIN + widget["x"] * UNIT_W, top + widget["y"] * UNIT_H
    w, h = widget["width"] * UNIT_W, widget["height"] * UNIT_H
    box = [(x0 + 0.05) / fig_w, 1 - (y0 + h - 0.05) / page_h, (w - 0.1) / fig_w, (h - 0.1) / page_h]
    frame = fig.add_axes(box)
    frame.set_axis_off()
    frame.add_patch(FancyBboxPatch((0, 0), 1, 1, boxstyle="round,pad=0,rounding_size=0.01",
                                   transform=frame.transAxes, facecolor=PANEL, edgecolor=GRID, linewidth=0.8))
    title = _cut(widget["title"], int(widget["width"] * CHARS_PER_UNIT * 0.8))
    frame.text(0.015, 1 - 0.1 / h, title, fontsize=7.5, fontweight="bold", color=TEXT, va="top",
               transform=frame.transAxes)
    if widget.get("example"):
        frame.text(0.985, 1 - 0.1 / h, "示例数字", fontsize=7, color="white", va="top", ha="right",
                   transform=frame.transAxes, bbox={"boxstyle": "round,pad=0.25", "facecolor": EXAMPLE, "linewidth": 0})

    return [box[0] + 0.12 / fig_w, box[1] + 0.2 / page_h, box[2] - 0.24 / fig_w, box[3] - 0.55 / page_h]

# Logs Insights table
def _draw_table(fig, inner, widget):
    ax = fig.add_axes(inner)
    ax.set_axis_off()
    columns, rows = widget["columns"], widget["rows"][:TABLE_ROWS]
    width = max(4, int(widget["width"] * CHARS_PER_UNIT / max(len(columns), 1)) - 2)
    cells = [[_cut(_format(v), width) for v in row] for row in rows]
    heads = [_cut(c, width) for c in columns]
    share = min(1.0, 0.14 * (len(cells) + 1))
    table = ax.table(cellText=cells, colLabels=heads, cellLoc="left", colLoc="left", bbox=[0, 1 - share, 1, share])
    table.auto_set_font_size(False)
    table.set_fontsize(6)
    for (r, _), cell in table.get_celld().items():
        cell.set_edgecolor(GRID)
        cell.set_linewidth(0.5)
        cell.set_facecolor("#EAF0F4" if r == 0 else "white")
        cell.get_text().set_color(TEXT)
    notes = []
    if len(widget["rows"]) > TABLE_ROWS:
        notes.append(f"共 {len(widget['rows'])} 行，只画前 {TABLE_ROWS} 行")
    if widget.get("error"):
        notes.append(f"查询出错：{widget['error']}")
    if notes:
        ax.text(0, 1 - share - 0.04, _cut("；".join(notes), int(widget["width"] * CHARS_PER_UNIT)),
                fontsize=5.5, color=MUTED, va="top", transform=ax.transAxes)

# Time series on a left and a right axis, with horizontal annotations
def _draw_series(fig, inner, widget, doc_range):
    ax = fig.add_axes(inner)
    axes, colours = {"left": ax}, iter(SERIES * 4)
    for line in widget["lines"]:
        if line["axis"] not in axes:
            axes[line["axis"]] = ax.twinx()
        for series in line["series"]:
            times = [datetime.fromisoformat(t) for t, _ in series["points"]]
            label = series["label"] + ("（示例）" if line["example"] and not widget["example"] else "")
            axes[line["axis"]].plot(times, [v for _, v in series["points"]], color=next(colours), linewidth=1.1,
                                    marker="o" if len(times) < 8 else None, markersize=2.5, label=label)
    for a in widget["annotations"]:
        ax.axhline(a["value"], color=ALARM_STATES["ALARM"], linewidth=0.8, linestyle="--")
        ax.text(0.99, a["value"], a["label"], color=ALARM_STATES["ALARM"], fontsize=5.5, va="bottom", ha="right",
                transform=ax.get_yaxis_transform())
    for axis in axes.values():
        axis.tick_params(labelsize=5.5, colors=MUTED, length=2)
        for spine in axis.spines.values():
            spine.set_color(GRID)
    ax.grid(color=GRID, linewidth=0.5)
    ax.set_xlim(datetime.fromisoformat(doc_range[0]), datetime.fromisoformat(doc_range[1]))
    ax.xaxis.set_major_locator(mdates.AutoDateLocator(maxticks=6))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%m-%d"))
    handles = [h for axis in axes.values() for h in axis.get_legend_handles_labels()[0]]
    ax.legend(handles=handles, fontsize=5.5, frameon=False, loc="upper left", ncol=3)

# Single values
def _draw_values(fig, inner, widget):
    ax = fig.add_axes(inner)
    ax.set_axis_off()
    for i, item in enumerate(widget["values"]):
        ax.text(0.02, 0.7 - i * 0.35, f"{item['value']:.2f}", fontsize=20, color=TEXT, transform=ax.transAxes)
        ax.text(0.02, 0.55 - i * 0.35, item["label"], fontsize=6.5, color=MUTED, transform=ax.transAxes, va="top")

# Alarm states
def _draw_alarms(fig, inner, widget):
    ax = fig.add_axes(inner)
    ax.set_axis_off()
    step = min(0.25, 0.95 / max(len(widget["alarms"]), 1))
    for i, alarm in enumerate(widget["alarms"]):
        ax.text(0.02, 0.95 - i * step, alarm["state"], fontsize=6, color="white", va="top", transform=ax.transAxes,
                bbox={"boxstyle": "round,pad=0.25", "facecolor": ALARM_STATES.get(alarm["state"], MUTED),
                      "linewidth": 0})
        ax.text(0.4 if widget["width"] < 12 else 0.2, 0.95 - i * step, alarm["name"], fontsize=6.5, color=TEXT,
                va="top", transform=ax.transAxes)

# Markdown text without its marks
def _draw_text(fig, inner, widget):
    ax = fig.add_axes(inner)
    ax.set_axis_off()
    text = re.sub(r"\*\*|`", "", widget["markdown"])
    wrapped = _wrap(text, int(widget["width"] * CHARS_PER_UNIT))
    ax.text(0, 1, wrapped, fontsize=6.5, color=TEXT, va="top", transform=ax.transAxes, linespacing=1.5)

# Page into the PDF, and into a PNG of the preview folder
def _save(pdf, fig, preview, number):
    pdf.savefig(fig)
    if preview:
        fig.savefig(preview / f"{number}.png", dpi=110)
    plt.close(fig)

# One section on one page
def _draw_section(pdf, doc, section, preview):
    head = 0.9
    rows = max([w["y"] + w["height"] for w in section["widgets"]] or [1])
    page_w, page_h = MARGIN * 2 + COLUMNS * UNIT_W, head + rows * UNIT_H + MARGIN
    fig = plt.figure(figsize=(page_w, page_h))
    fig.text(MARGIN / page_w, 1 - 0.35 / page_h, section["title"], fontsize=14, fontweight="bold", color=TEXT,
             va="top")
    fig.text(1 - MARGIN / page_w, 1 - 0.4 / page_h,
             f"{doc['dashboard']} 样例 · {doc['from'][:10]} 至 {doc['to'][:10]}", fontsize=7.5, color=MUTED,
             va="top", ha="right")
    draw = {"log": _draw_table, "alarm": _draw_alarms, "text": _draw_text}
    for widget in section["widgets"]:
        inner = _panel(fig, page_h, widget, head)
        if widget["type"] == "metric":
            if widget["view"] == "singleValue":
                _draw_values(fig, inner, widget)
            else:
                _draw_series(fig, inner, widget, (doc["from"], doc["to"]))
        else:
            draw[widget["type"]](fig, inner, widget)
    _save(pdf, fig, preview, section["title"][:2])

# Lines of the reading page: (indent, size, colour, bold, space above, text), all sizes in inches but the font
def _guide_lines(blocks):
    out = []
    for kind, text in blocks:
        size, colour, indent = GUIDE_STYLE[kind]
        text = re.sub(r"\*\*|`", "", text)
        mark, hang = {"bullet": ("• ", 0.12), "sub": ("– ", 0.12)}.get(kind, ("", 0.0))
        width = int((GUIDE_WIDTH - indent - hang) / (size * CHAR_EM / 72))
        above = {"h3": 0.22, "h4": 0.12, "sub": 0.01}.get(kind, 0.03)
        for i, line in enumerate(_wrap(text, width).split("\n")):
            out.append((indent + (hang if i else 0.0), size, colour, kind in ("h3", "h4"),
                        above if i == 0 else 0.0, (mark if i == 0 else "") + line))

    return out

# Reading page of one section: what it answers, how to read each widget, what to do when a value is off
def _draw_guide(pdf, doc, section, blocks, preview):
    head = 0.9
    lines = _guide_lines(blocks)
    body = sum(above + size * 1.7 / 72 for _, size, _, _, above, _ in lines)
    page_w, page_h = MARGIN * 2 + COLUMNS * UNIT_W, head + body + MARGIN
    fig = plt.figure(figsize=(page_w, page_h))
    fig.text(MARGIN / page_w, 1 - 0.35 / page_h, f"{section['title']} · 怎么看", fontsize=14, fontweight="bold",
             color=TEXT, va="top")
    fig.text(1 - MARGIN / page_w, 1 - 0.4 / page_h, f"{doc['dashboard']} 样例 · 文字在 {GUIDE}", fontsize=7.5,
             color=MUTED, va="top", ha="right")
    y = head - 0.1
    for indent, size, colour, bold, above, text in lines:
        y += above
        fig.text((MARGIN + indent) / page_w, 1 - y / page_h, text, fontsize=size, color=colour, va="top",
                 fontweight="bold" if bold else "normal")
        y += size * 1.7 / 72
    _save(pdf, fig, preview, f"{section['title'][:2]}-guide")

# How to see one strategy of one fund on the real dashboard: a line for guide_lines per step, and the filter boxes
def _subject_blocks(name, subject):
    return ([("h3", f"在 AWS CloudWatch 上只看这个策略：{subject['fund']} · {subject['strategy']}"),
             ("bullet", f"第 1 步：登录 AWS，Region 选 {REGION}（London），打开 CloudWatch → Dashboards → {name}。"),
             ("bullet", "第 2 步：在页面顶部的 5 个下拉框里，照下面选基金和策略，其他保持「全部」：")],
            [("bullet", "第 3 步：右上角选时间范围，默认是最近 90 天。"),
             ("bullet", "第 4 步：看业绩。01 节表格「PF 每个 deployment 最近一次 performance」，有净值、盈亏、累计收益、Sharpe 和回撤；"
                        "09 节表格有每个交易日的盈亏和回撤。"),
             ("bullet", f"01 节的回撤 alarm 和两张图不跟着 filter 变，总是显示全部 deployment；在图例里找 "
                        f"{subject['deployment']} 这条线。"),
             ("bullet", "每个策略在自己的 IBKR additional account 上运行，所以选了策略就是只看这个账户。"),
             ("bullet", "dashboard 显示的是策略在 IBKR paper 账户（模拟账户）上的运行结果；示例基金报告里的收益来自回测，两边的数字不会相同。")])

# First page: for a strategy dashboard first what to choose in the filters; then what the sample is, where its numbers come from, whether reading pages follow the sections, and
# the cover text of the reading guide (e.g. what to choose in the filters)
def _draw_cover(pdf, doc, preview, guided, cover):
    data = [w for s in doc["sections"] for w in s["widgets"] if w["type"] in ("log", "metric")]
    examples = sum(1 for w in data if w["example"])
    subject = SUBJECTS.get(doc["dashboard"])
    before, after = _subject_blocks(doc["dashboard"], subject) if subject else ([], [])
    height = lambda rows: sum(a + s * 1.7 / 72 for _, s, _, _, a, _ in rows)
    lines = [
        f"AWS CloudWatch dashboard {doc['dashboard']} 样例",
        f"数字来自 prod（{REGION}）上部署的 dashboard，读于 {doc['read_at'][:16].replace('T', ' ')} UTC；时间范围是 "
        f"dashboard 打开时的 {doc['start']}（{doc['from'][:10]} 至 {doc['to'][:10]}）。",
        f"每个表格运行它自己的 Logs Insights 查询，每张图读它自己的 metric。{len(data)} 个表格和图里有 {examples} 个"
        "在这段时间没有数据，标了「示例数字」，",
        "数字是 docs/render/dashboard_example/build.py 里的示例值，策略的累计收益、回撤和每日 PnL 用 strategy_example "
        "的本机重放（S01_futures_momentum/live_report/）。",
        "AWS 账号 ID、ARN、IBKR 账户号和邮箱已去掉。版式和 CloudWatch 上不完全一样，每个 metric、每个表格的每一列都画出来了。",
        *([f"每节后面一页「怎么看」：这一节回答什么问题、每个 widget 怎么看、异常时做什么；只在样例 PDF 里，文字在 {GUIDE}。"]
          if guided else []),
        *_wrap("Section：" + "、".join(s["title"] for s in doc["sections"]), 190).split("\n"),
    ]
    # Heights in inches: the title, then 0.42 per line, then the cover text of the reading guide
    extra, before, after = _guide_lines(cover), _guide_lines(before), _guide_lines(after)
    top = height(before) + FILTER_BOX + height(after) + 0.4 if subject else 0.0
    page_w = MARGIN * 2 + COLUMNS * UNIT_W
    page_h = max(6.0, 0.84 + 0.84 + top + 0.42 * (len(lines) - 1) + height(extra) + MARGIN)
    fig = plt.figure(figsize=(page_w, page_h))

    def write(rows, y):
        for indent, size, colour, bold, above, text in rows:
            y += above
            fig.text((MARGIN + indent) / page_w, 1 - y / page_h, text, fontsize=size, color=colour, va="top",
                     fontweight="bold" if bold else "normal")
            y += size * 1.7 / 72
        return y

    y = 0.84
    for i, line in enumerate(lines):
        fig.text(MARGIN / page_w, 1 - y / page_h, line, fontsize=20 if i == 0 else 9,
                 fontweight="bold" if i == 0 else "normal", color=TEXT, va="top")
        y += 0.84 if i == 0 else 0.42
        if i == 0 and subject:
            y = write(before, y - 0.3)
            step = (page_w - 2 * MARGIN - 0.3) / len(subject["filters"])
            for j, (label, value) in enumerate(subject["filters"].items()):
                left, chosen = MARGIN + 0.3 + j * step, value != "全部"
                fig.add_artist(FancyBboxPatch((left / page_w, 1 - (y + 0.85) / page_h), (step - 0.2) / page_w, 0.7 / page_h,
                                              boxstyle="square,pad=0", facecolor=PANEL, linewidth=2.0 if chosen else 0.8,
                                              edgecolor=EXAMPLE if chosen else MUTED, transform=fig.transFigure))
                fig.text((left + 0.12) / page_w, 1 - (y + 0.23) / page_h, label, fontsize=8, color=MUTED, va="top")
                fig.text((left + 0.12) / page_w, 1 - (y + 0.48) / page_h, value, fontsize=10, color=TEXT, va="top",
                         fontweight="bold" if chosen else "normal")
            y = write(after, y + FILTER_BOX) + 0.7
    write(extra, y)
    _save(pdf, fig, preview, "00")

# PDF of one dashboard
def draw(doc, path, preview=None, guide=None):
    """
    Draw the sample PDF of a dashboard: a cover page, then one page per section,
    each followed by its reading page when there is a reading guide.

    Parameters
    ----------
    doc : dict
        read_dashboard result, as saved in the .json.
    path : Path
        PDF to write.
    preview : Path or None
        Folder to also write each page into as PNG, for checking the layout.
    guide : dict of str to list of (str, str) or None
        reading_guide()[dashboard], checked by check_guide; None for no reading pages.
    """

    plt.rcParams["font.family"] = FONT_FAMILY
    plt.rcParams["pdf.fonttype"] = 42
    plt.rcParams["text.parse_math"] = False  # "$" in a text is a dollar, not mathtext
    with PdfPages(path, metadata={"Title": f"{doc['dashboard']} sample", "CreationDate": None}) as pdf:
        if preview:
            preview.mkdir(parents=True, exist_ok=True)
        _draw_cover(pdf, doc, preview, guide is not None, (guide or {}).get(COVER, []))
        for section in doc["sections"]:
            _draw_section(pdf, doc, section, preview)
            if guide is not None:
                _draw_guide(pdf, doc, section, guide[section["title"]], preview)

# %%
# Main
def main():
    """
    Read both dashboards from AWS (or the saved .json) and draw their samples.
    """

    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("root", type=Path, help="repository root")
    parser.add_argument("--from-json", action="store_true", help="redraw from the saved .json, without AWS")
    parser.add_argument("--preview", type=Path, help="also write each page as PNG into this folder")
    args = parser.parse_args()

    if not args.from_json:
        import boto3

        session = boto3.Session()
        cloudwatch = session.client("cloudwatch", region_name=REGION)
        bodies = {n: json.loads(cloudwatch.get_dashboard(DashboardName=n)["DashboardBody"]) for n in DASHBOARDS}
        check(list(bodies.values()))
        now = datetime.now(timezone.utc).replace(microsecond=0)
        for name, body in bodies.items():
            doc = redact(read_dashboard(name, body, session, now, args.root))
            (args.root / OUT_DIRS[name] / f"{name}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")

    guide = reading_guide((args.root / GUIDE).read_text())
    for name in DASHBOARDS:
        out = args.root / OUT_DIRS[name]
        doc = json.loads((out / f"{name}.json").read_text())
        if name in guide:
            check_guide(name, guide[name], [(s["title"], [(w["title"], w.get("columns", [])) for w in s["widgets"]
                                                          if w["title"]]) for s in doc["sections"]])
        draw(doc, out / f"{name}.pdf", args.preview / name if args.preview else None, guide.get(name))
        print(f"wrote {OUT_DIRS[name] / name}.pdf")


if __name__ == "__main__":
    main()
