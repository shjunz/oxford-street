# 策略运行时间

本文说明 `docs/architecture/Infra_architecture/Strategy_runtime/` 里每个策略的运行时间图：每天几点触发几次，每次运行的每个环节多长时间。本文按图的来源和读法分为 3 部分：

1. 哪些策略有图
2. 图从哪里来
3. 图怎么读

## 1. 哪些策略有图

有图的策略指在 AWS 上真正部署了的策略：schedule group `oxs-live-sg` 里，这个策略的 rebalance 或 performance schedule 至少有一条是 ENABLED。每个这样的策略一个文件夹 `docs/architecture/Infra_architecture/Strategy_runtime/{策略名}/`，里面有两个文件：

| 文件 | 内容 |
| --- | --- |
| `run-timeline.json` | 从 AWS 读到的 schedule、task 规格和各环节耗时的汇总，不含账户 ID 和 ARN（AD-42） |
| `run-timeline.svg` | 由 `run-timeline.json` 画出的图，不手改 |

策略下线后，`make strategy-diagrams` 不再更新它的文件夹，只打印一行 WARNING，由人决定删不删。

## 2. 图从哪里来

图的来源指生成图时读的 AWS 资源，都按 `infra/cdk.json` 里这个环境的 region 和 bucket 读：

- **触发时间**：EventBridge Scheduler 的每条 schedule（`get-schedule`）：cron 表达式、时区、启动哪个命令和哪个版本的 task definition，以及 ib-gateway 的启停窗口（AD-55）。
- **task 规格**：ECS task definition 的 CPU、内存和架构（`describe-task-definition`）。
- **耗时**：S3 上最近 `DAYS` 天（默认 10 天）每次运行写的运行审计 `strategy/{策略名}/_meta/audit/*.json`，和数据更新的 `providers/{供应商}/_meta/audit/*.json`。从 schedule 触发到程序开始的时间按审计的 `started_at` 减去触发时间算；程序里每个环节的耗时取审计的 `steps`（`oxs.runtime.timing`）。没有 `steps` 的旧运行只画总时长。不是 schedule 触发的运行（干跑、手动重跑）不计入。

生成图要先登录 AWS（aws CLI），再运行：

```bash
make strategy-diagrams                  # prod，最近 10 天
make strategy-diagrams ENV=dev DAYS=5
uv run --no-project python docs/architecture/Infra_architecture/Strategy_runtime/render/run-timeline.py . --from-json   # 只按 .json 重画
```

## 3. 图怎么读

图从上到下分为触发时间和每类任务的耗时两块：

- **每天几点触发**：横轴是 schedule 的时区（CME 策略为芝加哥时间）。灰色长条是 ib-gateway 的运行窗口，每个蓝色块是一次触发，宽度是触发到结束的中位耗时。右边写每天触发几次、第一次到最后一次的时间和最短相隔几分钟。调仓间隔最短 5 分钟（AD-57）。
- **每类任务的耗时**：rebalance 调仓、rebalance 空跑（不是调仓时间点或调仓日）、performance、data_update 各一张瀑布图。横轴是从 EventBridge 触发起算的秒数。灰色是等待 Fargate 启动 task，蓝色是程序里的环节，深色是中位耗时，浅色是最长的一次。细条是在上一个粗条的环节里面运行的环节，例如 MD1–MD3 增量下载在 RB3–RB4 取数里面。最后一行是触发到结束的总时间。
