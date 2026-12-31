# Risk & Trader：next_update

本文放 Risk & Trader 还没做完的事，做完一件就移进 [history/](history/)。格式和规则见 [5_CICD](../README.md) 第 3 节。

- **负责人**：gsh
- **最后更新**：2026-12-31

## 1. 想法

想法指还没决定做不做的事，一行一条，随时可以加。

现在没有。

## 2. 已确认，等着做

已确认指已经决定要做、还没开始的改动；"待决定"里的问题要在开工前定下来。

### 部署每日仿真，再删掉和回测收益的对比

- **需求编号**：FR-SIM-004

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：图上（I0、D4.1）每个交易日 data_update 成功后自动运行 `daily_sim_{strategy}`；现在 `python -m oxs.simulation daily-sim {name}` 只能手动运行，漏掉的日子用 `--session` 补跑

#### 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：`infra/`、`src/oxs/live`、`src/oxs/risk/post_trade`；部署 `oxs-compute`
- **待决定**：触发方式（data_update 成功后触发，还是固定时间，PD-22）和 ECS task definition（registry R8），Ops 提方案，Risk & Trader 定
- **验收标准**：连续 5 个交易日自动有仿真结果；和实盘的对比只用每日仿真

#### 代码

- **谁做**：Ops
- **状态**：没开始
- **步骤**：
  1. 加 task definition 和 schedule，部署
  2. 每日仿真跑稳以后，删掉 `src/oxs/live/workflow/workflow_pf.py` 读 `backtest-returns.csv`、`live_report.py` 画对比图这两处，和 `src/oxs/live/backtest_returns.py`（Workflow_PF 的 PF7）
  3. 在第 2 步之前，AWS 上的 performance 读不到本机的 `backtest-returns.csv`；需要报告里有实盘和回测的对比时，每次回测后手动上传这个文件

#### 部署

- **谁做**：Ops
- **状态**：没开始；部署 `oxs-compute`，见代码一段的第 1 步

### 确认收益归因的算式（PF8）

- **需求编号**：FR-PERF-002

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：`src/oxs/risk/post_trade/attribution.py` 是按数据字典的定义写的第一版，把实盘和仿真的收益差拆成各个原因，算式还没人确认

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：`src/oxs/risk/post_trade`
- **待决定**：无
- **验收标准**：Risk & Trader 书面确认每一项算式

#### 代码

- **谁做**：Risk & Trader
- **状态**：没开始；第一版算式已写好，等逐条确认
- **步骤**：逐条看 [README](../../../src/oxs/risk/post_trade/README.md) 里各部分的算式，不对就改代码

#### 部署

- **谁做**：Ops
- **状态**：没开始；改了算式才要部署 `oxs-live`

### 账户字段、realizedPNL 和订单事件（期货 PR 5）

- **需求编号**：FR-OPS-006

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：现在没有记下账户的保证金和流动性、券商的已实现盈亏和订单状态变化

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：`src/oxs/live`、`src/oxs/broker_interface`；registry、D2、schema 只加批准采集的字段；总账户和各 additional account 的 IBKR 应计利息一起采集，给 Account Owner 的基金 Scorecard 用
- **待决定**：无
- **验收标准**：账户快照有保证金、流动性、应计利息和 realizedPNL；订单状态变化有记录

#### 代码

- **谁做**：Ops
- **状态**：没开始
- **步骤**：一个 PR，在期货 PR 6 之前做

#### 部署

- **谁做**：Ops
- **状态**：没开始；合并后部署 `oxs-live`

### IBKR Flex 结单对账（期货 PR 6）

- **需求编号**：FR-OPS-007

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：用券商官方结单自动核对 OXS 的账本，现在只有并排的对账表，差额靠人看

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：`src/oxs/live`、`src/oxs/risk/post_trade`、`infra/`；Flex token 放 SSM SecureString `/oxs/ibkr/FLEX_TOKEN`（免费，AD-9），同步 I4、I5
- **待决定**：无
- **验收标准**：差异为 0，或每条差异都有解释

#### 代码

- **谁做**：Ops
- **状态**：没开始
- **步骤**：一个 PR，在期货 PR 5 之后做：下载结单，和订单账本、成交账本、净值账本对账，也核对每月入账的利息

#### 部署

- **谁做**：Ops
- **状态**：没开始；合并后部署，并把 Flex token 放进 SSM

### 订单类型扩展（期货 PR 8）

- **需求编号**：FR-EXEC-005、FR-RISK-002

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：以后的策略要用止损、触价等订单，现在只有市价和限价

#### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：订单 schema 和券商接口（`src/oxs/broker_interface/base.py`，IBKR 实现在 `src/oxs/live/brokers/ibkr.py`）；现有策略的行为不变，保留“撤掉上一轮未成交订单”（RB7.2、PF2）和“旧合约平仓、新合约开仓”的换月规则
- **待决定**：无
- **验收标准**：新订单类型的测试通过；现有策略干跑的订单和改动前相同

#### 代码

- **谁做**：Ops 写代码；Risk & Trader 写新订单类型的检查规则
- **状态**：没开始
- **步骤**：
  1. 加 Stop、Stop Limit、Trailing、MIT、LIT、TIF、改单
  2. Bracket、OCA、Combo 只到接口和测试
  3. Pre-trade 按触发价算金额和保证金

#### 部署

- **谁做**：Ops
- **状态**：没开始；合并后部署 `oxs-live`

### 跨轮保护性订单和 Combo 换月的设计草案（期货 PR 9）

- **需求编号**：FR-EXEC-006

#### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：止损单要跨调仓轮保留，换月想用一笔日历价差完成；这和“每轮先撤掉上一轮挂单”的规则冲突

#### 草案

- **谁做**：Ops 写草案
- **状态**：没开始
- **范围和接口**：只写设计，不改代码；以后作为可配置的新能力
- **待决定**：看完草案后，是否启用由 Risk & Trader 定
- **步骤**：在期货 PR 8 之后写草案
- **验收标准**：草案写明和现有撤单规则怎么共存，Risk & Trader 确认

#### 代码

- **状态**：不需要；只写设计

#### 部署

- **状态**：不需要；只写设计

## 3. 进行中

进行中指已经开始写，或已经部署、还在等检查结果的改动。

现在没有。
