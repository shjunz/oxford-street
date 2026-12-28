# C4 系统架构

## C1 System Context

![C1 System Context](C1-context.svg)

本系统每个交易日从 Federal Reserve Board 下载新闻稿、FOMC 声明和讲话，经 Amazon Bedrock 调用 Amazon Nova Micro 过滤新闻、写摘要、提出经济假设，交给 Quant Researcher 挑选；Quant Researcher 用 review 命令写回每条假设的状态和否决原因。Quant Researcher 在 QuantConnect 上用 QuantConnect Data Provider API 的数据研究、回测策略（规则策略、因子策略），把策略通用函数移植到本系统的 `src/oxs/research/`；表现好的策略确定并购买它需要的数据（Oxford Street Data Provider，目前只有 IBKR），再移植到 `strategy/`。Quant Developer 负责手动运行本系统的回测（只用历史数据，不需要账户）和实盘交易上线 / 下线。IBKR TWS 既用于交易，也是本系统目前唯一的数据源：本系统经 TWS API（IB Gateway）读账户、下单，也经它下载期货合约信息和日线（图上的 Oxford Street Data Provider）；IBKR 上有两个独立的账户，各有自己的 master 用户名和 paper 账户。prod 环境用 Account Owner 的账户，按用途分五个用户名：Account Owner 用 prod master 用户名，Quant Developer 部署的 IB Gateway 用自动交易用户名，Trader 用手动交易用户名手动调仓、撤单，Quant Researcher 用只读用户名盯盘，prod paper 用户名登录 paper 账户，在用真实资金前试运行。dev 环境用 Quant Developer 的账户：Quant Developer 用 dev master 用户名管理账户，用 dev paper 用户名登录 paper 账户测试下单。谁用哪个用户名画在 [I3 IBKR 用户名](../Infra_architecture/I3-ibkr-usernames.svg)，C1 只画这些人和 IBKR TWS。

## C2 Container

![C2 Container](C2-containers.svg)

图的左边上下两张：上图画写数据和调用的箭头（代码 → 存储、外部系统 → 代码、代码之间），下图只画从「策略数据」「共享数据」读的箭头（存储 → 代码或人），这样读的箭头不用绕过整张图。

Oxford Street 框里分两块："/src/oxs" 是代码 container；"AWS S3 · Oxford Street 云数据" 是存储，放共享数据（原始数据 bronze 和所有策略共用的公有 gold）和运行记录。箭头表示数据流向，编号是先后顺序。图右边的表格是两张图共用的一张，读写列写明每个编号画在上图（写）、下图（读）还是两张都有；表格分 7 类：研究、策略移植与上线，加上 [D4.1 任务 DAG](../Data_architecture/D4_lineage/D4-1-pipeline-dag.svg) 的 6 个任务；几个任务共用的步骤在每个任务里各列一行。每一步做什么以这张表和 [registry.md](../Data_architecture/registry.md) R4 为准，下面只写每类的触发方式和表里没有的规则：

