# oxs.runtime：任务运行与存储

所有 container 共用的库：读写本机或 S3 上的文件，管理写锁，并在每个任务开始时取回文件（㉘.5）、结束时保存文件和运行审计（㉙）。AWS 资源（S3 bucket）的定义在 [infra/](../../../infra/README.md)，不在这里。

## C3 Component

![C3 任务运行与存储](../../../docs/C4_System_architecture/runtime/C3-runtime.svg)

## C4 Code

![C4 任务运行与存储](../../../docs/C4_System_architecture/runtime/C4-runtime.svg)

## 运行

没有自己的命令，由 `oxs.live`、`oxs.simulation` 和 `oxs.etl` 的命令行入口调用。进程环境变量 `OXS_S3_BUCKET` 有值就读写这个 S3 bucket，没有就用本机文件。

## 规则

- **路径**：调用方只写本机路径，S3 的 key 由 [storage.py](storage.py) 换算。
- **防覆盖**：`gold/` 和 `strategy/` 的文件只有在 S3 上还是自己读过的版本时才能覆盖。
- **任务锁**：deployment 的任务先拿账户的锁 `accounts/{账户}/_meta/lock`，同一账户同时只有一个任务；没有 deployment 的策略任务拿 `strategy/{name}/_meta/lock`。拿不到就退出；data_update 没有任务锁，只用公有 gold 的写锁。
- **任务结束**：[task.py](task.py) 在命令出错或被停止时也保存文件、写运行审计、删除锁。
- **每个环节的耗时**：命令用 [timing.py](timing.py) 的 `with timed("⑩ …"):` 包住每个环节，task.py 在 ㉘.5 开始计时，把各环节的开始时间和耗时写进运行审计的 `steps`，并在日志里打印一行 `step timings: …`。在别的环节里面的环节 depth 更大。在 S3 上运行时，每个环节还打印一行 JSON `{"oxs_step": 环节, "component": …, "depth": …, "seconds": …, "run_id": …}`，按 C4 步骤编号归到 component（`timing.COMPONENTS`，没有编号的是 N/A），整个任务一行 `{"oxs_run": 命令, "seconds": …, "steps_seconds": …}`，`steps_seconds` 只加最外层的环节，嵌套的不重复算；dashboard `OXS-Infra` 用 Logs Insights 读这些行算耗时和估算成本。[docs/strategy/](../../../docs/strategy/README.md) 的运行时间图读的就是它。
- **策略 metric**：`print_metric` 在 S3 上运行时打印一行 `{"oxs_metric": 名字, "strategy": 策略, "deployment": deployment, "account": 账户, "value": 值}`，CloudWatch 的 metric filter 按它生成 dashboard `OXS-Strategy` 的 metric，dimension 只有 `Deployment`；本机不打印。名字和含义见 [task.py](task.py) 的 `STRATEGY_METRICS`。
- **事件**：`print_event` 在 S3 上运行时打印一行 `{"oxs_event": 种类, …}`（rebalance、performance、deployment、reconciliation、settlement），缺的值写 null，dashboard 显示为 N/A，不当成 0；run id、账户、deployment 这些高基数的 id 只在日志里，不做 metric dimension。
- **只读命令**：`status`、`halt`、`flatten` 不拿锁、不上传，S3 不通时用本机的记录。
