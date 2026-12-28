"""
test-diagrams.py - Write the T1 and T2 test diagrams (.puml) from the tests folder, run by `make test-diagrams`.

GROUPS below is the only hand-written part: which test files form one function, which C4 containers and code files
they test, and which C4 steps they check. Test numbers count the pytest cases in this order, so they move when tests
are added. Step texts come from workspace.dsl, entities from registry.md R6. Stops with an error when a test file or
a code file is in no group, or a step is not defined in workspace.dsl.

    python docs/architecture/Test_architecture/render/test-diagrams.py <repo root>
"""

# %%
# Imports
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT / "docs/architecture/System_architecture/render"))
from steps import STEPS, TASKS, dsl_steps, step_refs, sub_key, tasks_of  # noqa: E402

# %%
# Test groups

# C4 containers in the order of T1: key -> (name, folder)
CONTAINERS = {
    "etl": ("数据ETL", "src/oxs/etl"),
    "strategy": ("策略包", "strategy/{name}"),
    "simulation": ("仿真交易", "src/oxs/simulation"),
    "live": ("实盘交易", "src/oxs/live"),
    "pre": ("Pre-trade 风控", "src/oxs/risk/pre_trade"),
    "execution": ("订单生成与提交", "src/oxs/execution"),
    "post": ("Post-trade 风控", "src/oxs/risk/post_trade"),
    "research": ("策略研究", "src/oxs/research"),
    "hypothesis": ("经济假设", "src/oxs/agent_hypothesis"),
    "runtime": ("任务运行与存储", "src/oxs/runtime"),
    "loader": ("策略加载", "src/oxs/strategy_loader"),
    "brokerif": ("券商接口定义", "src/oxs/broker_interface"),
    "common": ("公共代码和部署", "src/oxs、infra"),
}
LEVELS = {"unit": "单元", "integration": "集成", "functional": "端到端"}