- **研究、策略移植与上线（①–⑥、㉚，人工）**：㉚ Quant Researcher / Developer 随时可以把 gold、bronze 取到本机研究、排查。
- **rebalance 实盘调仓（㉘、⑦–⑬、⑯–㉔、㉙，EventBridge 按调仓频率定时触发，`python -m oxs.live rebalance {name}`）**：不是调仓日就在 ⑧ 结束。⑱ 填了 drawdown 时先按 `strategy-pnl.csv` 的实盘回撤缩小权重；这个文件没更新到信号日时，`--submit` 的 rebalance 先跑一次 performance（㉕–㉗）再读，performance 失败或仍没更新到就不下单；dry run 不跑 performance，直接不下单。
- **performance 实盘表现评估（㉘、㉕–㉗、㉙，每个交易日收盘后，`python -m oxs.live performance {name}`）**：performance 不跑回测和仿真；当天的仿真一般还没算，当天的收益归因在下一个交易日补上。
- **data_update 数据更新（㉘、⑨–⑪、㉙，oxs-data-update 每日休市后增量更新，第一次运行即全量，每个数据供应商一个任务）**：⑪.4 写公有 gold 前先加写锁，所有策略读同一份；`--rebuild` 手动全量重建。
- **data_update_fed 新闻下载（㉘.1.3、⑨、②.1–②.2、㉙，每个交易日 16:45（芝加哥时间），不连 ib-gateway）**：当天的正文到 1 MB 就停止；全文 bronze 15 天后删掉，新闻目录长期保存。
- **research_hypothesis 经济假设（㉘.1.6、②.3–②.5、㉙，`oxs-research`，每个交易日 17:15（芝加哥时间），在新闻下载之后）**：当天的 token 到上限时不再调用，任务标出触顶后正常结束；当月 Bedrock 的用量超过 $2 时发邮件通知，到 $3 时由 `oxs-research-budget` 停用 schedule（[基础设施架构](../Infra_architecture/README.md) AD-65）。
- **daily_sim 每日仿真（㉘、⑭–⑮、㉙，`daily_sim_{strategy}`，代码已有，还没部署）**：从策略上线日起，每个交易日数据更新成功后自动运行，paper 和真实账户都跑，不连 IBKR。触发方式和 ECS task 未定义，见 [registry.md](../Data_architecture/registry.md) R8。
- **backtest 历史数据回测（㉘、⑭–⑮，独立命令，`python -m oxs.simulation backtest {name}`）**：由 Quant Developer 在本机手动运行（不是 ECS task），随时可跑，只用历史数据，不需要 paper 或真实账户；实盘交易和仿真交易互不调用。回测报告 PDF、每日回测收益写入本机的运行记录，不上传 S3。策略上线（⑥，先 paper 账户，再真实账户）前必须看过回测报告。

带小数点的是同一步的几个子步骤；C1–C3 的图上几个子步骤共用一根箭头时合写，例如 ㉖.1/2/3 = ㉖.1、㉖.2、㉖.3，每张图的图例列出本图用到的缩写，表格里每个子步骤一行：⑯.1–⑯.3 和 ㉕.1–㉕.3 由 Pre-trade 风控的"上一轮订单核对"执行，两个请求共用；㉖.1–㉖.4 的数据都从「策略数据 → 实盘交易」这根箭头读进来，㉖.4 再由「实盘交易 → Post-trade 风控」交过去；㉖.2 算出的策略每日盈亏、㉖.4 算出的收益归因和 ㉗ 共用「Post-trade 风控 → 策略数据」这根箭头。

编号按实际执行顺序排（⑭、⑮ 除外：回测和每日仿真不在 rebalance 里，保留原来的编号）：rebalance（⑦–⑬、⑯–㉔）由 EventBridge 按调仓频率定时触发，performance（㉕–㉗）每个交易日收盘后再跑。两个请求各自核对上一轮订单（⑯、㉕），互不等待；只有 `strategy-pnl.csv` 没更新到信号日时，rebalance 先跑一次 performance（例如收盘后那次失败了）。C1 图上的编号和这里一致。

