# 接口架构

本文件讲程序之间怎么调用：谁调用谁，传什么、返回什么，是同步还是异步，出错怎么办。程序怎么分见 [C4 系统架构](../../README.md)，数据的字段见 [D4 数据架构](../../../Data_architecture/README.md)，网络、端口和权限见 [Infra 架构](../../../Infra_architecture/README.md)。

系统没有对外的 HTTP API：人和定时都用命令行启动任务，所以没有 OpenAPI 文档。程序都是 Python，没有 C++ 代码。本文分为 7 部分：

1. 图和接口目录
2. 每个 workflow 的图
3. 每个 container 的图
4. 启动任务的命令
5. 外部接口
6. 内部接口
7. 修改和重新生成

## 1. 图和接口目录

接口图和 C4 图放在同一个文件夹，文件名都以 API 开头（总览除外）。C2 和 C3 两级各回答一个问题，上一级不写下一级的内容：

| 图 | 层级 | 方框 | 绿色接口 | 虚线边界 |
| --- | --- | --- | --- | --- |
| [C2_Container_API](../../C2_Container/C2_Container_API.svg) 总览 | C2：进程之间 | container、AWS 服务、外部系统 | 网络 API 和命令行的名称，例如 TWS API；线上写协议和交互方式 | Oxford Street、AWS、外部系统 |
| API-xx（短横线），在 [C3_Component/](../../C3_Component/) 每个 container 的文件夹 | C3：打开一个 container | 这个 container 的代码文件，和它用到的别的 container | 具体函数，例如 `risk_approve_orders()` | 这个 container 的运行边界：一个 Python 进程 |

另外两种不分层级，用来查细节：

- **API_xx（下划线）**：一个 workflow 的时序图，从触发到结束按时间顺序调用谁、在哪里会停下。带编号的是其中一段，例如 API_RB_5。它在每个 workflow 的文件夹，和 Workflow_xx、C2_xx 放在一起。
- **接口目录**：[interface-catalogue.md](interface-catalogue.md) 写一个接口的输入、输出、协议、出错处理和代码位置。

![接口总览](../../C2_Container/C2_Container_API.svg)

两级图的箭头都是：调用方 → 绿色接口 → 提供方。看图时注意：

- **C2 没有 Python 函数**：策略包、风控、订单生成这些 container 没有自己的进程，装进实盘交易等进程里，没有网络接口。它们的函数在 C3 的 API-xx。
- **C3 从代码生成**：[components.py](components.py) 读代码里的调用，不手画。通过对象的调用（例如 `broker.submit()`）代码里看不出类型，写在脚本的 `OBJECTS` 里。
- **C3 没有画的线**：读写文件、打印日志和文件名规则几乎每个文件都用，只列出函数，不画线。实盘交易和数据ETL 的调用太多，每个提供方合成一个绿框，框里是几个调用方合起来用到的函数。

API_xx 是时序图，从上往下就是时间顺序。图上的记号如下：

| 记号 | 意思 |
| --- | --- |
| 最上面一排方框 | 参与者：一个程序、AWS 服务或外部系统；下面的竖线是它的时间线 |
| 实线箭头 | 调用：起点的程序调用终点的函数，线上写步骤编号和函数名 |
| 虚线箭头 | 返回：终点拿到的结果 |
| `loop` 框 | 里面的步骤重复做，框上写到什么时候停 |
| `alt` 框 | 几种情况只走一种，虚线隔开，每格上面写条件 |
| `break` 框 | 条件成立时做完框里的事就结束，不再往下走 |
| `ref` 框 | 这一段的细节在另一张图，点开就是 |
| 红字 | 出错或停下，数字是 exit code，意思见第 4 节 |

例如查“下单时最多等多久”：

1. [C2_Container_API](../../C2_Container/C2_Container_API.svg)：实盘交易经 TWS API 连 IBKR Gateway，再到 IBKR。
2. [API-live](../../C3_Component/live/API-live.svg)：`workflow_rb.py` 调用订单生成与提交的 `execution_submit()`；[API-execution](../../C3_Component/execution/API-execution.svg) 里，`order_submit.py` 再调用 `Broker.submit()`。
3. [API_RB_5](../../C2_Container/9_Workflows/3_AWS/RB_Rebalance/API_RB_5_orders.svg)：看到每笔订单怎么去重、提交，连接断开时怎么办。
4. [接口目录](interface-catalogue.md)：搜 `Broker.submit`，`IF-BRK-15` 写着等状态最多 5 秒和被拒时抛出什么，最后一列点开代码。

