# Researcher & PM：next_update

本文放 Researcher & PM 还没做完的事，做完一件就移进 [history/](history/)。格式和规则见 [5_CICD](../README.md) 第 3 节。

- **负责人**：zsj
- **最后更新**：2026-12-31

## 1. 想法

想法指还没决定做不做的事，一行一条，随时可以加。

| 日期 | 想法 | 谁提的 | 需求编号 |
| --- | --- | --- | --- |
| 2026-12-30 | 给回补历史加结束日期（MD2、MD3）。现在 `--start` 早于已下载的最早起点时会重新下载，从 bronze 重放用 `--no-download`，没有结束日期。IBKR 的复权日线和连续合约只能取到今天，结束日期只对到期月合约的成交价日线有用 | llx | FR-DATA-007 |
| 2026-12-30 | 决定第一个特征集放哪些特征（MD7，registry R8）。`src/oxs/etl/feature.py` 能算 `return`、`volatility`、`mean`；`strategy_example` 的 `price_basic` 只演示写法，`weights.py` 没有用到 | llx | FR-DATA-003 |

## 2. 已确认，等着做

已确认指已经决定要做、还没开始的改动；"待决定"里的问题要在开工前定下来。

### 持仓量和结算价（期货 PR 7）

- **需求编号**：FR-DATA-002

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：持仓量用来判断合约流动性，结算价用来核对盈亏；现在没有采集

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：`src/oxs/etl`；能取到才新增字段，同步 registry、D2、数据字典
- **待决定**：能不能从 IBKR 免费取到，Researcher & PM 在 paper 上验证后定
- **验收标准**：目录里写明结论；采集的话，gold 里有数据并和 TWS 对过一次

#### 代码

- **谁做**：Ops
- **状态**：没开始
- **步骤**：
  1. 先在 paper 上验证能否免费取到
  2. 能取到才采集；取不到就把结论写进[期货数据能力目录](../../3_architecture/Data_architecture/provider/IBKR/futures-data-catalog.md)

#### 部署

- **谁做**：Ops
- **状态**：没开始；决定采集才部署 `oxs-data-update`；取不到就不需要

### 按调仓时间点运行（日内 PR 2–4）

- **需求编号**：FR-DATA-001、FR-PERF-005、FR-STR-003、FR-SIM-007、FR-RISK-003

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：每个调仓时间点都用到截至当时的数据重新算权重，表现评估也按时间点算收益；现在一天里每个时间点用的都是同一行日线权重

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：`src/oxs/etl`、`src/oxs/live`、`src/oxs/execution`、`src/oxs/risk`、`src/oxs/simulation`、`strategy/`；`strategy-pnl.csv` 的列 `session` 换成 `slot`
- **待决定**：IBKR 连续合约的 30 分钟 K 线能取多长的历史，Researcher & PM 在 paper 上实测；太短时用到期合约拼接，还是只回测最近一段
- **验收标准**：第二个调仓时间点开始时，能看到第一个时间点以来的收益；实盘和仿真能逐个时间点对比

##### 设计

目标如下：

- **策略**：每个调仓时间点读到上一个调仓时间点为止的全部数据，算出新的目标权重，再判断要不要下单。strategy_example 每 30 分钟调仓一次，就每 30 分钟用到截止这个时间点的数据重新算一次。
- **表现评估**：第二个调仓时间点开始时，就能算出第一个时间点到第二个时间点之间的收益，写出报告，不再要求至少 2 个交易日。
- **频率由策略决定**：数据的粒度、收益的粒度、报告的频率都跟着 `config.yaml` 的 `rebalance` 走，不写死成"按天"。

2026-12-24 的代码里，数据、策略和表现评估都以交易日为单位：

| 部分 | 现在 | 位置 |
| --- | --- | --- |
| 行情数据 | 日线 `daily_bar`，一个交易日一行；日内 K 线 `intraday_bar` 已随日内 PR 1 加上 | `src/oxs/etl/gold.py`、`src/oxs/etl/extraction/market/ibkr/`、`src/oxs/etl/transform/market/ibkr/` |
| 策略取数 | `data.fetch` 返回每日的开高低收，index 是交易日 | `strategy/*/data.py` |
| 策略权重 | `weights.compute` 每个交易日一行 | `strategy/*/weights.py` |
| 信号 | 信号日 = 执行日的前一个交易日，一天里每个调仓时间点的目标都一样 | `src/oxs/live/workflow/workflow_rb.py`、`src/oxs/execution/rebalance_sessions.py` |
| 数据检查 | 数据要到信号日 | `src/oxs/risk/pre_trade/data_freshness.py` |
| 实盘收益 | `strategy-pnl.csv` 一个交易日一行，用每日收盘价算 | `src/oxs/live/workflow/workflow_pf.py`、`src/oxs/risk/post_trade/` |
| 回撤降仓 | 按每日收益算 | `src/oxs/risk/post_trade/drawdown.py` |
| 报告 | 至少 2 个交易日的实盘收益才写 PDF | `src/oxs/live/workflow/workflow_pf.py` 的 `performance` |
| 回测、每日仿真 | 按日线，一个交易日一次调仓 | `src/oxs/simulation/` |

