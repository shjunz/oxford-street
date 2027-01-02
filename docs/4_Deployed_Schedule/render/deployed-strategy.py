"""
deployed-strategy.py - Draw, for each deployed strategy and agent schedule, when it runs and how long each step takes.

Everything comes from the deployed environment, not from the repository: the EventBridge Scheduler schedules of the
groups oxs-live-sg and oxs-research-sg (what starts, when, which task definition), the ECS task definitions (size) and
the audit logs the runs wrote to S3 (strategy/{name}/_meta/audit/, providers/{provider}/_meta/audit/,
research/_meta/audit/: start, end and the time of each step, oxs.runtime.timing). A strategy is deployed if one of its
rebalance or performance schedules is ENABLED; only those get charts, one folder per mode of its deployments
(strategy/deployments.yaml: paper -> Paper, live -> Live). The ENABLED schedules listed in AGENTS get the same charts,
one folder per schedule. The charts are read by researchers, so their text names no AWS service. Per folder,
Strategy/{name}/{Paper|Live}/ or Agent/{agent}/{schedule}/, it writes

    docs/4_Deployed_Schedule/{folder}/run-timeline.json      what was read, summed up (no account ids or ARNs, AD-42)
    docs/4_Deployed_Schedule/{folder}/1-daily-schedule.svg   chart 1: when each command runs on a trading day
    docs/4_Deployed_Schedule/{folder}/2-run-duration.svg     chart 2: how long each step of a run takes

The charts are drawn from the .json only; a new chart is one more entry in CHARTS.

Run by `make strategy-diagrams` with an AWS login (the aws CLI is used, nothing else is needed):

    uv run --no-project python docs/4_Deployed_Schedule/render/deployed-strategy.py <repo root> [--env prod] [--days 10]
    uv run --no-project python docs/4_Deployed_Schedule/render/deployed-strategy.py <repo root> --from-json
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

# Schedule groups read (infra/deploy_config.py SCHEDULE_GROUP, RESEARCH_SCHEDULE_GROUP)
SCHEDULE_GROUPS = ("oxs-live-sg", "oxs-research-sg")

# Days of audit logs read by default, and how late after its schedule a run may start (the
# Scheduler retries for 10 minutes, AD-28)
SAMPLE_DAYS = 10
MATCH_SECONDS = 600

# Output and download folders, relative to the repository root
OUT_DIR = Path("docs/4_Deployed_Schedule")
CACHE_DIR = Path("build/run-timeline")

# Data update modules (command `python -m {module}`): the run kind and the provider each one downloads; the
# last one is the name of workflow_md before OXQ-67-18, still in older audit logs
DATA_UPDATE_MODULES = {
    "oxs.etl.workflow.workflow_md": ("data_update", "ibkr"),
    "oxs.etl.workflow.workflow_fn": ("news_update", "fed"),
    "oxs.etl.provider.ibkr.pipeline": ("data_update", "ibkr"),
}

# Module of the economic hypotheses (oxs-research)
HYPOTHESIS_MODULE = "oxs.agent_hypothesis"

# Agent schedules drawn: agent -> schedule name on AWS -> (folder of its charts, named like its workflow in
# docs/3_architecture/System_architecture/C2_Container/9_Workflows/3_AWS/; S3 folder whose _meta/audit/ holds its audit logs)
AGENTS = {"News": {"oxs-data-update-fed": ("FN_FedNews", "providers/fed/"), "oxs-research": ("HY_Hypothesis", "research/")}}

# Deployments and their mode, and the folder each mode's charts go to
DEPLOYMENTS = Path("strategy/deployments.yaml")
MODE_DIRS = {"paper": "Paper", "live": "Live"}

# Run kinds in the order chart 2 draws them: kind -> title, starting with the workflow
KINDS = {
    "rebalance": "RB 调仓",
    "rebalance_idle": "RB 调仓空跑：不是调仓日，或过了调仓时间窗口，不下单",
    "performance": "PF 表现评估",
    "data_update": "MD 行情数据更新（所有策略共用）",
    "daily_sim": "DS 每日仿真",
    "news_update": "FN Fed 新闻下载",
    "hypothesis": "HY 经济假设",
}

# Rows of chart 1: kind -> name, what one run does
DAY_ROWS = {
    "rebalance": ("RB 调仓", "取数、算权重、检查后下单"),
    "performance": ("PF 表现评估", "核对成交、算当天盈亏、写报告"),
    "data_update": ("MD 行情数据更新", "下载当天行情、算共享特征（所有策略共用）"),
    "daily_sim": ("DS 每日仿真", "用当天行情算策略的理论表现，不连 IBKR"),
    "news_update": ("FN Fed 新闻下载", "下载并保存 Fed 新闻，不调用 LLM"),
    "hypothesis": ("HY 经济假设", "LLM 写新闻摘要，再由多个 agent 提出假设"),
}

# Chinese names of the time zones of the schedules
ZONE_NAMES = {"America/Chicago": "芝加哥时间", "America/New_York": "纽约时间", "Europe/London": "英国时间",
              "UTC": "UTC"}

# Time zone chart 1 shows the times in: the team works in the UK
DISPLAY_ZONE = "Europe/London"

# Chinese names of the steps oxs.runtime.timing records; a step not listed is shown as recorded
STEP_NAMES = {
    "TK5 download records": "TK5 取回上次保存的记录",
    "TK4 connect IBKR": "TK4 连接 IBKR",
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
    "DS1.3 gold": "DS1.3 读公有 gold",
    "DS1.4 weights": "DS1.4 算权重",
    "DS1.5 simulation": "DS1.5 仿真",
    "DS2 save": "DS2 保存当天的结果",
    "FN1 download": "FN1 下载新闻",
    "FN2 save": "FN2 保存新闻和目录",
    "HY1 read news and hypotheses": "HY1 读新闻和以前的假设",
    "HY2 filter and summarise": "HY2 LLM 筛选新闻、写摘要",
    "HY3 save summaries": "HY3 保存摘要",
    "HY2 propose hypotheses": "HY2 agent 提出经济假设",
    "HY3 save hypotheses": "HY3 保存经济假设",
    "TK6 save files": "TK6 保存记录",
}

# Step names of runs from before the steps were numbered by scenario (OXQ-67-13): old name -> current name
OLD_STEPS = {
    "⑦–⑧ clock and calendar": "RB1–RB2 clock and calendar",
    "⑨–⑫ data": "RB3–RB4 data",
    "⑨–⑪.1 download": "MD1–MD3 download",
    "⑪.2–⑪.4 gold": "MD4–MD6 gold",
    "⑪.5 features": "MD7 features",
    "⑬ weights": "RB5 weights",
    "⑱ live drawdown": "RB6 live drawdown",
    "⑯ previous round": "RB7 previous round",
    "⑰ account snapshot": "RB8 account snapshot",
    "⑲–⑳ orders and checks": "RB10–RB11 orders and checks",
    "㉑–㉓ submit orders": "RB12–RB14 submit orders",
    "㉔ run record": "RB15 run record",
    "㉕.1–㉕.3 previous round": "PF1–PF3 previous round",
    "㉕.4 close positions": "PF4 close positions",
    "㉖ strategy P&L and attribution": "PF5–PF8 strategy P&L and attribution",
    "㉗ report": "PF9 report",
    "㉘.4 connect IBKR": "TK4 connect IBKR",
    "㉘.5 download records": "TK5 download records",
    "㉙ save files": "TK6 save files",
    "②.3 read news and hypotheses": "HY1 read news and hypotheses",
    "②.4 filter and summarise": "HY2 filter and summarise",
    "②.5 save summaries": "HY3 save summaries",
    "②.4 propose hypotheses": "HY2 propose hypotheses",
    "②.5 save hypotheses": "HY3 save hypotheses",
}

# Steps drawn last, in this order: a run that stops early saves early and pulls their median start forward
LAST_STEPS = ("HY3 save hypotheses", "TK6 save files")

# Rows that are not steps of the program
STARTUP_ROW = "等待启动（触发到程序开始）"
UNSTEPPED_ROW = "程序运行（这个版本还没记录分步耗时）"
TOTAL_ROW = "触发到结束"

# Days of week of a cron expression
DAY_NAMES = {"MON-FRI": "周一至周五", "SUN-THU": "周日至周四", "*": "每天"}

# Colours: one hue for the program's steps, gray for waiting, light steps for the longest run
INK, INK_2, GRID, SURFACE = "#191919", "#666666", "#e5e5e5", "#ffffff"
BAR, BAR_MAX = "#257de0", "#b6d5f8"
WAIT, WAIT_MAX = "#8c8c8c", "#dcdcdc"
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

# Schedules of the groups, with what each one starts
def read_schedules(region):
    """
    Every schedule of SCHEDULE_GROUPS, read with get-schedule.

    Parameters
    ----------
    region : str
        AWS Region.

    Returns
    -------
    schedules : list of dict
        name, state, kind (a key of DAY_ROWS, gateway_start, gateway_stop or other),
        strategy and deployment, or provider, times ("HH:MM"), days, timezone and task (family:revision); sorted
        by name.
    """

    names = [(name, group) for group in SCHEDULE_GROUPS for name in
             _aws(["scheduler", "list-schedules", "--group-name", group, "--query", "Schedules[].Name"], region) or []]
    out = []
    for name, group in sorted(names):
        x = _aws(["scheduler", "get-schedule", "--group-name", group, "--name", name], region)
        times, days = _cron(x["ScheduleExpression"])
        target = json.loads(x["Target"].get("Input") or "{}")
        item = {"name": name, "state": x["State"], "kind": "other", "times": times, "days": days,
                "timezone": x.get("ScheduleExpressionTimezone", "UTC")}

        # RunTask: the command says what runs; only the family:revision of the task definition is kept
        if x["Target"]["Arn"].endswith(":ecs:runTask"):
            command = target["Overrides"]["ContainerOverrides"][0]["Command"]
            # Without a wrapper such as opentelemetry-instrument
            command = command[command.index("python"):]
            item["task"] = target["TaskDefinition"].rsplit("/", 1)[-1]
            if command[2:3] == ["oxs.live"] and command[3] in ("rebalance", "performance") or (
                    command[2:4] == ["oxs.simulation", "daily-sim"]):
                item.update(kind=command[3].replace("-", "_"), strategy=command[4])
                if "--deployment" in command:
                    item["deployment"] = command[command.index("--deployment") + 1]
            elif command[2] in DATA_UPDATE_MODULES:
                kind, provider = DATA_UPDATE_MODULES[command[2]]
                item.update(kind=kind, provider=provider)
            elif command[2:4] == [HYPOTHESIS_MODULE, "run"]:
                item["kind"] = "hypothesis"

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

# Mode of each deployment
def read_modes(path):
    """
    The mode of every deployment in strategy/deployments.yaml, read line by line (the file is a flat list).

    Parameters
    ----------
    path : Path
        strategy/deployments.yaml.

    Returns
    -------
    modes : dict
        Deployment id -> paper or live.

    Examples
    --------
    >>> import tempfile
    >>> f = Path(tempfile.mkdtemp()) / "d.yaml"
    >>> _ = f.write_text(chr(10).join(["deployments:", "- id: a", "  mode: paper", "- id: b", "  mode: live"]))
    >>> read_modes(f)
    {'a': 'paper', 'b': 'live'}
    """

    modes, current = {}, None
    for line in path.read_text().splitlines():
        key, _, value = line.strip().lstrip("- ").partition(":")
        if key == "id":
            current = value.strip()
        elif key == "mode" and current:
            modes[current] = value.strip()

    return modes

# %%
# Runs

# Kind of run an audit log is
def _run_kind(audit):
    """
    The kind of a run from its command: rebalance --submit (rebalance, or rebalance_idle when it wrote no run
    record), performance, data_update, daily_sim, news_update or hypothesis; None for a manual command (dry run,
    status, backtest, a missed daily simulation caught up with --session).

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
    >>> _run_kind({"command": "python -m oxs.simulation daily-sim s --deployment d --account A --mode paper"})
    'daily_sim'
    >>> _run_kind({"command": "python -m oxs.agent_hypothesis run"})
    'hypothesis'
    """

    words = audit["command"].split()
    if words[2:4] == ["oxs.live", "rebalance"] and "--submit" in words:
        return "rebalance" if audit.get("run_record") else "rebalance_idle"
    if words[2:4] == ["oxs.live", "performance"]:
        return "performance"
    if words[2:4] == ["oxs.simulation", "daily-sim"] and "--session" not in words:
        return "daily_sim"
    if words[2:4] == [HYPOTHESIS_MODULE, "run"]:
        return "hypothesis"
    if words[2:3] and words[2] in DATA_UPDATE_MODULES:
        return DATA_UPDATE_MODULES[words[2]][0]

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

# Runs of one chart, matched to their schedules
def match_runs(audits, schedules):
    """
    Each scheduled run with the schedule time that started it.

    Parameters
    ----------
    audits : list of dict
        Audit logs of the strategy and of the data updates, or of an agent schedule.
    schedules : list of dict
        ENABLED schedules those runs may belong to.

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
                step = OLD_STEPS.get(s["step"], s["step"])
                groups.setdefault((step, s["depth"]), []).append((r["startup"] + s["offset"], s["seconds"]))
        steps = [{"label": STEP_NAMES.get(step, step), "depth": depth, "wait": False,
                  "offset": statistics.median(o for o, _ in xs), "median": statistics.median(x for _, x in xs),
                  "longest": max(x for _, x in xs), "runs": len(xs)} for (step, depth), xs in groups.items()]
        # Start order, then LAST_STEPS
        last = {STEP_NAMES[step]: i for i, step in enumerate(LAST_STEPS, start=1)}
        rows += sorted(steps, key=lambda x: (last.get(x["label"], 0), x["offset"], x["depth"]))
    else:
        total = [r["total"] for r in runs]
        rows.append({"label": UNSTEPPED_ROW, "depth": 0, "wait": False, "offset": statistics.median(startup),
                     "median": statistics.median(total), "longest": max(total), "runs": len(runs)})
    end = [r["startup"] + r["total"] for r in runs]
    rows.append({"label": TOTAL_ROW, "depth": 0, "wait": False, "total": True, "offset": 0.0,
                 "median": statistics.median(end), "longest": max(end), "runs": len(runs)})

    return rows