# (level, name, containers, test files, code files, steps). Test files are relative to tests/{level}_test/, code
# files to the first container's folder, or to the repository root if they start with src/ or infra/.
# "⑭[backtest]" = the step in that task only
GROUPS = [
    ("unit", "原始数据下载", ["etl"], ["etl/provider/ibkr/test_extract.py", "etl/test_paths.py"],
     ["provider/ibkr/extract.py", "paths.py"], "⑨ ⑩ ⑪.1"),
    ("unit", "新闻下载", ["etl"], ["etl/provider/fed/test_news.py"], ["provider/fed/news.py"], "②.1 ②.2"),
    ("unit", "经济假设 workflow", ["hypothesis"],
     ["agent_hypothesis/test_workflow.py", "agent_hypothesis/test_llm.py"], ["workflow.py", "llm.py"],
     "②.3 ②.4 ②.5"),
    ("unit", "假设 agent", ["hypothesis"], ["agent_hypothesis/test_agent.py"], ["agent.py"], "②.4"),
    ("unit", "假设评审", ["hypothesis"], ["agent_hypothesis/test_review.py"], ["review.py", "__main__.py"], "②.6 ②.7"),
    ("unit", "证券主表", ["etl"], ["etl/provider/ibkr/test_instruments.py"], ["provider/ibkr/instruments.py"], "⑪.2"),
    ("unit", "下载计划、标准化", ["etl"], ["etl/provider/ibkr/test_pipeline.py", "etl/test_unify.py"],
     ["provider/ibkr/pipeline.py", "unify.py"], "⑨ ⑩ ⑪.3"),
    ("unit", "公有 gold", ["etl"], ["etl/test_gold.py"], ["gold.py"], "⑪.4 ⑫.2"),
    ("unit", "共享特征", ["etl"], ["etl/test_feature.py"], ["feature.py"], "⑪.5 ⑫.2"),
    ("unit", "历史数据回测", ["simulation"],
     ["simulation/test_backtest_run.py", "simulation/test_simulation_engine.py", "simulation/test_sample_split.py"],
     ["backtest_run.py", "simulation_engine.py", "sample_split.py"], "⑭[backtest] ⑮[backtest]"),
    ("unit", "回测报告", ["simulation"],
     ["simulation/test_simulation_report.py", "simulation/test_performance_metrics.py"],
     ["simulation_report.py", "performance_metrics.py"], "⑮[backtest]"),
    ("unit", "每日仿真", ["simulation"], ["simulation/test_daily_sim.py"],
     ["daily_sim.py", "src/oxs/live/simulation_results.py"], "⑭[daily_sim] ⑮[daily_sim] ㉖.3"),
    ("unit", "策略加载", ["loader"], ["strategy_loader/test_loader.py"], ["loader.py"], "⑦"),
    ("unit", "命令行", ["live"], ["live/test_main.py"], ["__main__.py"], "⑥"),
    ("unit", "deployment 登记和账户归属", ["live"], ["live/test_deployments.py"], ["deployments.py"], "⑥"),
    ("unit", "调仓各步骤", ["live"], ["live/test_runner.py"], ["runner.py"], "⑧ ⑬ ⑱ ㉔ ㉖.1"),
    ("unit", "实盘表现评估", ["live"], ["live/test_performance.py"], ["runner.py"],
     "㉕.4 ㉖.1 ㉖.2 ㉖.3 ㉖.4 ㉗"),
    ("unit", "券商接口定义：订单号规则、交易日历", ["brokerif"], ["broker_interface/test_base.py"], ["base.py"], "⑯.1 ㉕.1"),
    ("unit", "IBKR 适配器、IBKR 账本", ["live"], ["live/brokers/test_ibkr.py", "live/brokers/test_init.py"],
     ["brokers/ibkr.py", "brokers/__init__.py"], "⑧ ⑯.3 ⑰ ㉒ ㉓ ㉕.3 ㉕.4 ㉘.2"),
    ("unit", "上一轮订单核对", ["pre"], ["risk/pre_trade/test_previous_round.py"], ["previous_round.py"],
     "⑯.1 ⑯.2 ㉕.1 ㉕.2"),
    ("unit", "数据、权重、账户检查", ["pre"],
     ["risk/pre_trade/test_data_freshness.py", "risk/pre_trade/test_weight_limits.py",
      "risk/pre_trade/test_account_status.py"],
     ["data_freshness.py", "weight_limits.py", "account_status.py"], "⑱"),
    ("unit", "订单、保证金检查", ["pre"],
     ["risk/pre_trade/test_order_limits.py", "risk/pre_trade/test_margin_limits.py"],
     ["order_limits.py", "margin_limits.py"], "⑳"),
    ("unit", "调仓日历和时间点", ["execution"],
     ["execution/test_rebalance_sessions.py", "execution/test_rebalance_schedule.py"],
     ["rebalance_sessions.py", "rebalance_schedule.py"], "⑧ ㉘.1"),
    ("unit", "合约、整数手订单、成本", ["execution"],
     ["execution/test_tradable_assets.py", "execution/test_futures_contracts.py", "execution/test_order_plan.py",
      "execution/test_cost_estimate.py"],
     ["tradable_assets.py", "futures_contracts.py", "order_plan.py", "cost_estimate.py"], "⑲"),
    ("unit", "订单提交", ["execution"], ["execution/test_order_submit.py"], ["order_submit.py"], "㉑ ㉒ ㉓"),
    ("unit", "成交核对、策略盈亏", ["post"],
     ["risk/post_trade/test_fills.py", "risk/post_trade/test_strategy_pnl.py"], ["fills.py", "strategy_pnl.py"],
     "㉖.2"),
    ("unit", "收益归因", ["post"], ["risk/post_trade/test_attribution.py"], ["attribution.py"], "㉖.4"),
    ("unit", "回撤降仓", ["post"], ["risk/post_trade/test_drawdown.py"], ["drawdown.py"], "⑱"),
    ("unit", "实盘报告", ["post"], ["risk/post_trade/test_live_report.py"], ["live_report.py"], "㉗"),
    ("unit", "因子、样本、评价", ["research"],
     ["research/factor/test_operators.py", "research/combination_factor/test_combine.py",
      "research/sample/test_returns.py", "research/eval/cs/test_metrics.py"],
     ["factor/operators.py", "combination_factor/combine.py", "sample/returns.py", "eval/cs/metrics.py"], "③"),
    ("unit", "S3 存取、写锁", ["runtime"], ["runtime/test_storage.py"], ["storage.py"], "⑪.1 ⑪.4 ㉘.5 ㉙"),
    ("unit", "任务开始和结束", ["runtime"], ["runtime/test_task.py"], ["task.py"], "㉘.5 ㉙"),
    ("unit", "每个环节的耗时", ["runtime"], ["runtime/test_timing.py"], ["timing.py"], "㉙"),
    ("unit", "两处相同的文件", ["common"], ["test_copies.py"],
     ["src/oxs/simulation/report_table.py", "src/oxs/simulation/backtest_returns.py",
      "src/oxs/live/backtest_returns.py", "src/oxs/risk/post_trade/performance_metrics.py",
      "src/oxs/risk/post_trade/report_table.py"], "⑮[backtest]"),
    ("unit", "S3 bucket 和保留规则", ["common"], ["infra/test_storage_stack.py"], ["infra/storage_stack.py"], ""),
    ("unit", "告警邮件文字", ["common"], ["infra/test_alert_messages.py"], ["infra/alert_messages.py"], ""),
    ("unit", "部署设置和策略清单", ["common"], ["infra/test_deploy_config.py"], ["infra/deploy_config.py"], ""),
    ("unit", "VPC 和 security group", ["common"], ["infra/test_network_stack.py"], ["infra/network_stack.py"], ""),
    ("unit", "IAM role、SSM 参数", ["common"], ["infra/test_identity_stack.py"], ["infra/identity_stack.py"], ""),
    ("unit", "ECS、ECR 和 schedule", ["common"], ["infra/test_compute_stack.py"], ["infra/compute_stack.py"], ""),
    ("unit", "告警、dashboard 和回撤 alarm", ["common"], ["infra/test_ops_stack.py"],
     ["infra/ops_stack.py", "infra/dashboards.py"], ""),
    ("unit", "dashboard 样例的示例值", ["common"], ["infra/test_dashboard_example.py"], ["infra/dashboards.py"], ""),
    ("unit", "$3 自动停用", ["common"], ["infra/test_cost_stop.py"], ["infra/cost_stop.py"], ""),
    ("integration", "下载到 gold", ["etl"], ["test_etl_pipeline.py"], [], "⑨ ⑩ ⑪.1 ⑪.2 ⑪.3 ⑪.4"),
    ("integration", "策略取数和权重", ["strategy", "etl"], ["test_strategy_data.py"], [],
     "⑨ ⑩ ⑪.1 ⑪.2 ⑪.3 ⑪.4 ⑪.5 ⑫.2 ⑬"),
    ("integration", "一次调仓", ["live", "pre", "execution", "post"], ["test_rebalance.py"], [],
     "⑧ ⑬ ⑯.1 ⑯.2 ⑰ ⑱ ⑲ ⑳ ㉑ ㉓ ㉔"),
    ("integration", "记录符合 JSON Schema", ["live", "pre", "execution"], ["test_record_schemas.py"], [],
     "⑯.1 ⑯.2 ⑳ ㉓ ㉔"),
    ("functional", "命令行", ["live", "simulation", "etl"], ["test_cli.py"],
     ["src/oxs/simulation/__main__.py"], "㉘.1"),
    ("functional", "一整轮：数据、调仓、回测", ["etl", "strategy", "simulation", "live", "pre", "execution"],
     ["test_trading_round.py"], [],
     "⑦ ⑨ ⑩ ⑪.1 ⑪.2 ⑪.3 ⑪.4 ⑫.2 ⑬ ⑭[backtest] ⑮[backtest] ⑰ ⑱ ⑲ ⑳ ㉑ ㉓ ㉔"),
    ("functional", "S3 上的一整轮", ["etl", "strategy", "live", "pre", "execution", "runtime"], ["test_s3_round.py"], [],
     "⑩ ⑪.1 ⑪.2 ⑪.4 ⑫.2 ⑬ ㉒ ㉓ ㉔ ㉘.5 ㉙"),
]

