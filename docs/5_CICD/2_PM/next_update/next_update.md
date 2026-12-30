# Portfolio Manager：next_update

本文放 Portfolio Manager 还没做完的事，做完一件就移进 [history/](history/)。格式和规则见 [5_CICD](../../README.md) 第 3 节。

- **负责人**：zsj
- **最后更新**：2026-12-30

## 1. 想法

想法指还没决定做不做的事，一行一条，随时可以加。

现在没有。

## 2. 已确认，等着做

已确认指已经决定要做、还没开始的改动；"待决定"里的问题要在开工前定下来。

### 品种池有效期（RB4.1）

- **需求编号**：FR-STR-002
- **谁做**：Developer
- **为什么改**：图上（C3-strategy）品种池的每个成员带 `valid_from` / `valid_to`，按日期选出当时的品种池；现在 `config.yaml` 的 `universe` 只是一个列表
- **范围和接口**：`strategy/*/config.yaml`、`strategy/*/data.py`、`src/oxs/strategy_loader`
- **待决定**：YAML 写法，Portfolio Manager 定
- **步骤**：MVP 的品种池固定，所以放在 MVP 之后
- **验收标准**：给定日期能选出当时有效的品种
- **大小**：待商定

### 策略卡片的 enabled 和配置不一致

- **需求编号**：FR-STR-001
- **谁做**：Developer
- **为什么改**：`strategy/strategy_example/README.md` 的 Paper trading 一行写 `enabled: false`，`config.yaml` 是 `paper.enabled: true`（已上线）
- **范围和接口**：`strategy/strategy_example/README.md`
- **待决定**：改卡片，还是保留“卡片只写策略设定”的写法，Portfolio Manager 定
- **步骤**：决定后改一处文字
- **验收标准**：卡片和配置不再矛盾
- **大小**：待商定

### 重新生成实盘报告样例（PF9）

- **需求编号**：FR-PERF-004
- **谁做**：Developer
- **为什么改**：`live_report.py` 已经画第 2 页持仓和成本，`docs/4_Deployed_Schedule/report_example/3_Task_report/live/` 的样例是加这一页之前本机重放生成的，仓库里没有重放脚本
- **范围和接口**：新增重放脚本，不改报告
- **待决定**：无
- **步骤**：
  1. 写一个重放脚本
  2. 重新生成样例 PDF
- **验收标准**：样例第 2 页是持仓和成本，用脚本能重新生成
- **大小**：待商定

## 3. 进行中

进行中指已经开始写，或已经部署、还在等检查结果的改动。

现在没有。
