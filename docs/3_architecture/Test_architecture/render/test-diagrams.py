"""
test-diagrams.py - Write the test diagrams T0-T3 (.puml) and the table of what is not tested, run by `make test-diagrams`.
"""

# The diagrams follow the folders of tests/: T0 compares the three folders, T1 has one row per end-to-end test, T2 one row
# per integration test and workflow, T3 one diagram per container (named like its C3 diagram). File names and the number
# of tests come from tests/; what a file checks is written by hand below. Stops with an error when a test file or a code
# file is described nowhere, or a description names a file that does not exist.
#
#     python docs/3_architecture/Test_architecture/render/test-diagrams.py <repo root>

# %%
# Imports
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
OUT = ROOT / "docs/3_architecture/Test_architecture"

# %%
# Constants

END_TO_END, INTEGRATION, UNIT = "tests/1_end_to_end_test", "tests/2_integration_test", "tests/3_unit_test"

# Cards per row
COLUMNS = 4

# Fill of each part of a diagram
REAL, FAKE, CHECK, ENTRY = "#E3F2FD", "#FFE8D6", "#E4F4E4", "#FFFFFF"

# T3 diagrams: container as in its C3 diagram -> (Chinese name, folders of UNIT from top to bottom with what each does).
# A folder stands for its files and those of its sub-folders that are not listed themselves
CONTAINERS = {
    "etl": ("数据ETL", [("etl", "文件位置、字段、公有 gold、共享特征"), ("etl/extraction", "下载行情和新闻"),
                       ("etl/transform", "把 IBKR 的原始数据变成标准格式"), ("etl/workflow", "行情数据更新的命令")]),
    "research": ("策略研究", [("research", "因子计算、合成、样本和评价")]),
    "agent_hypothesis": ("经济假设", [("agent_hypothesis", "每天的流程和人工评审"), ("agent_hypothesis/common", "调用 LLM、记录过程"),
                                    ("agent_hypothesis/engines", "一个或几个 agent 提出假设")]),
    "simulation": ("仿真交易", [("simulation", "仿真引擎、样本划分、指标和报告"), ("simulation/workflow", "回测和每日仿真")]),
    "fund": ("基金", [("fund", "份额、费用、指标和两份报告")]),
    "runtime": ("任务运行与存储", [("runtime", "S3 存取、任务开始和结束、耗时")]),
    "live": ("实盘交易", [("live", "命令和 deployment"), ("live/workflow", "调仓和收盘后的流程"), ("live/brokers", "连接 IBKR")]),
    "risk-pre-trade": ("Pre-trade 风控", [("risk/pre_trade", "下单前的检查")]),
    "risk-post-trade": ("Post-trade 风控", [("risk/post_trade", "收盘后算盈亏、成交质量和回撤")]),
    "execution": ("订单生成与提交", [("execution", "把权重变成订单，再发出去")]),
    "strategy-loader": ("策略加载", [("strategy_loader", "读取策略文件夹")]),
    "broker-interface": ("券商接口定义", [("broker_interface", "券商接口的共用规则")]),
    "infra": ("基础设施", [("infra", "AWS 资源、告警、dashboard 和 CI 检查")]),
}

# Test files outside the folder of their container -> the folder they are drawn in
MOVED = {"test_copies.py": "simulation"}

