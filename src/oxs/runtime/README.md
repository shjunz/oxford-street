# 任务运行与存储（oxs.runtime）

所有 container 共用的库：读写本机或 S3 上的文件，管理写锁，并在每个任务开始时取回文件（TK5）、结束时保存文件和运行审计（TK6）。AWS 资源（S3 bucket）的定义在 [infra/](../../../infra/README.md)，不在这里。

本文按从业务到技术的顺序分为 5 部分，技术索引附在文末：01. Business Overview、02. Business Workflow、03. Available Resources、04. Daily Operations、05. Current Status & Roadmap。

## 01. Business Overview

Business Overview 指这个模块替谁做什么、在整个系统的哪一步。

| 项目 | 内容 |
| --- | --- |
| 业务目标 | 保证每个任务：同一账户同时只有一个在运行；出错或被停止也留下记录；每一步花了多长时间、多少钱都能查 |
| 适用岗位 | Ops（主）、Risk & Trader |
| 职责 | TK5 任务开始：拿锁、从 S3 取回文件；TK6 任务结束：保存文件、写运行审计、删锁；全程记录每个环节的耗时 |
| 不做的事 | 不算权重、不下单、不检查风控；不定义 AWS 资源 |
| 什么时候运行 | 自己不运行，由 `oxs.live`、`oxs.simulation`、`oxs.etl` 的每个命令在开始和结束时调用 |

### 谁负责哪个 component

下表列出本模块 C3 图上每个 component 由哪个岗位负责：负责的岗位可以直接改，别人要改先找它。改了计算规则、输出字段或函数接口，还要联系“改了找谁”里的岗位；只改内部写法不用。由 `make diagrams` 生成。

<!-- component-owners:start（make diagrams 从 workspace.dsl 生成，不要手改） -->
| C3 分组 | 状态 | 负责岗位 | 改了找谁 | component |
| --- | --- | --- | --- | --- |
| 任务开始和结束 | 已实现 | Ops | Researcher & PM、Risk & Trader | `task.py` |
| 文件读写和写锁 | 已实现 | Ops | Researcher & PM、Risk & Trader | `storage.py` |
<!-- component-owners:end -->

## 02. Business Workflow

Business Workflow 指一个任务从开始到结束经过的步骤，以及锁怎么防止重复下单。

**场景和步骤**：本 container 的代码执行 [I2 计算与调度](../../../docs/3_architecture/Infra_architecture/I2_Compute/I2-compute.svg) 的 TK5–TK6；编号和每一步的转移数据见 [workflow_registry.md](../../../docs/2_Core_Entity/Workflow_Entity/workflow_registry.md)。

![C3 任务运行与存储](../../../docs/3_architecture/System_architecture/C3_Component/runtime/C3-runtime.svg)

**接口**：代码文件之间、和别的 container 之间调用哪些函数，见 [API-runtime](../../../docs/3_architecture/System_architecture/C3_Component/runtime/API-runtime.svg)；每个函数的输入、输出和出错见 [接口目录](../../../docs/3_architecture/System_architecture/render/api/interface-catalogue.md)。

```mermaid
flowchart LR
    S[TK5 任务开始] --> L{拿得到锁？}
    L -->|拿不到| X[退出码 1<br>不运行]
    L -->|拿到| D[从 S3 取回文件]
    D --> R[命令本身<br>rebalance、performance、data_update…]
    R -->|成功、出错或被停止| E[TK6 保存文件<br>写运行审计<br>删锁]
    E --> C[打印 task finished<br>退出码 0 / 1 / 2 / 143]
```

### 锁

| 锁 | 谁拿 | 作用 | 自动过期 |
| --- | --- | --- | --- |
| 账户锁 `accounts/{账户}/_meta/lock` | 有 deployment 的任务 | 同一账户同时只有一个任务，不会两个任务同时下单 | 60 分钟 |
| 策略锁 `strategy/{name}/_meta/lock` | 没有 deployment 的策略任务 | 同一策略同时只有一个任务 | 60 分钟 |
| gold 写锁 `gold/_meta/lock` | data_update、策略的 `data.py` | 写公有 gold 时排队 | 30 分钟 |

锁过期是为了 task 被强制杀掉、没来得及删锁时也能恢复。`status`、`halt`、`flatten` 不拿锁，S3 不通时也能用。

### 退出码

| 退出码 | 含义 |
| --- | --- |
| 0 | 成功 |
| 1 | 没完成或被挡住，例如另一个 task 占着锁 |
| 2 | 出错或文件没保存 |
| 143 | 被 ECS 停止或超时 |

## 03. Available Resources

Available Resources 指你能查的记录和工具。

| 资源 | 内容 | 位置 |
| --- | --- | --- |
| 运行审计 | 每次任务一份：命令、退出码、每个环节的开始时间和耗时 `steps` | S3，和策略或 deployment 的记录放在一起 |
| 任务日志 | 标准输出、错误输出，最后一行是 `task finished: {命令} exit_code={退出码}` | CloudWatch Logs `/ecs/oxs-live`、`/ecs/oxs-data-update`，保留 30 天 |
| 策略 metric | `RebalanceFailed`、`DailyPnl`、`CumulativeReturn`、`Drawdown` | dashboard `OXS-Strategy` |
| 耗时和估算成本 | 按 步骤编号归到 component | dashboard `OXS-Infra` |
| 运行时间图 | 每个已部署策略和 News agent 每条定时每天几点触发、每个环节多长时间 | [docs/4_Deployed_Schedule/](../../../docs/4_Deployed_Schedule/README.md) |

