# 仿真交易（oxs.simulation）

用历史数据模拟策略的表现，不需要账户：上线前的回测（Backtest），和上线后每天给实盘做对照的每日仿真（Daily Sim）。它和 [实盘交易](../live/README.md) 用同一份策略代码，但互不调用。

本文按从业务到技术的顺序分为 5 部分，技术索引附在文末：01. Business Overview、02. Business Workflow、03. Available Resources、04. Daily Operations、05. Current Status & Roadmap。

## 01. Business Overview

Business Overview 指这个模块替谁做什么、在整个系统的哪一步。

| 项目 | 内容 |
| --- | --- |
| 业务目标 | 上线前：证明策略在历史上值得上线（回测报告）；上线后：给出"如果按仿真假设执行，策略今天应该赚多少"，作为实盘的对照 |
| 适用岗位 | Researcher & PM（主）、Risk & Trader（每日仿真） |
| 职责 | BT1、DS1 读公有 gold、用策略代码算每日权重、按假设成交、算每日收益；BT2 写回测报告和每日回测收益，DS2 写当天的仿真盈亏、仿真持仓 |
| 不做的事 | 不连 IBKR、不下载数据、不下单；不经过风控和整数手取整（输入是策略算出的原始每日权重） |
| 什么时候运行 | 回测：Ops 随时手动运行，上线前必须看过报告；每日仿真：从策略上线日起每个交易日一次（定时 17:15 芝加哥时间，每个 deployment 一次） |

| 对比 | 回测（Backtest） | 每日仿真（Daily Sim） |
| --- | --- | --- |
| 区间 | `backtest_start` 到最近一个已收盘交易日 | 只算当天 |
| 输出 | 回测报告 PDF、每日回测收益 | 当天的仿真盈亏、仿真持仓 |
| 写法 | 每次覆盖 | 只追加，已有的日子不改 |
| 用途 | 上线前决策 | 收益归因（实盘减仿真） |

### 谁负责哪个 component

下表列出本模块 C3 图上每个 component 由哪个岗位负责：负责的岗位可以直接改，别人要改先找它。改了计算规则、输出字段或函数接口，还要联系“改了找谁”里的岗位；只改内部写法不用。由 `make diagrams` 生成。

<!-- component-owners:start（make diagrams 从 workspace.dsl 生成，不要手改） -->
| C3 分组 | 状态 | 负责岗位 | 改了找谁 | component |
| --- | --- | --- | --- | --- |
| Backtest 运行流程 | 已实现 | Researcher & PM | Ops | `__main__.py` |
| Backtest 运行流程 | 已实现 | Researcher & PM | Risk & Trader | `workflow/workflow_bt.py` |
| Backtest 运行流程 | 已实现 | Researcher & PM | — | `backtest_returns.py` |
| Daily Sim 运行流程 | 已实现 | Risk & Trader | Researcher & PM | `workflow/workflow_ds.py` |
| 仿真引擎 | 部分实现 | Researcher & PM | Risk & Trader | `simulation_engine.py` |
| 仿真报告 | 已实现 | Researcher & PM | — | `simulation_report.py` |
| 仿真报告 | 已实现 | Researcher & PM | — | `sample_split.py` |
| 仿真报告 | 部分实现 | Researcher & PM | Risk & Trader | `performance_metrics.py` |
| 仿真报告 | 已实现 | Researcher & PM | — | `report_table.py` |
<!-- component-owners:end -->

## 02. Business Workflow

Business Workflow 指仿真的成交假设、收益计算、样本划分和与实盘的差别。

**场景和步骤**：本 container 的代码执行 [Workflow_LC](../../../docs/3_architecture/System_architecture/C2_Container/9_Workflows/1_Manual/LC_Lifecycle/Workflow_LC.svg) 的 LC6，[Workflow_BT](../../../docs/3_architecture/System_architecture/C2_Container/9_Workflows/2_Local/BT_Backtest/Workflow_BT.svg) 的 BT1–BT2，[Workflow_DS](../../../docs/3_architecture/System_architecture/C2_Container/9_Workflows/3_AWS/DS_DailySim/Workflow_DS.svg) 的 DS1–DS2；编号和每一步的转移数据见 [workflow_registry.md](../../../docs/2_Core_Entity/Workflow_Entity/workflow_registry.md)。

![C3 仿真交易](../../../docs/3_architecture/System_architecture/C3_Component/simulation/C3-simulation.svg)

**接口**：代码文件之间、和别的 container 之间调用哪些函数，见 [API-simulation](../../../docs/3_architecture/System_architecture/C3_Component/simulation/API-simulation.svg)；每个函数的输入、输出和出错见 [接口目录](../../../docs/3_architecture/System_architecture/render/api/interface-catalogue.md)。

### 成交假设

用连续合约的日线。信号日 t 的权重在 t+1（= 实盘的执行日）按 `config.yaml` 的 `paper.order_type` 成交：