# Test file -> (code it tests, separated by spaces, what it checks, fake parts). Test files are relative to UNIT; code is
# relative to src/oxs/, or to the repository root if it starts with infra/, docs/ or .github/
FILES = {
    "live/test_main.py": ("live/__main__.py", ["每个命令调用对应的函数", "命令写错时退出，什么都不运行", "flatten 没写 --yes 不执行"],
                          "命令背后的函数"),
    "live/test_deployments.py": ("live/deployments.py", ["一个账户同时只有一个 deployment", "暂停、停止、切换后旧的不能再交易",
                                                          "paper 账户不会变成 live"], ""),
    "live/workflow/test_workflow_rb.py": ("live/workflow/workflow_rb.py live/shared.py live/operations.py", ["选对信号日和执行日", "试运行不会覆盖已下单的记录",
                                                                            "没有数据就不继续"], "券商、策略"),
    "live/workflow/test_workflow_pf.py": ("live/workflow/workflow_pf.py", ["收益由成交和持仓算出", "和回测、每日仿真、IBKR 净值对比",
                                                                            "没有收盘价时不编造", "有持仓的 deployment 不能结算"], "券商、行情"),
    "live/brokers/test_ibkr.py": ("live/brokers/ibkr.py", ["下单前先写账本，再发单", "成交和手续费只记一次",
                                                            "只撤本账户的订单", "持仓、净值、保证金读对"], "IBKR 连接、S3"),
    "live/brokers/test_init.py": ("live/brokers/__init__.py", ["按策略配置选券商", "不认识的券商报错"], "IBKRBroker"),
    "risk/pre_trade/test_previous_round.py": ("risk/pre_trade/previous_round.py", ["上一轮没成交的订单全部撤掉", "不碰其他策略的订单",
                                                                                    "撤不掉就不继续"], "券商"),
    "risk/pre_trade/test_data_freshness.py": ("risk/pre_trade/data_freshness.py", ["数据是空的或过期就拦下"], ""),
    "risk/pre_trade/test_weight_limits.py": ("risk/pre_trade/weight_limits.py", ["总敞口、净敞口、单品种不超过上限", "不许做空时，负权重被拦下"], ""),
    "risk/pre_trade/test_account_status.py": ("risk/pre_trade/account_status.py", ["账户有问题时，每个问题各报一条"], ""),
    "risk/pre_trade/test_order_limits.py": ("risk/pre_trade/order_limits.py", ["订单数量和换手不超过上限", "没有价格的订单被拦下"], ""),
    "risk/pre_trade/test_margin_limits.py": ("risk/pre_trade/margin_limits.py", ["保证金不超过上限", "券商拒绝的订单先报出来"], ""),
    "risk/pre_trade/test_order_approval.py": ("risk/pre_trade/order_approval.py", ["有一项检查失败就不批准", "只有这里能批准订单"], ""),
    "execution/test_rebalance_sessions.py": ("execution/rebalance_sessions.py", ["按日、周、月选出调仓日", "跨年的那一周也对"], ""),
    "execution/test_rebalance_schedule.py": ("execution/rebalance_schedule.py", ["调仓时间点和时区换算正确", "夜盘算进下一个交易日",
                                                                                  "写成 AWS 的定时表达式"], ""),
    "execution/test_tradable_assets.py": ("execution/tradable_assets.py", ["没有交易权限的品种去掉", "不能做空时去掉负权重"], ""),
    "execution/test_futures_contracts.py": ("execution/futures_contracts.py", ["选对要交易的合约月份", "到期前按时换月"], ""),
    "execution/test_order_plan.py": ("execution/order_plan.py", ["权重换成整数手", "由多转空拆成两笔", "限价落在最小价格变动上"], ""),
    "execution/test_cost_estimate.py": ("execution/cost_estimate.py", ["买和卖都算手续费和滑点", "缺价格时报错，不估一个数"], ""),
    "execution/test_order_submit.py": ("execution/order_submit.py", ["没通过风控的订单不发", "休市或过了截止时间不发",
                                                                      "断线重试，同一订单不发两次"], "券商"),
    "risk/post_trade/test_fills.py": ("risk/post_trade/fills.py", ["滑点的正负号正确", "部分成交不算全部成交"], ""),
    "risk/post_trade/test_strategy_pnl.py": ("risk/post_trade/strategy_pnl.py", ["盈亏 = 现金变化 + 持仓市值", "换月不产生假盈亏",
                                                                                  "缺收盘价时顺延到下一天"], ""),
    "risk/post_trade/test_attribution.py": ("risk/post_trade/attribution.py", ["实盘和仿真的差，各部分加起来相等", "缺数据时写明，不猜"], ""),
    "risk/post_trade/test_drawdown.py": ("risk/post_trade/drawdown.py", ["回撤到阈值就降仓", "只在调仓日改变仓位"], ""),
    "risk/post_trade/test_live_report.py": ("risk/post_trade/live_report.py", ["各种情况都能写出 PDF"], ""),
    "strategy_loader/test_loader.py": ("strategy_loader/loader.py", ["配置写错或漏写时拒绝加载", "没填的可选功能不启用",
                                                                     "空模板不能直接运行"], ""),
    "broker_interface/test_base.py": ("broker_interface/base.py", ["由订单号认出策略和轮次", "CME 休市、周末、节假日判断正确"], ""),
    "etl/test_paths.py": ("etl/paths.py", ["原始数据和 gold 的文件名固定", "每个供应商都有设置文件"], ""),
    "etl/test_unify.py": ("etl/unify.py", ["供应商的字段名换成统一的", "日期换成交易所的收盘时间", "不是交易日就报错"], ""),
    "etl/test_gold.py": ("etl/gold.py", ["同一时间只有一个任务能写", "值变了就加新版本，旧版本保留", "按时点只读到当时已知的数据"], ""),
    "etl/test_feature.py": ("etl/feature.py", ["只重算 gold 变了的部分", "增量结果和全部重算相同", "改了定义必须换版本号"], "S3"),
    "etl/test_copy_local.py": ("etl/copy_local.py", ["只复制选中的年份和数据表", "没有 bucket 时报错"], "S3"),
    "etl/extraction/market/test_extract_market.py": ("etl/extraction/market/extract_market.py", ["只下载缺的日期，中间不留空",
                                                     "到期的合约不再下载", "调仓时只问连续合约"], "IB Gateway"),
    "etl/extraction/market/ibkr/test_extract_ibkr.py": ("etl/extraction/market/ibkr/extract_ibkr.py", ["原样存下 IBKR 的合约和 K 线",
                                                        "每次下载都留记录", "没有数据时不写文件"], "IB Gateway"),
    "etl/extraction/news/fed/test_extract_fed.py": ("etl/extraction/news/fed/extract_fed.py", ["读出新闻目录，时间换成 UTC", "正文只取文章部分"], ""),
    "etl/transform/market/ibkr/test_instruments.py": ("etl/transform/market/ibkr/instruments.py", ["每个品种一个连续合约编号", "用最新一次下载的合约信息"], ""),
    "etl/transform/market/ibkr/test_calendars.py": ("etl/transform/market/ibkr/calendars.py", ["读懂 IBKR 的交易时段", "夜盘算进下一个交易日",
                                                    "换月日和实际交易的合约一致"], ""),
    "etl/transform/market/ibkr/test_transform_ibkr.py": ("etl/transform/market/ibkr/transform_ibkr.py", ["成交价和复权价分开",
                                                         "真实 IBKR 样本也能转换", "假数据和真实数据的列相同"], "IB Gateway"),
    "etl/workflow/test_workflow_md.py": ("etl/workflow/workflow_md.py", ["命令的参数读对", "重放时不连 IBKR", "参数有冲突时拒绝运行"], "下载和重放的函数"),
    "research/factor/test_operators.py": ("research/factor/operators.py", ["滚动计算和 pandas 结果相同", "超出表格的位置是空值", "表格没对齐时报错"], ""),
    "research/combination_factor/test_combine.py": ("research/combination_factor/combine.py", ["标准化后按权重合成", "负权重把因子反过来", "不读后面的数据"], ""),
    "research/sample/test_returns.py": ("research/sample/returns.py", ["算下一根 K 线的收益", "按波动率调整收益"], ""),
    "research/eval/cs/test_metrics.py": ("research/eval/cs/metrics.py", ["已知答案的信号，IC 算得对", "分组收益和换手", "IC 衰减和半衰期"], ""),
    "agent_hypothesis/test_review.py": ("agent_hypothesis/review.py agent_hypothesis/__main__.py", ["评审只追加，以最新一条为准", "否决必须写原因"], "当前时间"),
    "agent_hypothesis/common/test_llm.py": ("agent_hypothesis/common/llm.py", ["到每天的费用上限就停", "输入太长时不发送", "出错重试后仍失败就报错"], "Amazon Bedrock"),
    "agent_hypothesis/common/test_tracing.py": ("agent_hypothesis/common/tracing.py", ["没装追踪工具也能运行", "一次运行一条追踪"], "追踪工具"),
    "agent_hypothesis/engines/test_native.py": ("agent_hypothesis/engines/native.py agent_hypothesis/common/desk.py", ["不合格的假设去掉",
                                                "最后一轮只能交结果", "工具出错时告诉模型"], "Amazon Bedrock"),
    "agent_hypothesis/engines/test_graph.py": ("agent_hypothesis/engines/graph.py agent_hypothesis/agents/supervisor.py agent_hypothesis/agents/hypothesis.py "
                                               "agent_hypothesis/agents/critic.py agent_hypothesis/common/chat_agent.py agent_hypothesis/compare.py",
                                               ["不能跳过 critic", "修改次数有上限", "被否决的记下原因"], "Amazon Bedrock"),
    "simulation/test_simulation_engine.py": ("simulation/simulation_engine.py", ["t 日信号，t+1 成交", "没有成交价就不交易", "每笔交易都扣成本"], ""),
    "simulation/test_sample_split.py": ("simulation/sample_split.py", ["IS 和 OOS 分界正确", "不分时用全部历史"], ""),
    "simulation/test_performance_metrics.py": ("simulation/performance_metrics.py", ["已知收益算出的指标正确", "没有波动时不给 Sharpe"], ""),
    "simulation/test_simulation_report.py": ("simulation/simulation_report.py", ["能写出 PDF", "标题写明按什么价格成交"], ""),
    "simulation/workflow/test_workflow_bt.py": ("simulation/workflow/workflow_bt.py", ["不下载数据就写出报告", "历史数据太短时提醒"], "策略"),
    "simulation/workflow/test_workflow_ds.py": ("simulation/workflow/workflow_ds.py live/simulation_results.py", ["重跑不改已有的日子", "漏掉的日子能补上",
                                                "实盘能读仿真写的文件", "paper 和 live 各算各的"], "策略、行情"),
    "test_copies.py": ("simulation/backtest_returns.py live/backtest_returns.py simulation/report_table.py risk/post_trade/report_table.py "
                       "risk/post_trade/performance_metrics.py", ["两处各留一份的文件内容相同", "实盘能读回测写的文件"], ""),
    "fund/test_accounting.py": ("fund/accounting.py", ["入金、赎回不改变收益率", "业绩报酬对同一段盈利只收一次", "先赎回最早的入金"], ""),
    "fund/test_figures.py": ("fund/figures.py", ["不满一年不年化", "最大回撤算得对", "资金加权收益看入金时间"], ""),
    "fund/test_fund_files.py": ("fund/fund_files.py", ["资金记录只追加、不修改", "发出去的报告不会被覆盖", "设置写错时拒绝"], "S3"),
    "fund/test_strategy_results.py": ("fund/strategy_results.py", ["真实基金只读真实账户的盈亏", "各策略的配比加起来是 1"], "deployment 登记、合约信息"),
    "runtime/test_storage.py": ("runtime/storage.py", ["旧版本不能覆盖新版本", "锁只有一个任务能拿到", "gold 只写到 S3"], "S3"),
    "runtime/test_task.py": ("runtime/task.py", ["开始时取回文件，结束时保存", "失败、中断也保存记录", "第二个任务不会同时运行"], "S3"),
    "runtime/test_timing.py": ("runtime/timing.py", ["记下每一步的耗时，出错也记", "每个步骤编号对应一个 component"], ""),
    "infra/test_network_stack.py": ("infra/network_stack.py", ["只有 IB Gateway 的 task 能连它", "S3 走内部通道"], ""),
    "infra/test_storage_stack.py": ("infra/storage_stack.py", ["bucket 私有、保留旧版本", "保留期限正确"], ""),
    "infra/test_identity_stack.py": ("infra/identity_stack.py", ["每个 task 只能写自己的文件夹", "IB Gateway 的 role 没有权限", "zsj、gsh 只能看，读不到 IBKR 密码"], ""),
    "infra/test_security.py": ("infra/security.py", ["登录信息不出现在模板里", "账户号不出现在模板里"], ""),
    "infra/test_compute_stack.py": ("infra/compute_stack.py", ["schedule 的时间和命令正确", "只运行启用的策略", "同时只有一个 IB Gateway"], ""),
    "infra/test_ops_stack.py": ("infra/ops_stack.py infra/dashboards.py", ["只有两个 dashboard", "每张表跟着下拉框筛，或标题写明不筛"], ""),
    "infra/test_monitoring.py": ("infra/monitoring.py", ["每个 task 都有告警", "周末不误报", "停研究时不影响交易的 schedule"], ""),
    "infra/test_cost.py": ("infra/cost.py", ["费用上限的设置正确", "Bedrock 单独算"], ""),
    "infra/test_alert_messages.py": ("infra/alert_messages.py", ["告警邮件写明 task、退出码和日志", "文字不超过 CloudWatch 的长度"], ""),
    "infra/test_cost_stop.py": ("infra/cost_stop.py", ["超过上限就停用 schedule", "停研究时不影响交易"], "AWS"),
    "infra/test_deploy_config.py": ("infra/deploy_config.py", ["缺设置时不能部署", "一个账户只部署一个策略", "模板策略从不部署"], "本机设置"),
    "infra/test_dashboard_example.py": ("docs/render/dashboard_example/build.py", ["每一列都有示例值", "样例里没有账户号"], ""),
    "infra/test_dashboard_filters.py": ("docs/render/dashboard_filters/build.py", ["filter 说明图和现在的 dashboard 一致"], ""),
    "infra/test_role_scope.py": (".github/scripts/role_scope.py", ["改别的岗位的文件会被拦下", "负责人批准后才通过"], "GitHub"),
}

