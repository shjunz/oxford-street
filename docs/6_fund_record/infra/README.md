# 系统仪表盘和部署

本文讲 OXS 在 AWS 上部署了什么、每天几点运行、出问题去哪里看。本文分为 4 部分：

1. 系统仪表盘
2. 部署了什么
3. 每天几点运行
4. 去哪里看状态

## 1. 系统仪表盘

系统仪表盘指 CloudWatch 上的 `OXS-Infra`，显示任务结果、费用、告警和错误，默认看最近 7 天。样例是 [OXS-Infra.pdf](OXS-Infra.pdf)，每一节后面有一页"怎么看"，写这一节回答什么问题、异常时做什么。

下图说明它看什么，以及顶部 5 个下拉框各自包含哪些表：想知道一个选项包含什么，就从它那一列往下看。

![OXS-Infra 的 filter](OXS-Infra-filters.svg)

- **先看哪里**：第 01 节任务结果、第 02 节费用、第 13 节告警和错误。
- **样例的数字**：2026-12-30 从 prod 读取，存在 [OXS-Infra.json](OXS-Infra.json)，去掉了账号和邮箱；标"示例数字"的部分当时还没有数据。
- **怎么更新**：样例在登录 AWS 后运行 `make dashboard-examples`；上面的图运行 `make dashboard-filters`，不用登录。

看策略表现的 dashboard `OXS-Strategy` 在各策略的文件夹里，例如 [S01 期货动量](../fund/fund_example/S01_futures_momentum/README.md)。

## 2. 部署了什么

AWS 资源分成 5 个 stack，都在 eu-west-2（London）：

| Stack | 管什么 |
| --- | --- |
| `oxs-network` | 网络 |
| `oxs-storage` | S3 bucket 和 image 仓库 |
| `oxs-identity` | 权限 |
| `oxs-compute` | 任务和定时 |
| `oxs-ops` | 告警、dashboard、预算和自动停用 |

现在运行的策略登记在 [deployments.yaml](../../../strategy/deployments.yaml)。怎么部署、怎么退回上一版见 [infra 的 README](../../../infra/README.md)，设计见 [I 基础设施架构](../../3_architecture/Infra_architecture/README.md)。

## 3. 每天几点运行

下表是周一至周五的安排，时间是英国时间；夏令时切换的几周会提前 1 小时。

| 时间 | 做什么 | 任务 |
| --- | --- | --- |
| 14:15–23:35 | 连接 IBKR | `ib-gateway` |
| 14:30–21:00 | 每 30 分钟调仓一次 | `oxs-live` |
| 22:15 | 收盘后表现评估 | `oxs-live` |
| 22:45 | 更新行情和 Fed 新闻 | `oxs-data-update` |
| 23:15 | 读新闻，提出经济假设 | `oxs-research` |

每个环节要多长时间，见[已部署的定时运行](../../4_Deployed_Schedule/README.md)里的图。

## 4. 去哪里看状态

| 想知道什么 | 去哪里看 |
| --- | --- |
| 任务有没有失败 | 告警邮件；CloudWatch dashboard `OXS-Infra` 第 01 节 |
| 为什么失败 | CloudWatch 日志 `/ecs/oxs-live`、`/ecs/oxs-data-update`、`/ecs/oxs-research`、`/ecs/ib-gateway`，保留 30 天 |
| 一次运行写了哪些文件、每步多久 | S3 `strategy/{策略}/_meta/audit/`、`providers/{供应商}/_meta/audit/`、`research/_meta/audit/` |
| 这个月花了多少钱 | `OXS-Infra` 第 02 节 |

**费用到线会自动停**：每月费用（不含 Bedrock）到 10 美元，全部定时停用，ib-gateway 关闭；Bedrock 到 3 美元，只停 `oxs-research`。停用后要手动恢复。