rebalance 和 performance 都按 deployment 运行：deployment 是一个策略在一个账户上的一段运行，登记在 `strategy/deployments.yaml`，一个账户同一时间只有一个 deployment，schedule 的命令带 `--deployment {id}`。上面的"本策略"指这个 deployment：㉘.5 取回、㉙ 保存的是 deployment 文件夹 `strategy/{name}/deployments/{id}/` 的 `records/`（这个文件出现之前的 deployment 用策略文件夹），任务锁是账户的锁；⑯、㉕ 只看、只撤订单号前缀是这个 deployment id 的订单，撤单和 ㉓ 提交订单前都先核对账户 fence `accounts/{账户}/_meta/deployment.json`，fence 写的是别的 deployment 时不撤单、不下单。切换账户上的策略、每次运行写的日志行和两个 dashboard（`OXS-Infra`、`OXS-Strategy`）见 [oxs.live](../../../src/oxs/live/README.md#deployment策略在哪个账户上运行) 和[基础设施架构](../Infra_architecture/README.md) AD-59、AD-60。

每张图的图例先写"箭头怎么看"：这张图有哪几种箭头（例如 代码文件 → 代码文件、container → 存储），每种是什么意思。C1–C3 的箭头是数据流，C4 的虚线箭头是代码依赖（谁用到谁的代码），方向常和 C3 相反。

C1–C3 的箭头起点是数据源，终点是处理这一步的代码所在的 container；写进存储（运行记录、共享数据）或提交给外部系统时，代码在起点。例如 ⑰ 的数据从 IBKR TWS 来，代码在实盘交易（券商接口，唯一连接 IBKR 的地方），⑰ 再把账户快照交给 Pre-trade 风控；⑯ 的核对代码在 Pre-trade 风控，箭头直接指向 Pre-trade 风控（代码里同样经过券商接口）。图右边的表格每步分两列：转移数据、作用；代码位置一列是代码所在的 container。

㉘.1–㉘.4 的箭头只画在 Deployment-ibkr 上，启动请求按任务分成 ㉘.1.1 rebalance、㉘.1.2 performance、㉘.1.3 data_update、㉘.1.4 daily_sim、㉘.1.5 backtest、㉘.1.6 research_hypothesis；㉘.5、㉙ 由「任务运行与存储」执行，也画在 C2 和 C3-runtime 上。Deployment-ibkr 只画 ㉘、㉙ 的箭头，也就是每个 task 怎么启动、怎么结束保存，另加 ②.4 oxs-research 调用 Amazon Bedrock 这一条，和 oxs-live、oxs-data-update 到 ib-gateway 的 TWS API 连接（灰色虚线，无编号，端口 live 4003 / paper 4004，和 I1 的 Ⓖ 是同一条连接）；各 task 里的业务步骤（②.3–②.5、⑦–㉗ 等）的箭头看 C2-containers 和各 C3，图题写明每个 task 跑哪些步骤（2026-12-27 起）。

[docs/architecture/Data_architecture/](../Data_architecture/README.md) 的数据图用同一套编号、同一个含义，全表见 [registry.md](../Data_architecture/registry.md) R4；生成图的脚本会检查两边是否一致，以及图上每个编号是否都在表格里。API 箭头：GET 从 API 指向读取方，POST 从发送方指向 API。

## 基础设施（I1–I6）

[docs/architecture/Infra_architecture/](../Infra_architecture/README.md) 讲这些程序在 AWS 上怎么运行。先看资源表和总览图（C4 的 Deployment），再看非功能需求、关键决策（已决定和待定的都列在一张表里）和故障模式表；然后看 6 张图：I1 网络、I2 计算与调度、I3 身份与密钥、I4 存储、I5 告警与自动停用、I6 费用。运维、环境与 stack、发布流程写成 README 里的文字，没有画图。

## 测试（T1、T2）

[docs/architecture/Test_architecture/](../Test_architecture/README.md) 的两张图用同一套编号：T1 是每个 container 有哪些测试，T2 是每个步骤由哪些测试检查。

## 策略运行时间

[docs/architecture/Infra_architecture/Strategy_runtime/](../Infra_architecture/Strategy_runtime/README.md) 给每个已部署的策略一张图：每天几点触发几次，每次运行每个环节多长时间。图按 AWS 上实际部署的 schedule 和每次运行写的运行审计生成（`make strategy-diagrams`），没部署的策略没有图。

## 源文件副本

`docs/copy/` 是 `docs/` 里所有手写文件的平铺副本，没有子文件夹，可以一次拖进 ChatGPT 这类对话里，不进 git。文件名是原来在 `docs/` 里的路径，文件夹之间用 `__` 连接，例如 `architecture/Data_architecture/D2_logical/data-dictionary.csv` 复制成 `architecture__Data_architecture__D2_logical__data-dictionary.csv`，每个文件保持原来的格式。生成的文件、脚本不复制：所有 `.svg`、`docs/architecture/Test_architecture/` 里的 `.puml`、`run-timeline.json`、报告和演示 `.pdf`、`.pptx`、`.py` 脚本、演示生成脚本的预览图和缓存（`.preview/`、`.mplconfig/`）、各文件夹的 `README.md`、`data-dictionary.csv` 以外的 `.csv` 和缓存文件。`make docs-copy` 同步一次；`make docs-copy-watch` 一直运行，每秒检查一次，`docs/` 里新增、修改、删除的文件同步到 `docs/copy/`，按 Ctrl-C 停止。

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

C3 图上一个小块 = 一个代码文件，C4 图画出同一个文件里的函数和类。C3 小块的底色是代码状态：蓝底已实现、黄底部分实现、灰色虚线框计划、橙色点线框待确认；框里的方括号是部署状态：[prod·paper]、[未部署]、[只在本机]。每张 C3 图的图例"框怎么看"列出本图用到的状态。图上画的都是已经决定的设计；代码还没做到的地方列在 [docs/next_update/src_update/](../../next_update/src_update/)。