# Code files without a unit test -> the test that runs them
ELSEWHERE = {"etl/transform/market/transform_market.py": "3_AWS/test_md_data_update.py",
             "etl/extraction/news/extract_news.py": "3_AWS/test_fn_news_download.py",
             "etl/workflow/workflow_fn.py": "3_AWS/test_fn_news_download.py",
             "agent_hypothesis/workflow_hy.py": "3_AWS/test_hy_hypothesis.py",
             **dict.fromkeys(("fund/workflow_fs.py", "fund/__main__.py", "fund/scorecard.py", "fund/statement.py",
                              "fund/strategy_pages.py", "fund/report_page.py"), "2_Local/test_fs_fund_report.py"),
             "simulation/__main__.py": "test_cli.py、test_trading_round.py"}

# T2 rows: test file -> workflow, what is tested, where it starts, real code, fake parts,
# what is compared
WORKFLOW_TESTS = [
    ("2_Local/test_bt_backtest.py", "BT 回测", "从 gold 到回测报告", "workflow_bt.run_backtest", "MD 的 gold → strategy_example\\n→ 仿真引擎 → 报告",
     "IB Gateway、时间", "后来的价格不改变以前的收益\\n手续费和滑点让收益变低\\n没有 gold 就停，不去下载"),
    ("2_Local/test_fs_fund_report.py", "FS 基金报告", "从资金记录到两份 PDF", "oxs.fund 的 flow、scorecard、\\nstatement 命令", "资金进出、策略盈亏 → 份额\\n和费用 → PDF",
     "基准行情、策略盈亏", "过去的报告不含后来的事\\nScorecard 不出现投资人\\n输入有错时退出，不写报告"),
    ("3_AWS/test_rb_rebalance.py", "RB 调仓", "一次调仓从头到尾", "workflow_rb.rebalance", "实盘交易 → Pre-trade 风控\\n→ 订单生成与提交 → Post-trade 风控",
     "券商、策略、行情", "休市、风控不过时不下单\\n重跑不重复下单\\n回撤到阈值时按比例缩小仓位"),
    ("3_AWS/test_rb_strategy_data.py", "RB 调仓", "取数和算权重（RB3–RB5）", "策略包的 data.py、weights.py", "策略包 → 数据ETL → gold",
     "IB Gateway", "缺的数据会补下载\\n收盘前不用当天的 K 线\\n权重符合策略设置"),
    ("3_AWS/test_pf_performance.py", "PF 表现评估", "成交后算盈亏，交给下一次 RB", "workflow_pf.performance", "RB 的订单 → Post-trade 风控\\n→ 盈亏、报告 → 下一次 RB",
     "券商、策略、行情", "盈亏 = 持仓变动 − 手续费\\n亏 15% 后，下一次 RB 的仓位减半\\nRB 会补跑漏掉的 PF"),
    ("3_AWS/test_md_data_update.py", "MD 行情数据更新", "从下载到 gold", "extract_market、transform_market", "下载 → 原始数据\\n→ 标准格式 → gold",
     "IB Gateway、当前时间", "重建后 gold 相同\\n价格修订时加新版本\\n停在中间后能接着做"),
    ("3_AWS/test_fn_news_download.py", "FN Fed 新闻下载", "从新闻目录到存下正文", "workflow_fn.data_update_fed", "读目录 → 下载网页\\n→ bronze、新闻目录",
     "美联储网站、S3", "同一篇新闻只下载一次\\n到每天的上限就停\\n打不开的网页留到下一次"),
    ("3_AWS/test_hy_hypothesis.py", "HY 经济假设", "从当天的新闻到经济假设", "workflow_hy 的运行函数", "新闻 → 摘要 → 假设\\n→ 检查 → 保存",
     "Amazon Bedrock、当前时间", "没有相关新闻就不提假设\\n重跑只补没做完的\\n调用失败也记下费用"),
    ("3_AWS/test_ds_daily_sim.py", "DS 每日仿真", "上线后逐日仿真", "workflow_ds.run_daily_sim", "MD 的 gold → strategy_example\\n→ 仿真引擎 → 每日盈亏",
     "IB Gateway、时间、调仓记录", "同一天的收益和回测相同\\n价格修订后，已写的日子不变\\n没上线的策略不仿真"),
    ("test_record_schemas.py", "共用", "写出的 JSON 记录符合格式", "workflow_rb.rebalance\\n和 IBKR 账本、基金报告", "写记录的代码\\nD3 的 JSON Schema",
     "券商、策略、行情", "每种记录的字段\\n和文档里的 schema 一致"),
]

