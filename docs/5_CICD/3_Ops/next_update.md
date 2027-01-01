# Ops：next_update

本文放 Ops 还没做完的事，做完一件就移进 [history/](history/)。格式和规则见 [5_CICD](../README.md) 第 3 节。

- **负责人**：llx
- **最后更新**：2027-01-01

## 1. 想法

想法指还没决定做不做的事，一行一条，随时可以加。

| 日期 | 想法 | 谁提的 | 需求编号 |
| --- | --- | --- | --- |
| 2026-12-30 | PR 自动请负责岗位 review（`role-scope` 现在只拦下，不通知） | llx | FR-INFRA-001 |
| 2026-12-30 | CD：有人批准后自动部署，只在收盘后或周末 | llx | FR-INFRA-001 |
| 2026-12-31 | 代码里的 `strategy_example` 也改名 `futures_momentum`。它正在 paper 账户运行，要迁移 S3 记录、重建定时和告警、改 IBKR 配置名，再重新部署 | llx | 无 |
| 2026-12-30 | I1 的 Ⓔ Ⓣ 线：IGW 到 Internet 的线贴着 ECS cluster 的右边往下走。试过两种排法都更乱，暂时不改（`Infra_architecture/I1-network.puml`） | llx | 无 |
| 2027-01-01 | 修一个报错信息。`strategy_example` 和 `strategy_template` 的 `data.py`：配置了 `today_bar: false`、又没有 gold 时，报 `KeyError: 'timestamp'`，看不出原因；应该报“public gold has no daily bars…”。两种情况都会停下、不下单，所以不急。改法是先检查 `bars.empty`，再按时间筛选，筛选后再检查一次。这两个文件归 Researcher & PM，动手前由 zsj 核实 | llx | FR-DATA-003 |

## 2. 已确认，等着做

已确认指已经决定要做、还没开始的改动；"待决定"里的问题要在开工前定下来。

几个岗位的改动之间按下面的顺序做（2026-12-26 定）。PR 编号沿用原来的计划：期货 PR 来自 12-25 的计划，Scorecard PR 来自 12-26 的计划，日内 PR 来自 12-24 的设计草案。

1. **先查部署结果**：各岗位"进行中"里的核对。
2. **再做期货 PR 5–9**：PR 5、6、8、9 在 Risk & Trader，PR 7 在 Researcher & PM。PR 5 改账户快照时顺手加上 IBKR 应计利息，基金 Scorecard 就不用再改账户代码；PR 6 的 Flex 对账也用来核对每月入账的利息。
3. **最后做基金 Scorecard PR 14、15**（Account Owner）：用到期货 PR 5、6 的结果。PR 12、13 不依赖期货 PR，2026-12-30 决定提前做，已写完、等验收。
4. **还没排进顺序的**：按调仓时间点运行（Researcher & PM）、架构评审 7.2–7.6（Ops）和其他条目，开始前再定。7.2 影响下单安全，建议排在按调仓时间点运行之前。
5. **Agent PR 3**（Ops）：不改交易代码，和上面几项没有先后依赖。

### 基金报告重新设计：Investor_report 和 raise_report（暂缓）

**暂缓**（llx，2026-12-31）：现在没有外部投资人，不记录新数据。例外：两份报告已按 llx 的要求写明钱怎么运作、为什么这么操作（2026-12-31，还没提交），只用已有的数据。决定募资，或第一个外部投资人入金之前再开始；下面的设计留到那时用。

- **需求编号**：FR-PERF-006、FR-PORT-003、FR-PERF-003

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：现在的两份报告不能交给投资人，也不能用来募资：没写交易哪些标的、为什么这样交易、目标是什么，盈亏和费用只有结果没有计算过程。改完以后，没有金融背景的人看完能说出钱投在哪里、赚了还是亏了、为什么、付了多少费用

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：改 `src/oxs/fund`、`fund.yaml` 的格式和 `docs/6_fund_record/`；按品种的盈亏要读 `src/oxs/live`、`src/oxs/simulation` 的记录；在本机运行，不用部署。算净值的公式不变；Scorecard PR 14、15 仍在 Account Owner 的计划里
- **待决定**：
  - 投资目标怎么写，Researcher & PM 定；建议写风险目标（例如年化波动率、最大回撤的上限），不写承诺的收益率
  - 投资人报告多久发一次，Account Owner 定；建议每月一次，月末后第一个交易日
  - 报告用中文、英文还是两份，Account Owner 定；建议先做中文
  - 募资报告能不能放回测业绩、可以发给谁，由合规专业人士确认；确认以前只在内部看
  - 募资用哪个策略，Researcher & PM 定；S01 是演示流程的策略，回测扣费后亏 4.1%，不建议用它募资
- **验收标准**：
  - 两份报告里没有代码名、“没有数据”和没解释的术语
  - 投资人报告上，各品种盈亏加上现金利息，减去费用，等于这一期的市值变化，误差小于 1 美元
  - 募资报告不出现任何投资人的信息；投资人报告不出现其他投资人的信息
  - 找一位没参与开发的人看完，能答对 4 个问题：交易什么、为什么能赚钱、什么时候会亏、费用怎么收

##### 设计

设计按现在的问题、两份报告的内容、文件夹、要记录的数据、更新清单分为 5 部分。

**1. 现在的问题**

| 报告 | 读者会问 | 现在的报告 |
| --- | --- | --- |
| 两份都有 | 你们交易什么 | 没有品种表，只有策略代码名 `strategy_example` |
| 两份都有 | 盈亏怎么算出来的 | 最后一页有文字说明，没有算式和例子 |
| 募资报告 | 为什么能赚钱，目标是什么 | 只有一句话的描述 |
| 募资报告 | 第一眼看到什么 | 业绩数字最显眼，不符合过往业绩的展示要求 |
| 募资报告 | 数据全不全 | 敞口、保证金、换手率、交易成本写“没有数据” |
| 投资人报告 | 这个月为什么亏 | 只有金额，没有原因 |
| 投资人报告 | 我的钱现在投在哪里 | 没有持仓 |
| 投资人报告 | 亏了为什么还收业绩报酬 | 没有解释：是上一年盈利时结算的 |

