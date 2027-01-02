# C4 系统架构

C4 的图按级别分文件夹：C1 在本文件夹；[C2_Container/](C2_Container/README.md) 放两张完整的 C2（数据流和接口）和 9 个 workflow 的图；[C3_Component/](C3_Component/) 里每个 container 一个文件夹，放它的 C3 图和接口图，[C4_Code/](C4_Code/) 放全部 C4。画图的源文件 [workspace.dsl](render/workspace.dsl) 在 [render/](render/)，和画图脚本放在一起；步骤全表 [workflow_registry.md](../../2_Core_Entity/Workflow_Entity/workflow_registry.md) 在 [Core_Entity/](../../2_Core_Entity/README.md)。TK 步骤画在 Infra_architecture/I2_Compute/ 的 I2 图上。

## C1 System Context

![C1 System Context](C1-context.svg)

本系统每个交易日从 Federal Reserve Board 下载新闻稿、FOMC 声明和讲话，经 Amazon Bedrock 调用 Amazon Nova Micro 过滤新闻、写摘要、提出经济假设，交给 Researcher & PM 挑选；Researcher & PM 用 review 命令写回每条假设的状态和否决原因。Researcher & PM 在 QuantConnect 上用 QuantConnect Data Provider API 的数据研究、回测策略（规则策略、因子策略），把策略通用函数移植到本系统的 `src/oxs/research/`；表现好的策略确定并购买它需要的数据（Oxford Street Data Provider，目前只有 IBKR），再移植到 `strategy/`。Ops 负责手动运行本系统的回测（只用历史数据，不需要账户）和实盘交易上线 / 下线。IBKR TWS 既用于交易，也是本系统目前唯一的数据源：本系统经 TWS API（IB Gateway）读账户、下单，也经它下载期货合约信息和日线（图上的 Oxford Street Data Provider）；IBKR 上有两个独立的账户，各有自己的 master 用户名和 paper 账户。prod 环境用 Account Owner 的账户，按用途分五个用户名：Account Owner 用 prod master 用户名，Ops 部署的 IB Gateway 用自动交易用户名，Risk & Trader 用手动交易用户名手动调仓、撤单，Researcher & PM 用只读用户名盯盘，prod paper 用户名登录 paper 账户，在用真实资金前试运行。dev 环境用 Ops 的账户：Ops 用 dev master 用户名管理账户，用 dev paper 用户名登录 paper 账户测试下单。谁用哪个用户名画在 [I4-1 IBKR 用户名](../Infra_architecture/I4_Identity/I4-1-ibkr-usernames.svg)，C1 只画这些人和 IBKR TWS。

## C2 Container

![C2 Container](C2_Container/C2_Container_Dataflow.svg)

C2 画出全部 container 和它们之间的数据流，不分先后。谁调用谁、用什么协议，见 [C2_Container_API](C2_Container/C2_Container_API.svg)。9 个 workflow 各做什么、通常哪个在前，见 [Workflow_overview](C2_Container/9_Workflows/Workflow_overview.svg)；每个 workflow 用到哪些 container、步骤的先后、触发方式和规则，以及箭头和编号怎么读，见 [C2_Container/README.md](C2_Container/README.md)。

## TK 步骤（I2）

TK 步骤指每个 ECS task 开始和结束时的步骤：怎么启动（TK1）、拿到哪些设置（TK2–TK4）、开始时取回和结束时保存的文件（TK5、TK6）。它们画在基础设施 [I2 计算与调度](../Infra_architecture/I2_Compute/I2-compute.svg) 的线上，图上方的步骤表写每个任务每一步具体怎么做；C4 不另画部署视图。

## C3 Component

每个 container 在 [C3_Component/](C3_Component/) 里有一个文件夹，入口见文末"各 container 的 README"。里面的 C3-xx 画有哪些代码文件、传什么数据；API-xx 画这些文件之间、和别的 container 之间调用哪些函数。策略研究没有 API 图，因为还没有别的 container 调用它。C3 是静态视图，和 C1、C2 一样箭头上只写编号 1、2、3…（只在本图内有效），每根箭头传什么见图右边的编号表。

