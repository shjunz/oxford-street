"""
run-timeline.py - Draw, for each deployed strategy, when its tasks start each day and how long each step of a run takes.

Everything comes from the deployed environment, not from the repository: the EventBridge Scheduler schedules of the
group oxs (what starts, when, which task definition), the ECS task definitions (size) and the audit logs the runs
wrote to S3 (strategy/{name}/_meta/audit/, providers/{provider}/_meta/audit/: start, end and the time of each step,
oxs.runtime.timing). A strategy is deployed if one of its rebalance or performance schedules is ENABLED; only those
get a chart. Per strategy it writes

    docs/architecture/Infra_architecture/Strategy_runtime/{name}/run-timeline.json   what was read, summed up (no account ids or ARNs, AD-42)
    docs/architecture/Infra_architecture/Strategy_runtime/{name}/run-timeline.svg    the chart, drawn from the .json only

Run by `make strategy-diagrams` with an AWS login (the aws CLI is used, nothing else is needed):

    uv run --no-project python docs/architecture/Infra_architecture/Strategy_runtime/render/run-timeline.py <repo root> [--env prod] [--days 10]
    uv run --no-project python docs/architecture/Infra_architecture/Strategy_runtime/render/run-timeline.py <repo root> --from-json   # redraw only
"""

# %%
# Imports
import argparse
import json
import re
import statistics
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

# %%
# Constants

# Schedule group of every schedule (infra/deploy_config.py SCHEDULE_GROUP)
SCHEDULE_GROUP = "oxs"

# Days of audit logs read by default, and how late after its schedule a run may start (the
# Scheduler retries for 10 minutes, AD-28)
SAMPLE_DAYS = 10
MATCH_SECONDS = 600

# Output and download folders, relative to the repository root
OUT_DIR = Path("docs/architecture/Infra_architecture/Strategy_runtime")
CACHE_DIR = Path("build/run-timeline")

# Task kinds in the order they are drawn: kind -> title
KINDS = {
    "rebalance": "rebalance --submit 调仓",
    "rebalance_idle": "rebalance --submit 空跑（不是调仓时间点或不是调仓日）",
    "performance": "performance 表现评估",
    "data_update": "data_update 数据更新（所有策略共用）",
}

# Chinese names of the steps oxs.runtime.timing records; a step not listed is shown as recorded
STEP_NAMES = {
    "TK5 download records": "TK5 取回上次保存的文件",
    "TK4 connect IBKR": "TK4 连接 IB Gateway",
    "RB1–RB2 clock and calendar": "RB1–RB2 连接 IBKR、时钟和交易日历",
    "RB3–RB4 data": "RB3–RB4 补数据和取数",
    "MD1–MD3 download": "MD1–MD3 增量下载",
    "MD4–MD6 gold": "MD4–MD6 写公有 gold",
    "MD7 features": "MD7 共享特征",
    "RB5 weights": "RB5 算权重",
    "RB6 live drawdown": "RB6 实盘回撤（必要时先补跑 PF1–PF9）",
    "RB7 previous round": "RB7 核对上一轮订单",
    "RB8 account snapshot": "RB8 账户、持仓和最新价",
    "RB10–RB11 orders and checks": "RB10–RB11 生成订单和检查",
    "RB12–RB14 submit orders": "RB12–RB14 提交订单",
    "RB15 run record": "RB15 写运行记录",
    "PF1–PF3 previous round": "PF1–PF3 核对上一轮订单",
    "PF4 close positions": "PF4 收盘净值和持仓",
    "PF5–PF8 strategy P&L and attribution": "PF5–PF8 策略盈亏和收益归因",
    "PF8 reconciliation": "PF8 和 IBKR 净值对账",
    "PF9 report": "PF9 表现评估报告",
    "TK6 save files": "TK6 保存文件、写运行审计",
}

# Rows that are not steps of the program
STARTUP_ROW = "TK1–TK2 EventBridge 启动 task 到程序开始"
UNSTEPPED_ROW = "程序运行（这个版本还没记录分步耗时）"
TOTAL_ROW = "触发到结束"

# Days of week of a cron expression
DAY_NAMES = {"MON-FRI": "周一至周五", "SUN-THU": "周日至周四", "*": "每天"}