**2. 两份报告的内容**

募资报告 `raise_report`，给还没投资的人看：

| 页 | 内容 |
| --- | --- |
| 1 基金是什么 | 一句话介绍、投资目标、适合和不适合谁、费率、赎回规则；不放业绩大数字 |
| 2 交易理念 | 为什么可能赚钱、怎么选品种、一次调仓的完整例子、什么时候会亏 |
| 3 交易标的 | 每个品种的名称、代码、交易所、类别、一手值多少钱、最近的仓位；按类别的占比图 |
| 4 怎么控制风险 | 单个品种、保证金、回撤的上限，碰到上限时做什么 |
| 5 业绩 | 每个完整的 12 个月和成立以来，扣费前、扣费后、基准；回撤图；回测要分开标 IS 和 OOS |
| 6 盈亏和费用怎么算 | 算式，加一个 100,000 美元的例子 |
| 7 风险和条款 | 风险提示、数据来源、是不是模拟业绩、怎么入金和赎回、联系人 |

投资人报告 `Investor_report`，每个投资人一份：

| 页 | 内容 |
| --- | --- |
| 1 你的钱 | 现在的市值、本期盈亏、入金以来盈亏、一段“本期发生了什么” |
| 2 为什么赚或亏 | 每个品种这一期赚了多少、亏了多少，和基准比较 |
| 3 钱投在哪里 | 期末持仓、现金、各策略的占比，和上一期相比的变化 |
| 4 计算过程 | 用这位投资人自己的数字，一行一行从期初算到期末 |
| 5 明细 | 每笔入金、赎回、高水位，和名词解释 |

第 4 页以示例基金的客户B 为例，写成这样（美元，2025-07-31 至 2026-12-11）：

| 步骤 | 金额 | 怎么算 |
| --- | --- | --- |
| 入金 | 150,000 | 2025-07-31 收盘后生效 |
| 加：交易盈亏 | -7,971 | 基金每天的盈亏，按这笔钱占基金的比例分 |
| 减：管理费 | -2,174 | 每天的市值 × 1% × 天数 ÷ 365，逐日相加 |
| 减：业绩报酬 | -520 | 2025 年底市值超过入金金额，超过的部分收 5%；2026 年亏损，没有再收 |
| 等于：期末市值 | 139,335 | 现在全部赎回能拿到的钱 |

**3. 文件夹**

2026-12-31 已经改成下面的结构，标“新增”的在清单里做：

```
docs/6_fund_record/fund/{基金}/
  README.md                       基金概要
  fund.yaml                       基金设置；新增：理念、目标、策略登记
  investors.csv、flows.csv        投资人、入金和赎回
  S01_{策略}/                     每个策略一个编号，不重复使用
    README.md
    aws_dashboard/  backtest_report/  daily_sim_report/  live_report/
  raise_report/                   {日期}-raise-report.pdf
  Investor_report/Client_{代号}/  {日期}-investor-report.pdf；每人一个文件夹，防止发错人（样例已改）
  commentary/{日期}.md            新增：每期说明，两份报告共用
  records/                        每天的净值、份额、配比；新增：持仓和按品种的盈亏
```

真实基金用同样的结构，只在本机和 S3 `fund_record/{基金}/`，不进 git。

**4. 要记录的数据**

| 数据 | 用在哪里 | 现在有没有 | 从哪来，存在哪里 |
| --- | --- | --- | --- |
| 交易理念、投资目标、适合谁 | 募资报告 1、2 页 | 没有 | 人工写进 `fund.yaml` |
| 策略登记：编号、名称、代码 id、开始和结束日 | 两份报告 | 编号只在文件夹名里 | 人工写进 `fund.yaml` |
| 品种名称、类别、一手值多少钱 | 募资报告 3 页 | 部分有：`config.yaml` 有代码，没有中文名和类别 | 品种信息表，每个品种一行 |
| 每天每个品种的手数、价格、市值 | 两份报告 3 页 | 实盘、仿真有持仓；回测没有 | 汇总到 `records/holdings.csv` |
| 每天每个品种的盈亏 | 投资人报告 2 页 | 没有（FR-PERF-003） | 持仓、成交和收盘价，存 `records/instrument-pnl.csv` |
| 总敞口、保证金 | 募资报告 3、4 页 | 只在调仓记录和日志里 | 调仓记录，存 `records/exposure.csv` |
| 手续费、滑点、换手率 | 募资报告 5、6 页 | 只在策略自己的记录和日志里 | 策略的记录，存 `records/costs.csv` |
| 风控上限 | 募资报告 4 页 | 有 | 策略的 `config.yaml` |
| 现金利息、无风险利率 | 两份报告的收益 | 没有 | Scorecard PR 14 |
| 每期说明 | 投资人报告 1 页 | 没有 | Researcher & PM 写 `commentary/` |
| 发给谁、哪天发的 | 核对和合规 | 部分有：只有生成时间 | `records/issued/` 的 `.json` 加发送日期 |

**5. 更新清单**