## C4 Code

每个 container 一张 C4 代码图，全部放在 [C4_Code/](C4_Code/)，由 `render/code-diagrams.py` 从 `.py` 文件生成，不写在 render/workspace.dsl 里。说明文字里的 RB5 这类编号和任务流程图同一套。

## 图例和检查

每张图的图例先写"箭头怎么看"：这张图有哪几种箭头（例如 代码文件 → 代码文件、container → 存储），每种是什么意思。C1–C3 的箭头是数据流，C4 的虚线箭头是代码依赖（谁用到谁的代码），方向常和 C3 相反。

[docs/3_architecture/Data_architecture/](../Data_architecture/README.md) 的数据图用同一套编号、同一个含义，全表见 [workflow_registry.md](../../2_Core_Entity/Workflow_Entity/workflow_registry.md) R4。`make diagrams` 先运行 `render/steps.py` 检查：静态视图的箭头不带步骤编号（C1、C2 的 1、2、3 是本图的箭头编号），每个编号都在 Core_Entity/Workflow_Entity/workflow_registry.md 里，每一步都画在某张任务流程图或 I 图（I2）的线上，各文档不再用旧编号。

## 基础设施（I0–I7）

[docs/3_architecture/Infra_architecture/](../Infra_architecture/README.md) 讲这些程序在 AWS 上怎么运行。先看 AWS 总览 I0（7 个 domain 和外部系统），再看非功能需求、关键决策和故障模式表；然后按 domain 看各文件夹：I1 网络、I2 计算、I3 存储、I4 身份、I5 安全、I6 监控、I7 费用。每个 domain 的 README 有它的图和从 `cdk synth` 生成的资源表。

## 测试（T0–T3）

[docs/3_architecture/Test_architecture/](../Test_architecture/README.md) 讲 `tests/` 里每个文件测什么：T0 是三类测试的总览，编号从大到小，T1 是端到端测试，按场景分，T2 是集成测试，按 workflow 分，T3 是单元测试，每个 container 一张，名字和 C3 对应。

## 接口（API 图）

[render/api/](render/api/README.md) 讲程序之间怎么调用。图和 C4 放在一起，文件名以 API 开头：[C2_Container_API](C2_Container/C2_Container_API.svg) 画进程之间的网络接口，API-xx 在每个 container 的文件夹，画里面的函数调用，API_xx 在每个 workflow 的文件夹，按时间顺序画。那里的 README 讲怎么读图、命令、exit code 和外部接口，接口目录写每个接口的输入、输出和出错处理。

## 策略运行时间

[docs/4_Deployed_Schedule/](../../4_Deployed_Schedule/README.md) 给每个已部署的策略和 News agent 的每条定时两张图，写给 Researcher & PM：图 1 是每天几点运行，图 2 是每次运行每个环节多长时间。图按 AWS 上实际部署的 schedule 和每次运行写的运行审计生成（`make strategy-diagrams`），没部署的没有图。

## 源文件副本

`docs/copy/` 是 `docs/` 里所有手写文件的平铺副本，没有子文件夹，可以一次拖进 ChatGPT 这类对话里，不进 git。文件名是原来在 `docs/` 里的路径，文件夹之间用 `__` 连接，例如 `2_Core_Entity/Data_Entity/data-dictionary.csv` 复制成 `2_Core_Entity__Data_Entity__data-dictionary.csv`，每个文件保持原来的格式。生成的文件、脚本不复制：所有 `.svg`、`docs/3_architecture/Test_architecture/` 里的 `.puml`、`run-timeline.json`、`internal-functions.md`、`interface-catalogue.md`、报告和演示 `.pdf`、`.pptx`、`.py` 脚本、演示生成脚本的预览图和缓存（`.preview/`、`.mplconfig/`）、各文件夹的 `README.md`（`Core_Entity/README.md` 照样复制）、`Core_Entity/` 的归类表（`data-dictionary.csv`、`roles.csv`）以外的 `.csv` 和缓存文件。`make docs-copy` 同步一次；`make docs-copy-watch` 一直运行，每秒检查一次，`docs/` 里新增、修改、删除的文件同步到 `docs/copy/`，按 Ctrl-C 停止。

