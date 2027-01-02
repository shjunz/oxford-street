# llx 的想法

本文放 llx 提出的想法，一行一条。归谁看 git 历史或讨论记录，不看这件事属于哪个岗位；日期是最早 commit 的日期，还没 commit 的是讨论的日期；规则见 [Project_Management.md](../../../../.claude/rules/Project_Management.md)。

## 1. 还没写草案

| 日期 | 想法 | 需求编号 | 证据 | 去向 |
| --- | --- | --- | --- | --- |
| 2027-01-02 | 建立性能基准：用固定的数据和固定的命令，测回测、每日仿真、因子算子和 rebalance 每一步的耗时、P95 和峰值内存，数据量从现在的 6 个品种逐级放大。现在只有 AWS 上每一步的耗时，没有内存，也没有放大后的结果。初步数据：rebalance 从触发到结束的中位数是 58 秒，其中约 50 秒在等 task 启动，算权重 0.002 秒；本机回测 624 个交易日，仿真引擎约 0.02 秒 | FR-SIM-001、FR-INFRA-004 | llx 和 Claude 的讨论，还没 commit | 还没写草案 |
| 2027-01-02 | 用 C++20 和 pybind11 重写计算最重的一个函数，Python 接口不变，和原来的实现比结果和速度。先做性能基准，基准证明计算是瓶颈才进正式代码。按初步数据，仿真引擎、风控和下单都不是瓶颈；候选是大规模因子研究的 `src/oxs/research/factor/operators.py`（已经用 numba 并行，要和 numba 比）和以后按调仓时间点的回测。进正式代码的代价是 image（ARM64）和 CI 都要加编译 | FR-SIM-001、FR-RES-001、FR-SIM-007 | llx 和 Claude 的讨论，还没 commit | 还没写草案 |
| 2027-01-02 | 加入 Modern C++ 以后，把 Python 和 C++ 之间的 pybind11 接口也画进 C3 的 API-xx 图：两边在同一个进程里运行，所以属于 C3，不画进 C2。`render/api/components.py` 现在只读 Python 代码，到时要能读出 pybind11 导出的函数。等上面一条的 C++ 代码写出来以后再做 | 无 | llx 和 Claude 的讨论，还没 commit | 还没写草案 |
| 2027-01-02 | 核对 AWS 上实际部署的资源和 `infra/` 的代码是否一致：只读，用 `cdk diff` 和 CloudFormation drift detection，列出差异、失败的运行和每月费用，并定下多久核对一次。现在 `cdk diff` 只在部署前手动运行，在 console 里手动改过的资源不会被发现。performance 的失败一起看：2026-12-25 是没有权限建 `/app/accounts`，后来的 image 已经修好；2027-01-01（假日）是 IBKR 没有给 3 个合约的收盘价，原因还没查清 | FR-INFRA-001、FR-INFRA-002、FR-INFRA-005 | llx 和 Claude 的讨论，还没 commit | 还没写草案 |
| 2027-01-01 | 修一个报错信息。`strategy_example` 和 `strategy_template` 的 `data.py`：配置了 `today_bar: false`、又没有 gold 时，报 `KeyError: 'timestamp'`，看不出原因；应该报“public gold has no daily bars…”。两种情况都会停下、不下单，所以不急。改法是先检查 `bars.empty`，再按时间筛选，筛选后再检查一次。这两个文件归 Researcher & PM，动手前由 zsj 核实 | FR-DATA-003 | commit e5185f7 | 还没写草案 |
| 2026-12-31 | 代码里的 `strategy_example` 也改名 `futures_momentum`。它正在 paper 账户运行，要迁移 S3 记录、重建定时和告警、改 IBKR 配置名，再重新部署 | 无 | commit c9c2d73 | 还没写草案 |
| 2026-12-30 | 给回补历史加结束日期（MD2、MD3）。现在 `--start` 早于已下载的最早起点时会重新下载，从 bronze 重放用 `--no-download`，没有结束日期。IBKR 的复权日线和连续合约只能取到今天，结束日期只对到期月合约的成交价日线有用 | FR-DATA-007 | commit 20ce365 | 还没写草案 |
| 2026-12-30 | 换更贵的模型前，决定 `oxs-research-budget` 要不要提高。Agent PR 2 以后 Bedrock 每月约 $0.42，Nova Micro 用 $3 够 | FR-INFRA-005 | commit 20ce365 | 还没写草案 |
| 2026-12-30 | 决定第一个特征集放哪些特征（MD7，registry R8）。`src/oxs/etl/feature.py` 能算 `return`、`volatility`、`mean`；`strategy_example` 的 `price_basic` 只演示写法，`weights.py` 没有用到 | FR-DATA-003 | commit 20ce365 | 还没写草案 |
| 2026-12-30 | PR 自动请负责岗位 review（`role-scope` 现在只拦下，不通知） | FR-INFRA-001 | commit e6755b4 | 还没写草案 |
| 2026-12-30 | I1 的 Ⓔ Ⓣ 线：IGW 到 Internet 的线贴着 ECS cluster 的右边往下走。试过两种排法都更乱，暂时不改（`Infra_architecture/I1-network.puml`） | 无 | commit 7584328 | 还没写草案 |
| 2026-12-30 | CD：有人批准后自动部署，只在收盘后或周末 | FR-INFRA-001 | commit 20ce365 | 还没写草案 |