- [x] **文件夹和编号**（2026-12-31，还没提交）：策略编号 S01、S02；`sample/` 拆成 `raise_report/`、`Investor_report/`；三种任务报告各一个文件夹；`aws_dashboard/` 样例第一页写明 filter 怎么填
- [x] **预留位置**（2026-12-31，还没提交）：两个报告文件夹写明是预留；D3.1、Data_architecture README 和 data_registry 标出位置
- [x] **投资人对账单第一步**（2026-12-31，还没提交）：每个客户一个文件夹；写明钱在哪个策略、买了什么、为什么、什么时候会亏；`fund.yaml` 加策略说明 `profiles` 和品种中文名 `products`
- [x] **募资报告第一步**（2026-12-31，还没提交）：按上面 7 页的顺序重写，加 100,000 美元的费用例子、每个完整的 12 个月、IS 和 OOS 两段；还缺投资目标、交易所和一手值多少钱、敞口和保证金的实际数字、联系人
- [ ] **Fund Report PR 1 基金资料**：`fund.yaml` 加理念、目标、适合谁、策略登记；加品种信息表；报告用策略名称，不用代码名。依赖：先定投资目标
- [ ] **Fund Report PR 2 数据**：每天按品种的持仓、盈亏，加敞口、保证金和成本；先登记新实体、字段和 schema。依赖：无；回测要先保存每天的持仓
- [ ] **Fund Report PR 3 募资报告**：按上面 7 页重写，生成示例基金的样例。依赖：PR 1、2
- [ ] **Fund Report PR 4 投资人报告**：按上面 5 页重写，加 `commentary/`，生成客户A、客户B 的样例。依赖：PR 1、2
- [ ] **Fund Report PR 5 存放和发送**：命令直接写进 `raise_report/`、`Investor_report/Client_{代号}/`，发出的留底加发送日期；S3 用同样的结构。依赖：PR 3、4
- [ ] **试读**：找一位没参与开发的人回答验收的 4 个问题，按反馈改一轮
- [ ] **合规确认**：Account Owner 在给第一个外部人看募资报告前找专业人士确认。英国限制向普通投资人推广这类基金，不能直接公开发布；过往业绩不满 12 个月不能展示。依据见 Account Owner 计划里基金 Scorecard 的第 7 部分

#### 代码

- **谁做**：Ops 写代码；Researcher & PM 写交易理念、目标和每期说明；Risk & Trader 核对盈亏和费用的算式；Account Owner 验收
- **状态**：进行中；第一步已做完，其余暂缓
- **步骤**：见设计第 5 部分的清单，按顺序合并

#### 部署

- **状态**：不需要；在本机运行

### Deployed_Schedule 的名字和 workflow 同步

- **需求编号**：无

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：[运行时间图](../../4_Deployed_Schedule/README.md)写"调仓 rebalance""经济假设 oxs_hypothesis"，两个 News 文件夹用 AWS 的 schedule 名，和 [9_Workflows](../../3_architecture/System_architecture/C2_Container/README.md) 的名字对不上。改完以后，从运行时间图能直接找到对应的 workflow 图

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：只改画图脚本、文档和图。schedule 名、命令、时间、权限、日志和 `src/` 都不改，不用部署。图用已存的 `run-timeline.json` 重画，不用登录 AWS

  | 现在 | 改成 |
  | --- | --- |
  | 调仓 rebalance | RB 调仓 |
  | 表现评估 performance | PF 表现评估 |
  | 数据更新 data_update | MD 行情数据更新 |
  | 新闻下载 data_update_fed | FN Fed 新闻下载 |
  | 经济假设 oxs_hypothesis | HY 经济假设 |
  | 文件夹 `Agent/News/oxs-data-update-fed/` | `Agent/News/FN_FedNews/` |
  | 文件夹 `Agent/News/oxs-research/` | `Agent/News/HY_Hypothesis/` |

  `Strategy/strategy_example/Paper/` 不改名：一张图里同时有 RB、PF、MD，仍按策略分
- **待决定**：无。AWS 上的名字另见下面的“AWS 资源按 workflow 命名”
- **验收标准**：图和 README 里的名字都以 RB、PF、MD、FN、HY 开头；README 有一张"workflow → AWS schedule 名"的对照表；两张图的时间和耗时和改名前相同

#### 代码

- **谁做**：Ops
- **状态**：进行中；已写完，6 张图只有名字变了，等 llx 看图后 commit
- **步骤**：
  1. [deployed-strategy.py](../../4_Deployed_Schedule/render/deployed-strategy.py)：改 `KINDS`、`DAY_ROWS` 的名字；`AGENTS` 里每条 schedule 加上它的文件夹名，输出改用文件夹名
  2. 用 `git mv` 改两个 News 文件夹的名字，再用 `--from-json` 重画 6 张图
  3. 改文档：Deployed_Schedule 的 README（表、图的链接、对照表）、[I2 的 README](../../3_architecture/Infra_architecture/I2_Compute/README.md) 第 2 节、本文件里旧文件夹的路径

#### 部署

- **谁做**：Ops
- **状态**：不需要；不改 AWS

### AWS 资源按 workflow 命名

- **需求编号**：FR-INFRA-004

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：AWS 上的名字（`oxs-data-update-fed`、`oxs-research`）和 workflow 的名字对不上，要查表才知道哪条是 FN、哪条是 HY。改完以后，在 AWS console 里看名字就知道是哪个 workflow

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：改名在 AWS 上是建新的、删旧的。业务数据在 S3，路径按策略和供应商分，不含 schedule 和 task 的名字，所以不用迁移、不会丢

  | 资源 | 改名的后果 | 建议 |
  | --- | --- | --- |
  | schedule，例如 `oxs-data-update-fed` | 没有历史数据；新旧交替时可能漏跑或重复触发 | 改 |
  | alarm | 状态和历史从头开始 | 名字里有 workflow 的改 |
  | task definition、log group，例如 `oxs-live` | 一个 task 跑两个 workflow（RB 和 PF、MD 和 FN），对不上一个名字；旧 log group 现在的设置是跟着删除，30 天日志会丢 | 不改 |
  | IAM role、budget、SNS topic | 权限和订阅要重建，邮件订阅要重新确认 | 不改 |
  | S3 bucket、ECR repository | 要搬数据或重新上传 image | 不改 |

  新名字把 workflow 放在最前，保留 deployment 和时间：`oxs-RB-{deployment}-{HHMM}`、`oxs-PF-{deployment}`、`oxs-MD-ibkr`、`oxs-FN-fed`、`oxs-HY`。`ib-gateway` 的启停不属于 workflow，不改