# Colours: one hue for the program's steps, gray for waiting, light steps for the longest run
INK, INK_2, GRID, SURFACE = "#191919", "#666666", "#e5e5e5", "#ffffff"
BAR, BAR_MAX = "#257de0", "#b6d5f8"
WAIT, WAIT_MAX = "#8c8c8c", "#dcdcdc"
WINDOW = "#eeeeee"
FONT = "PingFang SC, Noto Sans CJK SC, Microsoft YaHei, Helvetica, Arial, sans-serif"

# %%
# Deployment

# One aws CLI call
def _aws(args, region):
    """
    Run one aws CLI command and parse its JSON output.

    Parameters
    ----------
    args : list of str
        Arguments after `aws`.
    region : str
        AWS Region.

    Returns
    -------
    out : dict or list
        Parsed output.

    Raises
    ------
    RuntimeError
        If the command fails (no login, no permission).
    """

    done = subprocess.run(["aws", *args, "--region", region, "--output", "json"], capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"aws {' '.join(args[:2])} failed: {done.stderr.strip()}")

    return json.loads(done.stdout or "null")

# Times and days of one cron expression
def _cron(expression):
    """
    The times of day and the days of week of an EventBridge cron expression.

    Parameters
    ----------
    expression : str
        cron(minutes hours day-of-month month day-of-week year).

    Returns
    -------
    times : list of str
        "HH:MM" per start, sorted.
    days : str
        Day-of-week field, e.g. MON-FRI.

    Raises
    ------
    ValueError
        If the expression is not cron(...) or a field is not a number, list, range or step.

    Examples
    --------
    >>> _cron("cron(30 8 ? * MON-FRI *)")
    (['08:30'], 'MON-FRI')
    >>> _cron("cron(0/30 9-10 ? * MON-FRI *)")[0]
    ['09:00', '09:30', '10:00', '10:30']
    """

    match = re.fullmatch(r"cron\((\S+) (\S+) \S+ \S+ (\S+) \S+\)", expression)
    if not match:
        raise ValueError(f"not a cron expression: {expression}")

    def values(field, top):
        out = set()
        for part in field.split(","):
            base, _, step = part.partition("/")
            if base == "*":
                first, last = 0, top
            elif "-" in base:
                first, last = (int(x) for x in base.split("-"))
            else:
                first = int(base)
                last = top if step else first
            out.update(range(first, last + 1, int(step or 1)))
        return sorted(out)

    minutes, hours, days = values(match[1], 59), values(match[2], 23), match[3]

    return [f"{h:02d}:{m:02d}" for h in hours for m in minutes], days

# Schedules of the group, with what each one starts
def read_schedules(region):
    """
    Every schedule of SCHEDULE_GROUP, read with get-schedule.

    Parameters
    ----------
    region : str
        AWS Region.

    Returns
    -------
    schedules : list of dict
        name, state, kind (rebalance, performance, data_update, gateway_start, gateway_stop or other),
        strategy or provider, times ("HH:MM"), days, timezone and task (family:revision); sorted by name.
    """

    names = _aws(["scheduler", "list-schedules", "--group-name", SCHEDULE_GROUP, "--query", "Schedules[].Name"],
                 region)
    out = []
    for name in sorted(names or []):
        x = _aws(["scheduler", "get-schedule", "--group-name", SCHEDULE_GROUP, "--name", name], region)
        times, days = _cron(x["ScheduleExpression"])
        target = json.loads(x["Target"].get("Input") or "{}")
        item = {"name": name, "state": x["State"], "kind": "other", "times": times, "days": days,
                "timezone": x.get("ScheduleExpressionTimezone", "UTC")}

        # RunTask: the command says what runs; only the family:revision of the task definition is kept
        if x["Target"]["Arn"].endswith(":ecs:runTask"):
            command = target["Overrides"]["ContainerOverrides"][0]["Command"]
            item["task"] = target["TaskDefinition"].rsplit("/", 1)[-1]
            if command[2:3] == ["oxs.live"] and command[3] in ("rebalance", "performance"):
                item.update(kind=command[3], strategy=command[4])
            elif command[2].startswith("oxs.etl.provider."):
                item.update(kind="data_update", provider=command[2].split(".")[3])

        # UpdateService of the gateway: start or stop of a window (AD-55)
        elif x["Target"]["Arn"].endswith(":ecs:updateService"):
            item["kind"] = "gateway_start" if target.get("DesiredCount") else "gateway_stop"
        out.append(item)

    return out

