# 回测和实盘各留一份的文件（架构评审 7.6）

- **需求编号**：FR-SIM-002、FR-PERF-004

## 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：图上（C3-simulation、C3-risk-post-trade、C3-live）`performance_metrics.py`、`report_table.py` 在仿真交易和 Post-trade 风控里各有一份；`backtest_returns.py` 在仿真交易里写 `backtest-returns.csv`，在实盘交易里读，文件名常量两边各写一次。各留一份是因为实盘交易和仿真交易互不调用；`tests/3_unit_test/test_copies.py` 检查两份 `performance_metrics.py`、`report_table.py` 逐字相同，并检查实盘读回的正是回测写的 `backtest-returns.csv`，所以两边不会悄悄不一致，代价是每次要手动复制改动。已经定了每日仿真部署后删掉 `live/backtest_returns.py`，也定了回测指标改成调用 `src/oxs/research/eval/`。

## 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：决定放在哪里以后，把这两个文件移到一个两边都能 import、又不属于实盘交易和仿真交易的共享库，删掉副本和 `test_copies.py` 的逐字比较；`backtest_returns.py` 在每日仿真部署后删掉（见 Risk & Trader 的 next_update），不另外合并。
- **待决定**：共享文件放在哪里，Ops 定：新建共享库（例如 `src/oxs/reporting/`，C2 多一个 container 和两根 Definition 箭头，策略研究保持“实盘不调用”）；放进策略研究（和 Researcher & PM 的“回测复用研究的评价指标”合并，但 Post-trade 风控会 import 策略研究，要改 C2 上“研究阶段用的函数，实盘不调用”的说法）；或保持现状，`test_copies.py` 已经防止两份不一致，只接受手动复制的成本
- **验收标准**：C2、C3 的箭头和代码一致，测试全部通过

## 代码

- **谁做**：llx
- **状态**：没开始
- **步骤**：动手前先对照代码确认评审的说法

## 部署

- **谁做**：llx
- **状态**：没开始；改到实盘用的文件时部署 `oxs-live`；保持现状就不需要
