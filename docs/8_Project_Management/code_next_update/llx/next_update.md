# llx：next_update

本文放 llx 正在写代码、或已经部署还在等检查的改动；做完一件就移进 `archive/`。规则见 [Project_Management.md](../../../../.claude/rules/Project_Management.md)。

## 1. 轮到你做的

下表由 `make role-diagram` 从草案和各人的 next_update 生成，不手改。

<!-- todo:start -->
| 改动 | 需求编号 | 做什么 |
| --- | --- | --- |
| [让 PR 批准规则生效，定下贡献的算法](../zsj/next_update.md) | FR-INFRA-001 | 草案：llx（进行中）<br>代码：zsj 改 GitHub 设置；gzh 提供 GitHub 用户名；llx 改文件（进行中） |
| [账户字段、realizedPNL 和订单事件（期货 PR 5）](../../Draft/llx/account_fields_order_events.md) | FR-OPS-006 | 代码：llx（没开始）<br>部署：llx（没开始） |
| [Agent PR 3：搬到 AgentCore Runtime](../../Draft/llx/agentcore_runtime.md) | FR-AI-003 | 草案：llx（进行中）<br>代码：llx（没开始）<br>部署：llx（没开始） |
| [确认收益归因的算式（PF8）](../../Draft/llx/attribution_formula.md) | FR-PERF-002 | 部署：llx（没开始） |
| [AWS 资源按 workflow 命名](../../Draft/llx/aws_names_by_workflow.md) | FR-INFRA-004 | 草案：llx（进行中）<br>代码：llx（没开始）<br>部署：llx（没开始） |
| [回测复用研究的评价指标](../../Draft/llx/backtest_reuse_metrics.md) | FR-SIM-002 | 代码：llx（没开始） |
| [`brokers/ibkr.py` 同时是券商 adapter 和账本（架构评审 7.3）](../../Draft/llx/broker_adapter_and_ledger.md) | FR-OPS-005 | 代码：llx（没开始）<br>部署：llx（没开始） |
| [检查库里有撤单动作（架构评审 7.4）](../../Draft/llx/cancel_in_checks.md) | FR-RISK-001 | 代码：llx 写代码；gzh 验收（没开始）<br>部署：llx（没开始） |
| [OXS-Strategy dashboard 按基金筛选](../../Draft/llx/dashboard_by_fund.md) | FR-INFRA-004 | 草案：llx（进行中）<br>代码：llx；zsj 验收（没开始）<br>部署：llx（没开始） |
| [回测和实盘各留一份的文件（架构评审 7.6）](../../Draft/llx/duplicate_files.md) | FR-SIM-002、FR-PERF-004 | 草案：llx（进行中）<br>代码：llx（没开始）<br>部署：llx（没开始） |
| [IBKR Flex 结单对账（期货 PR 6）](../../Draft/llx/flex_reconciliation.md) | FR-OPS-007 | 代码：llx（没开始）<br>部署：llx（没开始） |
| [基金报告重新设计：Investor_report 和 raise_report（暂缓）](../../Draft/llx/fund_report_redesign.md) | FR-PERF-006、FR-PORT-003、FR-PERF-003 | 草案：llx（进行中）<br>代码：llx 写代码；zsj 写交易理念、目标和每期说明；gzh 核对盈亏和费用的算式；zsj 验收（没开始） |
| [基金 Scorecard（Scorecard PR 12–15）](../../Draft/llx/fund_scorecard_real_data.md) | FR-PERF-006、FR-PORT-003 | 草案：llx（进行中）<br>代码：llx 写代码；gzh 核对净值和费用的算式；zsj 核对资金配比；zsj 验收（没开始）<br>部署：llx（没开始） |
| [rebalance 运行中写公有 gold（架构评审 7.2）](../../Draft/llx/gold_write_in_rebalance.md) | FR-DATA-006 | 代码：llx（没开始）<br>部署：llx（没开始） |
| [新闻和经济假设按策略分](../../Draft/llx/hypotheses_by_strategy.md) | FR-AI-001、FR-AI-003 | 草案：llx（进行中）<br>代码：llx 写代码；zsj 定主题、验收假设（没开始）<br>部署：llx（没开始） |
| [Infra 文档的两处名字不一致](../../Draft/llx/infra_doc_names.md) | FR-INFRA-003 | 草案：llx（进行中）<br>代码：llx（没开始）<br>部署：llx（没开始） |
| [接入 Linear](../../Draft/llx/linear.md) | 无 | 草案：llx（进行中）<br>代码：llx；zsj、gzh 各自登录（没开始） |
| [删掉旧的环境变量](../../Draft/llx/old_env_vars.md) | 无 | 代码：llx、zsj、gzh 各在自己的电脑上做（没开始） |
| [持仓量和结算价（期货 PR 7）](../../Draft/llx/open_interest_settlement.md) | FR-DATA-002 | 草案：llx（进行中）<br>代码：llx（没开始）<br>部署：llx（没开始） |
| [订单类型扩展（期货 PR 8）](../../Draft/llx/order_types.md) | FR-EXEC-005、FR-RISK-002 | 代码：llx 写代码；gzh 写新订单类型的检查规则（没开始）<br>部署：llx（没开始） |
| [rebalance 里会先跑 performance（架构评审 7.5）](../../Draft/llx/performance_in_rebalance.md) | FR-PERF-001 | 草案：llx（进行中）<br>代码：llx（没开始）<br>部署：llx（没开始） |
| [跨轮保护性订单和 Combo 换月的设计草案（期货 PR 9）](../../Draft/llx/protective_orders_combo_roll.md) | FR-EXEC-006 | 草案：llx 写草案（没开始） |
| [按调仓时间点运行（日内 PR 2–4）](../../Draft/llx/rebalance_time_points.md) | FR-DATA-001、FR-PERF-005、FR-STR-003、FR-SIM-007、FR-RISK-003 | 草案：llx（进行中）<br>代码：llx 写代码；zsj 验收策略接口，gzh 验收表现评估和回撤降仓（没开始）<br>部署：llx（没开始） |
| [根目录 README 的基础设施一段](../../Draft/llx/root_readme_infra.md) | 无 | 草案：llx（进行中）<br>代码：llx（没开始） |
| [回测和 Pre-trade 共用权重调整规则](../../Draft/llx/shared_weight_rules.md) | FR-SIM-006、FR-PORT-002 | 代码：llx；gzh 验收规则（没开始）<br>部署：llx（没开始） |
| [策略卡片的 enabled 和配置不一致](../../Draft/llx/strategy_card_enabled.md) | FR-STR-001 | 草案：llx（进行中）<br>代码：llx（没开始） |
| [品种池有效期（RB4.1）](../../Draft/llx/universe_validity.md) | FR-STR-002 | 草案：llx（进行中）<br>代码：llx（没开始）<br>部署：llx（没开始） |
<!-- todo:end -->

