# C4 系统架构

C4 的图按级别分文件夹：C1 在本文件夹；[C2_Container/](C2_Container/) 放完整的 C2，每个任务一个文件夹（例如 `BT_Backtest/`），里面是它的任务流程图 Workflow_BT 和只画这个任务的 C2_BT；[C3_Component/](C3_Component/) 放全部 C3，[C4_Code/](C4_Code/) 放全部 C4。画图的源文件 [workspace.dsl](render/workspace.dsl) 在 [render/](render/)，和画图脚本放在一起；步骤全表 [workflow_registry.md](../../2_Core_Entity/Workflow_Entity/workflow_registry.md) 在 [Core_Entity/](../../2_Core_Entity/README.md)。TK 步骤画在 Infra_architecture/I2_Compute/ 的 I2 图上。

## C1 System Context

![C1 System Context](C1-context.svg)

本系统每个交易日从 Federal Reserve Board 下载新闻稿、FOMC 声明和讲话，经 Amazon Bedrock 调用 Amazon Nova Micro 过滤新闻、写摘要、提出经济假设，交给 Researcher 挑选；Researcher 用 review 命令写回每条假设的状态和否决原因。Researcher 在 QuantConnect 上用 QuantConnect Data Provider API 的数据研究、回测策略（规则策略、因子策略），把策略通用函数移植到本系统的 `src/oxs/research/`；表现好的策略确定并购买它需要的数据（Oxford Street Data Provider，目前只有 IBKR），再移植到 `strategy/`。Developer 负责手动运行本系统的回测（只用历史数据，不需要账户）和实盘交易上线 / 下线。IBKR TWS 既用于交易，也是本系统目前唯一的数据源：本系统经 TWS API（IB Gateway）读账户、下单，也经它下载期货合约信息和日线（图上的 Oxford Street Data Provider）；IBKR 上有两个独立的账户，各有自己的 master 用户名和 paper 账户。prod 环境用 Account Owner 的账户，按用途分五个用户名：Account Owner 用 prod master 用户名，Developer 部署的 IB Gateway 用自动交易用户名，Trader 用手动交易用户名手动调仓、撤单，Researcher 用只读用户名盯盘，prod paper 用户名登录 paper 账户，在用真实资金前试运行。dev 环境用 Developer 的账户：Developer 用 dev master 用户名管理账户，用 dev paper 用户名登录 paper 账户测试下单。谁用哪个用户名画在 [I4-1 IBKR 用户名](../Infra_architecture/I4_Identity/I4-1-ibkr-usernames.svg)，C1 只画这些人和 IBKR TWS。

## C2 Container

![C2 Container](C2_Container/C2-containers.svg)

Oxford Street 框里分两块："/src/oxs" 是代码 container；"AWS S3 · Oxford Street 云数据" 是存储，放共享数据（原始数据 bronze 和所有策略共用的公有 gold）和运行记录。C2 是静态视图：一根箭头 = 两个元素之间有数据流或调用，不分先后，先后顺序看下面的任务流程图。C1、C2、C3 的箭头上只写编号，编号写在箭头的起点：C1、C2、C3 是 1、2、3…，按 render/workspace.dsl 里的顺序编，只在本图内有效，两张图各编各的，和 RB5 这类步骤编号无关；图右边的编号表每个编号一行：从哪里到哪里、传的是什么、协议，讨论时可以说「C2 的 12 号箭头」。C2 的编号按任务流程图分组编：先 LC，再 RB、PF、FN、HY、BT，一根箭头画在几张任务流程图里时排在第一张下面，「任务流程」列写出全部；不在任何任务流程图里的箭头（任务开始和结束、取到本机的副本、Python import）排在最后的「其他」。

C1–C3 的箭头起点是数据源，终点是处理这一步的代码所在的 container；写进存储（运行记录、共享数据）或提交给外部系统时，代码在起点。例如账户快照从 IBKR TWS 来，代码在实盘交易（券商接口，唯一连接 IBKR 的地方），再交给 Pre-trade 风控。API 箭头：GET 从 API 指向读取方，POST 从发送方指向 API。

## 任务流程图和各任务的 C2（C2_Container/）

任务流程图指 C4 的 dynamic view，一张图解释一个 src 任务运行时的步骤在代码文件之间怎么走（LC 是人工流程，按 container 画），箭头上的编号是先后顺序，右边的表格每步一行：编号、转移数据、作用、代码、数据。一步画成几根箭头时，每根箭头是一个子步骤（例如 LC6 分成 LC6.1、LC6.2），表格先写这一步（灰底），再逐行写各子步骤的转移数据和作用。同一个文件夹里的 C2_<场景> 是只画这个任务用到的 container 和箭头的 C2，箭头上写的是任务流程图里同样的步骤编号（例如 C2_BT 的 BT1.3），一根箭头上有几步就写几个；同一个 container 里面的步骤（例如 BT1.2、BT1.6）只在任务流程图里看得到。调用线（深灰点线）不是数据流，不带编号，表里写「调用」。编号由场景前缀和序号组成，全表和数据图共用，在 [workflow_registry.md](../../2_Core_Entity/Workflow_Entity/workflow_registry.md) R4；带小数点的是子步骤，例如 RB7.1–RB7.3 是 RB7 的三步。建议按下面的顺序读：

