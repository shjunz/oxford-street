# rebalance 里会先跑 performance（架构评审 7.5）

- **需求编号**：FR-PERF-001

## 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：图上（C3-live）Workflow_RB 的 RB6.1 里，`workflow/workflow_rb.py` 在 `strategy-pnl.csv` 没更新到信号日时，`--submit` 先调用 `workflow/workflow_pf.py` 的 `performance` 再读。问题是performance 出错时 rebalance 也停下，两个任务的失败连在一起。

## 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：rebalance 不再调用 performance，只读已有的 `strategy-pnl.csv`；文件没更新到信号日时怎么处理还没定。
- **待决定**：`strategy-pnl.csv` 没更新到信号日时怎么处理，Risk & Trader 定
- **验收标准**：C2、C3 的箭头和代码一致，测试全部通过

## 代码

- **谁做**：llx
- **状态**：没开始
- **步骤**：动手前先对照代码确认评审的说法

## 部署

- **谁做**：llx
- **状态**：没开始；合并后部署 `oxs-live`