## 2. 进行中

### 基金 Scorecard PR 12、13：验收

- **需求编号**：FR-PERF-006、FR-PORT-003

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：代码、测试、样例和设计图已写完（2026-12-30），还没有人验收，也还没合并

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：模块 `src/oxs/fund`，在本机手动运行，不部署；其他模块的代码没有改
- **待决定**：无
- **验收标准**：见 [基金 Scorecard 的草案](../../Draft/llx/fund_scorecard_real_data.md)的 3 条，已由 `tests/3_unit_test/fund/` 检查

#### 代码

- **谁做**：llx 写代码（已写完）；gzh 核对净值和费用的算式（`accounting.py`、`figures.py`、`strategy_results.py`）；zsj 验收两份报告
- **状态**：进行中；写完，等验收和合并
- **步骤**：
  - Account Owner 看样例里的数字：[募资报告](../../../6_fund_record/fund/fund_example/raise_report/)、[投资人报告](../../../6_fund_record/fund/fund_example/Investor_report/)；两份报告都已写明钱怎么运作（12-31），还没做的部分见 [基金报告重新设计的草案](../../Draft/llx/fund_report_redesign.md)
  - Risk & Trader 用手算核对一笔入金的管理费、业绩报酬和高水位
  - 都通过后合并，移进 `archive/` 并写上贡献

#### 部署

- **状态**：不需要；在本机手动运行

### 用账单核对 LLM 费用的估算

- **需求编号**：FR-AI-006、FR-INFRA-005

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：摘要和 agent 每月约 $0.36 是估算，还没和 AWS 账单核对过

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：只更新 Infra README 第 6 节的费用
- **待决定**：无
- **验收标准**：文档里的费用是账单上的数字

#### 代码

- **谁做**：llx
- **状态**：进行中；等第一个月结束；不改代码，只改文档
- **步骤**：第一个月结束后，用 AWS 账单核对，再更新文档

#### 部署

- **状态**：不需要

### 交易日历和换月日历的核对（期货 PR 4）

- **需求编号**：FR-DATA-004

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：2026-12-30 已随 image dc4839a 部署（`oxs-live:20`、`oxs-data-update:21`）。时段的解析只用 `ib_async` 文档里的格式和假数据测过，还没见过 IBKR 的真实返回

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：不改代码，发现问题再改 `src/oxs/etl`
- **待决定**：无
- **验收标准**：部署一段的三条都通过

#### 代码

- **谁做**：llx
- **状态**：做完

#### 部署

- **谁做**：llx 查日志；gzh 和 TWS 核对
- **状态**：进行中；已部署，等检查
- **步骤**：
  1. 确认 2026-12-30 08:30 起的每次 rebalance 都是 `exit_code=0`
  2. 确认 `gold/trading_session/`、`gold/roll_schedule/` 有文件，日志里没有 `MD4 no … sessions of …`
  3. 把一个品种的时段和 TWS 的合约说明对一遍
- **上线和检查**：出问题时用 image f74e87d 回滚 `oxs-live`、`oxs-data-update`：要切到提交 f74e87d 的代码再 deploy `oxs-compute`，因为那个版本没有 `oxs-agent` image

### Fed 新闻下载的核对

- **需求编号**：FR-DATA-008

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：2026-12-30 核对过 S3 上 12-28、12-29 的新闻目录和摘要是 GLACIER_IR，`NewsBytes`、`NewsCapped` 有数；但最近 3 天的日志里没有 `data_update_fed` 的结束行

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：不改代码
- **待决定**：无
- **验收标准**：`data_update_fed` 是 `exit_code=0`

#### 代码

- **谁做**：llx
- **状态**：做完

#### 部署

- **谁做**：llx
- **状态**：进行中；已部署，等检查
- **步骤**：和 Ops 的“任务流程文件改名和 ETL 拆分的核对”一起看 2026-12-30 16:45（芝加哥时间）的运行

### 两个 dashboard 按 workflow、container 和岗位筛选

- **需求编号**：FR-INFRA-004

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：`OXS-Infra`、`OXS-Strategy` 现在只能按 Account、Strategy、Deployment、Task 筛，而且要手写正则表达式。改完以后，从下拉框选一个 workflow、container 或岗位，表格只留它的内容

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：只改 `infra/dashboards.py` 的查询和 filter，以后只部署 `oxs-ops`。不改 `src/`、不重做 image；日志保留 30 天，已有的日志也能筛

  **Workflow filter**：两个 dashboard 都加，单选下拉框，默认"全部"。日志里没有 workflow 这一列，用已有的列拼成"命令或事件:供应商"来认：

  | 选项 | 认哪些日志 |
  | --- | --- |
  | RB 调仓 | 命令 `rebalance`；事件 `rebalance`、`deployment` |
  | PF 表现评估 | 命令 `performance`；事件 `performance`、`reconciliation`、`settlement` |
  | MD 行情数据更新 | 命令 `data_update`，供应商 `ibkr` |
  | FN Fed 新闻下载 | 命令 `data_update`，供应商 `fed`；事件 `news` |
  | HY 经济假设 | 命令 `research_hypothesis`；事件 `hypothesis`、`llm_call` |

  LC、BT、FS 是人工或在本机运行，AWS 上没有它们的日志，所以不放进选项；DS 2027-01-02 部署时加进了选项。每一步算在启动它的那次运行里：RB 补下载行情时跑的 MD1–MD3，选 RB 才看得到

  **Container filter**：两个 dashboard 都加，单选下拉框，选项是日志里 `component` 列已有的 9 个：Research、ETL、Strategy、Simulation、Live、Pre-trade Risk、Execution、Post-trade Risk、Runtime

  | 表格 | 怎么筛 |
  | --- | --- |
  | 每一步的耗时、每个 component 的成本 | 直接按 `component` 列筛 |
  | 只讲一个 container 的表，例如"风控实际值和结果" | 在代码里给这张表写明它属于哪个 container |
  | 一行是一次完整运行的表，例如 task 成功率 | 不跟着筛，标题写"不按 container 筛"：一次运行经过多个 container。只有 data update 和 `oxs-research` 的运行表例外，整张算 ETL、Research |

  **Role filter**：两个 dashboard 都加，单选下拉框，选项是 [roles.csv](../../../2_Core_Entity/Role_Entity/roles.csv) 的 4 个岗位。意思是"这张表给谁看"，不是谁写的代码；按 [role-data.csv](../../../2_Core_Entity/Role_Entity/role-data.csv) 在代码里给每张表写明，一张表可以给几个岗位看

  **筛不了的**：CloudWatch 的图、alarm 和文字不读这些日志，不跟着变，标题里写明。筛掉的表格仍占位置，显示没有数据；CloudWatch 不能按 filter 隐藏表格

  **标题**：只属于一个 workflow 的表格，标题前加缩写，例如"RB 调仓结果和被挡住的原因"。`OXS-Infra` 01 节加一张表，每个 workflow 一行：最近一次运行、退出码、耗时。section 不重排
  **FN 算 ETL**（llx，2027-01-01）：`src/oxs/runtime/timing.py` 已改。下一次重做 image 并部署以后，新的日志才写 ETL；部署前的日志仍写 Research，30 天后过期，这段时间 Container 选 ETL 时看不到旧的 FN