| 任务流程图 | 这个任务的 C2 | 场景 | 触发 |
| --- | --- | --- | --- |
| [Workflow_LC](C2_Container/LC_Lifecycle/Workflow_LC.svg) | [C2_LC](C2_Container/LC_Lifecycle/C2_LC.svg) | 策略生命周期：研究、移植、回测、上线 / 下线（LC1–LC7） | 人工 |
| [Workflow_RB](C2_Container/RB_Rebalance/Workflow_RB.svg) | [C2_RB](C2_Container/RB_Rebalance/C2_RB.svg) | rebalance 实盘调仓（RB1–RB15） | EventBridge 按调仓频率定时，`python -m oxs.live rebalance {name}` |
| [Workflow_PF](C2_Container/PF_Performance/Workflow_PF.svg) | [C2_PF](C2_Container/PF_Performance/C2_PF.svg) | performance 实盘表现评估（PF1–PF9） | 每个交易日收盘后，`python -m oxs.live performance {name}` |
| [Workflow_MD](C2_Container/MD_DataUpdate/Workflow_MD.svg) | [C2_MD](C2_Container/MD_DataUpdate/C2_MD.svg) | data_update 行情数据更新（MD1–MD7） | oxs-data-update 每日休市后，每个数据供应商一个任务 |
| [Workflow_FN](C2_Container/FN_FedNews/Workflow_FN.svg) | [C2_FN](C2_Container/FN_FedNews/C2_FN.svg) | data_update_fed Fed 新闻下载（FN1–FN2） | 每个交易日 16:45（芝加哥时间），不连 ib-gateway |
| [Workflow_HY](C2_Container/HY_Hypothesis/Workflow_HY.svg) | [C2_HY](C2_Container/HY_Hypothesis/C2_HY.svg) | research_hypothesis 经济假设和人工评审（HY1–HY5） | `oxs-research` 每个交易日 17:15（芝加哥时间），在新闻下载之后；review 手动 |
| [Workflow_BT](C2_Container/BT_Backtest/Workflow_BT.svg) | [C2_BT](C2_Container/BT_Backtest/C2_BT.svg) | backtest 历史数据回测（BT1–BT2） | Developer 在本机手动，`python -m oxs.simulation backtest {name}` |
| [Workflow_DS](C2_Container/DS_DailySim/Workflow_DS.svg) | [C2_DS](C2_Container/DS_DailySim/C2_DS.svg) | daily_sim 每日仿真（DS1–DS2） | 每个交易日 data_update 成功后（代码已有，还没部署） |
| [Workflow_FS](C2_Container/FS_FundReport/Workflow_FS.svg) | [C2_FS](C2_Container/FS_FundReport/C2_FS.svg) | 基金 Scorecard 和投资人对账单（FS1–FS5） | 人工，`python -m oxs.fund flow / scorecard / statement {fund}` |

每张图的表格写了这一步做什么；下面只写表里没有的规则：

- **rebalance**：不是调仓日就在 RB2 结束。RB6 填了 drawdown 时先按 `strategy-pnl.csv` 的实盘回撤缩小权重；这个文件没更新到信号日时，`--submit` 的 rebalance 先跑一次 performance（PF1–PF9）再读，performance 失败或仍没更新到就不下单；dry run 不跑 performance，直接不下单。RB3 是 MD1–MD6 的子集，只补本策略缺的数据。
- **performance**：不跑回测和仿真；当天的仿真一般还没算，当天的收益归因在下一个交易日补上。RB7 和 PF1–PF3 由 Pre-trade 风控的"上一轮订单核对"执行，两个请求共用，互不等待。
- **data_update**：MD6 写公有 gold 前先加写锁，所有策略读同一份；第一次运行即全量，`--rebuild` 手动全量重建。
- **data_update_fed**：当天的正文到 1 MB 就停止；全文 bronze 15 天后删掉，新闻目录长期保存。
- **research_hypothesis**：当天的 token 到上限时不再调用，任务标出触顶后正常结束；当月 Bedrock 的用量超过 $2 时发邮件通知，到 $3 时由 `oxs-research-budget` 停用 schedule（[基础设施架构](../Infra_architecture/README.md) AD-65）。
- **daily_sim**：从策略上线日起运行，paper 和真实账户都跑，不连 IBKR。触发方式和 ECS task 未定义，见 [data_registry.md](../../2_Core_Entity/Data_Entity/data_registry.md) R8。
- **backtest**：只用历史数据，不需要 paper 或真实账户；实盘交易和仿真交易互不调用。回测报告 PDF、每日回测收益写入本机的运行记录，不上传 S3。策略上线（LC7，先 paper 账户，再真实账户）前必须看过回测报告（LC6）。
- **基金报告**：只读策略已有的盈亏，不连 IBKR、不下单，不在 AWS 上定时运行。每次从第一笔入金重算，所以过去任何一天的报告都能重新生成；发出去的报告（`--issue`）另存一份，不覆盖。