# Size of each task definition the schedules start
def read_task_sizes(schedules, region):
    """
    CPU, memory and architecture of every task definition a schedule starts.

    Parameters
    ----------
    schedules : list of dict
        Output of read_schedules.
    region : str
        AWS Region.

    Returns
    -------
    sizes : dict
        family:revision -> {"cpu": vCPU units, "memory": MiB, "arch": CPU architecture}.
    """

    sizes = {}
    for task in sorted({s["task"] for s in schedules if "task" in s}):
        d = _aws(["ecs", "describe-task-definition", "--task-definition", task], region)["taskDefinition"]
        sizes[task] = {"cpu": int(d["cpu"]), "memory": int(d["memory"]),
                       "arch": (d.get("runtimePlatform") or {}).get("cpuArchitecture", "X86_64")}

    return sizes

# Audit logs of one folder since a day
def read_audits(bucket, prefix, region, cache, since):
    """
    The audit logs under s3://{bucket}/{prefix}_meta/audit/ whose run started on or after `since`, copied
    into `cache` first (aws s3 sync).

    Parameters
    ----------
    bucket : str
        S3 bucket.
    prefix : str
        Folder, e.g. strategy/strategy_example/.
    region : str
        AWS Region.
    cache : Path
        Local folder for the copies.
    since : datetime.date
        First run date kept (UTC).

    Returns
    -------
    audits : list of dict
        Parsed audit logs, by run_id.

    Raises
    ------
    RuntimeError
        If the copy fails.
    """

    folder = cache / prefix / "_meta" / "audit"
    folder.mkdir(parents=True, exist_ok=True)
    done = subprocess.run(["aws", "s3", "sync", f"s3://{bucket}/{prefix}_meta/audit/", str(folder),
                           "--region", region, "--only-show-errors"], capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"aws s3 sync {prefix} failed: {done.stderr.strip()}")
    first = f"{since:%Y%m%d}"

    return [json.loads(p.read_text()) for p in sorted(folder.glob("*.json")) if p.stem[:8] >= first]

# %%
# Runs

# Kind of run an audit log is
def _run_kind(audit):
    """
    The kind of a run from its command: rebalance --submit (rebalance, or rebalance_idle when it wrote no run
    record), performance or data_update; None for a manual command (dry run, status, backtest).

    Parameters
    ----------
    audit : dict
        Audit log.

    Returns
    -------
    kind : str or None
        A key of KINDS.

    Examples
    --------
    >>> _run_kind({"command": "python -m oxs.live rebalance s --submit", "run_record": None})
    'rebalance_idle'
    >>> _run_kind({"command": "python -m oxs.live rebalance s", "run_record": "x"}) is None
    True
    """

    words = audit["command"].split()
    if words[2:4] == ["oxs.live", "rebalance"] and "--submit" in words:
        return "rebalance" if audit.get("run_record") else "rebalance_idle"
    if words[2:4] == ["oxs.live", "performance"]:
        return "performance"
    if words[2:3] and words[2].startswith("oxs.etl.provider."):
        return "data_update"

    return None

# Whether a cron day-of-week field includes a weekday
def _day_matches(days, weekday):
    """
    True if the day-of-week field of a cron expression includes `weekday`.

    Parameters
    ----------
    days : str
        Day-of-week field: *, ?, a name, a range or a list (MON-FRI, SUN-THU, SAT,SUN).
    weekday : int
        Python weekday, Monday = 0.

    Returns
    -------
    matches : bool
        True if the field includes `weekday`.

    Examples
    --------
    >>> _day_matches("MON-FRI", 4), _day_matches("MON-FRI", 5), _day_matches("SUN-THU", 6)
    (True, False, True)
    """

    if days in ("*", "?"):
        return True
    names = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
    for part in days.split(","):
        first, _, last = part.partition("-")
        a, b = names.index(first), names.index(last or first)
        span = range(a, b + 1) if a <= b else [*range(a, 7), *range(0, b + 1)]
        if weekday in span:
            return True

    return False

