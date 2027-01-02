# gsh：next_update

本文放 gsh 正在写代码、或已经部署还在等检查的改动；做完一件就移进 `archive/`。规则见 [Project_Management.md](../../../../.claude/rules/Project_Management.md)。

## 1. 轮到你做的

下表由 `make role-diagram` 从草案和各人的 next_update 生成，不手改。

<!-- todo:start -->
| 改动 | 需求编号 | 做什么 |
| --- | --- | --- |
| [让 PR 批准规则生效，定下贡献的算法](../zsj/next_update.md) | FR-INFRA-001 | 代码：zsj 改 GitHub 设置；gsh 提供 GitHub 用户名；llx 改文件（进行中） |
| [确认收益归因的算式（PF8）](../../Draft/llx/attribution_formula.md) | FR-PERF-002 | 代码：gsh（没开始） |
| [检查库里有撤单动作（架构评审 7.4）](../../Draft/llx/cancel_in_checks.md) | FR-RISK-001 | 代码：llx 写代码；gsh 验收（没开始） |
| [基金报告重新设计：Investor_report 和 raise_report（暂缓）](../../Draft/llx/fund_report_redesign.md) | FR-PERF-006、FR-PORT-003、FR-PERF-003 | 代码：llx 写代码；zsj 写交易理念、目标和每期说明；gsh 核对盈亏和费用的算式；zsj 验收（没开始） |
| [基金 Scorecard（Scorecard PR 12–15）](../../Draft/llx/fund_scorecard_real_data.md) | FR-PERF-006、FR-PORT-003 | 代码：llx 写代码；gsh 核对净值和费用的算式；zsj 核对资金配比；zsj 验收（没开始） |
| [接入 Linear](../../Draft/llx/linear.md) | 无 | 代码：llx；zsj、gsh 各自登录（没开始） |
| [删掉旧的环境变量](../../Draft/llx/old_env_vars.md) | 无 | 代码：llx、zsj、gsh 各在自己的电脑上做（没开始） |
| [订单类型扩展（期货 PR 8）](../../Draft/llx/order_types.md) | FR-EXEC-005、FR-RISK-002 | 代码：llx 写代码；gsh 写新订单类型的检查规则（没开始） |
| [按调仓时间点运行（日内 PR 2–4）](../../Draft/llx/rebalance_time_points.md) | FR-DATA-001、FR-PERF-005、FR-STR-003、FR-SIM-007、FR-RISK-003 | 代码：llx 写代码；zsj 验收策略接口，gsh 验收表现评估和回撤降仓（没开始） |
| [回测和 Pre-trade 共用权重调整规则](../../Draft/llx/shared_weight_rules.md) | FR-SIM-006、FR-PORT-002 | 代码：llx；gsh 验收规则（没开始） |
| [基金 Scorecard PR 12、13：验收](../llx/next_update.md) | FR-PERF-006、FR-PORT-003 | 代码：llx 写代码（已写完）；gsh 核对净值和费用的算式（`accounting.py`、`figures.py`、`strategy_results.py`）；zsj 验收两份报告（进行中） |
| [交易日历和换月日历的核对（期货 PR 4）](../llx/next_update.md) | FR-DATA-004 | 部署：llx 查日志；gsh 和 TWS 核对（进行中） |
| [两个 dashboard 按 workflow、container 和岗位筛选](../llx/next_update.md) | FR-INFRA-004 | 代码：llx；gsh、zsj 验收 `OXS-Strategy`（进行中） |
| [给 zsj 和 gsh 各开一个 AWS 账号](../llx/next_update.md) | FR-INFRA-003 | 部署：llx；zsj、gsh 各自登录、改密码（进行中） |
| [部署每日仿真，再删掉和回测收益的对比](../llx/next_update.md) | FR-SIM-004 | 代码：llx；gsh 确认运行时间（进行中） |
| [OXS-Strategy 对比 paper / live 和每日仿真的策略数据](../llx/next_update.md) | FR-PERF-002、FR-PERF-004、FR-INFRA-004、FR-SIM-004 | 代码：llx；gsh 核对收益差的原因，zsj 看图（进行中） |
<!-- todo:end -->

## 2. 进行中

现在没有。
