# C4 系统架构

## C1 System Context

![C1 System Context](C1-context.svg)

本系统每个交易日从 Federal Reserve Board 下载新闻稿、FOMC 声明和讲话，经 Amazon Bedrock 调用 Amazon Nova Micro 过滤新闻、写摘要、提出经济假设，交给 Quant Researcher 挑选；Quant Researcher 用 review 命令写回每条假设的状态和否决原因。Quant Researcher 在 QuantConnect 上用 QuantConnect Data Provider API 的数据研究、回测策略（规则策略、因子策略），把策略通用函数移植到本系统的 `src/oxs/research/`；表现好的策略确定并购买它需要的数据（Oxford Street Data Provider，目前只有 IBKR TWS），再移植到 `strategy/`。Quant Developer 负责手动运行本系统的回测（只用历史数据，不需要账户）和实盘交易上线 / 下线。IBKR TWS 既用于交易，也是本系统目前唯一的数据源：本系统经 TWS API（IB Gateway）读账户、下单，也经它下载期货合约信息和日线（图上的 Oxford Street Data Provider）；IBKR 上有两个独立的账户，各有自己的 master 用户名和 paper 账户。prod 环境用 Account Owner 的账户，按用途分五个用户名：Account Owner 用 prod master 用户名，Quant Developer 部署的 IB Gateway 用自动交易用户名，Trader 用手动交易用户名手动调仓、撤单，Quant Researcher 用只读用户名盯盘，prod paper 用户名登录 paper 账户，在用真实资金前试运行。dev 环境用 Quant Developer 的账户：Quant Developer 用 dev master 用户名管理账户，用 dev paper 用户名登录 paper 账户测试下单。

## C2 Container

![C2 Container](C2-containers.svg)

Oxford Street 框里分两块："/src/oxs" 是代码 container；"AWS S3 · Oxford Street 云数据" 是存储，放共享数据（原始数据 bronze 和所有策略共用的公有 gold）和运行记录。箭头表示数据流向，编号是先后顺序。图右边的表格分 7 类：研究、策略移植与上线，加上 [D4.1 任务 DAG](../Data_architecture/D4_lineage/D4-1-pipeline-dag.svg) 的 6 个任务；几个任务共用的步骤在每个任务里各列一行：

