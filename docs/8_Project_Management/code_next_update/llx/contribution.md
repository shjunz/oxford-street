# llx 的代码和部署贡献

本文记下 llx 做完的代码和部署，一条需求一行，用来算得分。算法见 [项目管理](../../README.md) 第 4 节。

| 改动 | 需求编号 | 阶段 | 占比 | 做了什么 | 证据 |
| --- | --- | --- | --- | --- | --- |
| 重新生成实盘报告样例（PF9） | FR-PERF-004 | 代码 | 100% | 重放脚本和新的报告样例 | `docs/render/task_report_example/build.py` |
| 2026-12-30 起点 | FR-DATA-001 | 代码 | 100% | 日内 K 线采集（已做完的部分） | git blame：`src/oxs/etl/workflow/workflow_md.py` |
| 2026-12-30 起点 | FR-DATA-001 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-DATA-003 | 代码 | 100% | 共享特征（已做完的部分） | git blame：`src/oxs/etl/feature.py` |
| 2026-12-30 起点 | FR-DATA-003 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-DATA-004 | 代码 | 100% | 交易日历、换月日历和合约补充字段（已做完的部分） | git blame：`src/oxs/etl/transform/market/ibkr/calendars.py` |
| 2026-12-30 起点 | FR-DATA-004 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-DATA-005 | 代码 | 100% | 时点数据版本（point-in-time） | git blame：`src/oxs/etl/gold.py` |
| 2026-12-30 起点 | FR-DATA-005 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-DATA-006 | 代码 | 95% | 期货行情采集与公有 gold | git blame：`src/oxs/etl/extraction/market/ibkr/extract_ibkr.py`，加上 `unify.py`、`paths.py` |
| 2026-12-30 起点 | FR-DATA-006 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-DATA-007 | 代码 | 100% | 历史回补、bronze 重放和本机取数（已做完的部分） | git blame：`src/oxs/etl/workflow/workflow_md.py` |
| 2026-12-30 起点 | FR-DATA-008 | 代码 | 100% | Fed 新闻采集 | git blame：`src/oxs/etl/workflow/workflow_fn.py` |
| 2026-12-30 起点 | FR-DATA-012 | 代码 | 100% | 数据质量监控（已做完的部分） | git blame：`infra/ops_stack.py` |
| 2026-12-30 起点 | FR-DATA-012 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-RES-001 | 代码 | 35% | 因子构造与前向收益 | git blame：`src/oxs/research/factor/operators.py` |
| 2026-12-30 起点 | FR-RES-002 | 代码 | 25% | 横截面因子评价 | git blame：`src/oxs/research/eval/cs/metrics.py` |
| 2026-12-30 起点 | FR-RES-004 | 代码 | 100% | 因子组合 | git blame：`src/oxs/research/combination_factor/combine.py` |
| 2026-12-30 起点 | FR-RES-009 | 代码 | 100% | QuantConnect 研究与移植流程 | git blame：`strategy/strategy_template/data.py` |
| 2026-12-30 起点 | FR-AI-001 | 代码 | 100% | 新闻过滤与摘要 | git blame：`src/oxs/agent_hypothesis/workflow_hy.py` |
| 2026-12-30 起点 | FR-AI-003 | 代码 | 100% | 经济假设 agent | git blame：`src/oxs/agent_hypothesis/agents/hypothesis.py` |
| 2026-12-30 起点 | FR-AI-004 | 代码 | 100% | 假设评审 | git blame：`src/oxs/agent_hypothesis/review.py` |
| 2026-12-30 起点 | FR-AI-005 | 代码 | 100% | 假设到因子的追溯（已做完的部分） | git blame：`src/oxs/agent_hypothesis/review.py` |
| 2026-12-30 起点 | FR-AI-006 | 代码 | 100% | LLM 费用控制与质量指标 | git blame：`src/oxs/agent_hypothesis/common/llm.py` |
| 2026-12-30 起点 | FR-STR-001 | 代码 | 100% | 策略包标准 | git blame：`src/oxs/strategy_loader/loader.py` |
| 2026-12-30 起点 | FR-STR-001 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-STR-004 | 代码 | 100% | 干跑与上线流程 | git blame：`src/oxs/live/workflow/workflow_rb.py` |
| 2026-12-30 起点 | FR-SIM-001 | 代码 | 100% | 历史回测与回测报告 | git blame：`src/oxs/simulation/workflow/workflow_bt.py` |
| 2026-12-30 起点 | FR-SIM-004 | 代码 | 100% | 每日仿真 | git blame：`src/oxs/simulation/workflow/workflow_ds.py` |
| 2026-12-30 起点 | FR-SIM-005 | 代码 | 100% | 交易成本模型（已做完的部分） | git blame：`src/oxs/execution/cost_estimate.py` |
| 2026-12-30 起点 | FR-SIM-005 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-RISK-001 | 代码 | 100% | 下单前风控检查 | git blame：`src/oxs/risk/pre_trade/weight_limits.py` |
| 2026-12-30 起点 | FR-RISK-001 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-RISK-003 | 代码 | 100% | 回撤降仓与回撤告警 | git blame：`src/oxs/risk/post_trade/drawdown.py` |
| 2026-12-30 起点 | FR-RISK-003 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-EXEC-001 | 代码 | 100% | 调仓日历与时间点 | git blame：`src/oxs/execution/rebalance_sessions.py` |
| 2026-12-30 起点 | FR-EXEC-001 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-EXEC-002 | 代码 | 100% | 目标权重到整数手订单与换月 | git blame：`src/oxs/execution/order_plan.py` |
| 2026-12-30 起点 | FR-EXEC-002 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-EXEC-004 | 代码 | 100% | 订单提交、去重与重发 | git blame：`src/oxs/execution/order_submit.py` |
| 2026-12-30 起点 | FR-EXEC-004 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-EXEC-007 | 代码 | 100% | 成交质量分析（已做完的部分） | git blame：`src/oxs/risk/post_trade/fills.py` |
| 2026-12-30 起点 | FR-EXEC-007 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-OPS-001 | 代码 | 100% | deployment 生命周期与账户 fence | git blame：`src/oxs/live/deployments.py` |
| 2026-12-30 起点 | FR-OPS-001 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-OPS-003 | 代码 | 100% | 紧急操作 | git blame：`src/oxs/live/__main__.py` |
| 2026-12-30 起点 | FR-OPS-004 | 代码 | 100% | 人工干预规范（已做完的部分） | git blame：`src/oxs/execution/README.md` |
| 2026-12-30 起点 | FR-OPS-005 | 代码 | 100% | IBKR 账本与每日对账表 | git blame：`src/oxs/live/brokers/ibkr.py` |
| 2026-12-30 起点 | FR-OPS-005 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-PERF-001 | 代码 | 100% | 策略每日盈亏 | git blame：`src/oxs/risk/post_trade/strategy_pnl.py` |
| 2026-12-30 起点 | FR-PERF-001 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-PERF-002 | 代码 | 100% | 实盘与仿真收益归因（已做完的部分） | git blame：`src/oxs/risk/post_trade/attribution.py` |
| 2026-12-30 起点 | FR-PERF-002 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-PERF-004 | 代码 | 100% | 实盘表现评估报告与 dashboard | git blame：`src/oxs/risk/post_trade/live_report.py` |
| 2026-12-30 起点 | FR-INFRA-001 | 代码 | 100% | 发布流程与发布前检查（已做完的部分） | git blame：`infra/app.py` |
| 2026-12-30 起点 | FR-INFRA-002 | 代码 | 100% | 定时任务编排 | git blame：`infra/compute_stack.py` |
| 2026-12-30 起点 | FR-INFRA-002 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-INFRA-003 | 代码 | 100% | 存储、版本、密钥和权限 | git blame：`infra/storage_stack.py` |
| 2026-12-30 起点 | FR-INFRA-003 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-INFRA-004 | 代码 | 100% | 监控、告警与 dashboard | git blame：`infra/ops_stack.py` |
| 2026-12-30 起点 | FR-INFRA-004 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-INFRA-005 | 代码 | 100% | 费用控制 | git blame：`infra/cost_stop.py` |
| 2026-12-30 起点 | FR-INFRA-005 | 部署 | 100% | 部署到 AWS prod 并检查 | 部署记录：Infra README、I2 README |
| 2026-12-30 起点 | FR-INFRA-007 | 代码 | 100% | 日常运行维护 | llx 2026-12-31 说明 |
| 2026-12-30 起点 | FR-INFRA-007 | 部署 | 100% | 日常运行维护 | llx 2026-12-31 说明 |
| 基金 Scorecard PR 12、13 | FR-PERF-006 | 代码 | 100% | `oxs.fund`：份额、费用、基金 Scorecard 和投资人对账单（PR 12、13，已做完的部分） | commit e6755b4 |
| 基金 Scorecard PR 12、13 | FR-PORT-003 | 代码 | 100% | 每个策略的资金配比（PR 13，已做完的部分） | commit e6755b4 |
| 仓库与协作管理 | FR-INFRA-008 | 代码 | 99% | 文件夹、规则、分工图和贡献图 | git blame：`.claude/rules/`、`.github/`、`CLAUDE.md`、`README.md`、`Makefile`、`docs/5_CICD/`、`docs/8_Project_Management/`（llx 6,522 行，zsj 37 行） |
| 给 zsj 和 gsh 各开一个 AWS 账号 | FR-INFRA-003 | 代码 | 100% | 两个 IAM group 和它们的测试 | c60cc86 |
| Deployed_Schedule 的名字、测试架构图重画 | 无 | 代码 | 100% | 运行时间图的名字和 workflow 同步；测试架构图按 `tests/` 的文件夹重画 | commit e5185f7、677f234 |
