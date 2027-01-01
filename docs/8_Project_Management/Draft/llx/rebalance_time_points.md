# 按调仓时间点运行（日内 PR 2–4）

- **需求编号**：FR-DATA-001、FR-PERF-005、FR-STR-003、FR-SIM-007、FR-RISK-003

## 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：每个调仓时间点都用到截至当时的数据重新算权重，表现评估也按时间点算收益；现在一天里每个时间点用的都是同一行日线权重

## 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：`src/oxs/etl`、`src/oxs/live`、`src/oxs/execution`、`src/oxs/risk`、`src/oxs/simulation`、`strategy/`；`strategy-pnl.csv` 的列 `session` 换成 `slot`
- **待决定**：IBKR 连续合约的 30 分钟 K 线能取多长的历史，Researcher & PM 在 paper 上实测；太短时用到期合约拼接，还是只回测最近一段
- **验收标准**：第二个调仓时间点开始时，能看到第一个时间点以来的收益；实盘和仿真能逐个时间点对比

### 设计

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

## 代码

- **谁做**：llx 写代码；zsj 验收策略接口，gsh 验收表现评估和回撤降仓
- **状态**：没开始
- **步骤**：见草案里的 PR 表，每个 PR 单独合并、上线；日内 PR 2 可以先于 PR 3 上线，在策略还按天算权重时，收益和报告已经按时间点更新。建议先做 Ops 的“rebalance 运行中写公有 gold”（7.2）

## 部署

- **谁做**：llx
- **状态**：没开始；每个 PR 单独上线