- **数据**：K 线长度由策略的 `config.yaml` 定（`data.bar_minutes`），`rebalance.every_minutes` 或 `rebalance.times` 的间隔必须是它的整数倍，strategy_example 用 30；rebalance 每一轮先补下载品种池到现在为止缺的日内 K 线（RB3），data_update 收盘后补齐当天的全部日内 K 线；`daily_bar` 不删，按日调仓的策略和每日收盘价照常用它。
- **策略接口**：`data.fetch` 按 `data.bar_minutes` 返回日内 K 线，index 是 K 线结束时间，没填 `bar_minutes` 的策略照常返回日线；`weights.compute` 每个 K 线一行目标权重，第 t 行只能用到 t 为止的数据；调仓时间点 t 用"在 t 之前已经结束的最后一根 K 线"那一行的权重；数据检查要求数据的最后一行是这根 K 线，不再检查信号日。
- **rebalance**：每个调仓时间点按顺序补下载日内 K 线（RB3）；跑一次表现评估（PF1–PF9），把上一个调仓时间点到现在的收益写进 `strategy-pnl.csv`、更新报告；取数、算权重（RB4–RB5），按到现在为止的回撤降仓；风控、下单（RB7–RB15），目标和持仓一致就不下单。
- **表现评估**：`strategy-pnl.csv` 一个调仓时间点一行，列 `slot`（时间点，UTC）代替 `session`，持仓按日内 K 线的收盘价估值，成交按成交价，扣手续费；回撤按每个调仓时间点的累计收益算，回撤降仓也按它判断；报告每个调仓时间点由 rebalance 更新一次，一个交易日一份 PDF `records/{session}-live-trading.pdf`，每次覆盖，有 1 个时间点的收益就写，需要 2 个以上数值的指标（波动、Sharpe、跟踪误差）不够时显示"—"；16:15 的 performance 照常跑，补上最后一个调仓时间点到收盘的收益，记收盘净值和持仓（PF4），写当天最终版报告。
- **回测和每日仿真**：用同样的日内 K 线、同样的调仓时间点，实盘和仿真才能逐个时间点对比、做收益归因；历史长度取决于 IBKR 能给多长的日内历史。
- **基础设施**：每轮多下载日内 K 线、多跑一次表现评估，估计每轮多几十秒，在 10 分钟的调仓窗口内；IBKR 限制历史数据请求的频率（文档写的是 10 分钟内 60 次），6 个品种每 30 分钟各请求一次不会超，需要在 paper 上验证；`oxs-live` 每月多几美分，S3 多一张按天分区的表，可以忽略。

2026-12-24 已确认的决定如下：

- **strategy_example 的策略逻辑**：改成按 K 线计数的动量，回看和跳过都按 30 分钟 K 线的根数算，参数在日内 PR 3 重新定；日内 PR 3 开始前先看 IBKR 能给多长的历史。
- **回测的历史长度**：先在 paper 账户上试 IBKR 连续合约（CONTFUT）的 30 分钟 K 线能取多长的历史，再决定日内 PR 4 怎么做；如果太短，可选用到期合约的日内 K 线拼接，或者只回测最近一段。
- **收盘后的 performance**：保留 16:15 的定时运行做收尾。

| PR | 内容 | 改代码 |
| --- | --- | --- |
| 2 | 表现评估按调仓时间点：`strategy-pnl.csv` 改成按时间点，回撤按时间点，rebalance 每轮先跑表现评估，报告去掉"至少 2 天" | 是 |
| 3 | 策略接口按调仓时间点：`data.fetch`、`weights.compute`、信号点、数据检查；strategy_example 改用日内数据 | 是 |
| 4 | 回测和每日仿真按调仓时间点：仿真引擎、收益归因按时间点 | 是 |

要同步的文档如下：

- **数据架构**：`data_registry.md` R3（`run_output.strategy_pnl` 的粒度）、`workflow_registry.md` R4（rebalance 每轮跑 PF1–PF9）；`strategy-pnl.csv` 的 schema 和数据字典；D4-3。
- **系统架构**：`workspace.dsl` 的步骤说明和数据流；根目录 `README.md` 的流程说明。
- **基础设施**：I 文档的任务时长（AD-15）、费用（第 6 节）。

