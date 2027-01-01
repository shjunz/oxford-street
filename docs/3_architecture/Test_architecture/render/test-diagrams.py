"""
test-diagrams.py - Write the T1 and T2 test diagrams (.puml) from the tests folder, run by `make test-diagrams`.

GROUPS below is the only hand-written part: which test files form one function, which C4 containers and code files
they test, and which steps they check. Test numbers count the pytest cases in this order, so they move when tests
are added. Step texts come from workflow_registry.md, entities from data_registry.md R6. Stops with an error when a test file
or a code file is in no group, or a step is not defined in workflow_registry.md.

    python docs/3_architecture/Test_architecture/render/test-diagrams.py <repo root>
"""

# %%
# Imports
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT / "docs/3_architecture/System_architecture/render"))
from steps import MAPPING, TASKS, load_steps, parents, step_key, step_refs, tasks_of  # noqa: E402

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
    "fund": ("基金", "src/oxs/fund"),
    "runtime": ("任务运行与存储", "src/oxs/runtime"),
    "loader": ("策略加载", "src/oxs/strategy_loader"),
    "brokerif": ("券商接口定义", "src/oxs/broker_interface"),
    "common": ("公共代码和部署", "src/oxs、infra"),
}
LEVELS = {"unit": "单元", "integration": "集成", "end_to_end": "端到端"}

# Folder of each level; the numbers put them in order, so tests import each other relatively (a module name cannot start with a digit)
FOLDERS = {"unit": "tests/1_unit_test", "integration": "tests/2_integration_test", "end_to_end": "tests/3_end_to_end_test"}

