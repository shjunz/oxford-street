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
- **任务锁**：策略的任务先拿 `strategy/{name}/_meta/lock`，拿不到就退出；data_update 没有任务锁，只用公有 gold 的写锁。
- **任务结束**：[task.py](task.py) 在命令出错或被停止时也保存文件、写运行审计、删除锁。
- **每个环节的耗时**：命令用 [timing.py](timing.py) 的 `with timed("⑩ …"):` 包住每个环节，task.py 在 ㉘.5 开始计时，把各环节的开始时间和耗时写进运行审计的 `steps`，并在日志里打印一行 `step timings: …`。在别的环节里面的环节 depth 更大。[docs/strategy/](../../../docs/strategy/README.md) 的运行时间图读的就是它。
- **策略 metric**：`print_metric` 在 S3 上运行时打印一行 `{"oxs_metric": 名字, "strategy": 策略, "value": 值}`，CloudWatch 的 metric filter 按它生成 dashboard `oxs-strategies` 的 metric；本机不打印。名字和含义见 [task.py](task.py) 的 `STRATEGY_METRICS`。
- **只读命令**：`status`、`halt`、`flatten` 不拿锁、不上传，S3 不通时用本机的记录。
