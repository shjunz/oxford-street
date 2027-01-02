# OXS 新员工阅读导航

本文给刚加入 Oxford Street（OXS）的员工用：按岗位告诉你先看哪张图、哪份 README，不需要读代码。每份模块 README 都按同样的 5 节写，读完你应该能回答文末的 6 个问题。

本文按从全局到岗位的顺序分为 5 部分：

1. 系统一页纸
2. 怎么读图
3. 岗位职责和阅读顺序
4. 怎么提出改进
5. 读完要能回答的问题

## 1. 系统一页纸

系统一页纸指 OXS 每天替你做的事，从研究到收盘后的评估。OXS 交易 CME 集团的期货（现在是 6 个微型期货），只用 IBKR 一家券商兼数据供应商，现在只在 **IBKR paper 账户**（模拟资金）上运行。

```mermaid
flowchart LR
    R["LC1–LC5 研究和移植<br/>QuantConnect 上研究、回测<br/>好的策略移植进 OXS"] --> B["LC6、BT1–BT2 回测<br/>上线前必须看回测报告"]
    B --> G["LC7 上线<br/>登记 deployment<br/>启用定时任务"]
    G --> RB["RB1–RB15 rebalance 调仓<br/>取数 → 算权重 → 风控 → 下单"]
    RB --> P["PF1–PF9 performance 收盘后<br/>核对成交 → 盈亏 → 归因 → 报告"]
    D["MD1–MD7 data_update 休市后<br/>下载行情、写公有 gold"] --> RB
    D --> S["DS1–DS2 daily_sim 每日仿真<br/>同一个策略的理论表现"]
    S --> P
```

| 什么时候 | 做什么 | 谁触发 | 现在的状态 |
| --- | --- | --- | --- |
| 随时 | 研究、回测 | Researcher & PM、Ops 手动 | 在本机运行 |
| 每个调仓时间点（strategy_example：芝加哥时间 08:30–15:00 每 30 分钟） | rebalance：取数、算目标权重、风控、下单 | AWS EventBridge 定时 | 已部署，paper 账户 |
| 每个交易日 16:15（芝加哥时间） | performance：核对成交、算盈亏、写报告 | AWS EventBridge 定时 | 已部署，paper 账户 |
| 每个交易日 16:45（芝加哥时间） | data_update：下载当天行情 | AWS EventBridge 定时 | 已部署 |
| 每个交易日 17:15，data_update 之后 | daily_sim：算策略的理论表现，给收益归因用 | 自动运行 | 2027-01-02 已部署，第一次运行在 2027-01-04 |

步骤编号（LC1、RB5 这类场景前缀加序号）在所有图和文档里含义相同，全表见 [workflow_registry.md](docs/2_Core_Entity/Workflow_Entity/workflow_registry.md) R4。

## 2. 怎么读图

怎么读图指 C 图、D 图各回答什么问题，以及 C3 图上的颜色和标记是什么意思。

| 图 | 回答什么 | 在哪 |
| --- | --- | --- |
| C1 | OXS 和哪些人、哪些外部系统打交道 | [C1-context.svg](docs/3_architecture/System_architecture/C1-context.svg) |
| C2 | OXS 分成哪几个模块、模块之间传什么数据 | [C2_Container_Dataflow.svg](docs/3_architecture/System_architecture/C2_Container/C2_Container_Dataflow.svg) |
| C1–C2 的文字说明 | 每个任务流程图（LC、RB、PF、MD、FN、HY、BT、DS）怎么读、基础设施和测试图在哪 | [C4 系统架构](docs/3_architecture/System_architecture/README.md) |
| C3 | 一个模块里每一步由哪个文件做、按什么顺序 | 每份模块 README 的第 02 节 |
| D1–D4 | 有哪些数据、存在哪、怎么流动 | [D4 数据架构](docs/3_architecture/Data_architecture/README.md) |
| 接口和时序图 | 程序之间怎么调用、出错怎么办；总览是 [C2_Container_API.svg](docs/3_architecture/System_architecture/C2_Container/C2_Container_API.svg) | [接口架构](docs/3_architecture/System_architecture/render/api/README.md) |

**C3 图的框**：

- **底色 = 代码状态**：蓝底已实现；黄底部分实现（在用，但设计里还有一部分没做到）；灰色虚线框是计划（已经决定、还没写）；橙色点线框待确认（做法还没最终确认）。
- **框里的方括号 = 部署状态**：`[prod·paper]` 已部署到 AWS，用 paper 账户定时运行；`[未部署]` 只能手动运行；`[只在本机]` 只在个人电脑上运行，不部署。
- **「负责：岗位」= 负责岗位**：规则由它定，结果错了找它；别人要改这个文件先找它。岗位职责见第 3 部分。
- **分组名前的编号**：这一组负责的步骤，按业务执行顺序排列。
- **箭头**：数据流，起点给出数据，终点收到后处理；每张图左上角的表格写着每个编号的数据和作用。

