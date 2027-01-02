# 部署每日仿真，再删掉和回测收益的对比

2027-01-02 开始写代码，以后只改 [next_update.md](../../../code_next_update/llx/next_update.md)；下面是当时的草案。

- **需求编号**：FR-SIM-004

## 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：图上（I0、D4.1）每个交易日 data_update 成功后自动运行 `daily_sim_{strategy}`；现在 `python -m oxs.simulation daily-sim {name}` 只能手动运行，漏掉的日子用 `--session` 补跑

## 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：`infra/`、`src/oxs/live`、`src/oxs/risk/post_trade`；部署 `oxs-compute`
- **待决定**：触发方式（data_update 成功后触发，还是固定时间，PD-22）和 ECS task definition（registry R8），Ops 提方案，Risk & Trader 定
- **验收标准**：连续 5 个交易日自动有仿真结果；和实盘的对比只用每日仿真

## 代码

- **谁做**：llx
- **状态**：没开始
- **步骤**：
  1. 加 task definition 和 schedule，部署
  2. 每日仿真跑稳以后，删掉 `src/oxs/live/workflow/workflow_pf.py` 读 `backtest-returns.csv`、`live_report.py` 画对比图这两处，和 `src/oxs/live/backtest_returns.py`（Workflow_PF 的 PF7）
  3. 在第 2 步之前，AWS 上的 performance 读不到本机的 `backtest-returns.csv`；需要报告里有实盘和回测的对比时，每次回测后手动上传这个文件

## 部署

- **谁做**：llx
- **状态**：没开始；部署 `oxs-compute`，见代码一段的第 1 步
