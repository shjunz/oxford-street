# zsj 的想法

本文放 zsj 提出的想法，一行一条。归谁看 git 历史或讨论记录，不看这件事属于哪个岗位；日期是最早 commit 的日期，还没 commit 的是讨论的日期；规则见 [Project_Management.md](../../../../.claude/rules/Project_Management.md)。

## 1. 还没写草案

| 日期 | 想法 | 需求编号 | 证据 | 去向 |
| --- | --- | --- | --- | --- |
| 2026-10-21 | 时序因子评价：在每个品种上按时间比较因子值和未来收益 | FR-RES-003 | commit 644a198，[research_spec](../../../../research_spec.md) M4.2 | 还没写草案 |
| 2026-10-20 | 组合优化：按风险和约束计算目标配比 | FR-PORT-001 | commit cc57b0a，research_spec 的“策略与仓位”，现在是 M7 | 还没写草案 |
| 2026-11-05 | 稳健性检验：看策略结论对参数和样本有多敏感 | FR-SIM-003 | commit 1771e17，research_spec M8.4，只有标题 | 还没写草案 |
| 2026-11-12 | 复现 Qullamaggie 的突破进场策略 | 无 | commit 0965dd3 | 研究过程在 [策略 README](../../../../strategy/qullamaggie_breakout/README.md)，还没写上线的草案 |

## 2. 已经往下走

| 日期 | 想法 | 需求编号 | 证据 | 去向 |
| --- | --- | --- | --- | --- |
| 2026-10-20 | 因子选择与信号合成模型 | FR-RES-005 | commit cc57b0a | [草案](../../Draft/zsj/factor_selection_signal_model.md) |
| 2026-10-25 | 因子构造与前向收益 | FR-RES-001 | commit 2a582f1 | 已实现 |
| 2026-10-20 | 横截面因子评价 | FR-RES-002 | commit cc57b0a | 已实现 |
| 2026-10-20 | 因子组合 | FR-RES-004 | commit cc57b0a | 已实现，代码是 llx 写的 |
| 2026-10-20 | 交易成本模型 | FR-SIM-005 | commit cc57b0a，research_spec 的“交易成本”，现在是 M6.2 | 部分实现，代码是 llx 写的 |
| 2026-10-31 | 因子库与因子卡片 | FR-RES-006 | commit ead5251 | 部分实现 |
