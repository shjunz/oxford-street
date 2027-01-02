# C2 Container

本文件讲 Oxford Street 有哪些 container、它们之间传什么数据，以及 9 个 workflow 运行时怎么用到它们。每个 container 里面有哪些代码文件见 [C3_Component/](../C3_Component/)，在 AWS 上怎么运行见[基础设施架构](../../Infra_architecture/README.md)。本文分为 4 部分：

1. 全部 container 的关系
2. 9 个 workflow 的任务和先后顺序
3. 每个 workflow 的规则
4. 修改和重新生成

同一批 container 有三种看法：

- **传什么数据**：看第 1 部分的 C2_Container_Dataflow。
- **谁调用谁**：看第 1 部分的 C2_Container_API。
- **一件事从头到尾经过哪些 container**：看第 2 部分里那个 workflow 的图。

## 1. 全部 container 的关系

container 指 `src/oxs/` 里的一个 Python 包、`strategy/` 里的策略包，或者一处存储，不是 Docker container。下图画出全部 container，以及它们和人、外部系统之间的全部数据流：

![C2 Container](C2_Container_Dataflow.svg)

- **两块**：Oxford Street 框里的 "/src/oxs" 是代码 container；"AWS S3 · Oxford Street 云数据" 是存储，放共享数据（原始数据 bronze 和所有策略共用的公有 gold）和运行记录。
- **箭头**：一根箭头是两个元素之间的数据流或调用，不分先后。起点是数据源，终点是处理这一步的代码所在的 container；写进存储或提交给外部系统时，代码在起点。例如账户快照从 IBKR TWS 来，代码在实盘交易（券商接口，唯一连接 IBKR 的地方），再交给 Pre-trade 风控。API 箭头：GET 从 API 指向读取方，POST 从发送方指向 API。
- **编号**：箭头上的 1、2、3… 只在本图内有效，和 RB5 这类步骤编号无关。图右边的编号表每个编号一行：从哪里到哪里、传的是什么、协议，讨论时可以说"C2 的 12 号箭头"。
- **编号的顺序**：按 workflow 分组，先 LC，再 RB、PF、FN、HY、BT。一根箭头属于几个 workflow 时排在第一个下面，"任务流程"列写出全部；不属于任何 workflow 的箭头（任务开始和结束、取到本机的副本、Python import）排在最后的"其他"。

[C2_Container_API](C2_Container_API.svg) 画同一批 container 的接口：谁提供、谁使用，是什么类型、走什么协议、怎么交互。怎么读见[接口架构](../render/api/README.md)。

## 2. 9 个 workflow 的任务和先后顺序

workflow 指一件事从开始到结束的全部步骤，例如一次调仓。下图写出每个 workflow 做什么、谁启动它、通常哪个在前：

![9 个 workflow 做什么、先后顺序](9_Workflows/Workflow_overview.svg)

最先做的是 LC：策略上线以后，RB 和 PF 才有定时。上线以后的每个交易日，通常依次是 RB、PF，然后 MD 和 FN 同时启动，最后是 HY。定时的 workflow 不互相启动，只有 DS 要等 MD 成功。

9 个 workflow 按在哪里运行分成三个文件夹：

- **[1_Manual/](9_Workflows/1_Manual/)**：人工流程，没有自己的命令。LC 中间会用到 BT 的命令。
- **[2_Local/](9_Workflows/2_Local/)**：由人在自己的电脑上输入命令，结果写在本机，AWS 的 dashboard 上看不到。
- **[3_AWS/](9_Workflows/3_AWS/)**：在 AWS 上自动运行。DS 2027-01-02 已部署，第一次运行在 2027-01-04。

每个 workflow 有一个文件夹，放三种图：

- **Workflow_xx**：步骤的先后顺序，图上是代码文件（LC 是人工流程，按 container 画）。一步画成几根箭头时，每根箭头是一个子步骤，例如 LC6 分成 LC6.1、LC6.2。右边的表每步一行：编号、转移数据、作用、代码、数据。
- **C2_xx**：从 C2_Container_Dataflow 里只留下这个 workflow 用到的 container 和箭头，用来看它们之间怎么交互。箭头上写的是 Workflow_xx 里同样的步骤编号，一根箭头上有几步就写几个。同一个 container 里面的步骤（例如 BT1.2、BT1.6）只在 Workflow_xx 里看得到。深灰点线是调用，不是数据流，不带编号。
- **API_xx**：程序之间怎么调用的时序图，写函数名、返回和出错处理。RB、PF、MD、HY 还有带编号的图，例如 API_RB_5，画其中一段的细节。每个 AWS 任务共用的开始和结束画在 [API_TK](9_Workflows/3_AWS/API_TK.svg)。