rebalance 和 performance 都按 deployment 运行：deployment 是一个策略在一个账户上的一段运行，登记在 `strategy/deployments.yaml`，一个账户同一时间只有一个 deployment，schedule 的命令带 `--deployment {id}`。"本策略"指这个 deployment：TK5 取回、TK6 保存的是 deployment 文件夹 `strategy/{name}/deployments/{id}/` 的 `records/`（这个文件出现之前的 deployment 用策略文件夹），任务锁是账户的锁；RB7、PF1–PF3 只看、只撤订单号前缀是这个 deployment id 的订单，撤单和 RB14 提交订单前都先核对账户 fence `accounts/{账户}/_meta/deployment.json`，fence 写的是别的 deployment 时不撤单、不下单。切换账户上的策略、每次运行写的日志行和两个 dashboard（`OXS-Infra`、`OXS-Strategy`）见 [oxs.live](../../../src/oxs/live/README.md#deployment策略在哪个账户上运行) 和[基础设施架构](../Infra_architecture/README.md) AD-59、AD-60。

## TK 步骤（I2）

TK 步骤指每个 ECS task 开始和结束时的步骤：怎么启动（TK1）、拿到哪些设置（TK2–TK4）、开始时取回和结束时保存的文件（TK5、TK6）。它们画在基础设施 [I2 计算与调度](../Infra_architecture/I2_Compute/I2-compute.svg) 的线上，图上方的步骤表写每个任务每一步具体怎么做；C4 不另画部署视图。

## C3 Component

每个 container 一张 C3 图，都在 [C3_Component/](C3_Component/)，入口见文末"各 container 的 README"。C3 是静态视图，和 C1、C2 一样箭头上只写编号 1、2、3…（只在本图内有效），每根箭头传什么见图右边的编号表。

## C4 Code

每个 container 一张 C4 代码图，全部放在 [C4_Code/](C4_Code/)，由 `render/code-diagrams.py` 从 `.py` 文件生成，不写在 render/workspace.dsl 里。说明文字里的 RB5 这类编号和任务流程图同一套。

## 图例和检查

每张图的图例先写"箭头怎么看"：这张图有哪几种箭头（例如 代码文件 → 代码文件、container → 存储），每种是什么意思。C1–C3 的箭头是数据流，C4 的虚线箭头是代码依赖（谁用到谁的代码），方向常和 C3 相反。

[docs/3_architecture/Data_architecture/](../Data_architecture/README.md) 的数据图用同一套编号、同一个含义，全表见 [workflow_registry.md](../../2_Core_Entity/Workflow_Entity/workflow_registry.md) R4。`make diagrams` 先运行 `render/steps.py` 检查：静态视图的箭头不带步骤编号（C1、C2 的 1、2、3 是本图的箭头编号），每个编号都在 Core_Entity/Workflow_Entity/workflow_registry.md 里，每一步都画在某张任务流程图或 I 图（I2）的线上，各文档不再用旧编号。

## 基础设施（I0–I7）

[docs/3_architecture/Infra_architecture/](../Infra_architecture/README.md) 讲这些程序在 AWS 上怎么运行。先看 AWS 总览 I0（7 个 domain 和外部系统），再看非功能需求、关键决策和故障模式表；然后按 domain 看各文件夹：I1 网络、I2 计算、I3 存储、I4 身份、I5 安全、I6 监控、I7 费用。每个 domain 的 README 有它的图和从 `cdk synth` 生成的资源表。

## 测试（T1、T2）

[docs/3_architecture/Test_architecture/](../Test_architecture/README.md) 的两张图用同一套编号：T1 是每个 container 有哪些测试，T2 是每个步骤由哪些测试检查。

## 策略运行时间

[docs/4_Deployed_Schedule/](../../4_Deployed_Schedule/README.md) 给每个已部署的策略和 News agent 的每条定时两张图，写给 Researcher：图 1 是每天几点运行，图 2 是每次运行每个环节多长时间。图按 AWS 上实际部署的 schedule 和每次运行写的运行审计生成（`make strategy-diagrams`），没部署的没有图。

## 源文件副本

`docs/copy/` 是 `docs/` 里所有手写文件的平铺副本，没有子文件夹，可以一次拖进 ChatGPT 这类对话里，不进 git。文件名是原来在 `docs/` 里的路径，文件夹之间用 `__` 连接，例如 `2_Core_Entity/Data_Entity/data-dictionary.csv` 复制成 `2_Core_Entity__Data_Entity__data-dictionary.csv`，每个文件保持原来的格式。生成的文件、脚本不复制：所有 `.svg`、`docs/3_architecture/Test_architecture/` 里的 `.puml`、`run-timeline.json`、报告和演示 `.pdf`、`.pptx`、`.py` 脚本、演示生成脚本的预览图和缓存（`.preview/`、`.mplconfig/`）、各文件夹的 `README.md`（`Core_Entity/README.md` 照样复制）、`Core_Entity/` 的归类表（`data-dictionary.csv`、`roles.csv`）以外的 `.csv` 和缓存文件。`make docs-copy` 同步一次；`make docs-copy-watch` 一直运行，每秒检查一次，`docs/` 里新增、修改、删除的文件同步到 `docs/copy/`，按 Ctrl-C 停止。

## 各 container 的 README

每份 README 都写给懂金融、不熟悉代码的新同事，按同样的顺序写：01. Business Overview、02. Business Workflow（含 C3 图）、03. Available Resources、04. Daily Operations、05. Current Status & Roadmap，命令、规则、C4 图放在文末的技术索引。按岗位的阅读顺序见 [新员工阅读导航](../../../README.md)。

| container | 类型 | 代码 | C3 / C4 在哪看 |
| --- | --- | --- | --- |
| 策略包 | 每个策略一个，被 live 和回测加载 | `strategy/{name}/` | [strategy/README.md](../../../strategy/README.md) |
| 数据ETL | 命令行（data_update，AWS 上每个工作日休市后定时运行）；调仓前也由策略的 data.py 调用 | `src/oxs/etl/` | [src/oxs/etl/README.md](../../../src/oxs/etl/README.md) |
| 仿真交易 | 命令行，包含 Backtest（手动）和 Daily Sim（每个交易日，还没部署，先手动运行）；不需要账户，不被 live 调用 | `src/oxs/simulation/` | [src/oxs/simulation/README.md](../../../src/oxs/simulation/README.md) |
| 实盘交易 | 命令行，AWS 上定时运行 | `src/oxs/live/` | [src/oxs/live/README.md](../../../src/oxs/live/README.md)（含一次 rebalance 的流程图和 AWS 部署图） |
| 风控 | 共享库 | `src/oxs/risk/` | [pre_trade/README.md](../../../src/oxs/risk/pre_trade/README.md)、[post_trade/README.md](../../../src/oxs/risk/post_trade/README.md) |
| 订单生成与提交 | 共享库 | `src/oxs/execution/` | [src/oxs/execution/README.md](../../../src/oxs/execution/README.md) |
| 策略加载 | 共享库，读取并校验策略配置，被 live 和仿真交易共用 | `src/oxs/strategy_loader/` | [src/oxs/strategy_loader/README.md](../../../src/oxs/strategy_loader/README.md) |
| 券商接口定义 | 共享库，券商接口和账户、订单、成交的数据结构，被实盘交易、订单生成、风控和策略加载共用 | `src/oxs/broker_interface/` | [src/oxs/broker_interface/README.md](../../../src/oxs/broker_interface/README.md) |
| 任务运行与存储 | 共享库 | `src/oxs/runtime/` | [src/oxs/runtime/README.md](../../../src/oxs/runtime/README.md) |
| 策略研究 | 研究用的函数库 | `src/oxs/research/` | [src/oxs/research/README.md](../../../src/oxs/research/README.md) |
| 经济假设 | 命令行（research_hypothesis，AWS 上每个交易日定时运行） | `src/oxs/agent_hypothesis/` | [src/oxs/agent_hypothesis/README.md](../../../src/oxs/agent_hypothesis/README.md) |
| 基金 | 命令行（手动）：投资人的份额和费用、基金 Scorecard、投资人对账单 | `src/oxs/fund/` | [src/oxs/fund/README.md](../../../src/oxs/fund/README.md) |

C3 图上一个小块 = 一个代码文件，C4 图画出同一个文件里的函数和类。C3 小块的底色是代码状态：蓝底已实现、黄底部分实现、灰色虚线框计划、橙色点线框待确认；框里的方括号是部署状态：[prod·paper]、[未部署]、[只在本机]。每张 C3 图的图例"框怎么看"列出本图用到的状态。图上画的都是已经决定的设计；代码还没做到的地方列在 [docs/5_CICD/](../../5_CICD/README.md) 各岗位的 `next_update.md`。