# (level, name, containers, test files, code files, steps). Test files are relative to the folder of their level (FOLDERS), code
# files to the first container's folder, or to the repository root if they start with src/ or infra/.
GROUPS = [
    ("unit", "原始数据下载", ["etl"], ["etl/extraction/market/ibkr/test_extract_ibkr.py", "etl/test_paths.py"],
     ["extraction/market/ibkr/extract_ibkr.py", "paths.py"], "MD1 MD2 MD3"),
    ("unit", "新闻下载", ["etl"],
     ["etl/extraction/news/test_extract_news.py", "etl/extraction/news/fed/test_extract_fed.py"],
     ["workflow/workflow_fn.py", "extraction/news/extract_news.py", "extraction/news/fed/extract_fed.py"],
     "FN1 FN2"),
    ("unit", "经济假设 workflow", ["hypothesis"],
     ["agent_hypothesis/test_workflow_hy.py", "agent_hypothesis/common/test_llm.py",
      "agent_hypothesis/common/test_tracing.py"], ["workflow_hy.py", "common/llm.py", "common/tracing.py"],
     "HY1 HY2 HY3"),
    ("unit", "假设 agent", ["hypothesis"], ["agent_hypothesis/engines/test_native.py"],
     ["engines/native.py", "common/desk.py"], "HY2"),
    ("unit", "多 agent 引擎", ["hypothesis"], ["agent_hypothesis/engines/test_graph.py"],
     ["engines/graph.py", "agents/supervisor.py", "agents/hypothesis.py", "agents/critic.py", "common/chat_agent.py",
      "compare.py"], "HY2"),
    ("unit", "假设评审", ["hypothesis"], ["agent_hypothesis/test_review.py"], ["review.py", "__main__.py"], "HY4 HY5"),
    ("unit", "基金净值、费用、份额", ["fund"], ["fund/test_accounting.py"], ["accounting.py"], "FS3"),
    ("unit", "基金的文件和策略盈亏", ["fund"], ["fund/test_fund_files.py", "fund/test_strategy_results.py"],
     ["fund_files.py", "strategy_results.py"], "FS1 FS2 FS3"),
    ("unit", "基金指标和两份报告", ["fund"], ["fund/test_figures.py", "fund/test_workflow_fs.py"],
     ["figures.py", "workflow_fs.py", "__main__.py", "scorecard.py", "statement.py", "strategy_pages.py", "report_page.py"], "FS1 FS2 FS3 FS4 FS5"),
    ("unit", "证券主表、交易日历、换月日历", ["etl"],
     ["etl/transform/market/ibkr/test_instruments.py", "etl/transform/market/ibkr/test_calendars.py"],
     ["transform/market/ibkr/instruments.py", "transform/market/ibkr/calendars.py"], "MD4"),
    ("unit", "下载计划、标准化", ["etl"],
     ["etl/workflow/test_workflow_md.py", "etl/extraction/market/test_extract_market.py",
      "etl/transform/market/ibkr/test_transform_ibkr.py", "etl/test_unify.py"],
     ["workflow/workflow_md.py", "extraction/market/extract_market.py", "transform/market/ibkr/transform_ibkr.py",
      "unify.py"], "MD1 MD2 MD5"),
    ("unit", "公有 gold、取到本机", ["etl"], ["etl/test_gold.py", "etl/test_copy_local.py"],
     ["gold.py", "copy_local.py"], "MD6 RB4.2"),
    ("unit", "共享特征", ["etl"], ["etl/test_feature.py"], ["feature.py"], "MD7 RB4.2"),
    ("unit", "历史数据回测", ["simulation"],
     ["simulation/workflow/test_workflow_bt.py", "simulation/test_simulation_engine.py", "simulation/test_sample_split.py"],
     ["workflow/workflow_bt.py", "simulation_engine.py", "sample_split.py"], "BT1 BT2"),
    ("unit", "回测报告", ["simulation"],
     ["simulation/test_simulation_report.py", "simulation/test_performance_metrics.py"],
     ["simulation_report.py", "performance_metrics.py"], "BT2"),
    ("unit", "每日仿真", ["simulation"], ["simulation/workflow/test_workflow_ds.py"],
     ["workflow/workflow_ds.py", "src/oxs/live/simulation_results.py"], "DS1 DS2 PF7"),
    ("unit", "策略加载", ["loader"], ["strategy_loader/test_loader.py"], ["loader.py"], "RB1"),
    ("unit", "命令行", ["live"], ["live/test_main.py"], ["__main__.py"], "LC7"),
    ("unit", "deployment 登记和账户归属", ["live"], ["live/test_deployments.py"], ["deployments.py"], "LC7"),
    ("unit", "调仓各步骤", ["live"], ["live/workflow/test_workflow_rb.py"],
     ["workflow/workflow_rb.py", "shared.py", "operations.py"], "RB2 RB5 RB9 RB15 PF5"),
    ("unit", "实盘表现评估", ["live"], ["live/workflow/test_workflow_pf.py"], ["workflow/workflow_pf.py"],
     "PF4 PF5 PF6 PF7 PF8 PF9"),
    ("unit", "券商接口定义：订单号规则、交易日历", ["brokerif"], ["broker_interface/test_base.py"], ["base.py"], "RB7.1 PF1"),
    ("unit", "IBKR 适配器、IBKR 账本", ["live"], ["live/brokers/test_ibkr.py", "live/brokers/test_init.py"],
     ["brokers/ibkr.py", "brokers/__init__.py"], "RB2 RB7.3 RB8 RB13 RB14 PF3 PF4 TK2"),
    ("unit", "上一轮订单核对", ["pre"], ["risk/pre_trade/test_previous_round.py"], ["previous_round.py"],
     "RB7.1 RB7.2 PF1 PF2"),
    ("unit", "数据、权重、账户检查", ["pre"],
     ["risk/pre_trade/test_data_freshness.py", "risk/pre_trade/test_weight_limits.py",
      "risk/pre_trade/test_account_status.py"],
     ["data_freshness.py", "weight_limits.py", "account_status.py"], "RB9"),
    ("unit", "订单、保证金检查", ["pre"],
     ["risk/pre_trade/test_order_limits.py", "risk/pre_trade/test_margin_limits.py",
      "risk/pre_trade/test_order_approval.py"],
     ["order_limits.py", "margin_limits.py", "order_approval.py"], "RB11"),
    ("unit", "调仓日历和时间点", ["execution"],
     ["execution/test_rebalance_sessions.py", "execution/test_rebalance_schedule.py"],
     ["rebalance_sessions.py", "rebalance_schedule.py"], "RB2 TK1"),
    ("unit", "合约、整数手订单、成本", ["execution"],
     ["execution/test_tradable_assets.py", "execution/test_futures_contracts.py", "execution/test_order_plan.py",
      "execution/test_cost_estimate.py"],
     ["tradable_assets.py", "futures_contracts.py", "order_plan.py", "cost_estimate.py"], "RB10"),
    ("unit", "订单提交", ["execution"], ["execution/test_order_submit.py"], ["order_submit.py"], "RB12 RB13 RB14"),
    ("unit", "成交核对、策略盈亏", ["post"],
     ["risk/post_trade/test_fills.py", "risk/post_trade/test_strategy_pnl.py"], ["fills.py", "strategy_pnl.py"],
     "PF6"),
    ("unit", "收益归因", ["post"], ["risk/post_trade/test_attribution.py"], ["attribution.py"], "PF8"),
    ("unit", "回撤降仓", ["post"], ["risk/post_trade/test_drawdown.py"], ["drawdown.py"], "RB6"),
    ("unit", "实盘报告", ["post"], ["risk/post_trade/test_live_report.py"], ["live_report.py"], "PF9"),
    ("unit", "因子、样本、评价", ["research"],
     ["research/factor/test_operators.py", "research/combination_factor/test_combine.py",
      "research/sample/test_returns.py", "research/eval/cs/test_metrics.py"],
     ["factor/operators.py", "combination_factor/combine.py", "sample/returns.py", "eval/cs/metrics.py"], "LC3"),
    ("unit", "S3 存取、写锁", ["runtime"], ["runtime/test_storage.py"], ["storage.py"], "MD3 MD6 TK5 TK6"),
    ("unit", "任务开始和结束", ["runtime"], ["runtime/test_task.py"], ["task.py"], "TK5 TK6"),
    ("unit", "每个环节的耗时", ["runtime"], ["runtime/test_timing.py"], ["timing.py"], "TK6"),
    ("unit", "两处相同的文件", ["common"], ["test_copies.py"],
     ["src/oxs/simulation/report_table.py", "src/oxs/simulation/backtest_returns.py",
      "src/oxs/live/backtest_returns.py", "src/oxs/risk/post_trade/performance_metrics.py",
      "src/oxs/risk/post_trade/report_table.py"], "BT2"),
    ("unit", "S3 bucket 和保留规则", ["common"], ["infra/test_storage_stack.py"], ["infra/storage_stack.py"], ""),
    ("unit", "告警邮件文字", ["common"], ["infra/test_alert_messages.py"], ["infra/alert_messages.py"], ""),
    ("unit", "部署设置和策略清单", ["common"], ["infra/test_deploy_config.py"], ["infra/deploy_config.py"], ""),
    ("unit", "CI 岗位职责范围", ["common"], ["infra/test_role_scope.py"], [".github/scripts/role_scope.py"], ""),
    ("unit", "VPC 和 security group", ["common"], ["infra/test_network_stack.py"], ["infra/network_stack.py"], ""),
    ("unit", "IAM role、SSM 参数", ["common"], ["infra/test_identity_stack.py"], ["infra/identity_stack.py"], ""),
    ("unit", "ECS、ECR 和 schedule", ["common"], ["infra/test_compute_stack.py"], ["infra/compute_stack.py"], ""),
    ("unit", "告警、dashboard 和回撤 alarm", ["common"], ["infra/test_ops_stack.py"],
     ["infra/ops_stack.py", "infra/dashboards.py"], ""),
    ("unit", "dashboard 样例的示例值", ["common"], ["infra/test_dashboard_example.py"], ["infra/dashboards.py"], ""),
    ("unit", "$3 自动停用", ["common"], ["infra/test_cost_stop.py"], ["infra/cost_stop.py"], ""),
    ("integration", "下载到 gold", ["etl"], ["test_etl_pipeline.py"], ["transform/market/transform_market.py"],
     "MD1 MD2 MD3 MD4 MD5 MD6"),
    ("integration", "策略取数和权重", ["strategy", "etl"], ["test_strategy_data.py"], [],
     "MD1 MD2 MD3 MD4 MD5 MD6 MD7 RB4.2 RB5"),
    ("integration", "一次调仓", ["live", "pre", "execution", "post"], ["test_rebalance.py"], [],
     "RB2 RB5 RB7.1 RB7.2 RB8 RB9 RB10 RB11 RB12 RB14 RB15"),
    ("integration", "记录符合 JSON Schema", ["live", "pre", "execution"], ["test_record_schemas.py"], [],
     "RB7.1 RB7.2 RB11 RB14 RB15"),
    ("end_to_end", "命令行", ["live", "simulation", "etl"], ["test_cli.py"],
     ["src/oxs/simulation/__main__.py"], "TK1"),
    ("end_to_end", "一整轮：数据、调仓、回测", ["etl", "strategy", "simulation", "live", "pre", "execution"],
     ["test_trading_round.py"], [],
     "RB1 MD1 MD2 MD3 MD4 MD5 MD6 RB4.2 RB5 BT1 BT2 RB8 RB9 RB10 RB11 RB12 RB14 RB15"),
    ("end_to_end", "S3 上的一整轮", ["etl", "strategy", "live", "pre", "execution", "runtime"], ["test_s3_round.py"], [],
     "MD2 MD3 MD4 MD6 RB4.2 RB5 RB13 RB14 RB15 TK5 TK6"),
]