## 2. 已经往下走

| 日期 | 想法 | 需求编号 | 证据 | 去向 |
| --- | --- | --- | --- | --- |
| 2027-01-02 | 删掉 native 引擎 | FR-AI-003 | llx 和 Claude 的讨论，还没 commit | [进行中](../../code_next_update/llx/next_update.md) |
| 2027-01-02 | 接口目录和时序图 | 无 | commit de8b36c | [进行中](../../code_next_update/llx/next_update.md) |
| 2027-01-02 | OXS-Infra 对比 paper / live 和每日仿真的运行性能 | FR-INFRA-004、FR-SIM-004 | llx 和 Claude 的讨论，还没 commit | [进行中](../../code_next_update/llx/next_update.md) |
| 2027-01-02 | OXS-Strategy 对比 paper / live 和每日仿真的策略数据 | FR-PERF-002、FR-PERF-004、FR-INFRA-004、FR-SIM-004 | llx 和 Claude 的讨论，还没 commit | [进行中](../../code_next_update/llx/next_update.md) |
| 2027-01-01 | 给 zsj 和 gzh 各开一个 AWS 账号 | FR-INFRA-003 | llx 和 Claude 的讨论，还没 commit | [进行中](../../code_next_update/llx/next_update.md) |
| 2027-01-01 | `infra/` 的代码按 I1–I7 分文件 | 无 | llx 和 Claude 的讨论，还没 commit | [进行中](../../code_next_update/llx/next_update.md) |
| 2027-01-01 | 新闻和经济假设按策略分 | FR-AI-001、FR-AI-003 | llx 和 Claude 的讨论，还没 commit | [草案](../../Draft/llx/hypotheses_by_strategy.md) |
| 2027-01-01 | AWS 资源按 workflow 命名 | FR-INFRA-004 | commit e5185f7 | [草案](../../Draft/llx/aws_names_by_workflow.md) |
| 2027-01-01 | 两个 dashboard 按 workflow、container 和岗位筛选 | FR-INFRA-004 | llx 和 Claude 的讨论，还没 commit | [进行中](../../code_next_update/llx/next_update.md) |
| 2027-01-01 | 补 workflow 的集成测试 | 无 | commit e5185f7 | [进行中](../../code_next_update/llx/next_update.md) |
| 2027-01-01 | 按新规则更新文档和代码的格式 | 无 | commit a347b5d | [进行中](../../code_next_update/llx/next_update.md) |
| 2026-12-31 | 基金报告重新设计：Investor_report 和 raise_report（暂缓） | FR-PERF-006、FR-PORT-003、FR-PERF-003 | commit c9c2d73 | [草案](../../Draft/llx/fund_report_redesign.md) |
| 2026-12-31 | OXS-Strategy dashboard 按基金筛选 | FR-INFRA-004 | commit c9c2d73 | [草案](../../Draft/llx/dashboard_by_fund.md) |
| 2026-12-31 | 让 PR 批准规则生效，定下贡献的算法 | FR-INFRA-001 | commit e08851d | [进行中](../../code_next_update/zsj/next_update.md) |
| 2026-12-30 | 基金 Scorecard（Scorecard PR 12–15） | FR-PERF-006、FR-PORT-003 | commit e6755b4 | [草案](../../Draft/llx/fund_scorecard_real_data.md) |
| 2026-12-30 | 基金 Scorecard PR 12、13：验收 | FR-PERF-006、FR-PORT-003 | commit e6755b4 | [进行中](../../code_next_update/llx/next_update.md) |
| 2026-12-30 | 用账单核对 LLM 费用的估算 | FR-AI-006、FR-INFRA-005 | commit 20ce365 | [进行中](../../code_next_update/llx/next_update.md) |
| 2026-12-30 | 持仓量和结算价（期货 PR 7） | FR-DATA-002 | commit 20ce365 | [草案](../../Draft/llx/open_interest_settlement.md) |
| 2026-12-30 | 品种池有效期（RB4.1） | FR-STR-002 | commit 20ce365 | [草案](../../Draft/llx/universe_validity.md) |
| 2026-12-30 | 策略卡片的 enabled 和配置不一致 | FR-STR-001 | commit 20ce365 | [草案](../../Draft/llx/strategy_card_enabled.md) |
| 2026-12-30 | 交易日历和换月日历的核对（期货 PR 4） | FR-DATA-004 | commit 20ce365 | [进行中](../../code_next_update/llx/next_update.md) |
| 2026-12-30 | Fed 新闻下载的核对 | FR-DATA-008 | commit 20ce365 | [进行中](../../code_next_update/llx/next_update.md) |
| 2026-12-30 | 评审假设 | FR-AI-004 | commit 20ce365 | [进行中](../../code_next_update/zsj/next_update.md) |
| 2026-12-30 | 部署每日仿真，再删掉和回测收益的对比 | FR-SIM-004 | commit 20ce365 | [进行中](../../code_next_update/llx/next_update.md) |
| 2026-12-30 | 确认收益归因的算式（PF8） | FR-PERF-002 | commit 20ce365 | [草案](../../Draft/llx/attribution_formula.md) |
| 2026-12-30 | 账户字段、realizedPNL 和订单事件（期货 PR 5） | FR-OPS-006 | commit 20ce365 | [草案](../../Draft/llx/account_fields_order_events.md) |
| 2026-12-30 | IBKR Flex 结单对账（期货 PR 6） | FR-OPS-007 | commit 20ce365 | [草案](../../Draft/llx/flex_reconciliation.md) |
| 2026-12-30 | 订单类型扩展（期货 PR 8） | FR-EXEC-005、FR-RISK-002 | commit 20ce365 | [草案](../../Draft/llx/order_types.md) |
| 2026-12-30 | 跨轮保护性订单和 Combo 换月的设计草案（期货 PR 9） | FR-EXEC-006 | commit 20ce365 | [草案](../../Draft/llx/protective_orders_combo_roll.md) |
| 2026-12-30 | 接入 Linear | 无 | commit 20ce365 | [草案](../../Draft/llx/linear.md) |
| 2026-12-30 | rebalance 运行中写公有 gold（架构评审 7.2） | FR-DATA-006 | commit 20ce365 | [草案](../../Draft/llx/gold_write_in_rebalance.md) |
| 2026-12-30 | `brokers/ibkr.py` 同时是券商 adapter 和账本（架构评审 7.3） | FR-OPS-005 | commit 20ce365 | [草案](../../Draft/llx/broker_adapter_and_ledger.md) |
| 2026-12-30 | 检查库里有撤单动作（架构评审 7.4） | FR-RISK-001 | commit 20ce365 | [草案](../../Draft/llx/cancel_in_checks.md) |
| 2026-12-30 | rebalance 里会先跑 performance（架构评审 7.5） | FR-PERF-001 | commit 20ce365 | [草案](../../Draft/llx/performance_in_rebalance.md) |
| 2026-12-30 | 回测和实盘各留一份的文件（架构评审 7.6） | FR-SIM-002、FR-PERF-004 | commit 20ce365 | [草案](../../Draft/llx/duplicate_files.md) |
| 2026-12-30 | Agent PR 3：搬到 AgentCore Runtime | FR-AI-003 | commit 20ce365 | [草案](../../Draft/llx/agentcore_runtime.md) |
| 2026-12-30 | 岗位改名的后续 | 无 | commit 20ce365 | [进行中](../../code_next_update/llx/next_update.md) |
| 2026-12-30 | Infra 文档的两处名字不一致 | FR-INFRA-003 | commit 20ce365 | [草案](../../Draft/llx/infra_doc_names.md) |
| 2026-12-30 | CI：自动测试和岗位职责范围检查 | FR-INFRA-001 | commit e6755b4 | [进行中](../../code_next_update/llx/next_update.md) |
| 2026-12-30 | 任务流程文件改名和 ETL 拆分的核对 | FR-INFRA-002 | commit 20ce365 | [进行中](../../code_next_update/llx/next_update.md) |
| 2026-12-30 | 多 agent 经济假设（Agent PR 1、2） | FR-AI-003 | commit 20ce365 | [进行中](../../code_next_update/llx/next_update.md) |
| 2026-12-30 | 收窄后的 task role 和重组后的 Infra 文档 | FR-INFRA-003 | commit 20ce365 | [进行中](../../code_next_update/llx/next_update.md) |
| 2026-12-28 | 按调仓时间点运行（日内 PR 2–4） | FR-DATA-001、FR-PERF-005、FR-STR-003、FR-SIM-007、FR-RISK-003 | commit 7584328 | [草案](../../Draft/llx/rebalance_time_points.md) |
| 2026-12-28 | dashboard 的时间列 | FR-INFRA-004 | commit 0795e2e | [进行中](../../code_next_update/llx/next_update.md) |
| 2026-12-27 | 查 credit 的余额和到期日 | FR-INFRA-005 | commit 25be4e3 | [草案](../../Draft/llx/aws_credit_balance.md) |
| 2026-12-25 | 根目录 README 的基础设施一段 | 无 | commit 97dac81 | [草案](../../Draft/llx/root_readme_infra.md) |
| 2026-12-20 | 删掉旧的环境变量 | 无 | commit 4a74830 | [草案](../../Draft/llx/old_env_vars.md) |
| 2026-12-08 | 回测复用研究的评价指标 | FR-SIM-002 | commit 52f7281 | [草案](../../Draft/llx/backtest_reuse_metrics.md) |
| 2026-12-08 | 回测和 Pre-trade 共用权重调整规则 | FR-SIM-006、FR-PORT-002 | commit 52f7281 | [草案](../../Draft/llx/shared_weight_rules.md) |