建议先看 C2_xx 知道有哪些 container 参加，再看 Workflow_xx 的先后顺序，最后看 API_xx 的函数调用。按下表的顺序读：

| 分组 | workflow | 做什么 | 触发 | 先后顺序 | container 之间的交互 | 函数调用 |
| --- | --- | --- | --- | --- | --- | --- |
| 人工 | LC | 策略生命周期：研究、移植、回测、上线 / 下线（LC1–LC7） | 人工 | [Workflow_LC](9_Workflows/1_Manual/LC_Lifecycle/Workflow_LC.svg) | [C2_LC](9_Workflows/1_Manual/LC_Lifecycle/C2_LC.svg) | [API_LC](9_Workflows/1_Manual/LC_Lifecycle/API_LC.svg) |
| 本机 | BT | backtest 历史数据回测（BT1–BT2） | Ops 在本机手动，`python -m oxs.simulation backtest {name}` | [Workflow_BT](9_Workflows/2_Local/BT_Backtest/Workflow_BT.svg) | [C2_BT](9_Workflows/2_Local/BT_Backtest/C2_BT.svg) | [API_BT](9_Workflows/2_Local/BT_Backtest/API_BT.svg) |
| 本机 | FS | 基金 Scorecard 和投资人对账单（FS1–FS5） | 人工在本机，`python -m oxs.fund flow / scorecard / statement {fund}` | [Workflow_FS](9_Workflows/2_Local/FS_FundReport/Workflow_FS.svg) | [C2_FS](9_Workflows/2_Local/FS_FundReport/C2_FS.svg) | [API_FS](9_Workflows/2_Local/FS_FundReport/API_FS.svg) |
| AWS | RB | rebalance 实盘调仓（RB1–RB15） | EventBridge 按调仓频率定时，`python -m oxs.live rebalance {name}` | [Workflow_RB](9_Workflows/3_AWS/RB_Rebalance/Workflow_RB.svg) | [C2_RB](9_Workflows/3_AWS/RB_Rebalance/C2_RB.svg) | [API_RB](9_Workflows/3_AWS/RB_Rebalance/API_RB.svg) |
| AWS | PF | performance 实盘表现评估（PF1–PF9） | 每个交易日 16:15（芝加哥时间），`python -m oxs.live performance {name}` | [Workflow_PF](9_Workflows/3_AWS/PF_Performance/Workflow_PF.svg) | [C2_PF](9_Workflows/3_AWS/PF_Performance/C2_PF.svg) | [API_PF](9_Workflows/3_AWS/PF_Performance/API_PF.svg) |
| AWS | MD | data_update 行情数据更新（MD1–MD7） | `oxs-data-update` 每个交易日 16:45（芝加哥时间），每个数据供应商一个任务 | [Workflow_MD](9_Workflows/3_AWS/MD_DataUpdate/Workflow_MD.svg) | [C2_MD](9_Workflows/3_AWS/MD_DataUpdate/C2_MD.svg) | [API_MD](9_Workflows/3_AWS/MD_DataUpdate/API_MD.svg) |
| AWS | FN | data_update_fed Fed 新闻下载（FN1–FN2） | 每个交易日 16:45（芝加哥时间），不连 ib-gateway | [Workflow_FN](9_Workflows/3_AWS/FN_FedNews/Workflow_FN.svg) | [C2_FN](9_Workflows/3_AWS/FN_FedNews/C2_FN.svg) | [API_FN](9_Workflows/3_AWS/FN_FedNews/API_FN.svg) |
| AWS | HY | research_hypothesis 经济假设和人工评审（HY1–HY5） | `oxs-research` 每个交易日 17:15（芝加哥时间），在新闻下载之后；review 手动 | [Workflow_HY](9_Workflows/3_AWS/HY_Hypothesis/Workflow_HY.svg) | [C2_HY](9_Workflows/3_AWS/HY_Hypothesis/C2_HY.svg) | [API_HY](9_Workflows/3_AWS/HY_Hypothesis/API_HY.svg) |
| AWS | DS | daily_sim 每日仿真（DS1–DS2） | 每个交易日 17:15（芝加哥时间），在 data_update 之后，每个 deployment 一个任务（2027-01-02 已部署） | [Workflow_DS](9_Workflows/3_AWS/DS_DailySim/Workflow_DS.svg) | [C2_DS](9_Workflows/3_AWS/DS_DailySim/C2_DS.svg) | [API_DS](9_Workflows/3_AWS/DS_DailySim/API_DS.svg) |