- **待决定**：只改 schedule 和 alarm，还是也把 task 拆成每个 workflow 一个。建议只改 schedule 和 alarm；按 workflow 看日志用上面 dashboard 的筛选
- **验收标准**：改名前后每条 schedule 的时间、命令、开关相同；部署后第一个交易日 5 个 workflow 都按时运行，没有漏跑或重复；S3 的文件和日志都还在

#### 代码

- **谁做**：Ops
- **状态**：没开始
- **步骤**：
  1. 改 `infra/compute_stack.py`、`infra/deploy_config.py` 的名字，`src/oxs/live/deployments.py` 里 id 长度的说明，以及测试
  2. 改 `deployed-strategy.py` 的 `AGENTS`、`infra/alert_messages.py`、Deployed_Schedule 的对照表和 Infra 文档；在 Infra README 加一条决策

#### 部署

- **谁做**：Ops
- **状态**：没开始；暂时不动 AWS，llx 同意后再做
- **步骤**：
  3. 先存下现在全部 schedule 的配置，再用 `cdk diff` 确认只有 schedule 和 alarm 变了、task 和 log group 没变
  4. 周末部署 `oxs-compute`、`oxs-ops`，再核对没有旧名字的 schedule 留下；出错时部署上一个提交

### 两个 dashboard 按 workflow 和 container 筛选

- **需求编号**：FR-INFRA-004

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：`OXS-Infra`、`OXS-Strategy` 现在只能按 Account、Strategy、Deployment、Task 筛，而且要手写正则表达式。改完以后，从下拉框选一个 workflow 或 container，表格只留它的内容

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

  LC、BT、FS 是人工或在本机运行，DS 还没部署，AWS 上没有它们的日志，所以不放进选项。每一步算在启动它的那次运行里：RB 补下载行情时跑的 MD1–MD3，选 RB 才看得到

  **Container filter**：两个 dashboard 都加，单选下拉框，选项是日志里 `component` 列已有的 9 个：Research、ETL、Strategy、Simulation、Live、Pre-trade Risk、Execution、Post-trade Risk、Runtime

  | 表格 | 怎么筛 |
  | --- | --- |
  | 每一步的耗时、每个 component 的成本 | 直接按 `component` 列筛 |
  | 只讲一个 container 的表，例如"风控实际值和结果" | 在代码里给这张表写明它属于哪个 container |
  | 一行是一次完整运行的表，例如 task 成功率 | 不跟着筛，标题写"不按 container 筛"：一次运行经过多个 container |

  **筛不了的**：CloudWatch 的图、alarm 和文字不读这些日志，不跟着变，标题里写明。筛掉的表格仍占位置，显示没有数据；CloudWatch 不能按 filter 隐藏表格

  **标题**：只属于一个 workflow 的表格，标题前加缩写，例如"RB 调仓结果和被挡住的原因"。`OXS-Infra` 01 节加一张表，每个 workflow 一行：最近一次运行、退出码、耗时。section 不重排
  **FN 算 ETL**（llx，2027-01-01）：`src/oxs/runtime/timing.py` 已改。下一次重做 image 并部署以后，新的日志才写 ETL；部署前的日志仍写 Research，30 天后过期，这段时间 Container 选 ETL 时看不到旧的 FN
- **待决定**：
  - 是否和"OXS-Strategy dashboard 按基金筛选"一起部署。建议先做这一项，它不用改 `src/`
- **验收标准**：
  - 两个 filter 都选"全部"时，每张表的内容和改之前相同
  - Workflow 选 RB 时，所有能筛的表只剩 RB；选 FN 时看不到 IBKR 的行情更新
  - Container 选 Execution 时，耗时表只剩 RB10–RB14 和 RB15
  - 选项里的 container 和 `timing.py` 的 `COMPONENTS` 相同，由测试检查

#### 代码

- **谁做**：Ops；Risk & Trader、Researcher & PM 验收 `OXS-Strategy`
- **状态**：没开始
- **步骤**：
  1. 先在 CloudWatch Logs Insights 里只读地试一次查询：拼出来的列能不能筛，缺 `component` 的行能不能当成固定的 container。不行就改成在日志里加 `workflow` 列，那样要重做 image，而且旧日志筛不了
  2. `infra/dashboards.py`：`VARIABLES` 加两个下拉框；`_logs`、`_events` 加上 workflow 和 container 的筛选；改标题，加 01 节的表。`_logs` 被 7 个函数直接使用，改完检查每张表的查询
  3. 测试：`test_ops_stack.py` 检查每张表有没有带上 filter、选项和 `COMPONENTS` 相同；`test_dashboard_example.py` 检查样例
  4. 文档：`docs/render/dashboard_example/` 的 `build.py` 和 `reading-guide.md`（filter 怎么用、哪些不跟着变），[Infra README](../../3_architecture/Infra_architecture/README.md) 的 AD-60，[I6 的 README](../../3_architecture/Infra_architecture/I6_Monitoring/README.md)

#### 部署

- **谁做**：Ops
- **状态**：没开始；暂时不动 AWS，llx 同意后再做
- **步骤**：
  5. `cdk diff` 确认只有两个 dashboard 有变化，再部署 `oxs-ops`；和"岗位改名的后续"第 1 步一起部署
  6. 在 CloudWatch 上按验收标准逐项选一遍，再运行 `make dashboard-examples`

### 补 workflow 的集成测试