- **待决定**：
  - 是否和"OXS-Strategy dashboard 按基金筛选"一起部署。建议先做这一项，它不用改 `src/`
- **验收标准**：
  - 三个下拉框都选"全部"时，每张表的内容和改之前相同
  - Workflow 选 RB 时，所有能筛的表只剩 RB；选 FN 时看不到 IBKR 的行情更新
  - Container 选 Execution 时，耗时表只剩 RB10–RB14 和 RB15
  - 选项里的 container 和 `timing.py` 的 `COMPONENTS` 相同，岗位和 `roles.csv` 相同，由测试检查
  - Role 选 Risk & Trader 时，只有给它看的表有数据

#### 代码

- **谁做**：llx；gzh、zsj 验收 `OXS-Strategy`
- **状态**：进行中；第 1–4 步已写完并提交（677f234），等验收
- **步骤**：
  1. 已通过（2027-01-01，查最近 7 天的日志）：两个 dashboard 的 50 张表，三个下拉框的每个选项都只读地试了一遍，没有报错。选“全部”时 50 张表都和没加这三个 filter 时相同；每行日志只属于一个 workflow；写在查询里的 container 和岗位都筛得对。5 张表这 7 天没有数据，只确认了查询能运行。不用在日志里加列，不用重做 image
  2. 已写完：`infra/dashboards.py` 的 `VARIABLES`、`CHOICES` 加三个下拉框；每张表写明 container 和岗位；改标题，加 01 节的表
  3. 已写完：`test_ops_stack.py` 检查每张表带上 filter 或标题写明不筛、选项和 `COMPONENTS`、`roles.csv` 相同；`test_dashboard_example.py` 检查样例
  4. 已写完：`docs/render/dashboard_example/` 的 `build.py` 和 `reading-guide.md`（filter 怎么用、哪些不跟着变），[Infra README](../../../3_architecture/Infra_architecture/README.md) 的 AD-60，[I6 的 README](../../../3_architecture/Infra_architecture/I6_Monitoring/README.md)

#### 部署

- **谁做**：llx
- **状态**：进行中；2027-01-01 已部署 5 个下拉框；剩第 7 步里 llx 的检查
- **步骤**：
  5. 做完（2027-01-01）：`cdk diff oxs-ops` 只有两个 dashboard 有变化，`oxs-compute` 没动。部署用 `npx aws-cdk deploy oxs-ops --exclusively -c env=prod`；"岗位改名的后续"第 1 步一起部署了。不加 `--exclusively` 会把 `oxs-compute` 一起部署，它的 3 个 task definition 会指向当前 commit 的 image，而 ECR 里没有这个 image
  6. 做完（2027-01-01，677f234）：`cdk diff` 只有两个 dashboard 有变化，部署后 50 张表的查询用“全部”和 RB 各跑一遍，没有报错。filter 改成 5 个下拉框 Fund、Strategy、Workflow、Container、Role（llx，2027-01-01）。每个策略一个 additional account，所以去掉 Account、Deployment；基金和策略从 `fund.yaml` 和 `deployments.yaml` 换成 deployment id 来筛，不改 `src/`、不重做 image。去掉 Task：普通文字的日志按 workflow 用到的 task 显示。选了基金或策略后，全部策略共用的行情、新闻和经济假设仍显示。两张说明图 `OXS-Infra-filters.svg`、`OXS-Strategy-filters.svg` 由 `make dashboard-filters` 生成。部署命令和第 5 步相同
  7. 进行中：`make dashboard-examples` 已运行（2027-01-01）；llx 登录 CloudWatch 控制台，按验收标准把 5 个下拉框逐项选一遍

### 补 workflow 的集成测试

- **需求编号**：无

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：集成测试按 workflow 分以后，看得出只有 RB、MD 有自己的集成测试，PF、FN、HY、BT、DS、FS 只在单元测试或别的测试里测到。改完以后，每个由命令启动的 workflow 都有一个集成测试，共 8 个；LC 是人工流程，没有自己的命令，不写（[测试架构](../../../3_architecture/Test_architecture/README.md)第 5 节）

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：只改 `tests/`，不改 `src/`。FN、HY、FS 原来从流程函数开始的测试移到集成测试，PF、BT、DS 新写；PF、BT、DS 的单元测试保留
- **待决定**：无
- **验收标准**：8 个 workflow 各有一个集成测试；有一个端到端测试走完"RB 下单 → PF 算盈亏 → 下一次 RB 按回撤缩小仓位"

#### 代码

- **谁做**：llx
- **状态**：进行中；集成测试已写完，等 commit；端到端测试没开始
- **步骤**：
  1. 已写完：`test_pf_performance.py`、`test_bt_backtest.py`、`test_ds_daily_sim.py`；移过来并改名：`test_fn_news_download.py`、`test_hy_hypothesis.py`、`test_fs_fund_report.py`；再按 workflow 在哪里运行分进 `2_Local/`、`3_AWS/`
  2. 没开始：写上面的端到端测试。同样的流程已在 `test_pf_performance.py` 里从流程函数测过，还没从命令行测

#### 部署

- **谁做**：llx
- **状态**：不需要；只改测试

### 岗位改名的后续

- **需求编号**：无

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：2026-12-31 岗位合并成 4 个（[roles.csv](../../../2_Core_Entity/Role_Entity/roles.csv)），README 和 `docs/` 已经换成新名字；下面几处要部署，或会改变正在运行的策略的配置版本，所以还是旧名字、旧路径

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：dashboard 文字、注释、schema 说明；不影响运行
- **待决定**：无；dashboard 文字已和下拉框一起部署
- **验收标准**：在仓库里搜索 Quant Researcher、Quant Developer 没有结果；CloudWatch 上第 04 节显示新名字

#### 代码