从哪张图开始，看你想知道什么：

- **想知道一件事怎么一步步完成**：看第 2 节的 API_xx。粗体是步骤编号，意思见 [workflow_registry.md](../../../../2_Core_Entity/Workflow_Entity/workflow_registry.md) R4；`ref` 框可以点开细节图。
- **想用或想改一个 container**：看第 3 节的 API-xx，知道谁调用它、它调用谁，再用函数名在接口目录里查输入、输出和出错。
- **只知道函数名或步骤编号**：直接搜接口目录，最后一节“按图查接口”列出它画在哪些图上。

## 2. 每个 workflow 的图

只想知道步骤的先后时看 Workflow_xx；想知道程序之间怎么调用时看 API_xx，再看细节图。

| Workflow | 步骤的先后 | 函数调用 | 细节图 |
| --- | --- | --- | --- |
| RB 调仓 | [Workflow_RB](../../C2_Container/9_Workflows/3_AWS/RB_Rebalance/Workflow_RB.svg) | [API_RB](../../C2_Container/9_Workflows/3_AWS/RB_Rebalance/API_RB.svg) | [时钟](../../C2_Container/9_Workflows/3_AWS/RB_Rebalance/API_RB_1_clock.svg)、[行情数据](../../C2_Container/9_Workflows/3_AWS/RB_Rebalance/API_RB_2_market_data.svg)、[权重](../../C2_Container/9_Workflows/3_AWS/RB_Rebalance/API_RB_3_weights.svg)、[检查](../../C2_Container/9_Workflows/3_AWS/RB_Rebalance/API_RB_4_checks.svg)、[下单](../../C2_Container/9_Workflows/3_AWS/RB_Rebalance/API_RB_5_orders.svg)、[结果](../../C2_Container/9_Workflows/3_AWS/RB_Rebalance/API_RB_6_result.svg)、[全部连在一起](../../C2_Container/9_Workflows/3_AWS/RB_Rebalance/API_RB_0_full.svg) |
| PF 实盘表现评估 | [Workflow_PF](../../C2_Container/9_Workflows/3_AWS/PF_Performance/Workflow_PF.svg) | [API_PF](../../C2_Container/9_Workflows/3_AWS/PF_Performance/API_PF.svg) | [核对和快照](../../C2_Container/9_Workflows/3_AWS/PF_Performance/API_PF_1_snapshot.svg)、[盈亏和报告](../../C2_Container/9_Workflows/3_AWS/PF_Performance/API_PF_2_pnl_report.svg) |
| MD 行情数据更新 | [Workflow_MD](../../C2_Container/9_Workflows/3_AWS/MD_DataUpdate/Workflow_MD.svg) | [API_MD](../../C2_Container/9_Workflows/3_AWS/MD_DataUpdate/API_MD.svg) | [下载](../../C2_Container/9_Workflows/3_AWS/MD_DataUpdate/API_MD_1_download.svg)、[写 gold 和特征](../../C2_Container/9_Workflows/3_AWS/MD_DataUpdate/API_MD_2_gold.svg) |
| FN Fed 新闻下载 | [Workflow_FN](../../C2_Container/9_Workflows/3_AWS/FN_FedNews/Workflow_FN.svg) | [API_FN](../../C2_Container/9_Workflows/3_AWS/FN_FedNews/API_FN.svg) | — |
| HY 经济假设 | [Workflow_HY](../../C2_Container/9_Workflows/3_AWS/HY_Hypothesis/Workflow_HY.svg) | [API_HY](../../C2_Container/9_Workflows/3_AWS/HY_Hypothesis/API_HY.svg) | [过滤和摘要](../../C2_Container/9_Workflows/3_AWS/HY_Hypothesis/API_HY_1_summaries.svg)、[三个 agent](../../C2_Container/9_Workflows/3_AWS/HY_Hypothesis/API_HY_2_agents.svg) |
| DS 每日仿真 | [Workflow_DS](../../C2_Container/9_Workflows/3_AWS/DS_DailySim/Workflow_DS.svg) | [API_DS](../../C2_Container/9_Workflows/3_AWS/DS_DailySim/API_DS.svg) | — |
| BT 回测 | [Workflow_BT](../../C2_Container/9_Workflows/2_Local/BT_Backtest/Workflow_BT.svg) | [API_BT](../../C2_Container/9_Workflows/2_Local/BT_Backtest/API_BT.svg) | — |
| FS 基金报告 | [Workflow_FS](../../C2_Container/9_Workflows/2_Local/FS_FundReport/Workflow_FS.svg) | [API_FS](../../C2_Container/9_Workflows/2_Local/FS_FundReport/API_FS.svg) | — |
| LC 策略生命周期 | [Workflow_LC](../../C2_Container/9_Workflows/1_Manual/LC_Lifecycle/Workflow_LC.svg) | [API_LC](../../C2_Container/9_Workflows/1_Manual/LC_Lifecycle/API_LC.svg) | — |