- **研究、策略移植与上线（①–⑥、㉚，人工）**：① QuantConnect Data Provider API 给 QuantConnect 提供行情与基本面数据 → ②.6 Quant Researcher 用 review 命令查看待看的经济假设 → ②.7 写回假设的状态（采纳或否决）和否决原因，追加写进共享数据 → ②.8 Quant Researcher 在 QuantConnect 研究、回测策略（规则策略、因子策略）→ ③ 从 QuantConnect 移植策略通用函数到 `src/oxs/research/` → ④ 表现好的策略：确定并购买它需要的数据（Oxford Street Data Provider）→ ⑤ 移植策略到 `strategy/` → ⑥ Quant Developer 让策略实盘交易上线 / 下线。㉚ Quant Researcher / Developer 随时可以把 gold、bronze 取到本机研究、排查。
- **rebalance 实盘调仓（㉘、⑦–⑬、⑯–㉔、㉙，EventBridge 按调仓频率定时触发，`python -m oxs.live rebalance {name}`）**：㉘.1 EventBridge 启动任务 → ㉘.2 把连接设置（账户 ID、Gateway 地址）注入任务 → ㉘.3 把 IBKR 用户名、密码给常驻的 IB Gateway → ㉘.4 IB Gateway 登录 IBKR，转发请求和订单 → ㉘.5 取回本策略上次保存的文件 → ⑦ 启动策略包 → ⑧ GET 时钟和交易日历（不是调仓日就结束），并把上一交易日的收盘净值写进 IBKR 净值账本→ ⑨ 看下载记录，找出本策略缺的数据 → ⑩ 增量下载 → ⑪.1–⑪.4 保存、清洗、写公有 gold（和 data_update 相同，只补缺的）→ ⑫.1 按日期选出品种池（universe 每个成员带 valid_from / valid_to，只画在 C3-strategy）→ ⑫.2 直接读公有 gold 和共享特征，按品种池和 data_as_of 过滤 → ⑬ 返回每日权重 → ⑯.1 Pre-trade 核对上一轮：GET 上一轮本策略订单的最新状态 → ⑯.2 上一轮仍未成交的本策略订单撤单 → ⑯.3 订单状态和成交追加写进 IBKR 订单账本、成交账本 → ⑰ GET 撤单之后的账户、持仓、最新价、可借券，下单前的持仓和价格追加写进持仓快照 → ⑱ Pre-trade 风控检查数据、调仓权重、账户、上一轮核对结果（填了 drawdown 时先按 `strategy-pnl.csv` 的实盘回撤缩小权重；这个文件没更新到信号日时，`--submit` 的 rebalance 先跑一次 performance（㉕–㉗）再读；performance 失败或仍没更新到就不下单（dry run 不跑 performance，直接不下单））→ ⑲ 通过检查的调仓权重进入订单生成与提交 → ⑳ 整数手订单回到 Pre-trade 检查订单数、金额、换手 → ㉑ 通过检查的订单进入订单提交 → ㉒ 下单前读 IBKR 订单账本，已发过的 client_order_id 跳过 → ㉓ 提交订单（干跑跳过）→ ㉔ 写运行记录 JSON → ㉙ 任务结束时保存文件、写运行审计。
- **performance 实盘表现评估（㉘、㉕–㉗、㉙，每个交易日收盘后，`python -m oxs.live performance {name}`）**：㉘.1–㉘.5 和 rebalance 相同 → ㉕.1 和 ⑯.1 一样 GET 上一轮本策略订单的最新状态 → ㉕.2 上一轮仍未成交的本策略订单撤单 → ㉕.3 订单状态和成交追加写进 IBKR 订单账本、成交账本 → ㉕.4 GET 账户净值和收盘价，净值追加写进 IBKR 净值账本，收盘后的持仓和价格追加写进持仓快照 → ㉖.1 读调仓请求记录 JSON，找策略上线第一天（最早一次真正下单的执行日，成交核对从这天开始；每日仿真和收益归因也从这天开始）→ ㉖.2 读 IBKR 订单账本、成交账本，得到上线以来的订单成交和手续费，算出的策略每日盈亏存进运行记录 → ㉖.3 读已保存的仿真盈亏、仿真持仓 → ㉖.4 把成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓交给 Post-trade 风控，收益归因（同一天的实盘减仿真）存进运行记录 → ㉗ Post-trade 风控核对成交质量，按持仓和成交算策略每日盈亏（不用账户净值），表现评估报告 PDF（含收益归因）写入运行记录 → ㉙ 任务结束时保存文件、写运行审计。performance 不跑回测和仿真；当天的仿真一般还没算，当天的收益归因在下一个交易日补上。
- **data_update 数据更新（㉘、⑨–⑪、㉙，oxs-data-update 每日休市后增量更新，第一次运行即全量，每个数据供应商一个任务）**：㉘.1 EventBridge 启动任务，㉘.2–㉘.4 和 rebalance 相同 → ⑨ 看下载记录，找出每张表上次下载到哪天 → ⑩ 按表增量下载 → ⑪.1 原样保存原始数据（bronze），记下载记录 → ⑪.2 用期货合约信息建证券主表 → ⑪.3 按字段映射标准化（silver，不落盘，箭头只画在 C3-etl）→ ⑪.4 先加写锁，再把这次下载和还没写进 gold 的 bronze 写进公有 gold 到「共享数据」（按主键合并，值变了加新版本；`--rebuild` 手动全量重建），所有策略读同一份 → ⑪.5 由公有 gold 算多个策略共用的特征，写进 `feature/`（只在这个任务里，定义在各策略的 config.yaml）→ ㉙ 供应商目录有变化时写进 `metadata/`，写运行审计。
- **data_update_fed 新闻下载（㉘.1、⑨、②.1–②.2、㉙，每个交易日 16:45（芝加哥时间），不连 ib-gateway）**：㉘.1 EventBridge 启动任务 → ⑨ 看下载记录 → ②.1 读 Fed 的 RSS 得到新闻目录，下载每篇新闻的网页、取出正文，当天的正文到 1 MB 就停止 → ②.2 全文原样存成 bronze（15 天后删掉），标题、链接、发布时间另存成新闻目录（长期保存）→ ㉙ 写运行审计。
- **research_hypothesis 经济假设（㉘.1、②.3–②.5、㉙，`oxs-research`，每个交易日 17:15（芝加哥时间），在新闻下载之后，还没部署）**：㉘.1 EventBridge 启动任务 → ②.3 读当天的新闻和以前提出过的假设、状态 → ②.4 经 Amazon Bedrock 的 Converse API 调用 Amazon Nova Micro 过滤新闻、写摘要、提出经济假设，每次输入不超过 10 万 token，回答按 JSON schema 校验 → ②.5 新闻摘要、经济假设追加写进共享数据 → ㉙ 写运行审计（含每次 LLM 调用的输入、输出、token 数、费用）。当天的 token 到上限时不再调用，任务标出触顶后正常结束；当月 Bedrock 的费用到 $2 时由 `oxs-research-budget` 停用 schedule。
- **daily_sim 每日仿真（㉘、⑭–⑮、㉙，`daily_sim_{strategy}`，代码已有，还没部署）**：从策略上线日起，每个交易日数据更新成功后自动运行，paper 和真实账户都跑，不连 IBKR。㉘.1 启动任务 → ㉘.5 取回文件 → ⑭ 用当天的代码和公有 gold 跑一遍同样的回测 → ⑮ 只追加当天的仿真盈亏、仿真持仓，已有就不改；列和实盘的策略每日盈亏、持仓快照相同，可以直接相减 → ㉙ 任务结束时保存文件、写运行审计。触发方式和 ECS task 未定义，见 [registry.md](../Data_architecture/registry.md) R8。
- **backtest 历史数据回测（㉘、⑭–⑮，独立命令，`python -m oxs.simulation backtest {name}`）**：由 Quant Developer 在本机手动运行（不是 ECS task），随时可跑，只用历史数据，不需要 paper 或真实账户；实盘交易和仿真交易互不调用。㉘.1 手动启动 → ⑭ 直接从策略包和共享数据取每日权重、历史价格（只读 gold，不下载、不连 IBKR）→ ⑮ 回测报告 PDF、每日回测收益写入本机的运行记录，不上传 S3。策略上线（⑥，先 paper 账户，再真实账户）前必须看过回测报告。