# Why a step has no test; any other step without one is drawn as missing
NO_TEST = {**dict.fromkeys(["LC1", "LC2", "LC4", "LC5", "LC6", "LC7"], "人工步骤"),
           **dict.fromkeys(["TK3", "TK4"], "要连真实的 IB Gateway"), "RB4.1": "还没有代码"}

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
        paths = [f"{FOLDERS[level]}/{f}" for f in files]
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
    errors += [f"{g['id']} {g['name']}: {s} 在 {MAPPING} 里没有定义" for g in groups for s in g["steps"]
               if s not in load_steps(ROOT)]

    covered = set()
    for g in groups:
        folder = ROOT / CONTAINERS[g["containers"][0]][1]
        covered |= {ROOT / c if c.startswith(("src/", "infra/", ".github/")) else folder / c for c in g["code"]}
    errors += [f"{p.relative_to(ROOT)}: 没有这个文件" for p in sorted(covered) if not p.exists()]
    errors += [f"{p.relative_to(ROOT)}: 没有写在任何一组的代码里" for p in sorted((ROOT / "src/oxs").rglob("*.py"))
               if p.name != "__init__.py" and p not in covered]

    return errors

# %%
# T1 coverage map

# Colour per test level; the D colours mean data domains, so these are others
COLORS = {"unit": "#E3F2FD", "integration": "#FFF3D6", "end_to_end": "#E4F4E4"}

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

    return [f"@startuml {name}", f"' {name} - 由 docs/3_architecture/Test_architecture/render/test-diagrams.py 生成，不要手改。",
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

# Step names of workflow_registry.md: the moved data
def step_names():
    """
    Moved data per step number.
    """

    return {step: row["转移数据"] for step, row in load_steps(ROOT).items()}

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
            f"  |<{COLORS['end_to_end']}> 绿 | 端到端测试：从命令行跑完整流程 |",
            "  卡片从上到下：测试组、测试编号、检查的步骤、被测的代码文件",
            "  同一组测到几个 container，就在几行里各出现一次，个数不重复计"]
    # Every step number written on a card, with its name from workflow_registry.md
    names = step_names()
    order = sorted({s for g in groups for s in g["steps"]}, key=step_key)
    out += ["  卡片上的 RB5 这类编号是业务步骤，和任务流程图、D4 图同一套（workflow_registry.md）："]
    out += wide_table(["步骤", "转移数据"], [[s, names[s]] for s in order]) + ["endlegend", ""]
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
    Every step of workflow_registry.md, without the numbers that only stand for their sub-steps.

    Returns
    -------
    rows : dict
        step -> moved data, in step order.
    """

    skip = parents(ROOT)

    return {step: row["转移数据"] for step, row in load_steps(ROOT).items() if step not in skip}

# Entities per step
def entities_by_step():
    """
    Entities every step writes and reads, from data_registry.md R6.

    Returns
    -------
    entities : dict
        step -> {"写": entity IDs, "读": entity IDs}.
    """

    registry = (ROOT / "docs/2_Core_Entity/Data_Entity/data_registry.md").read_text(encoding="utf-8")
    entities = {}
    for line in registry.split("## R6 ")[1].split("\n## ")[0].split("\n"):
        cells = [c.strip() for c in line.strip("|").split("|")]
        ids = re.findall(r"[A-Z]{3}-\d+", cells[0])
        if len(cells) != 5 or not ids:
            continue
        for verb, cell in (("写", cells[3]), ("读", cells[4])):
            for step in step_refs(cell, ROOT):
                entities.setdefault(step, {}).setdefault(verb, []).extend(ids)

    return entities

# T2 source
def traceability_matrix(groups, rows):
    """
    T2: one row per step, with its D4 entities and the test groups that check it.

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
    table, tested = ["|= 编号 |= 转移数据 |= 任务 |= D4 实体 |= 单元测试 |= 集成测试 |= 端到端测试 |"], 0
    for step, text in rows.items():
        found = {level: [g for g in groups if g["level"] == level and step in g["steps"]] for level in LEVELS}

        # D4 entities the step writes and reads
        ids = entities.get(step, {})
        used = r"\n".join(f"{verb} {'、'.join(dict.fromkeys(ids[verb]))}" for verb in ("写", "读") if verb in ids)
        runs = r"\n".join(t for t in TASKS if t in tasks_of(step)) or "人工"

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
    out += ["legend top left", "  <b>怎么看</b>　一行 = 一个业务步骤，一格 = 检查这一步的测试组和测试编号；图上没有箭头",
            "  步骤编号和任务流程图、D4 图相同（workflow_registry.md），D4 实体 = 这一步写、读的实体；测试组编号和 T1 相同",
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
    folder = ROOT / "docs/3_architecture/Test_architecture"
    for path, source in (("T1_coverage/T1-test-coverage-map.puml", coverage_map(test_groups)),
                         ("T2_traceability/T2-test-traceability-matrix.puml", traceability_matrix(test_groups, step_rows))):
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(source, encoding="utf-8")
    print(f"test diagrams: {test_groups[-1]['last']} tests in {len(test_groups)} groups, {len(step_rows)} rows")
