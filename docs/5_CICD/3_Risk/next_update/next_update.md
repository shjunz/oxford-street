# Risk：next_update

本文放 Risk 还没做完的事，做完一件就移进 [history/](history/)。格式和规则见 [5_CICD](../../README.md) 第 3 节。

- **负责人**：gsh
- **最后更新**：2026-12-30

## 1. 想法

想法指还没决定做不做的事，一行一条，随时可以加。

现在没有。

## 2. 已确认，等着做

已确认指已经决定要做、还没开始的改动；"待决定"里的问题要在开工前定下来。

### 部署每日仿真，再删掉和回测收益的对比

- **需求编号**：FR-SIM-004
- **谁做**：Developer
- **为什么改**：图上（I0、D4.1）每个交易日 data_update 成功后自动运行 `daily_sim_{strategy}`；现在 `python -m oxs.simulation daily-sim {name}` 只能手动运行，漏掉的日子用 `--session` 补跑
- **范围和接口**：`infra/`、`src/oxs/live`、`src/oxs/risk/post_trade`；部署 `oxs-compute`
- **待决定**：触发方式（data_update 成功后触发，还是固定时间，PD-22）和 ECS task definition（registry R8），Developer 提方案，Risk 定
- **步骤**：
  1. 加 task definition 和 schedule，部署
  2. 每日仿真跑稳以后，删掉 `src/oxs/live/workflow/workflow_pf.py` 读 `backtest-returns.csv`、`live_report.py` 画对比图这两处，和 `src/oxs/live/backtest_returns.py`（Workflow_PF 的 PF7）
  3. 在第 2 步之前，AWS 上的 performance 读不到本机的 `backtest-returns.csv`；需要报告里有实盘和回测的对比时，每次回测后手动上传这个文件
- **验收标准**：连续 5 个交易日自动有仿真结果；和实盘的对比只用每日仿真
- **大小**：待商定

### 确认收益归因的算式（PF8）

- **需求编号**：FR-PERF-002
- **谁做**：Risk
- **为什么改**：`src/oxs/risk/post_trade/attribution.py` 是按数据字典的定义写的第一版，把实盘和仿真的收益差拆成各个原因，算式还没人确认
- **范围和接口**：`src/oxs/risk/post_trade`
- **待决定**：无
- **步骤**：逐条看 [README](../../../../src/oxs/risk/post_trade/README.md) 里各部分的算式，不对就改代码
- **验收标准**：Risk 书面确认每一项算式
- **大小**：待商定

### 账户字段、realizedPNL 和订单事件（期货 PR 5）

- **需求编号**：FR-OPS-006
- **谁做**：Developer
- **为什么改**：现在没有记下账户的保证金和流动性、券商的已实现盈亏和订单状态变化
- **范围和接口**：`src/oxs/live`、`src/oxs/broker_interface`；registry、D2、schema 只加批准采集的字段；总账户和各 additional account 的 IBKR 应计利息一起采集，给 Account Owner 的基金 Scorecard 用
- **待决定**：无
- **步骤**：一个 PR，在期货 PR 6 之前做
- **验收标准**：账户快照有保证金、流动性、应计利息和 realizedPNL；订单状态变化有记录
- **大小**：待商定

### IBKR Flex 结单对账（期货 PR 6）

- **需求编号**：FR-OPS-007
- **谁做**：Developer
- **为什么改**：用券商官方结单自动核对 OXS 的账本，现在只有并排的对账表，差额靠人看
- **范围和接口**：`src/oxs/live`、`src/oxs/risk/post_trade`、`infra/`；Flex token 放 SSM SecureString `/oxs/ibkr/FLEX_TOKEN`（免费，AD-9），同步 I4、I5
- **待决定**：无
- **步骤**：一个 PR，在期货 PR 5 之后做：下载结单，和订单账本、成交账本、净值账本对账，也核对每月入账的利息
- **验收标准**：差异为 0，或每条差异都有解释
- **大小**：待商定

## 3. 进行中

进行中指已经开始写，或已经部署、还在等检查结果的改动。

现在没有。