# T1 rows: test file -> workflows it passes, scenario, command, real code, fake parts, what is compared
SCENARIOS = [
    ("test_trading_round.py", "MD → RB、BT", "更新数据，再调仓或回测", "oxs.live rebalance、halt、flatten\\noxs.simulation backtest",
     "一条命令的全部代码\\n策略用 strategy_example", "券商、IB Gateway、时间", "退出码、运行记录、订单\\n风控不过时不下单\\n回测只读 gold"),
    ("test_s3_round.py", "MD → RB → RB", "文件都在 S3，每个任务从空磁盘开始", "oxs.live rebalance --submit", "一条命令的全部代码\\n加上 S3 存取",
     "券商、IB Gateway、时间、S3", "下一个任务能读到上一个写的文件\\n重启后不重复下单"),
    ("test_cli.py", "不经过 workflow", "在新的 Python 进程里输入命令", "python -m oxs.live、oxs.simulation、\\noxs.etl.workflow.workflow_md", "命令的入口和参数",
     "没有；只测不连券商的命令", "帮助、报错和退出码\\n定时表达式\\n实盘和仿真互不导入"),
]

# What no test covers -> why, what it relies on now; written to the README between the marks
NOT_TESTED = [
    ("真实的 IB Gateway 和 IBKR 账户（TK3、TK4）", "要登录真实的 IB Gateway", "paper 账户上的运行记录和告警邮件"),
    ("部署到 AWS 以后的运行", "测试不登录 AWS", "`cdk synth` 检查模板，部署后看 dashboard"),
    ("策略生命周期（LC）", "人工步骤", "上线前看回测报告"),
    ("策略的品种池有效期（RB4.1）", "还没有代码", "—"),
]
MARKS = ("<!-- not-tested:start -->", "<!-- not-tested:end -->")