# Everything one strategy's chart shows
def strategy_summary(name, mode, env, schedules, sizes, audits, days, read_at):
    """
    The deployment and the timing of one strategy, as written to run-timeline.json.

    Parameters
    ----------
    name : str
        Strategy name.
    mode : str
        paper or live: only the schedules of this strategy's deployments in this mode.
    env : str
        Environment name (cdk.json).
    schedules : list of dict
        Every schedule of the group (read_schedules), each with the mode of its deployment.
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
        strategy, mode and the fields of _timing_summary; its schedules are this strategy's, the data updates
        and the gateway windows.
    """

    mine = [s for s in schedules if s["state"] == "ENABLED"
            and ((s.get("strategy") == name and s.get("mode") == mode)
                 or s["kind"] in ("data_update", "gateway_start", "gateway_stop"))]

    return {"strategy": name, "mode": mode, **_timing_summary(env, mine, sizes, audits, days, read_at)}

# Everything one agent schedule's charts show
def agent_summary(agent, schedule, env, sizes, audits, days, read_at):
    """
    The deployment and the timing of one agent schedule, as written to run-timeline.json.

    Parameters
    ----------
    agent : str
        A key of AGENTS.
    schedule : dict
        The ENABLED schedule (read_schedules).
    env : str
        Environment name (cdk.json).
    sizes : dict
        Task sizes (read_task_sizes).
    audits : list of dict
        Audit logs of the schedule's S3 folder.
    days : int
        Days of audit logs read.
    read_at : datetime
        Time the deployment was read, UTC.

    Returns
    -------
    summary : dict
        agent, schedule and the fields of _timing_summary.
    """

    return {"agent": agent, "schedule": schedule["name"],
            **_timing_summary(env, [schedule], sizes, audits, days, read_at)}