- **谁做**：llx
- **状态**：进行中；第 1 步做完，其余没开始
- **步骤**：
  1. `infra/dashboards.py` 里的 Quant Researcher、Quant Developer 已换成 Researcher & PM、Ops，2027-01-01 和上面的下拉框一起部署，样例已更新（等 commit）
  2. `strategy/strategy_example/config.yaml` 第 50 行注释里的路径换成 `docs/8_Project_Management/Draft/llx/rebalance_time_points.md`。`config_version` 按整个文件计算，改注释也会变，所以等下一次改这个策略的配置时一起改
  3. `Dockerfile`、`agent_hypothesis` 的 4 个 Python 文件、`workflow_bt.py`、`test_graph.py` 和 D3 的 `economic-hypothesis.schema.json`、`hypothesis-review.schema.json` 里的旧名字，以后改到时顺手换。改 `workflow_bt.py` 时 `.claude/rules/code_style/src.md` 里引用它的例子一起改；改 schema 前先确认说明文字会不会发给模型
  4. `docs/3_architecture/` 的 Infra、Data 两个文件夹和 `docs/2_Core_Entity/links.iuml` 里还有 Developer、Researcher、Trader（包括 [I4-1 IBKR 用户名](../../../3_architecture/Infra_architecture/I4_Identity/I4-1-ibkr-usernames.svg)）。System_architecture 的图已在 2027-01-01 换成 4 个岗位，这里按同样的对应改：Developer → Ops，Researcher → Researcher & PM，Trader → Risk & Trader

#### 部署

- **谁做**：llx
- **状态**：进行中；第 1 步已在 2027-01-01 部署，其余见代码一段

### 按新规则更新文档和代码的格式

- **需求编号**：无

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：2027-01-01 写好了两套规则，[code_style](../../../../.claude/rules/code_style/) 管代码，[doc_style](../../../../.claude/rules/doc_style/) 管文档，但以前写的文件还没按它们检查和修改。改完以后，同一类文件的写法相同，生成的图在 README 里能直接看到，新同事照着任何一份都能写对

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：只改文档、docstring 和测试的写法，不改函数的参数、返回值和计算结果。策略文件夹的 README 由 Researcher & PM 确认内容；其他岗位负责的代码文件，改之前告诉对应岗位
- **待决定**：无。2027-01-01 llx 定了两条，已写进 `code_style`：
  - 写在函数里面的小函数不要求写 docstring，上方写一行注释
  - 测试里逐组检查的 `for` 换成 `parametrize`，决定检查什么的 `if` 拆成几个测试，只准备数据的循环保留
- **验收标准**：
  - 下面列出的 README 都按 `doc_style` 显示图，仓库里没有断开的链接
  - `src/`、`infra/`、`strategy/` 的顶层函数都有 docstring
  - 用 `pytest.raises` 的测试都写了 `match`；没有逐组检查的 `for`，也没有决定检查什么的 `if`
  - `uv run pytest` 全部通过，测试的数量没有减少；`cdk diff` 没有变化

#### 代码

- **谁做**：llx；第 3 步和 zsj 一起做
- **状态**：进行中；第 1、5、6 步做完，第 2–4 步没开始
- **步骤**：
  1. 做完（a347b5d）：提交两套规则、测试文件夹改名和 `tests/samples/ibkr/README.md`
  2. 文档的图：
     - `docs/1_Functional_requirements/README.md` 直接显示 F1，用表列出 11 张 F2 的链接
     - `data_registry.md` 的 R1、R3、R6 节直接显示对应的 R 图
     - `docs/3_architecture/Data_architecture/README.md` 直接显示 D1
     - `docs/5_CICD/README.md` 直接显示发布流程图，用表列出 4 个岗位的 `code.svg`、`data.svg`
     - `infra/README.md` 的 02 节直接显示 I0 总览图
  3. 文档的结构：
     - `strategy/qullamaggie_breakout/README.md` 换成策略卡片，原来的研究过程原样移到同一文件夹的 `research.md`
     - `docs/3_architecture/System_architecture/README.md` 最后加一节"修改和重新生成"
  4. 文档的用词：按 `doc_style` 逐份检查，每个 PR 只改一类文档；2027-01-01 只检查了章节和链接，没有检查用词
  5. 做完（2027-01-01）：代码的说明。28 个顶层函数和 69 个测试用的辅助函数补上 docstring，79 个写在函数里面的小函数上方加一行注释；20 个文件的导入顺序、`Broker` 接口的 docstring 格式一起改好。`src/`、`infra/`、`strategy/` 的语句没有变
  6. 做完（2027-01-01）：测试的写法。29 处 `pytest.raises` 补上 `match`；逐组检查的 `for` 换成 `parametrize`，或者合成一次比较；用 `if` 决定检查什么的拆开；只准备数据的循环保留
- **注意**：不改 `strategy/strategy_example/config.yaml`，改注释也会改变 `config_version`

#### 部署

- **谁做**：llx
- **状态**：不需要；只改文档、docstring 和测试，运行结果不变，`src/` 的改动跟下一次 image 一起上线

### CI：自动测试和岗位职责范围检查

- **需求编号**：FR-INFRA-001

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：原来没有 CI，每个岗位都可能改到别人负责的代码。改完以后，测试没通过的 PR 不能合并；改到别人负责的文件的 PR 先拦下，负责的岗位批准后才能合并

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：`.github/workflows/ci.yml`、`role-scope.yml`、`.github/scripts/role_scope.py`；读 roles.csv 和 workspace.dsl 的 `Owner-` tag；不改 `src/`，不用部署。规则见 [5_CICD](../../../5_CICD/README.md) 第 3 节
- **待决定**：没有登记岗位的代码和 `infra/` 现在默认归 Ops，llx 确认
- **验收标准**：测试没通过的 PR 不能合并；改到别人负责的文件的 PR 被拦下，负责的岗位批准后能合并；职责内的 PR 直接通过

#### 代码

- **谁做**：llx
- **状态**：做完
- **步骤**：
  1. 已完成（2026-12-30，已提交并推到 `OXQ-67`）：workflow、检查脚本和测试。2026-12-31 在本机跑过 `ci.yml` 的 4 组检查，都通过；GitHub 上还没有运行过，从 `OXQ-67` 向 `main` 开 PR 时会第一次运行

#### 部署

- **谁做**：llx；zsj 改 GitHub 设置
- **状态**：进行中；不部署到 AWS，这里指在 GitHub 上启用
- **步骤**：
  2. 合并进 `main`，先只用 `ci.yml`；`role-scope.yml` 停用（llx，2026-12-30：拿到所有人的 GitHub 用户名之前不启用）
  3. gzh 提供 GitHub 用户名，填进 roles.csv；再把 GitHub 仓库变量 `ROLE_SCOPE_ENABLED` 设成 `true`，启用 `role-scope.yml`
  4. zsj 在 GitHub 的 `main` 分支设置里把 `test (unit)`、`test (integration)`、`test (doctest)`、`synth` 设成必须通过；`role-scope` 启用以后再加，停用时设了会让所有 PR 都合并不了
  5. 开两个测试 PR 核对验收标准

### 任务流程文件改名和 ETL 拆分的核对