# Schedule time a run belongs to
def _fire_time(started, schedules):
    """
    The latest start of one of `schedules` at most MATCH_SECONDS before `started`.

    Parameters
    ----------
    started : datetime
        Run start, UTC.
    schedules : list of dict
        ENABLED schedules of the run's kind.

    Returns
    -------
    fire : datetime or None
        The schedule's start, UTC; None if no schedule started the run (a manual run).
    """

    best = None
    for s in schedules:
        zone = ZoneInfo(s["timezone"])
        local = started.astimezone(zone)
        for day in (local.date(), local.date() - timedelta(days=1)):
            if not _day_matches(s["days"], day.weekday()):
                continue
            for t in s["times"]:
                fire = datetime.combine(day, datetime.strptime(t, "%H:%M").time(), tzinfo=zone)
                fire = fire.astimezone(timezone.utc)
                if 0 <= (started - fire).total_seconds() <= MATCH_SECONDS and (best is None or fire > best):
                    best = fire

    return best

# Runs of one strategy, matched to their schedules
def match_runs(audits, schedules):
    """
    Each scheduled run with the schedule time that started it.

    Parameters
    ----------
    audits : list of dict
        Audit logs of the strategy and of the data updates.
    schedules : list of dict
        ENABLED schedules of the strategy and of the data updates.

    Returns
    -------
    runs : list of dict
        kind, run_id, fire (ISO UTC), startup (seconds from the schedule to the program's start), total (seconds
        the program ran), exit_code and steps; per run started by a schedule.
    manual : int
        Runs no schedule started (dry runs, re-runs by hand).
    """

    runs, manual = [], 0
    for a in audits:
        kind = _run_kind(a)
        if kind is None:
            manual += 1
            continue
        started = datetime.fromisoformat(a["started_at"])
        finished = datetime.fromisoformat(a["finished_at"])
        base = "rebalance" if kind.startswith("rebalance") else kind
        fire = _fire_time(started, [s for s in schedules if s["kind"] == base])
        if fire is None:
            manual += 1
            continue
        runs.append({"kind": kind, "run_id": a["run_id"], "fire": fire.isoformat(),
                     "startup": (started - fire).total_seconds(), "total": (finished - started).total_seconds(),
                     "exit_code": a["exit_code"], "steps": a.get("steps", [])})

    return runs, manual

# Rows of one task's waterfall
def task_rows(runs):
    """
    Median start and length of each step over the runs, seconds from the schedule's start; a step is
    summed up over the runs that have it.

    Parameters
    ----------
    runs : list of dict
        Runs of one kind (match_runs).

    Returns
    -------
    rows : list of dict
        label, depth, wait (True for the time before the program starts), offset (median start),
        median and longest (seconds), runs (how many runs have the step); in start order, the total last.
    """

    startup = [r["startup"] for r in runs]
    rows = [{"label": STARTUP_ROW, "depth": 0, "wait": True, "offset": 0.0, "median": statistics.median(startup),
             "longest": max(startup), "runs": len(runs)}]

    # Steps of the runs that recorded them; older runs only have their total
    stepped = [r for r in runs if r["steps"]]
    if stepped:
        groups = {}
        for r in stepped:
            for s in r["steps"]:
                groups.setdefault((s["step"], s["depth"]), []).append((r["startup"] + s["offset"], s["seconds"]))
        steps = [{"label": STEP_NAMES.get(step, step), "depth": depth, "wait": False,
                  "offset": statistics.median(o for o, _ in xs), "median": statistics.median(x for _, x in xs),
                  "longest": max(x for _, x in xs), "runs": len(xs)} for (step, depth), xs in groups.items()]
        rows += sorted(steps, key=lambda x: (x["offset"], x["depth"]))
    else:
        total = [r["total"] for r in runs]
        rows.append({"label": UNSTEPPED_ROW, "depth": 0, "wait": False, "offset": statistics.median(startup),
                     "median": statistics.median(total), "longest": max(total), "runs": len(runs)})
    end = [r["startup"] + r["total"] for r in runs]
    rows.append({"label": TOTAL_ROW, "depth": 0, "wait": False, "total": True, "offset": 0.0,
                 "median": statistics.median(end), "longest": max(end), "runs": len(runs)})

    return rows