# Fields strategies and agents share
def _timing_summary(env, mine, sizes, audits, days, read_at):
    """
    The schedules drawn together and the timing of their runs.

    Parameters
    ----------
    env : str
        Environment name (cdk.json).
    mine : list of dict
        ENABLED schedules drawn (read_schedules).
    sizes : dict
        Task sizes (read_task_sizes).
    audits : list of dict
        Audit logs of their runs.
    days : int
        Days of audit logs read.
    read_at : datetime
        Time the deployment was read, UTC.

    Returns
    -------
    summary : dict
        env, read_at, sample, schedules, tasks (task sizes), runs (per kind: count, stepped, failed, rows).
    """

    runs, manual = match_runs(audits, mine)
    dates = sorted(r["fire"][:10] for r in runs)
    kinds = {}
    for kind in KINDS:
        some = [r for r in runs if r["kind"] == kind]
        if some:
            kinds[kind] = {"count": len(some), "stepped": sum(bool(r["steps"]) for r in some),
                           "failed": sum(r["exit_code"] not in (0, 1) for r in some), "rows": task_rows(some)}

    return {"env": env, "read_at": read_at.isoformat(timespec="seconds"),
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
        Over 2 minutes: 30 s or a whole number of minutes; else 1, 2 or 5 times a power of ten.

    Examples
    --------
    >>> _nice_step(58), _nice_step(7), _nice_step(250), _nice_step(900)
    (10, 2, 60, 180)
    """

    raw = max(span, 1e-9) / ticks
    if span > 120:
        return next(s for s in (30, 60, 120, 180, 300, 600, 900, 1800, 3600, raw) if s >= raw)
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

# A schedule time in DISPLAY_ZONE
def _shown(hhmm, zone, day):
    """
    The time of day in DISPLAY_ZONE of a schedule time in `zone` on `day`.

    Parameters
    ----------
    hhmm : str
        "HH:MM" in `zone`.
    zone : str
        Time zone of the schedule.
    day : datetime.date
        Day the times are converted on (the offset changes with daylight saving time).

    Returns
    -------
    hhmm : str
        "HH:MM" in DISPLAY_ZONE.

    Examples
    --------
    >>> from datetime import date
    >>> _shown("08:30", "America/Chicago", date(2026, 12, 28)), _shown("08:30", "America/Chicago", date(2026, 3, 20))
    ('14:30', '13:30')
    """

    start = datetime.combine(day, datetime.strptime(hhmm, "%H:%M").time(), tzinfo=ZoneInfo(zone))

    return f"{start.astimezone(ZoneInfo(DISPLAY_ZONE)):%H:%M}"

# Hours DISPLAY_ZONE is ahead of a zone on a day
def _ahead(zone, day):
    """
    Hours DISPLAY_ZONE is ahead of `zone` at noon on `day`.

    Parameters
    ----------
    zone : str
        Time zone.
    day : datetime.date
        Day.

    Returns
    -------
    hours : float
        DISPLAY_ZONE minus `zone`, e.g. 6 for Chicago in winter.

    Examples
    --------
    >>> from datetime import date
    >>> _ahead("America/Chicago", date(2026, 1, 15)), _ahead("America/Chicago", date(2026, 3, 20))
    (6.0, 5.0)
    """

    noon = datetime.combine(day, datetime.min.time().replace(hour=12))
    gap = noon.replace(tzinfo=ZoneInfo(zone)).utcoffset() - noon.replace(tzinfo=ZoneInfo(DISPLAY_ZONE)).utcoffset()

    return -gap.total_seconds() / 3600

# What a summary is about
def _subject(summary):
    """
    First words of a chart's title.

    Parameters
    ----------
    summary : dict
        Output of strategy_summary or agent_summary.

    Returns
    -------
    subject : str
        "strategy · Paper" or "agent · workflow".

    Examples
    --------
    >>> _subject({"agent": "News", "schedules": [{"kind": "hypothesis"}]})
    'News · HY 经济假设'
    """

    if "agent" in summary:
        return f"{summary['agent']} · {DAY_ROWS[summary['schedules'][0]['kind']][0]}"

    return f"{summary['strategy']} · {MODE_DIRS[summary['mode']]}"

# Title and subtitle of a chart
def _header(title, subtitle, left):
    """
    SVG elements of a chart's title and its subtitle.

    Parameters
    ----------
    title : str
        Title.
    subtitle : str
        One line under the title.
    left : float
        Left edge.

    Returns
    -------
    out : list of str
        SVG elements.
    """

    return [_text(left, 34, title, 18, weight="bold"), _text(left, 58, subtitle, 12, INK_2)]

# SVG document around the elements
def _svg(width, height, out):
    """
    An SVG document with a white background.

    Parameters
    ----------
    width, height : float
        Size in px.
    out : list of str
        SVG elements.

    Returns
    -------
    svg : str
        SVG document.
    """

    head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height:.0f}" '
            f'viewBox="0 0 {width} {height:.0f}" font-family="{FONT}">')

    return "\n".join([head, f'<rect width="{width}" height="{height:.0f}" fill="{SURFACE}"/>', *out, "</svg>"]) + "\n"

# Chart 1: when each command runs on a trading day
def draw_schedule(summary):
    """
    Chart 1 of one strategy or agent schedule: the hours of a day, the window the IBKR connection is open
    (strategies only), and a mark at every time a command starts.

    Parameters
    ----------
    summary : dict
        Output of strategy_summary or agent_summary.

    Returns
    -------
    svg : str
        SVG document.
    """

    # Agents do not use IBKR and do not check for a trading day
    agent = "agent" in summary
    width, left = 1280, 24
    plot_l, plot_r = left + 300, width - 250
    zone = summary["schedules"][0]["timezone"] if summary["schedules"] else "UTC"
    days = sorted({s["days"] for s in summary["schedules"] if s["kind"] in DAY_ROWS})
    read_at = summary["read_at"][:16].replace("T", " ")

    # Every time in DISPLAY_ZONE, converted on the day the deployment was read; all starts fall on one UK day
    day = datetime.fromisoformat(summary["read_at"]).date()
    schedules = [dict(s, times=[_shown(t, s["timezone"], day) for t in s["times"]]) for s in summary["schedules"]]
    out = _header(f"{_subject(summary)} · 图 1 {'每天' if agent else '每个交易日'}几点运行（{ZONE_NAMES[DISPLAY_ZONE]}）",
                  "、".join(DAY_NAMES.get(d, d) for d in days) + ("" if agent else " · 不是交易日时程序启动后直接结束")
                  + f" · 按 {read_at} UTC 时的部署画出", left)

    # How the strategy's own time zone maps to DISPLAY_ZONE: the usual gap, and the weeks the two switch at
    # different dates
    if zone != DISPLAY_ZONE:
        usual, now = _ahead(zone, day.replace(month=1, day=15)), _ahead(zone, day)
        odd = {_ahead(zone, day.replace(month=m, day=d)) for m, d in [(3, 20), (10, 30)]} - {usual}
        who, verb = ("定时", "设定") if agent else ("策略", "定时")
        note = (f"{who}按{ZONE_NAMES.get(zone, zone)}（{zone}）{verb}；平时英国比它早 {usual:g} 小时"
                + (f"，每年 3 月、10–11 月两地切换夏令时之间的几周早 {min(odd):g} 小时" if odd else "")
                + f"。图按 {day} 换算（早 {now:g} 小时）。")
        out.append(_text(left, 78, note, 12, INK_2))

    # Hours shown: whole hours around every start and the connection window
    starts = [_minutes(t) for s in schedules for t in s["times"]]
    lo, hi = (min(starts) // 60 * 60, -(-(max(starts) + 1) // 60) * 60) if starts else (0, 1440)
    # An agent schedule starts once a day: two more hours on each side
    if agent:
        lo, hi = max(0, lo - 120), min(1440, hi + 120)

    def x_of(m):
        return plot_l + (m - lo) / (hi - lo) * (plot_r - plot_l)

    # Rows: the IBKR connection, then each command that has a schedule
    ons = sorted(t for s in schedules if s["kind"] == "gateway_start" for t in s["times"])
    offs = sorted(t for s in schedules if s["kind"] == "gateway_stop" for t in s["times"])
    kinds = [k for k in DAY_ROWS if any(s["kind"] == k for s in schedules)]
    totals = {k: v["rows"][-1]["median"] for k, v in summary["runs"].items()}
    top, row_h = 110, 66
    first = 0 if agent else 1
    bottom = top + (first + len(kinds)) * row_h

    # Connection window behind every row, and the hour grid
    for a, b in zip(ons, offs):
        out.append(f'<rect x="{x_of(_minutes(a)):.1f}" y="{top}" width="{x_of(_minutes(b)) - x_of(_minutes(a)):.1f}" '
                   f'height="{bottom - top}" fill="#f5f5f5"/>')
    for m in range(lo, hi + 1, 60):
        out.append(f'<line x1="{x_of(m):.1f}" y1="{top}" x2="{x_of(m):.1f}" y2="{bottom}" stroke="{GRID}"/>')
        out.append(_text(x_of(m), bottom + 16, f"{m // 60:02d}:00", 11, INK_2, "middle"))
    out.append(f'<line x1="{plot_l}" y1="{bottom}" x2="{plot_r}" y2="{bottom}" stroke="#c8c8c8"/>')

    # IBKR connection: one bar per window, its times above the ends
    if not agent:
        cy = top + row_h / 2 + 6
        out.append(_text(left, cy - 2, "IBKR 连接", 13, weight="bold"))
        out.append(_text(left, cy + 15, "读账户、下单都要连着 IBKR", 11, INK_2))
        for a, b in zip(ons, offs):
            x0, x1 = x_of(_minutes(a)), x_of(_minutes(b))
            out.append(f'<rect x="{x0:.1f}" y="{cy - 10}" width="{x1 - x0:.1f}" height="20" rx="4" fill="{WAIT_MAX}" '
                       f'stroke="#bdbdbd"><title>IBKR 连接 {a}–{b}</title></rect>')
            out.append(_text(x0, cy - 16, a, 10, INK_2, "middle"))
            out.append(_text(x1, cy - 16, b, 10, INK_2, "middle"))
        out.append(_text(plot_r + 20, cy - 2, "、".join(f"{a}–{b}" for a, b in zip(ons, offs)) or "全天", 12))
        out.append(_text(plot_r + 20, cy + 15, "其他时间不连 IBKR" if ons else "一直连着", 11, INK_2))

    # One mark per start; a time is written above it when there is room
    for i, kind in enumerate(kinds, start=first):
        name, what = DAY_ROWS[kind]
        cy = top + i * row_h + row_h / 2 + 6
        out.append(_text(left, cy - 2, name, 13, weight="bold"))
        out.append(_text(left, cy + 15, what, 11, INK_2))
        times = sorted({t for s in schedules if s["kind"] == kind for t in s["times"]})
        last = -1e9
        for t in times:
            x = x_of(_minutes(t))
            out.append(f'<rect x="{x - 3:.1f}" y="{cy - 10}" width="6" height="20" rx="2" fill="{BAR}">'
                       f'<title>{name} {t}</title></rect>')
            if x - last >= 30:
                out.append(_text(x, cy - 16, t, 10, INK_2, "middle"))
                last = x

        # Right: how often, and how long a run takes (chart 2)
        gaps = sorted({b - a for a, b in zip(map(_minutes, times), map(_minutes, times[1:]))})
        if len(gaps) == 1:
            span = f"{times[0]}–{times[-1]}，每 {gaps[0]} 分钟"
        elif gaps:
            span = f"{times[0]}–{times[-1]}，最短相隔 {gaps[0]} 分钟"
        else:
            span = times[0]
        each = f" · 每次约 {_seconds(totals[kind])}" if kind in totals else ""
        out.append(_text(plot_r + 20, cy - 2, f"{len(times)} 次/天{each}", 12))
        out.append(_text(plot_r + 20, cy + 15, span, 11, INK_2))

    # Key
    y = bottom + 50
    out.append(f'<rect x="{left}" y="{y - 11}" width="6" height="12" rx="2" fill="{BAR}"/>')
    out.append(_text(left + 14, y, "一次运行开始的时间", 12, INK_2))
    if not agent:
        out.append(f'<rect x="{left + 150}" y="{y - 11}" width="22" height="12" rx="3" fill="{WAIT_MAX}" '
                   'stroke="#bdbdbd"/>')
        out.append(_text(left + 180, y, "IBKR 连接开着的时段（浅灰底色延伸到所有行）", 12, INK_2))
    out.append(_text(left, y + 22, "每次运行的时长（右边的“每次约”）比图上一格小得多，所以只画开始时间；每个环节多长时间见图 2"
                     "（2-run-duration.svg）。", 11, INK_2))

    return _svg(width, y + 44, out)

# Waterfall of one run kind
def _waterfall(title, info, left, plot_l, plot_r, y):
    """
    SVG elements of one waterfall: a row per step, seconds from the scheduled start.

    Parameters
    ----------
    title : str
        Run kind title.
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
    out = [_text(left, y, f"{title} · {note}", 14, weight="bold")]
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

# Chart 2: how long each step of a run takes
def draw_durations(summary):
    """
    Chart 2 of one strategy or agent schedule: one waterfall per run kind, seconds from the scheduled start.

    Parameters
    ----------
    summary : dict
        Output of strategy_summary or agent_summary.

    Returns
    -------
    svg : str
        SVG document.
    """

    width, left = 1280, 24
    plot_l, plot_r = left + 340, width - 320
    sample = summary["sample"]
    period = f"{sample['first']} 至 {sample['last']}" if sample["first"] else "还没有运行记录"
    out = _header(f"{_subject(summary)} · 图 2 每次运行的耗时",
                  f"样本：最近 {sample['days']} 天按时间表自动运行的 {sample['runs']} 次（{period}），"
                  f"手动运行 {sample['manual']} 次不计入 · 横轴从这次运行的计划时间起算", left)
    y = 72

    # One waterfall per run kind
    for kind, title in KINDS.items():
        if kind in summary["runs"]:
            part, y = _waterfall(title, summary["runs"][kind], left, plot_l, plot_r, y + 40)
            out += part
    if not summary["runs"]:
        y += 40
        out.append(_text(left, y, "这段时间的自动运行没有留下运行记录，画不出耗时；有了运行记录后重新生成。", 13))

    # Key
    y += 30
    x = left
    for color, text in [(BAR, "程序里的环节：中位耗时"), (BAR_MAX, "最长的一次"),
                        (WAIT, "等待启动：从计划时间到程序开始运行")]:
        out.append(f'<rect x="{x}" y="{y - 10}" width="14" height="10" rx="2" fill="{color}"/>')
        out.append(_text(x + 20, y, text, 12, INK_2))
        x += 40 + 13 * len(text)
    out.append(_text(left, y + 20, "细条 = 在上一个粗条的环节里面运行的环节。make strategy-diagrams 重新生成。", 11, INK_2))

    return _svg(width, y + 40, out)

# Charts of each folder: file name -> drawing function; a new chart is one more entry
CHARTS = {
    "1-daily-schedule.svg": draw_schedule,
    "2-run-duration.svg": draw_durations,
}

# %%
# Command line
def main(argv=None):
    """
    Read the deployment and the audit logs, then write run-timeline.json and the CHARTS per deployed strategy and
    agent schedule; with --from-json only redraw the CHARTS from the saved .json files.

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
    parser.add_argument("--from-json", action="store_true", help="only redraw the charts from the saved .json files")
    args = parser.parse_args(argv)
    out_dir = args.root / OUT_DIR

    # Redraw only
    if args.from_json:
        for path in sorted(out_dir.glob("*/*/*/run-timeline.json")):
            summary = json.loads(path.read_text())
            for file, chart in CHARTS.items():
                (path.parent / file).write_text(chart(summary), encoding="utf-8")
            print(f"drawn {path.parent.relative_to(args.root)}: {', '.join(CHARTS)}")
        return 0

    # Deployment of the environment
    env = json.loads((args.root / "infra" / "cdk.json").read_text())["context"]["environments"][args.env]
    region, bucket = env["region"], env["bucket_name"]
    read_at = datetime.now(timezone.utc)
    schedules = read_schedules(region)
    sizes = read_task_sizes(schedules, region)

    # Mode of each schedule's deployment; a schedule without --deployment runs the strategy's own paper account
    modes = read_modes(args.root / DEPLOYMENTS)
    for s in schedules:
        if "strategy" in s:
            s["mode"] = modes.get(s.get("deployment", s["strategy"]), "paper")
    deployed = sorted({(s["strategy"], s["mode"]) for s in schedules
                       if s["kind"] in ("rebalance", "performance") and s["state"] == "ENABLED"})
    print(f"{args.env}: {len(schedules)} schedules, deployed: {', '.join(f'{n} {m}' for n, m in deployed) or 'none'}")

    # Audit logs: the data updates once, each strategy's own
    since = (read_at - timedelta(days=args.days)).date()
    cache = args.root / CACHE_DIR / args.env
    providers = sorted({s["provider"] for s in schedules if s["kind"] == "data_update" and s["state"] == "ENABLED"})
    shared = [a for p in providers for a in read_audits(bucket, f"providers/{p}/", region, cache, since)]
    summaries = {}
    for name, mode in deployed:
        audits = read_audits(bucket, f"strategy/{name}/", region, cache, since) + shared
        summaries[f"Strategy/{name}/{MODE_DIRS[mode]}"] = strategy_summary(name, mode, args.env, schedules, sizes,
                                                                           audits, args.days, read_at)

    # Agent schedules, each with the audit logs of its own folder
    enabled = {s["name"]: s for s in schedules if s["state"] == "ENABLED"}
    for agent, drawn in AGENTS.items():
        for name, (folder, prefix) in drawn.items():
            if name in enabled:
                audits = read_audits(bucket, prefix, region, cache, since)
                summaries[f"Agent/{agent}/{folder}"] = agent_summary(agent, enabled[name], args.env, sizes, audits,
                                                                   args.days, read_at)

    # One folder each: the data, then the charts drawn from it
    for path, summary in summaries.items():
        folder = out_dir / path
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "run-timeline.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
                                                  encoding="utf-8")
        for file, chart in CHARTS.items():
            (folder / file).write_text(chart(summary), encoding="utf-8")
        print(f"{path}: {summary['sample']['runs']} runs -> {folder.relative_to(args.root)}/{{{','.join(CHARTS)}}}")

    # Folders of strategies and schedules that are no longer deployed are left for a person to remove
    stale = sorted(str(p.parent.relative_to(out_dir)) for p in out_dir.glob("*/*/*/run-timeline.json")
                   if str(p.parent.relative_to(out_dir)) not in summaries)
    if stale:
        print(f"WARNING not deployed any more, charts left as they were: {', '.join(stale)}", file=sys.stderr)

    return 0

if __name__ == "__main__":
    sys.exit(main())