- **需求编号**：FR-INFRA-002

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：2026-12-30 已推 image f74e87d，并 deploy `oxs-compute`（`oxs-data-update:20`、`oxs-research:6`，命令改成 `oxs.etl.workflow.workflow_md`、`workflow_fn`）和 `oxs-ops`（metric filter 改成匹配 `workflow_md`）；Fed 的任务以前在 TK6 因为没有 `metadata/` 而失败

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：不改代码
- **待决定**：无
- **验收标准**：`data_update_ibkr` 和 `data_update_fed` 都是 `exit_code=0`；S3 上有 `providers/fed/metadata/provider.yaml` 和 `providers/fed/_meta/audit/` 里的运行审计；17:15 的 `oxs-research` 是 `exit_code=0`；alarm `oxs-data-update-missing` 不报警

#### 代码

- **谁做**：llx
- **状态**：做完

#### 部署

- **谁做**：llx
- **状态**：进行中；已部署，等检查
- **步骤**：
  1. 2026-12-30 16:45（芝加哥时间）之后用 `aws logs tail /ecs/oxs-data-update --since 1h --region eu-west-2` 看结果
  2. 有了 Fed 的运行审计再运行 `make strategy-diagrams`，`docs/4_Deployed_Schedule/Agent/News/FN_FedNews/` 的图 2 才有耗时；同时换掉策略图里旧的步骤名

### dashboard 的时间列

- **需求编号**：FR-INFRA-004

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：`OXS-Infra` 01、08 节的 `last_run` 和 `OXS-Strategy` 01 节的 `first_run`、`last_run`、04 节的 `last_success` 以前显示成毫秒数，已改成用 `fromMillis` 显示，2026-12-29 已 deploy `oxs-ops`

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：不改代码
- **待决定**：无
- **验收标准**：都是 `YYYY-MM-DD HH:MM:SS.mmm`

#### 代码

- **谁做**：llx
- **状态**：做完

#### 部署

- **谁做**：llx
- **状态**：进行中；已部署，等检查
- **步骤**：在 CloudWatch 上看这几列

### 多 agent 经济假设（Agent PR 1、2）

- **需求编号**：FR-AI-003

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：把提出假设的单个 agent 换成 supervisor、hypothesis、critic 三个 agent，目的是学习和展示 LangChain、LangGraph、Amazon Bedrock AgentCore

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：`src/oxs/agent_hypothesis`、`infra/`
- **待决定**：supervisor 和 critic 用哪个模型，从下面的候选里选，不选就都用 Nova Micro
- **验收标准**：一次 `oxs-research` 运行的 trace 能看到三个 agent、每次工具调用和 token；原来还要求能改回 `native`，2027-01-02 llx 决定删掉 `native`，这条取消

##### 设计

```
START → supervisor ─┬→ hypothesis agent → supervisor
                    ├→ critic agent     → supervisor
                    └→ record（代码校验）→ END
```

| 层 | 工具 | 用途 |
| --- | --- | --- |
| 单个 agent | LangChain `create_agent`、`ChatBedrockConverse` | hypothesis agent、critic agent 的 prompt 和工具 |
| 编排 | LangGraph `StateGraph` | supervisor、退回修改的循环、共享状态 |
| 监控 | AgentCore Observability | 每次运行的 trace、耗时、token |
| 托管 | AgentCore Runtime | 运行 graph |

- **Supervisor**：LLM 决定下一步是提出、批评、修改还是结束。代码加两条硬限制：没经过 critic 的假设不能进入 record，最多退回修改 2 次。
- **Hypothesis agent**：沿用 `agents/hypothesis.py` 的 prompt 和 4 个只读工具，修改时多收到上一版假设和批评。
- **Critic agent**：用同样的只读工具核对正文和行情，对每条假设给出 `accept`、`revise` 或 `reject` 和理由，检查传导机制是否成立、是否已经反映在价格里、是否和旧假设重复。
- **Record**：沿用 `record_hypotheses` 的代码校验。被 `reject` 的假设也保存，附上批评，最终采纳仍由 Researcher & PM 决定。
- **不变的部分**：HY1 读输入、HY2 过滤和写摘要、HY3 写出、HY4 和 HY5 评审都沿用现有代码，只替换 HY2 里提出假设这一段。
- **不用 `langgraph-supervisor` 包**：LangChain 官方文档写明它已停止积极维护。

2026-12-30 在 eu-west-2 用工具调用试过，能用的模型如下。Claude Haiku 5.5、Sonnet 5.5 被拒绝；Claude Sonnet 4.6 要先交 use case 表格。

| 模型 | 输入（USD / 百万 token） | 输出（USD / 百万 token） |
| --- | --- | --- |
| Nova Micro（现在用的） | 0.049 | 0.196 |
| Nova Lite | 0.084 | 0.336 |
| gpt-oss-20b | 0.11 | 0.47 |
| GLM 4.7 Flash | 0.11 | 0.62 |
| gpt-oss-120b | 0.23 | 0.93 |
| Ministral 14B 3.0 | 0.31 | 0.31 |
| Qwen3 235B | 0.34 | 1.37 |
| DeepSeek v3.2 | 0.961 | 2.8675 |
| Nova Pro | 1.13 | 4.52 |

开工前要先查清、否则会影响费用或交易的事如下：

- **AgentCore 的费用可能停掉交易**：Observability 按 CloudWatch 收费，已经算在 `oxs-live-budget` 里，估计在免费额度内。`oxs-live-budget` 每月估算约 $9.8，离 $10 的停用线很近，所以部署后第一周在 Billing 里看 CloudWatch 有没有增加。Runtime 在账单里可能是另一个 service 名，Agent PR 3 部署前查清，再从 `oxs-live-budget` 移到 `oxs-research-budget`。
- **费用上限只管模型调用**：代码里每天约 $0.136 的上限不包含 Observability 和 Runtime 的费用。Agent PR 3 部署前估算一次每月费用，写进 Infra README。
- **更强的模型不一定能用**：Nova Micro 当 supervisor 和 critic 可能偏弱，但 Claude Haiku 5.5 在 Bedrock 上仍拒绝这个账户（AD-61），只能从上面的候选里选。换模型时同步改 `infra/identity_stack.py`，它现在只允许一个模型。

#### 代码

- **谁做**：llx
- **状态**：进行中；PR 1、2 写完，还剩选模型
- **步骤**：
  1. Agent PR 1（LangGraph）2026-12-30 已做完，写在 `src/oxs/agent_hypothesis/README.md`；还剩选模型。两个引擎的盲评取消，因为 `native` 已删掉

#### 部署