# Why a step has no test; any other step without one is drawn as missing
NO_TEST = {**dict.fromkeys("①②④⑤⑥㉚", "人工步骤"), **dict.fromkeys(["㉘.3", "㉘.4"], "要连真实的 IB Gateway"),
           "⑫.1": "还没有代码"}

# %%
# Numbers

# pytest cases per test file
def case_counts():
    """
    pytest cases per test file, from `pytest --collect-only tests`; the
    doctests in src/ are not counted.

    Returns
    -------
    counts : Counter
        Path relative to the repository root -> number of cases.
    """

    run = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", "tests"],
                         cwd=ROOT, capture_output=True, text=True)
    if run.returncode:
        sys.exit(run.stdout[-2000:] + run.stderr[-2000:])

    return Counter(line.split("::")[0] for line in run.stdout.split("\n") if "::" in line)

# IDs and test numbers of the groups
def numbered_groups(counts):
    """
    GROUPS with their ID and test numbers.

    Parameters
    ----------
    counts : Counter
        Output of case_counts.

    Returns
    -------
    groups : list of dict
        id, level, name, containers, files, code, steps, first, last.
    """

    groups, at = [], 0
    for n, (level, name, containers, files, code, steps) in enumerate(GROUPS, 1):
        paths = [f"tests/{level}_test/{f}" for f in files]
        size = sum(counts[p] for p in paths)
        groups.append({"id": f"T-{n:02d}", "level": level, "name": name, "containers": containers, "files": paths,
                       "code": code, "steps": steps.split(), "first": at + 1, "last": at + size})
        at += size

    return groups