# %%
# Tests

# Tests per file
def case_counts():
    """
    Number of tests per file, from pytest --collect-only.

    Returns
    -------
    counts : Counter
        Tests per path relative to the repository root.
    """

    run = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", "tests"],
                         cwd=ROOT, capture_output=True, text=True)
    if run.returncode:
        sys.exit(run.stdout[-2000:] + run.stderr[-2000:])

    return Counter(line.split("::")[0] for line in run.stdout.split("\n") if "::" in line)

# Folder a unit test file is drawn in
def block_of(path):
    """
    The deepest folder of CONTAINERS that holds a unit test file.

    Parameters
    ----------
    path : str
        Path relative to UNIT.

    Returns
    -------
    folder : str
        "" if no container has the file.
    """

    folders = [folder for _, blocks in CONTAINERS.values() for folder, _ in blocks if path.startswith(f"{folder}/")]

    return MOVED.get(path) or max(folders, key=len, default="")

# Path of a code file
def code_path(code):
    """
    Path of a code file named in FILES.

    Parameters
    ----------
    code : str
        Relative to src/oxs/, or to the repository root if it starts with infra/, docs/ or .github/.

    Returns
    -------
    path : Path
        Path in the repository.
    """

    return ROOT / code if code.startswith(("infra/", "docs/", ".github/")) else ROOT / "src/oxs" / code

