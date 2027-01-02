# Deployed_Schedule 的名字和 workflow 同步

| 项目 | 内容 |
| --- | --- |
| 完成日期 | 2027-01-01 |
| 需求编号 | 无 |
| 上线 | commit 677f234；不用部署 |

## 1. 做了什么

### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：[运行时间图](../../../../4_Deployed_Schedule/README.md)写"调仓 rebalance""经济假设 oxs_hypothesis"，两个 News 文件夹用 AWS 的 schedule 名，和 [9_Workflows](../../../../3_architecture/System_architecture/C2_Container/README.md) 的名字对不上。改完以后，从运行时间图能直接找到对应的 workflow 图

### 草案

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
- **待决定**：无。AWS 上的名字另见草案 [AWS 资源按 workflow 命名](../../../Draft/llx/aws_names_by_workflow.md)
- **验收标准**：图和 README 里的名字都以 RB、PF、MD、FN、HY 开头；README 有一张"workflow → AWS schedule 名"的对照表；两张图的时间和耗时和改名前相同

### 代码

- **谁做**：llx
- **状态**：做完
- **步骤**：
  1. [deployed-strategy.py](../../../../4_Deployed_Schedule/render/deployed-strategy.py)：改 `KINDS`、`DAY_ROWS` 的名字；`AGENTS` 里每条 schedule 加上它的文件夹名，输出改用文件夹名
  2. 用 `git mv` 改两个 News 文件夹的名字，再用 `--from-json` 重画 6 张图
  3. 改文档：Deployed_Schedule 的 README（表、图的链接、对照表）、[I2 的 README](../../../../3_architecture/Infra_architecture/I2_Compute/README.md) 第 2 节、本文件里旧文件夹的路径

### 部署

- **谁做**：llx
- **状态**：不需要；不改 AWS