- **共用的部分**：在 AWS 上运行的任务，开始和结束都一样：加锁、取回文件、保存、放锁、告警。这一段只画在 [API_TK](../../C2_Container/9_Workflows/3_AWS/API_TK.svg)。
- **RB 怎么拆**：API_RB_1 到 API_RB_6 从 API_RB_0 的同一份源文件取出，改一处，两边都变。
- **没有细节图的 5 个**：FN、DS、BT、FS 的调用在 API_xx 里已经全部画出，LC 大部分是人工步骤。

## 3. 每个 container 的图

container 的名字和 C3 相同。一个 container 的代码文件和数据流看 C3-xx，文件之间调用哪些函数看 API-xx：

| container | 代码文件 | 接口 |
| --- | --- | --- |
| 实盘交易 | [C3-live](../../C3_Component/live/C3-live.svg) | [API-live](../../C3_Component/live/API-live.svg) |
| 仿真交易 | [C3-simulation](../../C3_Component/simulation/C3-simulation.svg) | [API-simulation](../../C3_Component/simulation/API-simulation.svg) |
| 基金 | [C3-fund](../../C3_Component/fund/C3-fund.svg) | [API-fund](../../C3_Component/fund/API-fund.svg) |
| 策略包 | [C3-strategy](../../C3_Component/strategy/C3-strategy.svg) | [API-strategy](../../C3_Component/strategy/API-strategy.svg) |
| 策略加载 | [C3-strategy-loader](../../C3_Component/strategy-loader/C3-strategy-loader.svg) | [API-strategy-loader](../../C3_Component/strategy-loader/API-strategy-loader.svg) |
| Pre-trade 风控 | [C3-risk-pre-trade](../../C3_Component/risk-pre-trade/C3-risk-pre-trade.svg) | [API-risk-pre-trade](../../C3_Component/risk-pre-trade/API-risk-pre-trade.svg) |
| Post-trade 风控 | [C3-risk-post-trade](../../C3_Component/risk-post-trade/C3-risk-post-trade.svg) | [API-risk-post-trade](../../C3_Component/risk-post-trade/API-risk-post-trade.svg) |
| 订单生成与提交 | [C3-execution](../../C3_Component/execution/C3-execution.svg) | [API-execution](../../C3_Component/execution/API-execution.svg) |
| 券商接口定义 | [C3-broker-interface](../../C3_Component/broker-interface/C3-broker-interface.svg) | [API-broker-interface](../../C3_Component/broker-interface/API-broker-interface.svg) |
| 数据ETL | [C3-etl](../../C3_Component/etl/C3-etl.svg) | [API-etl](../../C3_Component/etl/API-etl.svg) |
| 经济假设 | [C3-agent_hypothesis](../../C3_Component/agent_hypothesis/C3-agent_hypothesis.svg) | [API-agent_hypothesis](../../C3_Component/agent_hypothesis/API-agent_hypothesis.svg) |
| 任务运行与存储 | [C3-runtime](../../C3_Component/runtime/C3-runtime.svg) | [API-runtime](../../C3_Component/runtime/API-runtime.svg) |
| 策略研究 | [C3-research](../../C3_Component/research/C3-research.svg) | 没有：还没有别的 container 调用它，文件之间也不互相调用 |