# Mistakes in the descriptions
def problems(counts):
    """
    Differences between the descriptions and the files in tests/ and src/.

    Parameters
    ----------
    counts : Counter
        Output of case_counts.

    Returns
    -------
    errors : list of str
        Empty if every test file and every code file is described.
    """

    described = {f"{UNIT}/{f}" for f in FILES} | {f"{INTEGRATION}/{row[0]}" for row in WORKFLOW_TESTS}
    described |= {f"{END_TO_END}/{row[0]}" for row in SCENARIOS}
    errors = [f"{f}: 没有写说明" for f in sorted(set(counts) - described)]
    errors += [f"{f}: 写了说明，但没有这个测试文件" for f in sorted(described - set(counts))]
    errors += [f"{f}: 不属于 CONTAINERS 里的任何文件夹" for f in FILES if not block_of(f)]
    tested = {code_path(c) for codes, _, _ in FILES.values() for c in codes.split()} | {code_path(c) for c in ELSEWHERE}
    errors += [f"{p.relative_to(ROOT)}: 没有这个文件" for p in sorted(tested) if not p.exists()]
    errors += [f"{p.relative_to(ROOT)}: 没有写在任何测试文件的说明里，也不在 ELSEWHERE 里" for p in sorted((ROOT / "src/oxs").rglob("*.py"))
               if p.name != "__init__.py" and p not in tested]

    return errors

# %%
# Drawing

# Opening lines of a diagram
def header(name, title, purpose):
    """
    Opening lines shared by the diagrams.

    Parameters
    ----------
    name : str
        File name without its ending.
    title, purpose : str
        Title, and the question the diagram answers.

    Returns
    -------
    lines : list of str
        PlantUML lines.
    """

    return [f"@startuml {name}", f"' {name} - 由 docs/3_architecture/Test_architecture/render/test-diagrams.py 生成，不要手改。",
            "!include ../../Data_architecture/common/style.iuml", "hide stereotype", "skinparam defaultTextAlignment left", "",
            "title", f"<size:24><b>{title}</b></size>", f"<size:15><plain>{purpose}</plain></size>", "end title", ""]

# Card of one test file
def card(path, count):
    """
    Text of one test file's card.

    Parameters
    ----------
    path : str
        Path relative to UNIT.
    count : int
        Number of tests.

    Returns
    -------
    text : str
        Name, number of tests, tested code, what it checks and the fake parts.
    """

    codes, checks, fake = FILES[path]
    names = codes.replace("__", "~__").split()
    # The first file with its folder, the others by name, two per line; a name used twice keeps its folder
    bases = Counter(n.rsplit("/", 1)[-1] for n in names)
    rest = [n.rsplit("/", 1)[-1] if bases[n.rsplit("/", 1)[-1]] == 1 else "/".join(n.rsplit("/", 2)[-2:]) for n in names[1:]]
    others = [f"<color:#555555>　　{'、'.join(rest[i:i + 2])}</color>" for i in range(0, len(rest), 2)]
    lines = [f"<size:15><b>{path.rsplit('/', 1)[-1]}</b></size>　<color:#555555>{count} 个</color>",
             f"<color:#555555>测　{names[0]}</color>", *others, *(f"• {c}" for c in checks)]
    if fake:
        lines.append(f"<color:#B35C00>假的：{fake}</color>")

    return r"\n".join(lines)