## 各 container 的 README

每份 README 都写给懂金融、不熟悉代码的新同事，按同样的顺序写：01. Business Overview、02. Business Workflow（含 C3 图）、03. Available Resources、04. Daily Operations、05. Current Status & Roadmap，命令、规则、C4 图放在文末的技术索引。按岗位的阅读顺序见 [新员工阅读导航](../../../README.md)。

| container | 类型 | 代码 | C3 / C4 在哪看 |
| --- | --- | --- | --- |
| 策略包 | 每个策略一个，被 live 和回测加载 | `strategy/{name}/` | [strategy/README.md](../../../strategy/README.md) |
| 数据ETL | 命令行（data_update，AWS 上每个工作日休市后定时运行）；调仓前也由策略的 data.py 调用 | `src/oxs/etl/` | [src/oxs/etl/README.md](../../../src/oxs/etl/README.md) |
| 仿真交易 | 命令行，包含 Backtest（手动）和 Daily Sim（每个交易日定时运行）；不需要账户，不被 live 调用 | `src/oxs/simulation/` | [src/oxs/simulation/README.md](../../../src/oxs/simulation/README.md) |
| 实盘交易 | 命令行，AWS 上定时运行 | `src/oxs/live/` | [src/oxs/live/README.md](../../../src/oxs/live/README.md)（含一次 rebalance 的流程图和 AWS 部署图） |
| 风控 | 共享库 | `src/oxs/risk/` | [pre_trade/README.md](../../../src/oxs/risk/pre_trade/README.md)、[post_trade/README.md](../../../src/oxs/risk/post_trade/README.md) |
| 订单生成与提交 | 共享库 | `src/oxs/execution/` | [src/oxs/execution/README.md](../../../src/oxs/execution/README.md) |
| 策略加载 | 共享库，读取并校验策略配置，被 live 和仿真交易共用 | `src/oxs/strategy_loader/` | [src/oxs/strategy_loader/README.md](../../../src/oxs/strategy_loader/README.md) |
| 券商接口定义 | 共享库，券商接口和账户、订单、成交的数据结构，被实盘交易、订单生成、风控和策略加载共用 | `src/oxs/broker_interface/` | [src/oxs/broker_interface/README.md](../../../src/oxs/broker_interface/README.md) |
| 任务运行与存储 | 共享库 | `src/oxs/runtime/` | [src/oxs/runtime/README.md](../../../src/oxs/runtime/README.md) |
| 策略研究 | 研究用的函数库 | `src/oxs/research/` | [src/oxs/research/README.md](../../../src/oxs/research/README.md) |
| 经济假设 | 命令行（research_hypothesis，AWS 上每个交易日定时运行） | `src/oxs/agent_hypothesis/` | [src/oxs/agent_hypothesis/README.md](../../../src/oxs/agent_hypothesis/README.md) |
| 基金 | 命令行（手动）：投资人的份额和费用、基金 Scorecard、投资人对账单 | `src/oxs/fund/` | [src/oxs/fund/README.md](../../../src/oxs/fund/README.md) |

C3 图上一个小块 = 一个代码文件，C4 图画出同一个文件里的函数和类。C3 小块的底色是代码状态：蓝底已实现、黄底部分实现、灰色虚线框计划、橙色点线框待确认；框里的方括号是部署状态：[prod·paper]、[未部署]、[只在本机]。每张 C3 图的图例"框怎么看"列出本图用到的状态。图上画的都是已经决定的设计；代码还没做到的地方列在 [docs/8_Project_Management/](../../8_Project_Management/README.md) 的草案和 `next_update.md`。