## 4. 启动任务的命令

启动任务的命令指定时或人用来启动一个 workflow 的命令行。它是异步的：EventBridge Scheduler 发出 `RunTask` 就结束，不等任务做完，结果看 exit code、S3 上的文件和日志。

| Workflow | 命令（前面都是 `python -m`） | 谁启动 |
| --- | --- | --- |
| RB | `oxs.live rebalance {策略} --deployment {id} --submit` | 定时；不加 `--submit` 是干跑 |
| PF | `oxs.live performance {策略} --deployment {id}` | 定时 |
| MD | `oxs.etl.workflow.workflow_md` | 定时 |
| FN | `oxs.etl.workflow.workflow_fn` | 定时 |
| HY | `oxs.agent_hypothesis run`；评审用 `list`、`review` | `run` 定时，其他人工 |
| DS | `oxs.simulation daily-sim {策略} --deployment {id} --account … --mode … --folder …` | 定时 |
| BT | `oxs.simulation backtest {策略}` | 人工，在本机 |
| FS | `oxs.fund flow`、`scorecard`、`statement` | 人工，在本机 |

在 AWS 上运行的任务都经过 `src/oxs/runtime/task.py` 的 `run_task()`，exit code 的意思相同：

| exit code | 意思 |
| --- | --- |
| 0 | 做完，或者这次没有事要做 |
| 1 | 没做成：检查不通过、有订单被拒，或锁被别的任务占着 |
| 2 | 程序出错，或结果没有保存成功 |
| 130、143 | 被中断，或被停止。RB、PF、DS 运行超过 50 分钟也会被停止；其他任务没有这个限制 |

不是 0 时发告警邮件。已经启动的任务失败后不会自动重跑，等下一次定时。

## 5. 外部接口

外部接口指进程外的系统，都经网络调用。“连接”一列的字母是 [I1 网络](../../../Infra_architecture/I1_Network/README.md) 的连线标号，协议和端口在那里。

| 系统 | 谁调用，代码在哪 | 请求 → 返回 | 同步还是异步 | 最多等多久 | 出错怎么办 | 步骤 | 连接 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| IBKR：账户和交易 | 实盘交易，`src/oxs/live/brokers/ibkr.py` | 时间、账户、持仓、行情、试算保证金、下单、撤单 → 账户快照、订单状态、成交 | 代码等到返回才继续；成交是异步的，下一轮或收盘后再查 | 连接 15 秒；行情 15 秒；下单后等状态 5 秒；其他请求我们的代码没有设超时 | 连不上或账户不对：任务停下。行情等不到：改用日线。下单时连接断开：先查 IBKR 收到没有，没有才重发 | RB2、RB7、RB8、RB14、PF1–PF4 | Ⓖ Ⓔ |
| IBKR：历史数据 | 数据ETL，`src/oxs/etl/extraction/market/ibkr/extract_ibkr.py` | 合约、起止日期 → 合约信息、K 线 | 同步 | K 线每个请求 60 秒；合约信息没有设超时 | 不认识的合约：`ValueError` | RB3.3、MD2 | Ⓖ Ⓔ |
| S3 | 任务运行与存储，`src/oxs/runtime/storage.py`；其他 container 都经过它 | 文件的读、写、列出 → 内容和 ETag | 同步；下载用 16 个线程 | 用 boto3 的默认值 | boto3 最多试 5 次，仍失败抛出 `StorageError`；文件被别人改过抛出 `StorageConflict`，不覆盖 | TK5、TK6 和每次写文件 | Ⓗ |
| Fed RSS 和新闻正文 | 数据ETL，`src/oxs/etl/extraction/news/extract_news.py` | 网址 → RSS、网页 | 同步，两次请求之间停 0.5 秒 | 每个请求 30 秒 | RSS 读不到：任务停下，2；一篇新闻读不到：只跳过这一篇 | FN1 | Ⓣ |
| Bedrock（Converse API） | 经济假设，写摘要用 `src/oxs/agent_hypothesis/common/llm.py`，三个 agent 用 `common/chat_agent.py` | prompt 和工具定义 → 按工具格式写的回答、token 数 | 同步 | 等回答 120 秒 | boto3 最多试 5 次，模型出错再重试 2 次；拒答或格式不对抛出 `LlmError`；到了当天的费用上限就停 | HY | Ⓢ |
| X-Ray | 经济假设，由 OpenTelemetry 自动发送 | 每次运行的 trace → 无 | 异步 | — | 不影响任务的结果 | HY | Ⓤ |
| CloudWatch Logs | 所有任务，`src/oxs/runtime/task.py` 打印 JSON 日志行 | 标准输出 → 无；dashboard 和告警从日志里查 | 异步 | — | 不影响任务的结果 | 所有步骤 | Ⓘ |
| EventBridge Scheduler、ECS | AWS 按定时调用，配置在 `infra/compute_stack.py` | task definition 和命令 → 新的 task | 异步 | 10 分钟内重试 | `RunTask` 没发成功时最多重试 10 次；task 启动以后不再重试 | TK1 | Ⓐ |
| SSM Parameter Store | Fargate 在 container 启动前读，我们的代码不调用 | 参数名 → 环境变量 | 同步 | — | 读不到：task 启动失败，发告警邮件 | TK2、TK3 | Ⓒ Ⓓ |