```
收盘 t                    t+1                                         收盘 t+2
  │ 用到 t 为止的数据        │ market：开盘价成交                          │
  │ 算出信号日 t 的权重       │ moc：收盘价成交                             │
  │                         │ limit：最低价 ≤ 限价（买）或最高价 ≥ 限价（卖）  │
  │                         │        才成交，按限价；没成交保持原仓位          │
```

- **限价**：取策略 `limit_prices` 在信号日 t 那一行。
- **调仓日**：和实盘用同一个调仓日历，其余日子沿用上次的权重。
- **统计起点**：第一次成交的那天。

### 收益计算

```
成交当天的收益 = 旧权重 × (成交价 ÷ t 收盘价 − 1) + 新权重 × (t+1 收盘价 ÷ 成交价 − 1)
没交易或没成交的品种 = 持有权重 × (今天收盘价 ÷ 昨天收盘价 − 1)
成本（填了 costs 才扣）= 每次成交扣手续费和滑点（限价单没有滑点）
```

**数值示例**（示例数字，市价单）：旧权重 0.20、新权重 0.30，t 收盘 100，t+1 开盘 101 成交，t+1 收盘 103：

```
0.20 × (101 ÷ 100 − 1) + 0.30 × (103 ÷ 101 − 1) = 0.0020 + 0.0059 = 0.79%（扣成本前）
```

### 样本划分

| 段 | 范围 | 用途 |
| --- | --- | --- |
| IS | `backtest_start` 到 `split.is_end` | 选参数 |
| Embargo | `is_end` 之后的 `embargo_sessions` 个交易日 | 不参与评价，隔开 IS 和 OOS |
| OOS | Embargo 之后到信号日 | 只做报告，不能拿来改参数 |

strategy_example：IS 到 2025-06-30，Embargo 21 个交易日，之后是 OOS。

### 每日仿真

- **每个 deployment 一份**：起点、资金和 `records/` 都用 deployment 自己的，同一个策略的 paper 和 live 各仿真一次，互不混用；不写 deployment 时用策略文件夹和 `paper.capital`。
- **起点**：第一次真正下单（`submitted` / `partial`）的执行日。之前没有持仓，当天按前一个交易日的权重建仓，不管那天是不是调仓日，和实盘第一次建仓一样；之后按调仓日历调仓。
- **盈亏**：`position_pnl` 是隔夜持仓的收盘到收盘盈亏，`trade_pnl` 是当天成交从成交价到收盘价的盈亏，已扣滑点；两项之和减手续费等于当日收益 × 资金。列和实盘的策略每日盈亏相同，可以直接相减。
- **持仓**：连续合约的手数，不取整；没有持仓的品种写 `qty` = 0。
- **成本**：按 `config.yaml` 的 `costs`，当时用的假设和滑点金额也写进 `sim-pnl.csv`；没填都写 0。
- **只追加**：这天已有就不改，所以以后改代码、修正 gold 都不影响历史。补跑用的是补跑时的代码和 gold，`git_sha`、`data_as_of`、`run_at` 记着是哪一次。

### 和实盘的差别

这些差别是实盘和仿真收益不同的原因，收益归因按 [Post-trade 风控](../risk/post_trade/README.md) 的 6 项拆开：

| 差别 | 仿真 | 实盘 | 归因里的列 |
| --- | --- | --- | --- |
| 下单时刻 | t+1 开盘或收盘，不模拟日内时间点 | t+1 的某个调仓时间点，能看到当时为止的日线 | `residual` |
| 手数 | 连续合约手数，不取整 | 到期月合约整数手 | `rounding` |
| 换月 | 连续合约内部换月不扣成本 | 实际换月要付成本，有基差 | `roll_basis`、`commission` |
| 回撤降仓 | 不跟着降 | 按 `drawdown` 降 | `rounding` |
| 权重漂移 | 调仓日之间不考虑权重随价格漂移 | 持仓手数不变 | — |
| 风控 | 不经过 | 超限整次不下单 | — |

## 03. Available Resources

Available Resources 指你能用的报告、数据和工具。样例见 [报告样例](../../../docs/6_fund_record/README.md)。

| 资源 | 内容 | 文件或位置 |
| --- | --- | --- |
| 回测报告 PDF | 回测曲线、回撤，以及 IS / Embargo / OOS 各段的年化收益、波动、Sharpe、最大回撤 | 本机 `strategy/{策略}/records/{最后交易日}-backtest_IS-起止_OOS-起止.pdf`（没有样本划分时是 `_FULL-起止`），换一种划分重跑会另存一份 |
| 每日回测收益 | 每个交易日一行：`strategy`、`benchmark`（等权基准）、`turnover` | 本机 `records/backtest-returns.csv`，每次覆盖 |
| 仿真盈亏 | 每个交易日一行：`position_pnl`、`trade_pnl`、`commission`、`pnl`、`return`、成本假设、`git_sha`、`data_as_of`、`run_at` | S3 `strategy/{策略}/records/sim-pnl.csv` |
| 仿真持仓 | 每个交易日每个品种一行：收盘时的仿真持仓 | S3 `strategy/{策略}/records/sim-positions.csv` |
| 实盘对照 | 表现评估报告第 4 页、收益归因 | 见 [Post-trade 风控](../risk/post_trade/README.md) |
| dashboard `OXS-Strategy` 第 05 节 Simulation | 账户和每日仿真并排：收益、回撤、收益差的原因、持仓差；用 Mode 下拉框分开 paper 和 live | AWS console → CloudWatch → Dashboards |
| 历史行情 | 公有 gold 的连续合约日线 | 见 [数据ETL](../etl/README.md) |