步骤编号由 workflow 的缩写和序号组成，全系统共用一套，登记在 [workflow_registry.md](../../../2_Core_Entity/Workflow_Entity/workflow_registry.md) R4；带小数点的是子步骤，例如 RB7.1–RB7.3 是 RB7 的三步。

## 3. 每个 workflow 的规则

每张图的表格写了每一步做什么，这里只写表里没有的规则：

- **rebalance**：不是调仓日就在 RB2 结束。RB6 填了 drawdown 时先按 `strategy-pnl.csv` 的实盘回撤缩小权重；这个文件没更新到信号日时，`--submit` 的 rebalance 先跑一次 performance（PF1–PF9）再读，performance 失败或仍没更新到就不下单；dry run 不跑 performance，直接不下单。RB3 是 MD1–MD6 的子集，只补本策略缺的数据。
- **performance**：不跑回测和仿真；当天的仿真一般还没算，当天的收益归因在下一个交易日补上。RB7 和 PF1–PF3 由 Pre-trade 风控的"上一轮订单核对"执行，两个请求共用，互不等待。
- **data_update**：MD6 写公有 gold 前先加写锁，所有策略读同一份；第一次运行即全量，`--rebuild` 手动全量重建。
- **data_update_fed**：当天的正文到 1 MB 就停止；全文 bronze 15 天后删掉，新闻目录长期保存。
- **research_hypothesis**：当天的 token 到上限时不再调用，任务标出触顶后正常结束；当月 Bedrock 的用量超过 $2 时发邮件通知，到 $3 时由 `oxs-research-budget` 停用 schedule（[基础设施架构](../../Infra_architecture/README.md) AD-65）。
- **daily_sim**：从策略上线日起运行，paper 和真实账户都跑，不连 IBKR。每个 deployment 各跑一次，用它自己的资金和 `records/`，paper 和 live 不混在一起；命令里写明 deployment，仿真交易不读实盘交易的登记表（[基础设施架构](../../Infra_architecture/README.md) AD-71）。
- **backtest**：只用历史数据，不需要 paper 或真实账户；实盘交易和仿真交易互不调用。回测报告 PDF、每日回测收益写入本机的运行记录，不上传 S3。策略上线（LC7，先 paper 账户，再真实账户）前必须看过回测报告（LC6）。
- **基金报告**：只读策略已有的盈亏，不连 IBKR、不下单，不在 AWS 上定时运行。每次从第一笔入金重算，所以过去任何一天的报告都能重新生成；发出去的报告（`--issue`）另存一份，不覆盖。

rebalance 和 performance 都按 deployment 运行：deployment 是一个策略在一个账户上的一段运行，登记在 `strategy/deployments.yaml`，一个账户同一时间只有一个 deployment，schedule 的命令带 `--deployment {id}`。"本策略"指这个 deployment：TK5 取回、TK6 保存的是 deployment 文件夹 `strategy/{name}/deployments/{id}/` 的 `records/`（这个文件出现之前的 deployment 用策略文件夹），任务锁是账户的锁；RB7、PF1–PF3 只看、只撤订单号前缀是这个 deployment id 的订单，撤单和 RB14 提交订单前都先核对账户 fence `accounts/{账户}/_meta/deployment.json`，fence 写的是别的 deployment 时不撤单、不下单。切换账户上的策略、每次运行写的日志行和两个 dashboard（`OXS-Infra`、`OXS-Strategy`）见 [oxs.live](../../../../src/oxs/live/README.md#deployment策略在哪个账户上运行) 和[基础设施架构](../../Infra_architecture/README.md) AD-59、AD-60。

## 4. 修改和重新生成

本文件夹的 `.svg` 都从源文件生成，不手改。先改来源，再运行 `make diagrams`：

| 改什么 | 来源 |
| --- | --- |
| container、箭头 | [workspace.dsl](../render/workspace.dsl) |
| 步骤的编号和文字 | [workflow_registry.md](../../../2_Core_Entity/Workflow_Entity/workflow_registry.md) R4 |
| Workflow_overview | [workflow-overview.puml](../render/workflow-overview.puml)；触发和时间以 `workflow_registry.md` R5 为准 |

C2_xx 没有自己的源文件，由 `make diagrams` 从 C2_Container_Dataflow 里截出来。API 图的源文件在 [render/api/diagrams/](../render/api/diagrams/)，由 `make api-diagrams` 生成。