- **需求编号**：无

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：集成测试按 workflow 分以后，看得出只有 RB、MD 有自己的集成测试，PF、FN、HY、BT、DS、FS 只在单元测试或别的测试里测到。改完以后，每个由命令启动的 workflow 都有一个集成测试，共 8 个；LC 是人工流程，没有自己的命令，不写（[测试架构](../../3_architecture/Test_architecture/README.md)第 5 节）

#### 草案

- **谁做**：Ops
- **状态**：做完
- **范围和接口**：只改 `tests/`，不改 `src/`。FN、HY、FS 原来从流程函数开始的测试移到集成测试，PF、BT、DS 新写；PF、BT、DS 的单元测试保留
- **待决定**：无
- **验收标准**：8 个 workflow 各有一个集成测试；有一个端到端测试走完"RB 下单 → PF 算盈亏 → 下一次 RB 按回撤缩小仓位"

#### 代码

- **谁做**：Ops
- **状态**：进行中；集成测试已写完，等 commit；端到端测试没开始
- **步骤**：
  1. 已写完：`test_pf_performance.py`、`test_bt_backtest.py`、`test_ds_daily_sim.py`；移过来并改名：`test_fn_news_download.py`、`test_hy_hypothesis.py`、`test_fs_fund_report.py`；再按 workflow 在哪里运行分进 `2_Local/`、`3_AWS/`
  2. 没开始：写上面的端到端测试。同样的流程已在 `test_pf_performance.py` 里从流程函数测过，还没从命令行测

#### 部署

- **谁做**：Ops
- **状态**：不需要；只改测试

### OXS-Strategy dashboard 按基金筛选

- **需求编号**：FR-INFRA-004

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：现在 4 个 filter 里没有基金，要知道 deployment id 才能只看一个策略；01 节的回撤 alarm、累计收益和每日 PnL 图不跟着 filter 变。改完以后选基金和策略编号就能只看这个策略

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：`strategy/deployments.yaml` 加基金和策略编号两个字段，`src/oxs/live` 把它们写进日志，`infra/dashboards.py` 加 filter；要部署 `oxs-compute` 和 `oxs-ops`
- **待决定**：仓库是公开的，真实基金在 `deployments.yaml` 里只能写代号，代号怎么取由 Account Owner 定
- **验收标准**：在 `Fund` 填一个基金的代号，表格里只剩这个基金的 deployment

#### 代码

- **谁做**：Ops；Researcher & PM 验收
- **状态**：没开始
- **步骤**：
  1. 登记两个字段并写进日志，旧日志没有这两列，按 deployment id 查
  2. dashboard 加 `Fund` filter；先试两张图能不能跟着 filter 变，不能就在图的标题里写明

#### 部署

- **谁做**：Ops
- **状态**：没开始；部署 `oxs-compute` 和 `oxs-ops`
- **步骤**：
  3. 收盘后部署，更新 `aws_dashboard/` 样例和它的第一页

### 接入 Linear

- **需求编号**：无

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：让三个人能在看板上看到谁在做什么。计划内容、决定和贡献以本文件夹为准，Linear 只从这里同步，不反向改

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：不改 `src/`
- **待决定**：Linear 的 issue 前缀：git 历史里 OXQ 已经用到 OXQ-67，要先确认会不会重复
- **验收标准**：一个岗位的已确认改动在 Linear 上都有对应的 issue，内容一致

#### 代码

- **谁做**：Ops；每个人自己登录
- **状态**：没开始；不改 `src/`，只做配置和同步
- **步骤**：
  1. 接入 Linear 官方 MCP，由 Ops 登录，先同步一个岗位试用；“想法”不同步，“已确认”以后才建 issue
  2. 给每条已确认的改动加上“Linear 编号”
  3. 接 GitHub 集成，branch 名或 PR 标题带 issue 编号，按 PR 状态更新 issue

#### 部署

- **状态**：不需要

### rebalance 运行中写公有 gold（架构评审 7.2）

- **需求编号**：FR-DATA-006

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：图上（Workflow_RB 的 RB3）RB3 里策略的 `data.py` 调用数据ETL，补齐本策略缺的数据，并写进公有 gold。问题是实盘路径依赖 IBKR 历史数据下载成功；公有 gold 有 data_update 和每个策略的 rebalance 两类写入方，只靠写锁避免冲突；策略包的取数代码带了副作用。

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：rebalance 只读公有 gold，数据没到信号日时由 `data_freshness.py`（RB9）拦下，补数据只在 data_update 里做。影响下单安全，建议排在日内 PR 之前
- **待决定**：无
- **验收标准**：C2、C3 的箭头和代码一致，测试全部通过

#### 代码

- **谁做**：Ops
- **状态**：没开始
- **步骤**：动手前先对照代码确认评审的说法

#### 部署

- **谁做**：Ops
- **状态**：没开始；合并后部署 `oxs-live`

### `brokers/ibkr.py` 同时是券商 adapter 和账本（架构评审 7.3）

- **需求编号**：FR-OPS-005

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：图上（C3-live）`brokers/ibkr.py` 连接 IBKR，同时读写 IBKR 订单账本、成交账本、净值账本和持仓快照。问题是接第二家券商时要连账本逻辑一起重写，`Broker` Protocol 隔开的只是一半。

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：账本读写拆成单独的文件，`brokers/ibkr.py` 只和 IBKR 通信。
- **待决定**：无
- **验收标准**：C2、C3 的箭头和代码一致，测试全部通过

#### 代码

- **谁做**：Ops
- **状态**：没开始
- **步骤**：动手前先对照代码确认评审的说法

#### 部署

- **谁做**：Ops
- **状态**：没开始；合并后部署 `oxs-live`

### 检查库里有撤单动作（架构评审 7.4）