# T3 source
def container_map(container, counts):
    """
    T3 of one container: one block per folder, one card per test file.

    Parameters
    ----------
    container : str
        Key of CONTAINERS.
    counts : Counter
        Output of case_counts.

    Returns
    -------
    text : str
        PlantUML source.
    """

    label, blocks = CONTAINERS[container]
    groups = [(folder, text, [f for f in FILES if block_of(f) == folder]) for folder, text in blocks]
    files = [f for _, _, members in groups for f in members]
    total = sum(counts[f"{UNIT}/{f}"] for f in files)
    twin = "代码在 infra/" if container == "infra" else f"代码见 C3-{container}"
    out = header(f"T3-{container}", f"T3 单元测试：{label}", f"每个测试文件测哪段代码、检查什么。{len(files)} 个文件，{total} 个测试；{twin}")
    out += ["top to bottom direction", "skinparam nodesep 14", "skinparam ranksep 16", "skinparam packageStyle rectangle", "",
            "legend top left", "  <b>怎么看</b>　一个方框 = tests/3_unit_test/ 里的一个文件夹，一张卡片 = 一个测试文件；图上没有箭头",
            "  卡片从上到下：测试文件名和测试个数、被测的代码、检查什么、哪些部分是假的",
            f"  |<{REAL}> 蓝 | 只用写在测试里的小数据，没有假的部分 |", f"  |<{FAKE}> 橙 | 有假的部分，写在卡片最后一行 |",
            "  每张卡片只列主要的检查，不是全部", "endlegend", "",
            "<style>", ".card, .blank {", "  MinimumWidth 330", "}", "</style>",
            "skinparam rectangle<<blank>> {", "  BackgroundColor transparent", "  BorderColor transparent", "}", ""]
    columns = min(COLUMNS, max(len(members) for _, _, members in groups))
    links, above = [], []
    for n, (folder, text, members) in enumerate(groups):
        # Empty cards fill up the last row, so that every card stays in its column
        size = -(-len(members) // columns) * columns
        block = [f"C{n}_{i}" for i in range(size)]
        out.append(f'rectangle "<size:17><b>{folder}/</b></size>　<size:14>{text}</size>" as B{n}_ $C_PIPE {{')
        for i, name in enumerate(block):
            if i < len(members):
                f = members[i]
                out.append(f'  rectangle "{card(f, counts[f"{UNIT}/{f}"])}" as {name} <<card>> {FAKE if FILES[f][2] else REAL}')
            else:
                out.append(f'  rectangle " " as {name} <<blank>>')
        out.append("}")
        links += [f"{a} -[hidden]down-> {b}" for a, b in zip(block, block[columns:])]
        links += [f"{a} -[hidden]down-> {b}" for a, b in zip(above, block)]
        above = block[-columns:]
    out += ["", *links, "", "@enduml", ""]

    return "\n".join(out)

# One row of T0, T1 and T2
def flow_row(i, name, entry, real, fake, check):
    """
    Boxes and arrows of one row: what runs, from where it starts to what is compared.

    Parameters
    ----------
    i : int
        Number of the row, unique in the diagram.
    name, entry, real, fake, check : str
        Text of the five boxes.

    Returns
    -------
    boxes, links : list of str
        PlantUML lines.
    """

    boxes = [f'rectangle "{name}" as N{i} $C_PIPE', f'rectangle "<b>从哪里进入</b>\\n{entry}" as E{i} {ENTRY}',
             f'rectangle "{real}" as R{i} {REAL}', f'rectangle "<color:#B35C00>假的</color>\\n{fake}" as F{i} {FAKE}',
             f'rectangle "核对\\n{check}" as K{i} {CHECK}']
    links = [f"N{i} -[hidden]-> E{i}", f"E{i} --> R{i} : 运行", f"R{i} <--> F{i} : 请求和回答", f"R{i} ---> K{i} : 结果"]

    return boxes, links

# T1 and T2 source
def flow_map(name, title, purpose, folder, rows, notes, counts):
    """
    T1 or T2: one row per test file.

    Parameters
    ----------
    name, title, purpose : str
        As in header.
    folder : str
        Folder of the test files.
    rows : list of tuple
        WORKFLOW_TESTS or SCENARIOS.
    notes : list of str
        Extra legend lines.
    counts : Counter
        Output of case_counts.

    Returns
    -------
    text : str
        PlantUML source.
    """

    total = sum(counts[f"{folder}/{row[0]}"] for row in rows)
    out = header(name, title, f"{purpose}{len(rows)} 个文件，{total} 个测试")
    out += ["left to right direction", "skinparam nodesep 26", "skinparam ranksep 46", "skinparam packageStyle rectangle", "",
            "legend top left", f"  <b>怎么看</b>　一行 = {folder}/ 里的一个测试文件，从左往右是测试运行的顺序",
            f"  |<{REAL}> 蓝 | 真的代码 |", f"  |<{FAKE}> 橙 | 假的部分：不连网络、不用真实账户 |", f"  |<{CHECK}> 绿 | 核对的结果，只列主要的 |",
            *notes, "endlegend", ""]
    links = []
    # Graphviz stacks the rows from the bottom up, so the last row is written first
    for i, (file, workflow, question, *boxes) in reversed(list(enumerate(rows, 1))):
        label = (f"<size:18><b>{workflow}</b></size>\\n{question}\\n\\n<color:#555555>{file}</color>\\n"
                 f"<color:#555555>{counts[f'{folder}/{file}']} 个测试</color>")
        lines, arrows = flow_row(i, label, *boxes)
        out += lines
        links += arrows
    out += ["", *links, "", "@enduml", ""]

    return "\n".join(out)

# T0 source
def overview(counts):
    """
    T0: one row per test folder, from where the test enters to what it checks.

    Parameters
    ----------
    counts : Counter
        Output of case_counts.

    Returns
    -------
    text : str
        PlantUML source.
    """

    rows = [
        (END_TO_END, "1　端到端测试", "从命令行开始，几个 workflow 连起来对不对", "运行命令行\\n例如 oxs.live rebalance … --submit",
         "<b>一条命令的全部代码</b>\\n从读配置到写文件", "<b>券商、行情、时间、S3</b>\\nFakeBroker、FakeIB、内存里的 S3",
         "<b>退出码、文件、发出的订单</b>\\n例如：重启后不重复下单"),
        (INTEGRATION, "2　集成测试", "一个 workflow 里的几个 container 接起来对不对", "调用一个任务的流程函数",
         "<b>几个模块连着跑</b>\\n例如 取数 → 权重 → 风控 → 下单", "<b>券商、行情、时间</b>\\nFakeBroker、FakeIB",
         "<b>运行记录、gold、发出的订单</b>\\n例如：休市时记录是 blocked，没有订单"),
        (UNIT, "3　单元测试", "一个函数或 class 的规则对不对", "测试直接调用函数",
         "<b>一个函数或 class</b>\\n例如 order_submit.py", "<b>只有它用到的外部连接</b>\\n多数测试不需要",
         "<b>返回值、报错</b>\\n例如：同一订单不发两次"),
    ]
    out = header("T0-test-overview", "T0 测试总览", "三类测试有什么区别：从哪里进入、哪些是真的、哪些是假的、核对什么。"
                 f"共 {sum(counts.values())} 个测试")
    out += ["left to right direction", "skinparam nodesep 26", "skinparam ranksep 46", "skinparam packageStyle rectangle", "",
            "legend top left", "  <b>怎么看</b>　一行 = tests/ 里的一个文件夹，从左往右是一个测试运行的顺序；从大到小：越往下，一个测试跑到的代码越少，测试个数越多",
            f"  |<{REAL}> 蓝 | 真的代码（src/oxs/ 或 infra/） |", f"  |<{FAKE}> 橙 | 假的部分：不连网络、不用真实账户 |",
            f"  |<{CHECK}> 绿 | 测试核对的结果 |",
            "  三类共用：conftest.py 把数据路径换到临时文件夹、关掉 S3；fakes.py 是假的 IB Gateway、券商和 Bedrock",
            "  每次 PR 由 CI 全部运行；src/ 里 docstring 的例子（doctest）另外运行，不算在这里",
            "  <b>三类都测不到</b>：真实的 IB Gateway 和 IBKR 账户、部署到 AWS 以后的运行", "endlegend", ""]
    links = []
    for i, (folder, name, question, entry, real, fake, check) in reversed(list(enumerate(rows, 1))):
        files = [f for f in counts if f.startswith(f"{folder}/")]
        size = sum(counts[f] for f in files)
        label = f"<size:20><b>{name}</b></size>\\n{folder}/\\n{len(files)} 个文件，{size} 个测试\\n\\n<b>{question}？</b>"
        lines, arrows = flow_row(i, label, entry, real, fake, check)
        out += lines
        links += arrows
    out += ["", *links, "", "@enduml", ""]

    return "\n".join(out)

# %%
# Write

# README table
def write_not_tested():
    """
    Write the tables of what has no test between the MARKS of the README.

    Returns
    -------
    None
    """

    readme = OUT / "README.md"
    text = readme.read_text(encoding="utf-8")
    table = ["| 没有测到什么 | 为什么 | 现在靠什么检查 |", "| --- | --- | --- |", *(f"| {' | '.join(row)} |" for row in NOT_TESTED), "",
             "下面的代码文件没有单元测试：", "", "| 代码文件 | 现在在哪里测 |", "| --- | --- |",
             *(f"| `src/oxs/{code}` | {where} |" for code, where in ELSEWHERE.items())]
    start, end = (re.escape(m) for m in MARKS)
    body = "\n".join([MARKS[0], *table, MARKS[1]])
    readme.write_text(re.sub(f"{start}.*{end}", lambda m: body, text, flags=re.S), encoding="utf-8")

if __name__ == "__main__":
    cases = case_counts()
    errors = problems(cases)
    if errors:
        sys.exit("测试图和代码不一致，改 test-diagrams.py 里的说明：\n" + "\n".join(errors))
    notes = ["  LC 策略生命周期是人工流程，没有自己的命令，所以没有集成测试"]
    sources = {"T0_overview/T0-test-overview": overview(cases),
               "T1_end_to_end/T1-end-to-end-test": flow_map(
                   "T1-end-to-end-test", "T1 端到端测试", "使用者输入命令，几个 workflow 连起来对不对。", END_TO_END, SCENARIOS, [], cases),
               "T2_integration/T2-integration-test": flow_map(
                   "T2-integration-test", "T2 集成测试", "每个 workflow 里的 container 接起来对不对。", INTEGRATION, WORKFLOW_TESTS, notes, cases),
               **{f"T3_unit/T3-{c}": container_map(c, cases) for c in CONTAINERS}}
    for path, source in sources.items():
        (OUT / path).parent.mkdir(parents=True, exist_ok=True)
        (OUT / f"{path}.puml").write_text(source, encoding="utf-8")
    write_not_tested()
    print(f"test diagrams: {len(sources)} diagrams, {len(cases)} test files, {sum(cases.values())} tests")