- **谁做**：llx
- **状态**：进行中；已部署，等有新闻的一次运行
- **步骤**：
  2. Agent PR 2（AgentCore Observability，AD-67）2026-12-30 已推 image dc4839a 并 deploy `oxs-identity`、`oxs-compute`（`oxs-research:7`）、`oxs-ops`；手动跑了一次，`exit_code=0`，trace 写进了 `/aws/bedrock-agentcore/runtimes/oxs-research`，但当时没有当天的新闻，三个 agent 没有被调用
  3. 核对 2026-12-30 17:15（芝加哥时间）起有新闻的一次运行：trace 能看到三个 agent、每次工具调用和 token；`hypothesis` 事件的 `summaries_missing` 是 0；GenAI Observability 页面能不能看到只写进自己 log group 的 trace，看不到时改用 Logs Insights，并更新 I6 README
  4. 等日志里第一次出现 `price_history` 时确认 `ok` 是 true；IAM 模拟显示 task role 能读 `gold/`，但 agent 还没调用过它

### 收窄后的 task role 和重组后的 Infra 文档

- **需求编号**：FR-INFRA-003

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：task role 在 2026-12-28 部署；Infra 文档按 domain 重组的 6 步都已完成，还没看过

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：缺权限时补 `infra/identity_stack.py` 的前缀清单
- **待决定**：无
- **验收标准**：日志里没有 `AccessDenied`；文档和图没有要改的地方，或要改的已记成新的条目

#### 代码

- **谁做**：llx
- **状态**：做完

#### 部署

- **谁做**：llx
- **状态**：进行中；已部署，等检查；文档还没看过
- **步骤**：
  1. 在 CloudWatch Logs 里看 `/oxs/oxs-data-update-*` 和 `oxs-live` 的日志，搜 `AccessDenied`；有的话把报错的 S3 key 补进前缀清单
  2. 看 [Infra README](../../../3_architecture/Infra_architecture/README.md) 和 7 个 domain 的 README：搬过去的文字放得对不对、资源表的列够不够用；再看 I1-1、I1-2、I1-3、I5、I2 和 I4-1 几张图
  3. 看 C1、C2、`C3-broker-interface`、`C3-live-rebalance`、`C2_Container/` 的任务流程图和 D4 的 3 张图：照着一张图的编号能不能读懂一个场景；C2 有 49 根箭头，偏密，觉得太乱时决定哪些可以合并
  4. 看 `7_presentation/archive` 里 `oxs-architecture` 第 9 页和 `core-entity`

### `infra/` 的代码按 I1–I7 分文件

- **需求编号**：无

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：现在监控和费用写在同一个 `ops_stack.py`，安全的设置写在 `identity_stack.py`，看文件名对不上 Infra 文档的 I1–I7。改完以后每个 domain 有自己的代码文件

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：只动 `infra/` 的代码和它的测试、文档。新增 `security.py`（I5，SSM 连接设置）、`monitoring.py`（I6，告警、alarm、dashboard、自动停用）、`cost.py`（I7，两个 budget）；`ops_stack.py` 和 `identity_stack.py` 保留，负责把它们装进 stack。自动停用的 Lambda 按 Infra 文档现在的划分放在 I6。AWS 上的 5 个 stack 和全部资源不改名、不搬（AD-69）
- **待决定**：无；stack 改名或拆开暂时不做，llx 2027-01-01 决定
- **验收标准**：拆分前后 `cdk synth` 生成的 5 个模板里，全部资源的编号和设置都相同；测试一个不少，全部通过；Infra 文档资源表的"CDK 文件"一列指向新文件

#### 代码

- **谁做**：llx
- **状态**：进行中；写完，等合并
- **步骤**：
  1. 已写完：拆开代码和测试，更新 Infra 文档、需求的证据、测试图和代码规则
  2. llx 合并以后移进 `archive/`

#### 部署

- **状态**：不需要；AWS 上的资源没有变化

### 给 zsj 和 gzh 各开一个 AWS 账号

- **需求编号**：FR-INFRA-003

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：现在只有 llx 能登录 AWS，zsj 看不到 AI 提出的经济假设，gzh 看不到 dashboard，都要等 llx 转发。改完以后，两个人自己登录就能看，zsj 还能自己写回对假设的决定

#### 草案

- **谁做**：llx
- **状态**：做完（llx，2027-01-01 同意权限范围）
- **范围和接口**：
  - 在现有的 AWS 账号里加两个 IAM 用户 `oxs-zsj`、`oxs-gzh`，不另外注册 AWS 账号
  - 三个人都是 founder：zsj 和 gzh 都能看全部内容，不能改；只有 `oxs-deployer` 能改。例外是 zsj 能写回对假设的决定，gzh 不能
  - 唯一看不到的是 IBKR 的登录信息，因为拿到密码就能下单
  - `infra/identity_stack.py` 加两个 IAM group 和它们的 policy；不改现有的 role、S3 路径和定时任务
  - 逐项的权限见 [I4 身份](../../../3_architecture/Infra_architecture/I4_Identity/README.md) 第 2 节，决策是 AD-70
- **待决定**：无
- **验收标准**：
  - 两个用户都能打开 `OXS-Infra`、`OXS-Strategy`，每张表都有数据；都能下载 S3 里 `strategy/` 的报告（`fund_record/` 现在还没有文件，有了再试）；都能看到账单
  - 两个用户都能运行 `oxs.agent_hypothesis` 的 `list`；`review` 只有 `oxs-zsj` 能成功，`oxs-gzh` 报没有权限
  - `oxs-zsj` 不能删除评审，也不能写 S3 的其他位置
  - 两个用户都能改自己的密码，都读不到 SSM 参数的值，不能部署、启动或停止任务

##### 设计

设计按权限写在哪里、policy 怎么组成、怎么登录分为 3 部分。

**1. 权限写在哪里**

| 内容 | 谁建 | 原因 |
| --- | --- | --- |
| IAM group 和 policy | CDK，`oxs-identity` stack | 改动要经过评审，能写测试 |
| IAM 用户、初始密码 | llx 在 AWS console 里建，再加进 group | 密码不能进 CDK 和仓库 |

**2. policy 怎么组成**

| IAM group | 谁在里面 | policy |
| --- | --- | --- |
| `oxs-founder` | zsj、gzh | 自带的 `ReadOnlyAccess`、`SignInLocalDevelopmentAccess`、`IAMUserChangePassword`；拒绝 `ssm:GetParameter*` |
| `oxs-hypothesis-reviewer` | zsj | 只允许写 `research/hypothesis_review/`，不含删除 |

`ReadOnlyAccess` 已经包括 dashboard、日志查询、S3 的全部文件和费用，不用再按 prefix 写。拒绝 `ssm:GetParameter*` 时对全部参数生效，不只写密码的名字：按路径一次读多个参数的命令检查的是路径，只写名字可能挡不住。

账单还要多一步：AWS 默认不让 IAM 用户看账单，要用 root 账号在 Account 页面打开 IAM 用户看账单的开关。

**3. 怎么登录**