## 04. Daily Operations

Daily Operations 指上线前、上线后各要做什么，结果怎么看，异常怎么查。

**上线前（每个新策略或改参数后）：**

1. Ops 运行回测，你读回测报告。
2. 只按 IS 段的结果选参数；OOS 段只看，不拿来改参数。
3. 看换手、最大回撤是否和风控上限（`paper.limits`）匹配，不匹配就先收紧上限或改策略。

**上线后每天：**

1. 确认当天的仿真结果已经写进 `sim-pnl.csv`（定时每个交易日 17:15 自动运行；漏掉的日子用 `--session` 补跑）。
2. 和实盘对照：看表现评估报告第 4 页的归因。

**异常怎么查：**

| 现象 | 先查什么 |
| --- | --- |
| 回测打印 `WARNING` | gold 没覆盖回测区间：先更新数据（data_update）再重跑 |
| 每日仿真返回 1 | gold 没有这一天：先更新数据再跑 |
| 每日仿真什么都没写，返回 0 | 策略还没上线（没有已提交的调仓） |
| 回测和每日仿真对不上 | 补跑用的是补跑时的代码和 gold；看 `git_sha`、`data_as_of` |

**权限边界：** 回测只在本机运行，结果不上传 S3；`sim-pnl.csv` 只追加，不能手改历史行。

## 05. Current Status & Roadmap

Current Status & Roadmap 指已经能用的功能、现在的限制和计划。

| 类别 | 内容 |
| --- | --- |
| 已实现 | 回测和回测报告、每日仿真、成本假设、IS / Embargo / OOS；回测只在本机运行 |
| 现有限制 | 每日仿真的定时 2027-01-02 已部署，第一次运行在 2027-01-04，还没有检查过结果；只用日线，不模拟日内调仓时间点；IBKR 连续合约的日线历史很短（strategy_example 的品种从 2022-12 到 2023-12 不等），只适合演示，不能用于真实研究；回测结果不在 S3，paper 账户的报告要对比时手动上传 `backtest-returns.csv` |
| 计划 | 检查前 5 个交易日的每日仿真；回测和 Pre-trade 共用同一套权重调整规则（按上限调整、回撤降仓）；回测报告改用 [策略研究](../research/README.md) 的评价指标；回测和每日仿真按调仓时间点运行（[草案](../../../docs/8_Project_Management/Draft/llx/rebalance_time_points.md)） |
| 待确认 | 每日仿真 17:15 运行、对比晚一个交易日，等 Risk & Trader 确认（AD-71）；日内回测能用多长的 IBKR 日内历史 |

提出改进的方法见 [新员工阅读导航](../../../README.md) 第 4 部分。

## 技术索引

- **C4 代码图**：![C4 仿真交易](../../../docs/3_architecture/System_architecture/C4_Code/C4-simulation.svg)
- **回测命令**：`python -m oxs.simulation backtest strategy_example`。从 `backtest_start`（没有就取最近 `lookback_sessions` 个交易日）回测到最近一个已收盘的交易日；只读公有 gold，不连 IBKR、不下载。
- **每日仿真命令**：`python -m oxs.simulation daily-sim strategy_example`；给某个 deployment 跑时加 `--deployment ID --account 账户名 --mode paper`（或 `live`），有自己的资金或文件夹时再加 `--capital`、`--folder`，AWS 上的定时就是这样启动的；补跑漏掉的一天加 `--session 2026-12-14`。每次只往 `records/` 的 `sim-pnl.csv`、`sim-positions.csv` 追加一个交易日；还没上线时什么都不写，返回 0；gold 没有这一天时返回 1。
- **文件**：`__main__.py`（命令行）、`workflow/workflow_bt.py`、`backtest_returns.py`（BT1–BT2）、`workflow/workflow_ds.py`（DS1–DS2）、`simulation_engine.py`（BT1、DS1）、`simulation_report.py`、`sample_split.py`、`performance_metrics.py`、`report_table.py`（BT2）。
- **策略加载**：读取并校验策略配置用 [oxs.strategy_loader](../strategy_loader/README.md) 的 `loader.py`，和 oxs.live 共用一份。
- **相同的文件**：`performance_metrics.py`、`report_table.py` 和 [oxs.risk.post_trade](../risk/post_trade/README.md) 里的同名文件内容相同。改一份就要改另一份，`tests/3_unit_test/test_copies.py` 会检查。