## 04. Daily Operations

Daily Operations 指出了问题时怎么用这些记录。

| 现象 | 先查什么 |
| --- | --- |
| 退出码 1，日志说锁被占着 | 是不是另一个任务还在跑；task 被强制杀掉时锁按上表自动过期，急的话人工删 `_meta/lock` |
| 退出码 2 | 日志里的错误；文件已经照样保存、锁已删除，同一个调仓时间点可以重跑，不会重复下单 |
| 退出码 143 | ECS 停止或超时：看 `/aws/events/oxs-task-stopped` 的停止原因 |
| 想知道某一步为什么慢 | 运行审计的 `steps`，或 dashboard `OXS-Infra` 对应 component 的耗时 |

**权限边界：** 不要手改 S3 上的锁和运行审计，除非按上表处理被强制杀掉的任务。

## 05. Current Status & Roadmap

Current Status & Roadmap 指已经能用的功能、现在的限制和计划。

| 类别 | 内容 |
| --- | --- |
| 已实现 | 本机和 S3 读写、防覆盖、账户锁、策略锁、gold 写锁、运行审计、每个环节的耗时、策略 metric、事件日志 |
| 现有限制 | 任务被强制杀掉时，锁要等到过期才能自动恢复 |
| 计划 | 没有 |
| 待确认 | 事故处理步骤：S3 文件丢失或损坏时按版本恢复（I 文档 PD-21） |

提出改进的方法见 [新员工阅读导航](../../../README.md) 第 4 部分。

## 技术索引

### C4 代码图

![C4 任务运行与存储](../../../docs/3_architecture/System_architecture/C4_Code/C4-runtime.svg)

### 运行

没有自己的命令，由 `oxs.live`、`oxs.simulation` 和 `oxs.etl` 的命令行入口调用。进程环境变量 `OXS_S3_BUCKET` 有值就读写这个 S3 bucket，没有就用本机文件。

### 规则

- **路径**：调用方只写本机路径，S3 的 key 由 [storage.py](storage.py) 换算。
- **数据文件夹**：本机数据文件夹 `DATA_DIR`（`<repo>/data`，和 S3 bucket 同一结构）定义在 [storage.py](storage.py)，`oxs.etl.paths` 从这里读；`oxs.runtime` 不 import `oxs.etl`，两个包不互相依赖。
- **防覆盖**：`gold/` 和 `strategy/` 的文件只有在 S3 上还是自己读过的版本时才能覆盖。
- **任务锁**：deployment 的任务先拿账户的锁 `accounts/{账户}/_meta/lock`，同一账户同时只有一个任务；没有 deployment 的策略任务拿 `strategy/{name}/_meta/lock`。拿不到就退出；data_update 没有任务锁，只用公有 gold 的写锁。任务锁的有效期是 `task.LOCK_TTL`（60 分钟），gold 写锁是 `oxs.etl.gold.LOCK_TTL`（30 分钟）。
- **任务结束**：[task.py](task.py) 在命令出错或被停止时也保存文件、写运行审计、删除锁。
- **每个环节的耗时**：命令用 [timing.py](timing.py) 的 `with timed("MD2 …"):` 包住每个环节，task.py 在 TK5 开始计时，把各环节的开始时间和耗时写进运行审计的 `steps`，并在日志里打印一行 `step timings: …`。在别的环节里面的环节 depth 更大。在 S3 上运行时，每个环节还打印一行 JSON `{"oxs_step": 环节, "component": …, "depth": …, "seconds": …, "run_id": …}`，按 步骤编号归到 component（`timing.COMPONENTS`，没有编号的是 N/A），整个任务一行 `{"oxs_run": 命令, "seconds": …, "steps_seconds": …}`，`steps_seconds` 只加最外层的环节，嵌套的不重复算；dashboard `OXS-Infra` 用 Logs Insights 读这些行算耗时和估算成本。[docs/4_Deployed_Schedule/](../../../docs/4_Deployed_Schedule/README.md) 的运行时间图读的就是它。
- **策略 metric**：`print_metric` 在 S3 上运行时打印一行 `{"oxs_metric": 名字, "strategy": 策略, "deployment": deployment, "account": 账户, "value": 值}`，CloudWatch 的 metric filter 按它生成 dashboard `OXS-Strategy` 的 metric，dimension 只有 `Deployment`；本机不打印。名字和含义见 [task.py](task.py) 的 `STRATEGY_METRICS`。
- **事件**：`print_event` 在 S3 上运行时打印一行 `{"oxs_event": 种类, …}`（rebalance、performance、deployment、reconciliation、settlement），缺的值写 null，dashboard 显示为 N/A，不当成 0；run id、账户、deployment 这些高基数的 id 只在日志里，不做 metric dimension。
- **只读命令**：`status`、`halt`、`flatten` 不拿锁、不上传，S3 不通时用本机的记录。