带小数点的是同一步的几个子步骤；C1–C3 的图上几个子步骤共用一根箭头时合写，例如 ㉖.1/2/3 = ㉖.1、㉖.2、㉖.3，每张图的图例列出本图用到的缩写，表格里每个子步骤一行：⑯.1–⑯.3 和 ㉕.1–㉕.3 由 Pre-trade 风控的"上一轮订单核对"执行，两个请求共用；㉖.1–㉖.4 的数据都从「策略数据 → 实盘交易」这根箭头读进来，㉖.4 再由「实盘交易 → Post-trade 风控」交过去；㉖.2 算出的策略每日盈亏、㉖.4 算出的收益归因和 ㉗ 共用「Post-trade 风控 → 策略数据」这根箭头。

编号按实际执行顺序排（⑭、⑮ 除外：回测和每日仿真不在 rebalance 里，保留原来的编号）：rebalance（⑦–⑬、⑯–㉔）由 EventBridge 按调仓频率定时触发，performance（㉕–㉗）每个交易日收盘后再跑。两个请求各自核对上一轮订单（⑯、㉕），互不等待；只有 `strategy-pnl.csv` 没更新到信号日时，rebalance 先跑一次 performance（例如收盘后那次失败了）。C1 图上的编号和这里一致。

rebalance 和 performance 都按 deployment 运行：deployment 是一个策略在一个账户上的一段运行，登记在 `strategy/deployments.yaml`，一个账户同一时间只有一个 deployment，schedule 的命令带 `--deployment {id}`。上面的"本策略"指这个 deployment：㉘.5 取回、㉙ 保存的是 deployment 文件夹 `strategy/{name}/deployments/{id}/` 的 `records/`（这个文件出现之前的 deployment 用策略文件夹），任务锁是账户的锁；⑯、㉕ 只看、只撤订单号前缀是这个 deployment id 的订单，撤单和 ㉓ 提交订单前都先核对账户 fence `accounts/{账户}/_meta/deployment.json`，fence 写的是别的 deployment 时不撤单、不下单。切换账户上的策略、每次运行写的日志行和两个 dashboard（`OXS-Infra`、`OXS-Strategy`）见 [oxs.live](../../../src/oxs/live/README.md#deployment策略在哪个账户上运行) 和[基础设施架构](../Infra_architecture/README.md) AD-59、AD-60。

每张图的图例先写"箭头怎么看"：这张图有哪几种箭头（例如 代码文件 → 代码文件、container → 存储），每种是什么意思。C1–C3 的箭头是数据流，C4 的虚线箭头是代码依赖（谁用到谁的代码），方向常和 C3 相反。

C1–C3 的箭头起点是数据源，终点是处理这一步的代码所在的 container；写进存储（运行记录、共享数据）或提交给外部系统时，代码在起点。例如 ⑰ 的数据从 IBKR TWS 来，代码在实盘交易（券商接口，唯一连接 IBKR 的地方），⑰ 再把账户快照交给 Pre-trade 风控；⑯ 的核对代码在 Pre-trade 风控，箭头直接指向 Pre-trade 风控（代码里同样经过券商接口）。图右边的表格每步分两列：转移数据、作用；代码位置一列是代码所在的 container。

㉘.1–㉘.4 的箭头只画在 C2-deployment-ibkr 上；㉘.5、㉙ 由「任务运行与存储」执行，也画在 C2 和 C3-runtime 上。

[docs/architecture/Data_architecture/](../Data_architecture/README.md) 的数据图用同一套编号、同一个含义，全表见 [registry.md](../Data_architecture/registry.md) R4；生成图的脚本会检查两边是否一致，以及图上每个编号是否都在表格里。API 箭头：GET 从 API 指向读取方，POST 从发送方指向 API。

## 基础设施（I1–I6）

[docs/architecture/Infra_architecture/](../Infra_architecture/README.md) 讲这些程序在 AWS 上怎么运行。先看资源表和总览图（C4 的 C2 Deployment），再看非功能需求、关键决策（已决定和待定的都列在一张表里）和故障模式表；然后看 6 张图：I1 网络、I2 计算与调度、I3 身份与密钥、I4 存储、I5 告警与自动停用、I6 费用。运维、环境与 stack、发布流程还没部署，先写成 README 里的文字和待办，部署后再决定要不要画图。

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
| 任务运行与存储 | 共享库 | `src/oxs/runtime/` | [src/oxs/runtime/README.md](../../../src/oxs/runtime/README.md) |
| 策略研究 | 研究用的函数库 | `src/oxs/research/` | [src/oxs/research/README.md](../../../src/oxs/research/README.md) |

C3 图上一个小块 = 一个代码文件，C4 图画出同一个文件里的函数和类。C3 小块的底色是代码状态：蓝底已实现、黄底部分实现、灰色虚线框计划、橙色点线框待确认；框里的方括号是部署状态：[prod·paper]、[未部署]、[只在本机]。每张 C3 图的图例"框怎么看"列出本图用到的状态。图上画的都是已经决定的设计；代码还没做到的地方列在 [docs/src_next_update/](../../src_next_update/)。