- 看 dashboard：浏览器登录 AWS console。
- 运行命令：`aws login --region eu-west-2`，需要自带的 policy `SignInLocalDevelopmentAccess`。不创建 access key。
- MFA：这次的 policy 不写和 MFA 有关的规则，登录要求以后由 llx 定（llx，2027-01-01 决定；PD-4）。

#### 代码

- **谁做**：llx
- **状态**：做完；c60cc86
- **步骤**：
  1. 已写完：`infra/identity_stack.py` 加两个 group 和 policy；4 个测试检查两个 group 只有这些 policy、读不到 SSM 参数的值、评审只能写不能删、CDK 不建用户
  2. 已做完：llx 看过 `cdk diff`，commit 并 push 到 OXQ-67

#### 部署

- **谁做**：llx；zsj、gzh 各自登录、改密码
- **状态**：进行中；group 和用户都建好了，等 zsj、gzh 登录和验收
- **步骤**：
  1. llx 检查 root 账号开了 MFA（NFR-13）
  2. 已做完：2027-01-01 部署 `oxs-identity`，只新增两个 group 和 policy
  3. llx 用 root 账号打开 IAM 用户看账单的开关
  4. 已做完：2027-01-01 llx 在 console 里建 `oxs-zsj`、`oxs-gzh`，核对过 group 正确、没有 access key；llx 把初始密码私下发给本人。2027-01-02 把 `oxs-gsh` 改名为 `oxs-gzh`，group、权限和初始密码不变；llx 把新用户名告诉 gzh
  5. zsj、gzh 第一次登录并改密码
  6. 三个人按验收标准逐条检查；通过后 I4 的"等验收"改成"在用"，更新 `getting-started`

### 部署每日仿真，再删掉和回测收益的对比

- **需求编号**：FR-SIM-004

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：每日仿真只能在本机手动运行，漏掉的日子要补跑，所以 AWS 上的 performance 拿不到仿真结果，没法对比。改完以后每个 deployment 每个交易日自动仿真一次，paper 和 live 各算各的

#### 草案

- **谁做**：llx；当时的草案在 [archive](../../Draft/llx/archive/deploy_daily_sim.md)
- **状态**：做完
- **范围和接口**：
  - 定时 `oxs-daily-sim-<deployment>`：芝加哥时间周一到周五 17:15，用 `oxs-live` 的 task definition（AD-71，代替 PD-22）
  - 命令加 `--deployment`、`--account`、`--mode`、`--capital`、`--folder`，仿真用这个 deployment 自己的资金和 `records/`，所以同一个策略的 paper 和 live 不会混在一起
  - 仿真不连 IBKR、不下单，`oxs.simulation` 不导入 `oxs.live`
- **待决定**：无。llx 2027-01-02 定了固定时间和晚一个交易日的对比；原来写由 Risk & Trader 定，所以请 gzh 在第 4 步确认
- **验收标准**：连续 5 个交易日自动有仿真结果；和实盘的对比只用每日仿真

#### 代码

- **谁做**：llx；gzh 确认运行时间
- **状态**：进行中；第 1 步做完（commit de8b36c），第 2 步等每日仿真跑稳
- **步骤**：
  1. 做完：按 deployment 仿真、定时、分步计时和 `daily_sim` 日志，加上测试
  2. 每日仿真跑稳以后，删掉 `src/oxs/live/workflow/workflow_pf.py` 读 `backtest-returns.csv`、`live_report.py` 画对比图这两处，和 `src/oxs/live/backtest_returns.py`（Workflow_PF 的 PF7）
  3. 在第 2 步之前，AWS 上的 performance 读不到本机的 `backtest-returns.csv`；需要报告里有实盘和回测的对比时，每次回测后手动上传这个文件
  4. gzh 确认 17:15 运行、对比晚一个交易日可以接受

#### 部署

- **谁做**：llx
- **状态**：进行中；2027-01-02 已部署（commit de8b36c），等第一次运行
- **步骤**：
  1. 做完：llx 登录 AWS 并 commit
  2. 做完：部署 `oxs-compute`，定时 `oxs-daily-sim-strategy_example` 已启用，用 `oxs-live:21`。要退回时，旧版本是 `oxs-live:20`（image dc4839a）
  3. 2027-01-04（周一）17:15 以后，确认 `/ecs/oxs-live` 有 `daily-sim` 的运行，`exit_code=0`，这个 deployment 的 `records/` 多了一行仿真结果
  4. 连续看 5 个交易日，再运行 `make strategy-diagrams` 更新运行时间图

### OXS-Infra 对比 paper / live 和每日仿真的运行性能

- **需求编号**：FR-INFRA-004、FR-SIM-004

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：现在看不出真实运行和每日仿真各花多少时间、内存和钱。改完以后在 OXS-Infra 的 07 节并排看

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：两个 dashboard 都加第 6 个下拉框 `Mode`，选项是全部、Paper 和每日仿真、Live 和每日仿真；Workflow 下拉框加 DS。07 节加三张图表：每种运行的耗时、P95、峰值内存、成功率和估算成本；两边都有的取数、算权重的耗时；每天的平均耗时。每次运行的日志多一列 `peak_memory_mb`。总耗时只并排看，不算谁更快：rebalance 要等 IBKR，每日仿真不连 IBKR
- **待决定**：无；llx 2027-01-02 定了先用保留 30 天的日志，不加 CloudWatch metric
- **验收标准**：`Mode` 选“全部”时，原来每张表的内容不变；选 Paper 时看不到 live 的行，选 Live 时看不到 paper 的行；07 节同时有 RB、PF 和 DS 的数字

#### 代码

- **谁做**：llx
- **状态**：做完；commit de8b36c
- **步骤**：
  1. 做完：`infra/dashboards.py`、`src/oxs/runtime/task.py`、样例、说明和测试
  2. 做完：部署前用 10 天的真实日志把 158 个查询只读地试了一遍，没有报错

#### 部署

- **谁做**：llx
- **状态**：进行中；2027-01-02 已部署（commit de8b36c），等每日仿真的数据
- **步骤**：
  1. 做完：部署 `oxs-ops`，两个 dashboard 都有 6 个下拉框
  2. 有了第一次每日仿真以后，按验收标准选一遍 `Mode`，再运行 `make dashboard-examples`

### OXS-Strategy 对比 paper / live 和每日仿真的策略数据