# Gaps and mistakes in GROUPS
def problems(groups, counts, rows):
    """
    What GROUPS leaves out or names wrongly.

    Parameters
    ----------
    groups : list of dict
        Output of numbered_groups.
    counts : Counter
        Output of case_counts.
    rows : dict
        Output of matrix_rows.

    Returns
    -------
    errors : list of str
        Empty if GROUPS is complete.
    """

    used = Counter(f for g in groups for f in g["files"])
    errors = [f"{f}: 不在 GROUPS 里" for f in counts if f not in used]
    errors += [f"{f}: 在 GROUPS 里，但没有测试" for f in used if not counts[f]]
    errors += [f"{f}: 写了两次" for f, n in used.items() if n > 1]
    known = {step + (f"[{task}]" if task else "") for step, task in rows}
    errors += [f"{g['id']} {g['name']}: {s} 在 workspace.dsl 里没有定义" for g in groups for s in g["steps"]
               if s not in known]

    covered = set()
    for g in groups:
        folder = ROOT / CONTAINERS[g["containers"][0]][1]
        covered |= {ROOT / c if c.startswith(("src/", "infra/")) else folder / c for c in g["code"]}
    errors += [f"{p.relative_to(ROOT)}: 没有这个文件" for p in sorted(covered) if not p.exists()]
    errors += [f"{p.relative_to(ROOT)}: 没有写在任何一组的代码里" for p in sorted((ROOT / "src/oxs").rglob("*.py"))
               if p.name != "__init__.py" and p not in covered]

    return errors

# %%
# T1 coverage map

# Colour per test level; the D colours mean data domains, so these are others
COLORS = {"unit": "#E3F2FD", "integration": "#FFF3D6", "functional": "#E4F4E4"}

# Test numbers of a group
def span(group):
    """
    Test numbers of a group, e.g. "test 1–20".
    """

    return f"test {group['first']}–{group['last']}"

# Opening lines of a diagram
def header(name, title, purpose):
    """
    Opening lines shared by both diagrams.
    """

    return [f"@startuml {name}", f"' {name} - 由 docs/architecture/Test_architecture/render/test-diagrams.py 生成，不要手改。",
            "!include ../../Data_architecture/common/style.iuml", "hide stereotype", "",
            "title", f"<size:22><b>{title}</b></size>", f"<size:14><plain>{purpose}</plain></size>", "end title", ""]

# Card of one test group
def card(group, container):
    """
    Text of a group's card in one container's row; the code files only in the row of the first container.
    """

    steps = [re.sub(r"\[\w+\]", "", s) for s in group["steps"]]
    code = [c.rsplit("/", 1)[-1].replace("__", "~__") for c in group["code"]] if group["containers"][0] == container else []
    lines = [f"<b>{group['id']} {group['name']}</b>",
             f"{LEVELS[group['level']]}　{span(group)}（{group['last'] - group['first'] + 1} 个）"]
    lines += [" ".join(steps[i:i + 8]) for i in range(0, len(steps), 8)]
    lines += [f"<color:#555555><size:11>{', '.join(code[i:i + 2])}</size></color>" for i in range(0, len(code), 2)]

    return r"\n".join(lines)