- **需求编号**：FR-RISK-001

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：图上（C3-risk-pre-trade 的 `previous_round.py`）上一轮订单核对放在 Pre-trade 风控里，撤掉上一轮仍未成交的订单，rebalance 和 performance 都调用。问题是Pre-trade 风控的其他文件只做检查，这个文件会改变账户状态；收盘后的 performance 因此也有撤单能力。

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：撤单部分搬到订单生成与提交，或单独成一个文件，Pre-trade 风控只留核对。
- **待决定**：无
- **验收标准**：C2、C3 的箭头和代码一致，测试全部通过

#### 代码

- **谁做**：Ops 写代码；Risk & Trader 验收
- **状态**：没开始
- **步骤**：动手前先对照代码确认评审的说法

#### 部署

- **谁做**：Ops
- **状态**：没开始；合并后部署 `oxs-live`

### rebalance 里会先跑 performance（架构评审 7.5）

- **需求编号**：FR-PERF-001

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：图上（C3-live）Workflow_RB 的 RB6.1 里，`workflow/workflow_rb.py` 在 `strategy-pnl.csv` 没更新到信号日时，`--submit` 先调用 `workflow/workflow_pf.py` 的 `performance` 再读。问题是performance 出错时 rebalance 也停下，两个任务的失败连在一起。

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：rebalance 不再调用 performance，只读已有的 `strategy-pnl.csv`；文件没更新到信号日时怎么处理还没定。
- **待决定**：`strategy-pnl.csv` 没更新到信号日时怎么处理，Risk & Trader 定
- **验收标准**：C2、C3 的箭头和代码一致，测试全部通过

#### 代码

- **谁做**：Ops
- **状态**：没开始
- **步骤**：动手前先对照代码确认评审的说法

#### 部署

- **谁做**：Ops
- **状态**：没开始；合并后部署 `oxs-live`

### 回测和实盘各留一份的文件（架构评审 7.6）

- **需求编号**：FR-SIM-002、FR-PERF-004

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：图上（C3-simulation、C3-risk-post-trade、C3-live）`performance_metrics.py`、`report_table.py` 在仿真交易和 Post-trade 风控里各有一份；`backtest_returns.py` 在仿真交易里写 `backtest-returns.csv`，在实盘交易里读，文件名常量两边各写一次。各留一份是因为实盘交易和仿真交易互不调用；`tests/3_unit_test/test_copies.py` 检查两份 `performance_metrics.py`、`report_table.py` 逐字相同，并检查实盘读回的正是回测写的 `backtest-returns.csv`，所以两边不会悄悄不一致，代价是每次要手动复制改动。已经定了每日仿真部署后删掉 `live/backtest_returns.py`，也定了回测指标改成调用 `src/oxs/research/eval/`。

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：决定放在哪里以后，把这两个文件移到一个两边都能 import、又不属于实盘交易和仿真交易的共享库，删掉副本和 `test_copies.py` 的逐字比较；`backtest_returns.py` 在每日仿真部署后删掉（见 Risk & Trader 的 next_update），不另外合并。
- **待决定**：共享文件放在哪里，Ops 定：新建共享库（例如 `src/oxs/reporting/`，C2 多一个 container 和两根 Definition 箭头，策略研究保持“实盘不调用”）；放进策略研究（和 Researcher & PM 的“回测复用研究的评价指标”合并，但 Post-trade 风控会 import 策略研究，要改 C2 上“研究阶段用的函数，实盘不调用”的说法）；或保持现状，`test_copies.py` 已经防止两份不一致，只接受手动复制的成本
- **验收标准**：C2、C3 的箭头和代码一致，测试全部通过

#### 代码

- **谁做**：Ops
- **状态**：没开始
- **步骤**：动手前先对照代码确认评审的说法

#### 部署

- **谁做**：Ops
- **状态**：没开始；改到实盘用的文件时部署 `oxs-live`；保持现状就不需要

### Agent PR 3：搬到 AgentCore Runtime

- **需求编号**：FR-AI-003

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：把 graph 搬到 AgentCore Runtime 运行，`oxs-research` 只负责定时启动、读写数据和调用 Runtime。eu-west-2 支持 Runtime。目的是学习和展示 Amazon Bedrock AgentCore

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：`src/oxs/agent_hypothesis`、`infra/`；C2 新增 AgentCore Runtime
- **待决定**：什么时候开始（可以和期货 PR 并行，也可以排在它们之后）；开工前同意 C2 的改动。都由 Ops 定
- **验收标准**：一次定时运行经 Runtime 完成，结果格式和 ECS 上一致；停用 `oxs-research-sg` 后不会再有 Runtime 调用

##### 设计

- **分工**：`oxs-research` 做 HY1、写摘要，再把当天有关新闻的 ID、`run_id` 和当天已花的费用发给 Runtime；Runtime 跑 graph，返回假设、批评和每次模型调用的记录；`oxs-research` 校验后写出（HY3）。
- **权限**：Runtime 用单独的 role，只能读工具用到的 S3 前缀、调用配置里的模型、写自己的日志，没有 S3 写权限；`oxs-research` 只加调用这一个 Runtime 的权限。
- **入口**：`oxs-agent` image 加 Runtime 的 HTTP 入口，和 ECS 用同一份 graph 代码。
- **审计**：费用上限和 `record_llm_call` 现在依赖同一个进程，搬过去以后由返回结果带回。Runtime 中途失败时，从它的日志补算当天已花的费用。
- **退路**：`config.yaml` 新增 `runtime: ecs | agentcore`，Runtime 出问题时改回 `ecs`。
- **架构**：新增 Runtime 会改 C2 和 Infra 图，C2 只在 Ops 明确同意后才改。

#### 代码

- **谁做**：Ops
- **状态**：没开始
- **步骤**：先查清 Runtime 在账单里的 service 名，再写代码和部署

#### 部署