# Everything one strategy's chart shows
def strategy_summary(name, env, schedules, sizes, audits, days, read_at):
    """
    The deployment and the timing of one strategy, as written to run-timeline.json.

    Parameters
    ----------
    name : str
        Strategy name.
    env : str
        Environment name (cdk.json).
    schedules : list of dict
        Every schedule of the group (read_schedules).
    sizes : dict
        Task sizes (read_task_sizes).
    audits : list of dict
        Audit logs of the strategy and of the data updates.
    days : int
        Days of audit logs read.
    read_at : datetime
        Time the deployment was read, UTC.

    Returns
    -------
    summary : dict
        strategy, env, read_at, sample, schedules (of this strategy, the data updates and the gateway windows),
        tasks (task sizes), runs (per kind: count, stepped, failed, rows).
    """

    mine = [s for s in schedules if s["state"] == "ENABLED"
            and (s.get("strategy") == name or s["kind"] in ("data_update", "gateway_start", "gateway_stop"))]
    runs, manual = match_runs(audits, mine)
    dates = sorted(r["fire"][:10] for r in runs)
    kinds = {}
    for kind in KINDS:
        some = [r for r in runs if r["kind"] == kind]
        if some:
            kinds[kind] = {"count": len(some), "stepped": sum(bool(r["steps"]) for r in some),
                           "failed": sum(r["exit_code"] not in (0, 1) for r in some), "rows": task_rows(some)}

    return {"strategy": name, "env": env, "read_at": read_at.isoformat(timespec="seconds"),
            "sample": {"days": days, "first": dates[0] if dates else None, "last": dates[-1] if dates else None,
                       "runs": len(runs), "manual": manual},
            "schedules": mine,
            "tasks": {t: sizes[t] for t in sorted({s["task"] for s in mine if "task" in s})},
            "runs": kinds}

# %%
# Chart

# Text element
def _text(x, y, text, size=12, color=INK, anchor="start", weight="normal"):
    """
    One SVG text element.

    Parameters
    ----------
    x, y : float
        Position of the baseline.
    text : str
        Text, escaped here.
    size : int
        Font size in px.
    color : str
        Fill.
    anchor : str
        text-anchor.
    weight : str
        font-weight.

    Returns
    -------
    svg : str
        The element.
    """

    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{color}" text-anchor="{anchor}" '
            f'font-weight="{weight}">{escape(text)}</text>')

# Seconds as text
def _seconds(value):
    """
    Seconds for a label: one decimal below 10 s, whole seconds below 2 minutes, else minutes and seconds.

    Parameters
    ----------
    value : float
        Seconds.

    Returns
    -------
    text : str
        e.g. 3.4 s, 52 s, 2 min 05 s.

    Examples
    --------
    >>> _seconds(3.44), _seconds(52.2), _seconds(125)
    ('3.4 s', '52 s', '2 min 05 s')
    """

    if value < 10:
        return f"{value:.1f} s"
    if value < 120:
        return f"{value:.0f} s"

    return f"{int(value // 60)} min {int(value % 60):02d} s"

# Round axis step
def _nice_step(span, ticks=6):
    """
    A round step for about `ticks` ticks over `span`.

    Parameters
    ----------
    span : float
        Axis length in data units.
    ticks : int
        Wanted tick count.

    Returns
    -------
    step : float
        1, 2 or 5 times a power of ten.

    Examples
    --------
    >>> _nice_step(58), _nice_step(7), _nice_step(900)
    (10, 2, 200)
    """

    raw = max(span, 1e-9) / ticks
    power = 1.0
    while power * 10 <= raw:
        power *= 10
    for m in (1, 2, 5, 10):
        if raw <= m * power:
            step = m * power
            return int(step) if step >= 1 else step

    return 10 * power

# Minutes after midnight of "HH:MM"
def _minutes(hhmm):
    """
    Minutes after midnight.

    Parameters
    ----------
    hhmm : str
        "HH:MM".

    Returns
    -------
    minutes : int
        Minutes after midnight.
    """

    h, m = hhmm.split(":")

    return int(h) * 60 + int(m)