# Key table split side by side into a few column blocks, so a long list stays short
def wide_table(head, rows, blocks=3):
    """
    Legend lines of a table whose rows are spread over `blocks` side-by-side column blocks.

    Parameters
    ----------
    head : list of str
        Column titles of one block.
    rows : list of list of str
        Cells of every row, in reading order (down the first block, then the next).
    blocks : int
        Number of side-by-side blocks.

    Returns
    -------
    lines : list of str
        Table lines for a legend.
    """

    height = -(-len(rows) // blocks)
    lines = ["  " + "".join(f"|= {h} " for h in head * blocks) + "|"]
    for i in range(height):
        cells = []
        for b in range(blocks):
            k = b * height + i
            cells += rows[k] if k < len(rows) else [" "] * len(head)
        lines.append("  " + "".join(f"| {c} " for c in cells) + "|")

    return lines

# Step names of workspace.dsl: the moved data, the text before " >> "
def step_names():
    """
    Moved data per step number, the first text where a step differs per task.
    """

    names = {}
    for (step, _), text in dsl_steps(ROOT / "docs/architecture/System_architecture/workspace.dsl").items():
        names.setdefault(step, text.split(" >> ")[0].strip())

    return names

# T1 source
def coverage_map(groups):
    """
    T1: one row per C4 container, one card per test group.

    Parameters
    ----------
    groups : list of dict
        Output of numbered_groups.

    Returns
    -------
    text : str
        PlantUML source.
    """

    sizes = Counter()
    for g in groups:
        sizes[g["level"]] += g["last"] - g["first"] + 1
    parts = "，".join(f"{label} {sizes[level]} 个" for level, label in LEVELS.items())
    out = header("T1-test-coverage-map", "T1 测试覆盖图", f"每个 C4 container 有哪些测试。共 {groups[-1]['last']} 个：{parts}")
    out += ["left to right direction", "skinparam nodesep 10", "skinparam ranksep 14",
            "skinparam packageStyle rectangle", "", "legend top left",
            "  <b>怎么看</b>　一行 = 一个 C4 container，一张卡片 = 一组测试；图上没有箭头", "  |= 颜色 |= 含义 |",
            f"  |<{COLORS['unit']}> 蓝 | 单元测试：只测一个功能的代码 |",
            f"  |<{COLORS['integration']}> 黄 | 集成测试：几个模块一起跑，券商和行情是假的 |",
            f"  |<{COLORS['functional']}> 绿 | 端到端测试：从命令行跑完整流程 |",
            "  卡片从上到下：测试组、测试编号、检查的 C4 步骤、被测的代码文件",
            "  同一组测到几个 container，就在几行里各出现一次，个数不重复计"]
    # Every step number written on a card, with its name from workspace.dsl
    names = step_names()
    used = {re.sub(r"\[\w+\]", "", s) for g in groups for s in g["steps"]}
    order = sorted(used, key=lambda s: (STEPS.index(s[0]), sub_key(s)))
    out += ["  卡片上的圈数字是 C4 的步骤编号，和 C4、D4 图同一套："]
    out += wide_table(["步骤", "C4 转移数据"], [[s, names[s]] for s in order]) + ["endlegend", ""]
    for level, color in COLORS.items():
        out += [f"skinparam rectangle<<{level}>> {{", f"  BackgroundColor {color}", "}"]
    out += ["skinparam rectangle<<box>> {", "  BackgroundColor $C_TASK", "  BorderColor $C_TASK", "  FontColor #FFFFFF",
            "}", "<style>", ".box {", "  MinimumWidth 230", "}", ".card {", "  MinimumWidth 215", "}", "</style>", ""]

    # Graphviz stacks the rows from the bottom up, so the last container is written first
    chains = []
    for key, (label, folder) in reversed(CONTAINERS.items()):
        out += [f'rectangle " " as {key} $C_PIPE {{',
                f'  rectangle "<size:18><b>{label}</b></size>\\n{folder}" as {key}_0 <<box>>']
        for n, g in enumerate([g for g in groups if key in g["containers"]], 1):
            out.append(f'  rectangle "{card(g, key)}" as {key}_{n} <<{g["level"]}>> <<card>>')
            chains.append(f"{key}_{n - 1} -[hidden]-> {key}_{n}")
        out.append("}")

    return "\n".join([*out, "", *chains, "", "@enduml", ""])

# %%
# T2 traceability matrix

# Rows of T2
def matrix_rows():
    """
    Every step of workspace.dsl, without the numbers that only stand for their sub-steps.

    Returns
    -------
    rows : dict
        (step, task) -> moved data. The task is "" unless the step differs per task.
    """

    texts = {k: v.split(" >> ")[0].strip() for k, v in dsl_steps(ROOT / "docs/architecture/System_architecture/workspace.dsl").items()}
    parents = {step[0] for step, _ in texts if "." in step}
    by_step = {}
    for (step, task), text in texts.items():
        if step not in parents:
            by_step.setdefault(step, {})[task] = text
    rows = {}
    for step in sorted(by_step, key=lambda s: (s[0], sub_key(s))):
        tasks = by_step[step]
        if len(set(tasks.values())) == 1:
            rows[(step, "")] = next(iter(tasks.values()))
        else:
            rows.update({(step, task): text for task, text in tasks.items()})

    return rows

# Entities per step
def entities_by_step():
    """
    Entities every step writes and reads, from registry.md R6.

    Returns
    -------
    entities : dict
        (step, task) -> {"写": entity IDs, "读": entity IDs}.
    """

    registry = (ROOT / "docs/architecture/Data_architecture/registry.md").read_text(encoding="utf-8")
    entities = {}
    for line in registry.split("## R6 ")[1].split("\n## ")[0].split("\n"):
        cells = [c.strip() for c in line.strip("|").split("|")]
        ids = re.findall(r"[A-Z]{3}-\d+", cells[0])
        if len(cells) != 5 or not ids:
            continue
        for verb, cell in (("写", cells[3]), ("读", cells[4])):
            for part in cell.split("、"):
                task = re.search(r"（(backtest|daily_sim)）", part)
                for step in step_refs(part):
                    entities.setdefault((step, task.group(1) if task else ""), {}).setdefault(verb, []).extend(ids)

    return entities

# T2 source
def traceability_matrix(groups, rows):
    """
    T2: one row per C4 step, with its D4 entities and the test groups that check it.

    Parameters
    ----------
    groups : list of dict
        Output of numbered_groups.
    rows : dict
        Output of matrix_rows.

    Returns
    -------
    text : str
        PlantUML source.
    """

    entities = entities_by_step()
    table, tested = ["|= 编号 |= C4 转移数据 |= 任务 |= D4 实体 |= 单元测试 |= 集成测试 |= 端到端测试 |"], 0
    for (step, task), text in rows.items():
        key = step + (f"[{task}]" if task else "")
        found = {level: [g for g in groups if g["level"] == level and key in g["steps"]] for level in LEVELS}

        # D4 entities: of the step, and of the step in this task
        ids = {}
        for k in dict.fromkeys([(step, ""), (step, task)]):
            for verb, names in entities.get(k, {}).items():
                ids.setdefault(verb, []).extend(names)
        used = r"\n".join(f"{verb} {'、'.join(dict.fromkeys(ids[verb]))}" for verb in ("写", "读") if verb in ids)
        runs = r"\n".join("人工" if t == "research" else t for t in TASKS if t in ([task] if task else tasks_of(step)))

        cells = [f"<b>{step}</b>", text if len(text) <= 30 else text[:29] + "…", runs, used or "—"]
        row = "".join(f"|{c} " for c in cells)
        if any(found.values()):
            tested += 1
            for level, matches in found.items():
                names = r"\n".join(f"{g['id']}　{span(g)}" for g in matches)
                row += f"|<{COLORS[level]}>{names} " if matches else "|— "
        else:
            row += f"|<color:#B35C00>没有：{NO_TEST.get(step, '缺测试')}</color> |— |— "
        table.append(row + "|")

    out = header("T2-test-traceability-matrix", "T2 测试追溯矩阵",
                 f"每个步骤由哪些测试检查。共 {len(rows)} 行，{tested} 行有测试")
    out += ["legend top left", "  <b>怎么看</b>　一行 = C4 的一个步骤，一格 = 检查这一步的测试组和测试编号；图上没有箭头",
            "  步骤编号和 C4、D4 图相同，D4 实体 = 这一步写、读的实体；测试组编号和 T1 相同",
            "  橙色字 = 没有自动测试，后面写原因", "  格子里的测试组：",
            *wide_table(["测试组", "名称"], [[g["id"], g["name"]] for g in groups]), "endlegend", "",
            "skinparam rectangle {", "  BackgroundColor #FFFFFF", "  BorderColor #FFFFFF", "}", "",
            "rectangle matrix [", *table, "]", "", "@enduml", ""]

    return "\n".join(out)

# %%
# Write

if __name__ == "__main__":
    cases = case_counts()
    test_groups, step_rows = numbered_groups(cases), matrix_rows()
    errors = problems(test_groups, cases, step_rows)
    if errors:
        sys.exit("测试图和代码不一致，改 test-diagrams.py 的 GROUPS：\n" + "\n".join(errors))
    folder = ROOT / "docs/architecture/Test_architecture"
    for path, source in (("T1_coverage/T1-test-coverage-map.puml", coverage_map(test_groups)),
                         ("T2_traceability/T2-test-traceability-matrix.puml", traceability_matrix(test_groups, step_rows))):
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(source, encoding="utf-8")
    print(f"test diagrams: {test_groups[-1]['last']} tests in {len(test_groups)} groups, {len(step_rows)} rows")