- **谁做**：Ops
- **状态**：没开始；先查清 Runtime 在账单里的 service 名，再部署

### 岗位改名的后续

- **需求编号**：无

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：2026-12-31 岗位合并成 4 个（[roles.csv](../../2_Core_Entity/Role_Entity/roles.csv)），README 和 `docs/` 已经换成新名字；下面几处要部署，或会改变正在运行的策略的配置版本，所以还是旧名字、旧路径

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：dashboard 文字、注释、schema 说明；不影响运行
- **待决定**：dashboard 文字单独部署一次 `oxs-ops`，还是和下一次 `oxs-ops` 的部署一起做；建议一起做
- **验收标准**：在仓库里搜索 Quant Researcher、Quant Developer 没有结果；CloudWatch 上第 04 节显示新名字

#### 代码

- **谁做**：Ops
- **状态**：没开始
- **步骤**：
  1. `infra/dashboards.py` 第 274 行的 Quant Researcher、Quant Developer 换成 Researcher & PM、Ops，`cdk diff` 确认只有 dashboard `OXS-Infra` 有变化再部署 `oxs-ops`；部署后运行 `make dashboard-examples`
  2. `strategy/strategy_example/config.yaml` 第 50 行注释里的路径换成 `docs/5_CICD/1_Researcher_PM/next_update.md`。`config_version` 按整个文件计算，改注释也会变，所以等下一次改这个策略的配置时一起改
  3. `Dockerfile`、`agent_hypothesis` 的 4 个 Python 文件、`workflow_bt.py`、`test_graph.py` 和 D3 的 `economic-hypothesis.schema.json`、`hypothesis-review.schema.json` 里的旧名字，以后改到时顺手换。改 `workflow_bt.py` 时 `.claude/rules/code_style/src.md` 里引用它的例子一起改；改 schema 前先确认说明文字会不会发给模型
  4. `docs/3_architecture/` 的 Infra、Data 两个文件夹和 `docs/2_Core_Entity/links.iuml` 里还有 Developer、Researcher、Trader（包括 [I4-1 IBKR 用户名](../../3_architecture/Infra_architecture/I4_Identity/I4-1-ibkr-usernames.svg)）。System_architecture 的图已在 2027-01-01 换成 4 个岗位，这里按同样的对应改：Developer → Ops，Researcher → Researcher & PM，Trader → Risk & Trader

#### 部署

- **谁做**：Ops
- **状态**：没开始；第 1 步要部署 `oxs-ops`，见代码一段

### 根目录 README 的基础设施一段

- **需求编号**：无

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：写着“运维、环境与 stack、发布流程还没部署”，5 个 stack 已经部署

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：根目录 `README.md`
- **待决定**：要不要改成指向 I2、I6 的 README，Ops 定
- **验收标准**：文字和部署现状一致

#### 代码

- **谁做**：Ops
- **状态**：没开始；只改文字
- **步骤**：决定后改一处文字

#### 部署

- **状态**：不需要

### Infra 文档的两处名字不一致

- **需求编号**：FR-INFRA-003

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：route table 实际的 Name tag 是 `subnet-public-a`、`subnet-public-b`，文档和 AD-27 写的是 `rt-public-a`、`rt-public-b`；Internet Gateway 实际的 Name tag 是 `oxs`，文档和图写的是 `igw-oxs`

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：改代码要重建资源，改文档不用
- **待决定**：改代码还是改文档，Ops 定
- **验收标准**：名字一致

#### 代码

- **谁做**：Ops
- **状态**：没开始
- **步骤**：决定后改一边

#### 部署

- **谁做**：Ops
- **状态**：没开始；决定改代码才要部署，会重建资源；改文档就不需要

### 删掉旧的环境变量

- **需求编号**：无

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：已经不用 Nasdaq Data Link

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：只有本机环境文件，不改仓库
- **待决定**：无
- **验收标准**：本机没有这个变量

#### 代码

- **谁做**：每个人在自己的电脑上做
- **状态**：没开始；不改仓库，每个人改自己的电脑
- **步骤**：本机环境文件里如果还有 `NASDAQ_DATA_LINK_API_KEY`，手动删掉

#### 部署

- **状态**：不需要

## 3. 进行中

进行中指已经开始写，或已经部署、还在等检查结果的改动。

### 测试架构图按 `tests/` 的文件夹重画

- **需求编号**：无

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：以前的 T1、T2 按 container 和业务步骤排，图上没有测试文件名。改完以后，看图就知道 `tests/` 里每个文件测什么、检查什么

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：改 `docs/3_architecture/Test_architecture/`、引用它的文档和脚本，以及 3 个集成测试的文件名；不改测试内容
- **待决定**：无。2027-01-01 llx 定了：编号和 C4 一样从大到小，T1 和 `1_end_to_end_test/` 是端到端测试，T3 和 `3_unit_test/` 是单元测试；单元测试每个 container 一张图，集成测试按 workflow 分，端到端测试按场景分；取消按业务步骤查测试的矩阵，只在 README 留"没有测到什么"的表
- **验收标准**：`tests/` 的每个测试文件都在图上出现一次；新增文件没写说明时 `make test-diagrams` 报错；仓库里没有指向旧图的链接

#### 代码

- **谁做**：Ops
- **状态**：进行中；已写完，等 llx 看图后 commit
- **步骤**：
  1. T0 总览、T1、T2、T3 共 13 张和"没有测到什么"的表，都由 [test-diagrams.py](../../3_architecture/Test_architecture/render/test-diagrams.py) 生成
  2. 3 个集成测试改名：`test_md_data_update.py`、`test_rb_rebalance.py`、`test_rb_strategy_data.py`
  3. 改了引用旧图和旧文件名的文档、规则和脚本，删除了 `T1_coverage/` 和 `T2_traceability/`

#### 部署