#### 代码

- **谁做**：Ops 写代码；Researcher & PM 验收策略接口，Risk & Trader 验收表现评估和回撤降仓
- **状态**：没开始
- **步骤**：见草案里的 PR 表，每个 PR 单独合并、上线；日内 PR 2 可以先于 PR 3 上线，在策略还按天算权重时，收益和报告已经按时间点更新。建议先做 Ops 的“rebalance 运行中写公有 gold”（7.2）

#### 部署

- **谁做**：Ops
- **状态**：没开始；每个 PR 单独上线

### 回测复用研究的评价指标

- **需求编号**：FR-SIM-002

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：图上（C2「策略研究 → 仿真交易」）回测报告用策略研究的评价指标，现在 `src/oxs/simulation/performance_metrics.py` 自己算

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：`src/oxs/simulation`，改成调用 `src/oxs/research/eval/`；和 Ops 的“回测和实盘各留一份的文件”（7.6）一起考虑
- **待决定**：无
- **验收标准**：同一组收益，回测报告和研究的指标数值相同

#### 代码

- **谁做**：Ops
- **状态**：没开始
- **步骤**：一个 PR

#### 部署

- **状态**：不需要；回测在本机运行

### 回测和 Pre-trade 共用权重调整规则

- **需求编号**：FR-SIM-006、FR-PORT-002

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：图上（C2「仿真交易 → Pre-trade 风控」）两边用同一套规则；现在回测用原始每日权重，权重上限只在 Pre-trade 检查，回撤降仓只在 rebalance 生效

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：`src/oxs/risk/pre_trade`、`src/oxs/simulation`；把规则放到两边都能调用的地方
- **待决定**：无
- **验收标准**：同一组权重，回测和 Pre-trade 调整后的结果相同

#### 代码

- **谁做**：Ops；Risk & Trader 验收规则
- **状态**：没开始
- **步骤**：先实现按上限调整权重（FR-PORT-002），再让仿真引擎调用同一个函数

#### 部署

- **谁做**：Ops
- **状态**：没开始；Pre-trade 在 `oxs-live` 里运行，合并后部署

### 品种池有效期（RB4.1）

- **需求编号**：FR-STR-002

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：图上（C3-strategy）品种池的每个成员带 `valid_from` / `valid_to`，按日期选出当时的品种池；现在 `config.yaml` 的 `universe` 只是一个列表

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：`strategy/*/config.yaml`、`strategy/*/data.py`、`src/oxs/strategy_loader`
- **待决定**：YAML 写法，Researcher & PM 定
- **验收标准**：给定日期能选出当时有效的品种

#### 代码

- **谁做**：Ops
- **状态**：没开始
- **步骤**：MVP 的品种池固定，所以放在 MVP 之后

#### 部署

- **谁做**：Ops
- **状态**：没开始；合并后部署 `oxs-live`

### 策略卡片的 enabled 和配置不一致

- **需求编号**：FR-STR-001

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：`strategy/strategy_example/README.md` 的 Paper trading 一行写 `enabled: false`，`config.yaml` 是 `paper.enabled: true`（已上线）

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：`strategy/strategy_example/README.md`
- **待决定**：改卡片，还是保留“卡片只写策略设定”的写法，Researcher & PM 定
- **验收标准**：卡片和配置不再矛盾

#### 代码

- **谁做**：Ops
- **状态**：没开始；只改文字
- **步骤**：决定后改一处文字

#### 部署

- **状态**：不需要

## 3. 进行中

进行中指已经开始写，或已经部署、还在等检查结果的改动。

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

- **谁做**：Ops 查日志；Risk & Trader 和 TWS 核对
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

- **谁做**：Ops
- **状态**：进行中；已部署，等检查
- **步骤**：和 Ops 的“任务流程文件改名和 ETL 拆分的核对”一起看 2026-12-30 16:45（芝加哥时间）的运行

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

- **谁做**：Researcher & PM
- **状态**：进行中；不改代码，做评审和盲评
- **步骤**：
  1. 评审 2026-12-28 的 3 条假设：设好 `OXS_S3_BUCKET` 后运行 `python -m oxs.agent_hypothesis list --status pending` 查看，用 `review` 命令逐条采纳或否决
  2. 盲评 `build/agent_compare/2026-12-27/blind.md` 里的假设，逐条写采纳或否决，评完再打开 `key.json`
  3. 算出两个引擎的采纳率，写进 `src/oxs/agent_hypothesis/README.md` 的对比表；以后有新的新闻日时再跑几次 `compare`

#### 部署

- **状态**：不需要