# Day strip: every start of one day
def _day_strip(summary, left, plot_l, plot_r, y):
    """
    SVG elements of the day strip: the gateway windows and every start of each task.

    Parameters
    ----------
    summary : dict
        Output of strategy_summary.
    left, plot_l, plot_r : float
        Left edge of the labels, and of the plot.
    y : float
        Top of the strip.

    Returns
    -------
    out : list of str
        SVG elements.
    y : float
        Bottom of the strip.
    """

    schedules = summary["schedules"]
    out = []
    zone = schedules[0]["timezone"] if schedules else "UTC"
    days = sorted({s["days"] for s in schedules if s["kind"] in ("rebalance", "performance")})
    out.append(_text(left, y, f"每天几点触发（{zone}，" + "、".join(DAY_NAMES.get(d, d) for d in days)
                     + "；不是交易日或不是调仓日时，程序启动后直接结束）", 14, weight="bold"))
    starts = [_minutes(t) for s in schedules for t in s["times"]]
    lo, hi = (min(starts) // 60 * 60, -(-(max(starts) + 1) // 60) * 60) if starts else (0, 1440)

    def x_of(m):
        return plot_l + (m - lo) / (hi - lo) * (plot_r - plot_l)

    strip = [("gateway", "ib-gateway 运行窗口"), ("rebalance", "rebalance --submit"),
             ("performance", "performance"), ("data_update", "data_update（所有策略共用）")]
    totals = {k: v["rows"][-1]["median"] for k, v in summary["runs"].items()}
    top = y + 14
    bottom = top + len(strip) * 30 + 6
    for m in range(lo, hi + 1, 60):
        out.append(f'<line x1="{x_of(m):.1f}" y1="{top}" x2="{x_of(m):.1f}" y2="{bottom}" stroke="{GRID}"/>')
        out.append(_text(x_of(m), bottom + 14, f"{m // 60:02d}:00", 11, INK_2, "middle"))
    for i, (kind, label) in enumerate(strip):
        cy = top + 18 + i * 30
        out.append(_text(left, cy + 4, label, 12))

        # Gateway windows (paper phase, AD-55)
        if kind == "gateway":
            ons = sorted(t for s in schedules if s["kind"] == "gateway_start" for t in s["times"])
            offs = sorted(t for s in schedules if s["kind"] == "gateway_stop" for t in s["times"])
            for a, b in zip(ons, offs):
                x0, x1 = x_of(_minutes(a)), x_of(_minutes(b))
                out.append(f'<rect x="{x0:.1f}" y="{cy - 9}" width="{x1 - x0:.1f}" height="18" rx="4" '
                           f'fill="{WINDOW}" stroke="#c8c8c8"><title>ib-gateway {a}–{b}</title></rect>')
            text = "、".join(f"{a}–{b}" for a, b in zip(ons, offs)) if ons else "全天运行"
            out.append(_text(plot_r + 12, cy + 4, text, 12, INK_2))
            continue

        # One block per start, as wide as the median schedule-to-end time
        times = sorted({t for s in schedules if s["kind"] == kind for t in s["times"]})
        long = max(totals.get(kind, 0), totals.get("rebalance_idle", 0) if kind == "rebalance" else 0)
        px = max(2.0, long / 60 / (hi - lo) * (plot_r - plot_l))
        for t in times:
            out.append(f'<rect x="{x_of(_minutes(t)):.1f}" y="{cy - 9}" width="{px:.1f}" height="18" rx="1" '
                       f'fill="{BAR}"><title>{kind} {t}</title></rect>')
        gaps = [b - a for a, b in zip(map(_minutes, times), map(_minutes, times[1:]))]
        every = f"，最短相隔 {min(gaps)} 分钟" if gaps else ""
        span = f"{times[0]}–{times[-1]}" if len(times) > 1 else (times[0] if times else "没有部署")
        out.append(_text(plot_r + 12, cy + 4, f"{len(times)} 次/天 · {span}{every}", 12, INK_2))
    y = bottom + 34
    out.append(_text(left, y, "蓝色块的宽度 = 触发到结束的中位耗时，太窄时画成 2 px。", 11, INK_2))

    return out, y

# Waterfall of one task kind
def _waterfall(title, info, left, plot_l, plot_r, y):
    """
    SVG elements of one waterfall: a row per step, seconds from the schedule's start.

    Parameters
    ----------
    title : str
        Task title.
    info : dict
        One entry of the summary's runs.
    left, plot_l, plot_r : float
        Left edge of the labels, and of the plot.
    y : float
        Baseline of the title.

    Returns
    -------
    out : list of str
        SVG elements.
    y : float
        Bottom of the waterfall.
    """

    rows = info["rows"]
    note = f"{info['count']} 次运行，{info['stepped']} 次有分步耗时"
    if info["failed"]:
        note += f"，{info['failed']} 次异常退出"
    out = [_text(left, y, f"{title}：每个环节从 EventBridge 触发起算的时间（{note}）", 14, weight="bold")]
    end = max(r["offset"] + r["longest"] for r in rows)
    step = _nice_step(end)
    axis_end = -(-end // step) * step

    def xs(sec):
        return plot_l + sec / axis_end * (plot_r - plot_l)

    top, row_h = y + 24, 22
    bottom = top + len(rows) * row_h + 4
    tick = 0
    while tick <= axis_end + 1e-9:
        out.append(f'<line x1="{xs(tick):.1f}" y1="{top}" x2="{xs(tick):.1f}" y2="{bottom}" stroke="{GRID}"/>')
        out.append(_text(xs(tick), bottom + 14, _seconds(tick) if tick else "0", 11, INK_2, "middle"))
        tick += step
    for x, head in [(12, "中位"), (92, "最长"), (172, "次数")]:
        out.append(_text(plot_r + x, top - 4, head, 11, INK_2))
    for i, r in enumerate(rows):
        cy = top + 4 + i * row_h + row_h / 2
        bold = "bold" if r.get("total") else "normal"
        out.append(_text(left + 14 * r["depth"], cy + 4, r["label"], 12, INK, weight=bold))
        solid, light = (WAIT, WAIT_MAX) if r["wait"] else (BAR, BAR_MAX)
        x0, h = xs(r["offset"]), 6 if r["depth"] else 12
        tip = escape(f'{r["label"]}：中位 {_seconds(r["median"])}，最长 {_seconds(r["longest"])}，{r["runs"]} 次')
        for color, sec in [(light, r["longest"]), (solid, r["median"])]:
            out.append(f'<rect x="{x0:.1f}" y="{cy - h / 2:.1f}" width="{max(1.5, xs(sec) - plot_l):.1f}" '
                       f'height="{h}" rx="3" fill="{color}"><title>{tip}</title></rect>')
        out.append(_text(plot_r + 12, cy + 4, _seconds(r["median"]), 12, INK, weight=bold))
        out.append(_text(plot_r + 92, cy + 4, _seconds(r["longest"]), 12, INK_2))
        out.append(_text(plot_r + 172, cy + 4, str(r["runs"]), 12, INK_2))

    return out, bottom + 14

# The whole chart
def draw(summary):
    """
    The chart of one strategy: a day strip with every start, then one waterfall per task kind.

    Parameters
    ----------
    summary : dict
        Output of strategy_summary.

    Returns
    -------
    svg : str
        SVG document.
    """

    width, left = 1280, 24
    plot_l, plot_r = left + 340, width - 320
    out, y = [], 34

    # Title and where the numbers come from
    sample = summary["sample"]
    period = f"{sample['first']} 至 {sample['last']}" if sample["first"] else "还没有运行"
    sizes = " · ".join(f"{t}：{v['cpu'] / 1024:g} vCPU / {v['memory'] / 1024:g} GB {v['arch']}"
                       for t, v in summary["tasks"].items())
    out.append(_text(left, y, f"{summary['strategy']} · 每天的触发时间和每次运行的耗时", 18, weight="bold"))
    out.append(_text(left, y + 22, f"环境 {summary['env']} · 读取于 {summary['read_at'][:16].replace('T', ' ')} UTC"
                     f" · 样本：最近 {sample['days']} 天由 EventBridge 触发的 {sample['runs']} 次运行（{period}）"
                     f"，手动运行 {sample['manual']} 次不计入", 12, INK_2))
    out.append(_text(left, y + 40, f"实际部署的 ECS task definition · {sizes}", 12, INK_2))
    y += 76

    # Day strip, then one waterfall per task kind
    part, y = _day_strip(summary, left, plot_l, plot_r, y)
    out += part
    for kind, title in KINDS.items():
        if kind in summary["runs"]:
            part, y = _waterfall(title, summary["runs"][kind], left, plot_l, plot_r, y + 40)
            out += part

    # Key and sources
    y += 30
    x = left
    for color, text in [(BAR, "程序里的环节：中位耗时"), (BAR_MAX, "最长的一次"),
                        (WAIT, "等待：EventBridge 启动 task、拉 image、启动容器")]:
        out.append(f'<rect x="{x}" y="{y - 10}" width="14" height="10" rx="2" fill="{color}"/>')
        out.append(_text(x + 20, y, text, 12, INK_2))
        x += 40 + 13 * len(text)
    out.append(_text(left, y + 20, "细条 = 在上一个粗条的环节里面运行的环节。数据：EventBridge Scheduler（schedule group "
                     "oxs）、ECS task definition、S3 上每次运行的 _meta/audit/*.json；make strategy-diagrams 重新生成。",
                     11, INK_2))
    y += 40
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{y}" viewBox="0 0 {width} {y}" '
            f'font-family="{FONT}">')

    return "\n".join([head, f'<rect width="{width}" height="{y}" fill="{SURFACE}"/>', *out, "</svg>"]) + "\n"

# %%
# Command line
def main(argv=None):
    """
    Read the deployment and the audit logs, then write run-timeline.json and run-timeline.svg per deployed
    strategy; with --from-json only redraw the SVGs from the saved .json files.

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
    parser.add_argument("--env", default="prod", help="environment of infra/cdk.json (default prod)")
    parser.add_argument("--days", type=int, default=SAMPLE_DAYS, help=f"days of runs (default {SAMPLE_DAYS})")
    parser.add_argument("--from-json", action="store_true", help="only redraw the SVGs from the saved .json files")
    args = parser.parse_args(argv)
    out_dir = args.root / OUT_DIR

    # Redraw only
    if args.from_json:
        for path in sorted(out_dir.glob("*/run-timeline.json")):
            path.with_suffix(".svg").write_text(draw(json.loads(path.read_text())), encoding="utf-8")
            print(f"drawn {path.with_suffix('.svg').relative_to(args.root)}")
        return 0

    # Deployment of the environment
    env = json.loads((args.root / "infra" / "cdk.json").read_text())["context"]["environments"][args.env]
    region, bucket = env["region"], env["bucket_name"]
    read_at = datetime.now(timezone.utc)
    schedules = read_schedules(region)
    sizes = read_task_sizes(schedules, region)
    deployed = sorted({s["strategy"] for s in schedules
                       if s["kind"] in ("rebalance", "performance") and s["state"] == "ENABLED"})
    print(f"{args.env}: {len(schedules)} schedules, deployed strategies: {', '.join(deployed) or 'none'}")

    # Audit logs: the data updates once, each strategy's own
    since = (read_at - timedelta(days=args.days)).date()
    cache = args.root / CACHE_DIR / args.env
    providers = sorted({s["provider"] for s in schedules if s["kind"] == "data_update" and s["state"] == "ENABLED"})
    shared = [a for p in providers for a in read_audits(bucket, f"providers/{p}/", region, cache, since)]
    for name in deployed:
        audits = read_audits(bucket, f"strategy/{name}/", region, cache, since) + shared
        summary = strategy_summary(name, args.env, schedules, sizes, audits, args.days, read_at)
        folder = out_dir / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "run-timeline.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
                                                  encoding="utf-8")
        (folder / "run-timeline.svg").write_text(draw(summary), encoding="utf-8")
        print(f"{name}: {summary['sample']['runs']} runs -> {(folder / 'run-timeline.svg').relative_to(args.root)}")

    # Folders of strategies that are no longer deployed are left for a person to remove
    stale = sorted(p.parent.name for p in out_dir.glob("*/run-timeline.json") if p.parent.name not in deployed)
    if stale:
        print(f"WARNING not deployed any more, chart left as it was: {', '.join(stale)}", file=sys.stderr)

    return 0

if __name__ == "__main__":
    sys.exit(main())