- **谁做**：Ops
- **状态**：不需要；不改运行的代码

### 按新规则更新文档和代码的格式

- **需求编号**：无

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：2027-01-01 写好了两套规则，[code_style](../../../.claude/rules/code_style/) 管代码，[doc_style](../../../.claude/rules/doc_style/) 管文档，但以前写的文件还没按它们检查和修改。改完以后，同一类文件的写法相同，生成的图在 README 里能直接看到，新同事照着任何一份都能写对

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

- **谁做**：Ops；第 3 步和 Researcher & PM 一起做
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

- **谁做**：Ops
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
- **范围和接口**：`.github/workflows/ci.yml`、`role-scope.yml`、`.github/scripts/role_scope.py`；读 roles.csv 和 workspace.dsl 的 `Owner-` tag；不改 `src/`，不用部署。规则见 [5_CICD](../README.md) 第 4 节
- **待决定**：没有登记岗位的代码和 `infra/` 现在默认归 Ops，llx 确认
- **验收标准**：测试没通过的 PR 不能合并；改到别人负责的文件的 PR 被拦下，负责的岗位批准后能合并；职责内的 PR 直接通过

#### 代码

- **谁做**：llx
- **状态**：做完
- **步骤**：
  1. 已完成（2026-12-30，已提交并推到 `OXQ-67`）：workflow、检查脚本和测试。2026-12-31 在本机跑过 `ci.yml` 的 4 组检查，都通过；GitHub 上还没有运行过，从 `OXQ-67` 向 `main` 开 PR 时会第一次运行

#### 部署

- **谁做**：Ops；zsj 改 GitHub 设置
- **状态**：进行中；不部署到 AWS，这里指在 GitHub 上启用
- **步骤**：
  2. 合并进 `main`，先只用 `ci.yml`；`role-scope.yml` 停用（llx，2026-12-30：拿到所有人的 GitHub 用户名之前不启用）
  3. gsh 提供 GitHub 用户名，填进 roles.csv；再把 GitHub 仓库变量 `ROLE_SCOPE_ENABLED` 设成 `true`，启用 `role-scope.yml`
  4. zsj 在 GitHub 的 `main` 分支设置里把 `test (unit)`、`test (integration)`、`test (doctest)`、`synth` 设成必须通过；`role-scope` 启用以后再加，停用时设了会让所有 PR 都合并不了
  5. 开两个测试 PR 核对验收标准

### 让 PR 批准规则生效，定下贡献的算法

- **需求编号**：FR-INFRA-001

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：`.github/CODEOWNERS` 已经写好（llx，2026-12-30：每个 PR 都要 llx 批准），但要在 GitHub 上打开才生效

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：`.github/CODEOWNERS`、`docs/2_Core_Entity/Role_Entity/roles.csv`、`history/2026_12_30_baseline.md`
- **待决定**：
  - 四个阶段的权重，现在用建议值：想法 10%、草案 25%、代码 40%、部署 25%；三个人定
  - 每条需求的大小（S、M、L），没定的暂按 1 分算；三个人定
  - 分成规则（怎么从得分算到钱）由三个人在仓库外书面约定
- **验收标准**：别人开的 PR 没有 llx 批准就不能合并；llx 自己的 PR 由 zsj 合并；权重和大小已定

#### 代码

- **谁做**：Account Owner（zsj）改 GitHub 设置；gsh 提供 GitHub 用户名；Ops 改文件
- **状态**：进行中
- **步骤**：
  1. gsh 提供 GitHub 用户名，Ops 填进 roles.csv
  3. 权重定了以后，把 `docs/5_CICD/render/contribution.py` 的 `STAGES` 改成定下的值、`AGREED` 改成 `True`；大小写进 requirements.yaml 每条需求的 `size`

#### 部署

- **谁做**：Account Owner（zsj）
- **状态**：没开始；不部署到 AWS，这里指改 GitHub 设置
- **步骤**：
  2. 仓库在 `shjunz` 名下，由 zsj 在 GitHub 给 `main` 打开“Require a pull request before merging”（Required approvals 填 1）、“Require review from Code Owners”和“Dismiss stale pull request approvals when new commits are pushed”；bypass list 加 Repository admin，用来合并 llx 自己的 PR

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

- **谁做**：Ops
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

- **谁做**：Ops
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
- **验收标准**：一次 `oxs-research` 运行的 trace 能看到三个 agent、每次工具调用和 token；把 `engine` 改回 `native` 后仍能正常运行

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

- **谁做**：Ops；Researcher & PM 做盲评
- **状态**：进行中；PR 1、2 写完，还剩选模型和盲评
- **步骤**：
  1. Agent PR 1（LangGraph）2026-12-30 已做完，写在 `src/oxs/agent_hypothesis/README.md`；还剩选模型，和 Researcher & PM 的盲评

#### 部署

- **谁做**：Ops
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

- **谁做**：Ops
- **状态**：进行中；已部署，等检查；文档还没看过
- **步骤**：
  1. 在 CloudWatch Logs 里看 `/oxs/oxs-data-update-*` 和 `oxs-live` 的日志，搜 `AccessDenied`；有的话把报错的 S3 key 补进前缀清单
  2. 看 [Infra README](../../3_architecture/Infra_architecture/README.md) 和 7 个 domain 的 README：搬过去的文字放得对不对、资源表的列够不够用；再看 I1-1、I1-2、I1-3、I5、I2 和 I4-1 几张图
  3. 看 C1、C2、`C3-broker-interface`、`C3-live-rebalance`、`C2_Container/` 的任务流程图和 D4 的 3 张图：照着一张图的编号能不能读懂一个场景；C2 有 49 根箭头，偏密，觉得太乱时决定哪些可以合并
  4. 看 `7_presentation` 里 `oxs-architecture` 第 9 页和 `core-entity`
