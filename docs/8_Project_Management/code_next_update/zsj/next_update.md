# zsj：next_update

本文放 zsj 正在写代码、或已经部署还在等检查的改动；做完一件就移进 `archive/`。规则见 [Project_Management.md](../../../../.claude/rules/Project_Management.md)。

## 1. 轮到你做的

下表由 `make role-diagram` 从草案和各人的 next_update 生成，不手改。

<!-- todo:start -->
| 改动 | 需求编号 | 做什么 |
| --- | --- | --- |
| [因子选择与信号合成模型](../../Draft/zsj/factor_selection_signal_model.md) | FR-RES-005 | 草案：zsj（进行中）<br>代码：zsj（没开始） |
| [查 credit 的余额和到期日](../../Draft/llx/aws_credit_balance.md) | FR-INFRA-005 | 代码：zsj（没开始） |
| [OXS-Strategy dashboard 按基金筛选](../../Draft/llx/dashboard_by_fund.md) | FR-INFRA-004 | 代码：llx；zsj 验收（没开始） |
| [基金报告重新设计：Investor_report 和 raise_report（暂缓）](../../Draft/llx/fund_report_redesign.md) | FR-PERF-006、FR-PORT-003、FR-PERF-003 | 代码：llx 写代码；zsj 写交易理念、目标和每期说明；gsh 核对盈亏和费用的算式；zsj 验收（没开始） |
| [基金 Scorecard（Scorecard PR 12–15）](../../Draft/llx/fund_scorecard_real_data.md) | FR-PERF-006、FR-PORT-003 | 代码：llx 写代码；gsh 核对净值和费用的算式；zsj 核对资金配比；zsj 验收（没开始） |
| [新闻和经济假设按策略分](../../Draft/llx/hypotheses_by_strategy.md) | FR-AI-001、FR-AI-003 | 代码：llx 写代码；zsj 定主题、验收假设（没开始） |
| [接入 Linear](../../Draft/llx/linear.md) | 无 | 代码：llx；zsj、gsh 各自登录（没开始） |
| [删掉旧的环境变量](../../Draft/llx/old_env_vars.md) | 无 | 代码：llx、zsj、gsh 各在自己的电脑上做（没开始） |
| [按调仓时间点运行（日内 PR 2–4）](../../Draft/llx/rebalance_time_points.md) | FR-DATA-001、FR-PERF-005、FR-STR-003、FR-SIM-007、FR-RISK-003 | 代码：llx 写代码；zsj 验收策略接口，gsh 验收表现评估和回撤降仓（没开始） |
| [基金 Scorecard PR 12、13：验收](../llx/next_update.md) | FR-PERF-006、FR-PORT-003 | 代码：llx 写代码（已写完）；gsh 核对净值和费用的算式（`accounting.py`、`figures.py`、`strategy_results.py`）；zsj 验收两份报告（进行中） |
| [两个 dashboard 按 workflow、container 和岗位筛选](../llx/next_update.md) | FR-INFRA-004 | 代码：llx；gsh、zsj 验收 `OXS-Strategy`（进行中） |
| [按新规则更新文档和代码的格式](../llx/next_update.md) | 无 | 代码：llx；第 3 步和 zsj 一起做（进行中） |
| [CI：自动测试和岗位职责范围检查](../llx/next_update.md) | FR-INFRA-001 | 部署：llx；zsj 改 GitHub 设置（进行中） |
| [多 agent 经济假设（Agent PR 1、2）](../llx/next_update.md) | FR-AI-003 | 代码：llx；zsj 做盲评（进行中） |
| [给 zsj 和 gsh 各开一个 AWS 账号](../llx/next_update.md) | FR-INFRA-003 | 部署：llx；zsj、gsh 各自登录、改密码（进行中） |
| [OXS-Strategy 对比 paper / live 和每日仿真的策略数据](../llx/next_update.md) | FR-PERF-002、FR-PERF-004、FR-INFRA-004、FR-SIM-004 | 代码：llx；gsh 核对收益差的原因，zsj 看图（进行中） |
<!-- todo:end -->

## 2. 进行中

### 评审假设、盲评两种引擎

- **需求编号**：FR-AI-004、FR-AI-003

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：有假设被采纳或否决，才能算采纳率，才能比较两种引擎

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：不改代码
- **待决定**：无
- **验收标准**：对比表有两个引擎的采纳率；有采纳率以后 Ops 再运行一次 `make dashboard-examples`

#### 代码

- **谁做**：zsj
- **状态**：进行中；不改代码，做评审和盲评
- **步骤**：
  1. 评审 4 条待决定的假设（2026-12-28 三条、2026-12-30 一条）：`oxs-zsj` 开好以前，llx 运行 `python -m oxs.agent_hypothesis list --status pending`，把结果私下发给 zsj；zsj 回编号、用不用和原因；llx 用 `review … --reviewer zsj` 写回。开好以后 zsj 自己运行这两个命令，步骤见 [getting-started](../../../7_presentation/getting-started_2027-01-01.pdf) 第 10 页
  2. 盲评 `build/agent_compare/2026-12-27/blind.md` 里的假设（文件只在 llx 的电脑上，由 llx 私下发给 zsj，先不发 `key.json`），逐条写采纳或否决，评完再打开 `key.json`
  3. 算出两个引擎的采纳率，写进 `src/oxs/agent_hypothesis/README.md` 的对比表；以后有新的新闻日时再跑几次 `compare`

#### 部署

- **状态**：不需要

### 让 PR 批准规则生效，定下贡献的算法

- **需求编号**：FR-INFRA-001

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：`.github/CODEOWNERS` 已经写好（llx，2026-12-30：每个 PR 都要 llx 批准），但要在 GitHub 上打开才生效

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：`.github/CODEOWNERS`、`docs/2_Core_Entity/Role_Entity/roles.csv`、`docs/8_Project_Management/`
- **待决定**：
  - 四个阶段的权重，现在用建议值：想法 10%、草案 25%、代码 40%、部署 25%；三个人定
  - 每条需求的大小（S、M、L），没定的暂按 1 分算；三个人定
  - 分成规则（怎么从得分算到钱）由三个人在仓库外书面约定
- **验收标准**：别人开的 PR 没有 llx 批准就不能合并；llx 自己的 PR 由 zsj 合并；权重和大小已定

#### 代码

- **谁做**：zsj 改 GitHub 设置；gsh 提供 GitHub 用户名；llx 改文件
- **状态**：进行中
- **步骤**：
  1. gsh 提供 GitHub 用户名，Ops 填进 roles.csv
  3. 权重定了以后，把 `docs/8_Project_Management/render/contribution.py` 的 `STAGES` 改成定下的值、`AGREED` 改成 `True`；大小写进 requirements.yaml 每条需求的 `size`

#### 部署

- **谁做**：zsj
- **状态**：没开始；不部署到 AWS，这里指改 GitHub 设置
- **步骤**：
  2. 仓库在 `shjunz` 名下，由 zsj 在 GitHub 给 `main` 打开“Require a pull request before merging”（Required approvals 填 1）、“Require review from Code Owners”和“Dismiss stale pull request approvals when new commits are pushed”；bypass list 加 Repository admin，用来合并 llx 自己的 PR