- **需求编号**：FR-PERF-002、FR-PERF-004、FR-INFRA-004、FR-SIM-004

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：现在表里的 tracking error 是和回测比的，看不出账户和每日仿真差在哪里。改完以后在 OXS-Strategy 的 05 节直接看两边的收益、持仓和差的原因。回测只在本机看，不进对比：它和每日仿真用同一个引擎和同一份权重代码

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：用同一个 `Mode` 下拉框。05 节加累计收益、每日收益、回撤三张线图，收益差和原因（成交价、手续费、没成交、取整、换月、未解释）、收盘持仓差、每日仿真结果三张表。performance 多写 `comparison`、`position_gap` 两种日志；`performance` 日志里的 tracking error 改成和每日仿真比
- **待决定**：无；llx 2027-01-02 接受对比晚一个交易日（performance 16:15 运行，早于每日仿真），定时不改
- **验收标准**：同一个交易日，日志里两边的收益和 `performance-attribution.csv` 相同，各个原因加起来等于收益差；选一个 Strategy 和一个 Mode 后，线图只有这个 deployment 的两条线

#### 代码

- **谁做**：llx；gzh 核对收益差的原因，zsj 看图
- **状态**：进行中；代码做完（commit de8b36c），等 gzh 核对、zsj 看图
- **步骤**：做完 `src/oxs/live/workflow/workflow_pf.py`、`infra/dashboards.py`、样例、说明和测试

#### 部署

- **谁做**：llx
- **状态**：进行中；2027-01-02 已部署（commit de8b36c），等第一行对比
- **步骤**：
  1. 做完：和上一项一起部署
  2. 2027-01-04（周一）16:15 看 performance 有没有成功。2027-01-01 是假日，那次失败了：IBKR 没有给 `MCLH7`、`MESH7`、`MYMH7` 的收盘价，并报没有订阅行情（Error 162）。周一再失败，当天就没有对比
  3. 2027-01-05（周二）16:15 的 performance 以后才有第一行对比，按验收标准检查

### 接口目录和时序图

- **需求编号**：无

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：现在的图只写步骤的先后和传什么数据，看不出调用的是哪个函数、返回什么、等多久、出错怎么办。改完以后在 [接口架构](../../../3_architecture/System_architecture/render/api/README.md) 一处查到

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：只加文档和生成脚本，不改业务代码。图和 C4 放在同一个文件夹，共 36 张，分两级：C2_Container_API 只画进程之间的网络接口；除策略研究外，每个 container 一张 API-xx，画里面的函数调用，从代码生成。另外每个 workflow 一张时序图 API_xx，RB、PF、MD、HY 另有细节图，AWS 任务共用的开始和结束是 API_TK。接口目录 144 条，输入、输出从代码读，出错处理手写在 `interfaces.csv`。系统没有对外的 HTTP API，不写 OpenAPI
- **待决定**：无
- **验收标准**：`make api-diagrams` 通过，它检查步骤编号、函数名、调用双方和图之间的链接；每个超时和 exit code 都能在代码里找到；不改业务代码和 AWS 配置

##### 设计

**图和目录**：都在 [System_architecture/](../../../3_architecture/System_architecture/README.md) 里，和原来的 C4 图放在一起。

| 内容 | 放在哪里 | 张数 | 怎么来 |
| --- | --- | --- | --- |
| 总览 [C2_Container_API](../../../3_architecture/System_architecture/C2_Container/C2_Container_API.svg)：container、AWS 服务、外部系统之间的网络接口和协议 | `C2_Container/` | 1 | 手画 |
| API-xx（短横线）：打开一个 container，看里面的文件调用哪些函数 | `C3_Component/<container>/` | 12 | 从代码生成 |
| API_xx（下划线）：一个 workflow 的时序图和细节图 | `C2_Container/9_Workflows/` 里各 workflow 的文件夹 | 23 | 手画；RB 的 6 张细节图从 API_RB_0 取出 |
| [接口目录](../../../3_architecture/System_architecture/render/api/interface-catalogue.md)：144 条接口的输入、输出、出错处理 | `render/api/` | — | 从代码和 `interfaces.csv` 生成 |
| [内部函数清单](../../../3_architecture/System_architecture/render/api/internal-functions.md)：被别的 container 导入的函数和类 | `render/api/` | — | 从代码生成 |

**一起改的文件**：

- 原来的 `C2_Container.svg` 改名 `C2_Container_Dataflow.svg`；C3 图按 container 分文件夹。
- 12 个模块 README 加“接口”一行，指向自己的 API-xx。
- `make api-diagrams` 生成并检查全部接口图；`.claude/rules/architecture-docs.md` 写明什么时候要更新。

**画图时发现、还没改的问题**：这次不改业务代码，要不要改由 llx 决定，决定改时先写进 `idea.md`。

- IBKR 的部分请求没有设超时，例如账户、持仓和合约信息，IBKR 不回答时会一直等。
- 数据ETL 和策略包从实盘交易的代码里导入 `connect`，和 container 的分工不一致。
- 回测里 BT2.3、BT2.4 的代码在 BT2.1、BT2.2 之前运行，和编号的顺序不同。

#### 代码

- **谁做**：llx
- **状态**：进行中；已写完，还没 commit，等 llx 验收
- **步骤**：
  1. 做完：24 张图，接口目录，`make api-diagrams` 的检查
  2. 做完：图移进 `System_architecture/`，`C2_Container.svg` 改名 `C2_Container_Dataflow.svg`；C3 每个 container 一个文件夹，新画 9 张接口图，目录补 25 条
  3. 做完：按 llx 定的两级重画 C2_Container_API 和 12 张 API-xx；原来 container 的时序图里，讲先后顺序的 5 张改归 workflow
  4. llx 看图和接口目录，确认后 commit
  5. 做完：llx 决定 HY2.2–HY2.4 按三个 agent 写，见下一项“删掉 native 引擎”

#### 部署

- **谁做**：llx
- **状态**：不需要；只改文档

### 删掉 native 引擎

- **需求编号**：FR-AI-003

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：提出假设有两个引擎，AWS 上只用 `langgraph`，`native` 用不到，文档里的 HY2.2–HY2.4 却按 `native` 写。改完以后只有三个 agent 轮流这一种做法，代码和文档一致

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：删掉 `engines/native.py`、对比两个引擎的 `compare.py` 和 `compare` 命令、`config.yaml` 的 `engine`。输出文件和日志的 `engine` 字段保留，值都是 `langgraph`，旧文件仍能读。HY2.2 拆成 HY2.2.1–HY2.2.4，写明三个 agent 各做什么
- **待决定**：无
- **验收标准**：全部测试通过；没装 `agent` extra 时 `list`、`review` 仍能运行；部署后一次有新闻的运行 `exit_code=0`，`engine` 是 `langgraph`

#### 代码

- **谁做**：llx
- **状态**：进行中；已写完，还没 commit
- **步骤**：
  1. 做完：删代码，`native` 的工具测试移到 `test_desk.py`，集成测试改成三个 agent
  2. llx 看过以后 commit
  3. llx 告诉 zsj：两个引擎的盲评取消，不用再评 `blind.md`

#### 部署

- **谁做**：llx
- **状态**：没开始；AWS 上现在就用 `langgraph`，不急，和下一次 image 一起部署