## 3. 岗位职责和阅读顺序

岗位职责和阅读顺序指每个岗位负责什么业务、负责哪些代码，以及先读哪几份 README。每个岗位能改哪些文件、改了找谁，看 [docs/5_CICD/](docs/5_CICD/README.md) 里自己文件夹的 `code.svg`；C3 图上每个框也标着「负责：岗位」。

| 岗位 | 业务职责 | 负责的代码 | 先读 | 再读 | 常用资源 |
| --- | --- | --- | --- | --- | --- |
| **Researcher & PM** | 数据、因子和策略研究、回测；策略设定、上线和修订 | 数据ETL 全部、策略包、策略研究、回测、经济假设、调仓日、表现评估报告 | [数据ETL](src/oxs/etl/README.md)<br>[策略包](strategy/README.md) | [策略研究](src/oxs/research/README.md)<br>[仿真交易](src/oxs/simulation/README.md)<br>[经济假设](src/oxs/agent_hypothesis/README.md)<br>[Post-trade 风控](src/oxs/risk/post_trade/README.md) | 公有 gold、数据字典<br>回测报告、表现评估报告<br>dashboard `OXS-Strategy` |
| **Risk & Trader** | 下单前检查、回撤、对账、收益归因；订单、换月、成交质量 | Pre-trade 风控、Post-trade 风控、订单生成与提交、券商接口、IBKR 连接、每日仿真 | [Pre-trade 风控](src/oxs/risk/pre_trade/README.md)<br>[订单生成与提交](src/oxs/execution/README.md) | [Post-trade 风控](src/oxs/risk/post_trade/README.md)<br>[实盘交易](src/oxs/live/README.md)<br>[仿真交易](src/oxs/simulation/README.md) | TWS（手动交易用户名）<br>调仓请求记录、订单账本<br>收益归因、IBKR 对账表 |
| **Ops** | 命令、定时运行、deployment、AWS、CI；模块边界和接口 | 实盘的命令和运行流程、deployment 登记、任务锁和文件读写、策略加载、基金报告的代码、AWS 资源 | [实盘交易](src/oxs/live/README.md)<br>[AWS 资源](infra/README.md) | [任务运行与存储](src/oxs/runtime/README.md)<br>[策略加载](src/oxs/strategy_loader/README.md)<br>[基金](src/oxs/fund/README.md) | dashboard `OXS-Infra`<br>告警邮件<br>CloudWatch Logs |
| **Account Owner** | IBKR 账户、出入金、真实资金的最终决定 | 不负责代码；基金报告改了要确认 | [报告样例](docs/6_fund_record/README.md) | [基金](src/oxs/fund/README.md) | 募资报告、投资人对账单 |

报告长什么样见 [报告样例](docs/6_fund_record/README.md)。

## 4. 怎么提出改进

怎么提出改进指你认为某条业务规则不合理时，怎样把它变成一条能验收的改动。OXS 的待办和决定都记在 [docs/8_Project_Management/](docs/8_Project_Management/README.md)，改进建议也按那里的流程走：

1. **写清楚现状**：引用 README 第 02 节的规则或 C3 图上的步骤编号，例如"RB11 单笔名义金额超过 `max_order_notional` 就整次不下单"。
2. **写清楚问题**：用一个真实或示例的数字说明哪里不合理，例如某天的调仓请求记录。
3. **写清楚建议**：要改成什么规则，影响哪个步骤。
4. **写验收标准**：改完以后用什么检查它对了，例如"用 2026-12-14 的数据干跑，`failures` 为空、订单手数为 X"；能写成测试的，开发会把它写进测试。
5. **交给 Ops**：先把建议写进自己的 `idea.md`，确认后写成草案给大家讨论，再排进 PR。核心交易规则、风控上限、费用和交易安全的改动，都要先确认才动代码。

## 5. 读完要能回答的问题

读完你岗位的 README 和 C3 图后，你应该能回答：

1. 我的业务模块在整个系统中处于什么位置？（第 01 节）
2. 系统目前替我完成了哪些工作，具体是怎么做的？（第 02 节）
3. 我有哪些数据、指标、报告和工具可以使用？（第 03 节）
4. 我每天应该如何开展工作、分析结果及调查异常？（第 04 节）
5. 系统目前发展到了哪一步，还有哪些业务能力需要完善？（第 05 节）
6. 如果我认为现有业务逻辑不合理，如何提出改进需求及验收标准？（本文第 4 部分）