## 6. 内部接口

内部接口指 container 之间的调用。它们都是同一个进程里的 Python 函数，是同步的，出错时抛出异常；container 之间没有消息队列，也没有网络请求。

两份清单都从代码生成：

- **[interface-catalogue.md](interface-catalogue.md)**：图上两个程序之间的接口，写明步骤、输入、输出和出错处理。想知道一个接口怎么用时看它。
- **[internal-functions.md](internal-functions.md)**：被别的 container 导入的全部函数和类，写明签名和谁在用。改一个函数之前看它。

两个对象接口要注意：

- **券商接口 `Broker`**：实盘交易、风控和订单提交只认这个接口。换券商时写一个新的实现，不改调用方。
- **策略包接口**：每个策略都要写 `fetch` 和 `compute`。

两个任务之间不互相调用，只通过 S3 上的文件传数据，例如 DS 写 `sim-pnl.csv`，第二天的 PF 读它。文件清单见 [data-location.csv](../../../../2_Core_Entity/Data_Entity/data-location.csv)。唯一的例外在同一个进程里：rebalance 发现实盘盈亏没更新到信号日时，先调用一次 `performance()`（RB6.1）。

## 7. 修改和重新生成

| 什么变了 | 改哪里 |
| --- | --- |
| 函数的参数、返回值、docstring，文件之间的调用 | 不用手改，重新生成；API-xx 也从代码画 |
| 新的对象接口（通过变量调用方法），或启动 container 的命令 | `components.py` 的 `OBJECTS`、`STARTS` |
| 调用的顺序、返回或出错的处理 | [diagrams/](diagrams/) 里和图同名的 `.puml`：这个 workflow 的 `API_xx`；RB 的细节只改 `API_RB_0_full.puml` |
| 新增、改名、删除图上的接口，或出错处理变了 | `interfaces.csv`；编号不改，也不重复使用 |
| 新的 container 或外部系统 | `diagrams/C2_Container_API.puml`；`style.iuml` 加参与者；`interfaces.py` 的 `ALIASES` |
| 命令、exit code、外部接口的超时和重试 | 本文件第 4、5 节 |

图之间的链接只写图名，例如 `[[API_RB.svg API_RB]]`；生成时按 [place.py](../../render/place.py) 放进对应的文件夹，并改成正确的路径。

改完运行 `make api-diagrams`。它先检查下面几项，有一项不对就停下，不生成：

- 步骤编号都在 `workflow_registry.md` 里。
- 时序图上每个函数都在接口目录里，也在被调用方的代码里。
- 箭头起点的程序真的调用了这个函数。
- 图之间的链接都存在。

脚本检查不了调用的先后、`alt` 和 `loop` 的条件，以及超时的秒数，改 workflow 的代码时要自己核对。

`.svg`（包括 API-xx）、`interface-catalogue.md` 和 `internal-functions.md` 是生成的，不手改。
