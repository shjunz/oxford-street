# 实盘交易（oxs.live）

按调仓时间点给策略下单（rebalance），每个交易日收盘后评估表现（performance）。它把策略包、风控、订单生成和券商接口串成一次完整的调仓。现在只在 IBKR paper 账户上运行，真实资金暂不开放。

本文按从业务到技术的顺序分为 5 部分，技术索引附在文末：01. Business Overview、02. Business Workflow、03. Available Resources、04. Daily Operations、05. Current Status & Roadmap。

## 01. Business Overview

Business Overview 指这个模块替谁做什么、在整个系统的哪一步。

| 项目 | 内容 |
| --- | --- |
| 业务目标 | 让上线的策略按时、按规则、不重复地在账户里调仓，并每天给出可核对的表现 |
| 适用岗位 | Ops（主）、Risk & Trader；Researcher & PM 看它产出的记录 |
| 职责 | LC7 管理 deployment（哪个策略在哪个账户运行）；rebalance（RB1–RB5、RB7–RB15）；performance（PF1–PF9）；唯一连接 IBKR 的地方（RB2、RB7、RB8、RB14、PF1–PF4） |
| 不做的事 | 不跑回测和每日仿真（在 [仿真交易](../simulation/README.md)），只读它们保存的结果 |
| 什么时候运行 | AWS EventBridge 定时：每个调仓时间点一次 rebalance；每个交易日 16:15（芝加哥时间）一次 performance |

| 命令 | 一句话 | 谁运行 |
| --- | --- | --- |
| `rebalance` | 一次调仓：取数、算权重、风控、下单 | 定时；Ops 可以干跑 |
| `performance` | 收盘后核对成交、算盈亏、写报告 | 定时 |
| `status` | 看账户、持仓和最近的订单 | Ops |
| `halt` / `flatten` | 紧急撤单 / 撤单并平仓 | Ops |
| `deployment …` | 上线、暂停、停止、关闭 | Ops |
| `history` | 策略在每个 deployment 上的盈亏连起来 | Ops |
| `schedule` | 打印调仓时间点的定时表达式 | Ops |

### 谁负责哪个 component

下表列出本模块 C3 图上每个 component 由哪个岗位负责：负责的岗位可以直接改，别人要改先找它。改了计算规则、输出字段或函数接口，还要联系“改了找谁”里的岗位；只改内部写法不用。由 `make diagrams` 生成。

<!-- component-owners:start（make diagrams 从 workspace.dsl 生成，不要手改） -->
| C3 分组 | 状态 | 负责岗位 | 改了找谁 | component |
| --- | --- | --- | --- | --- |
| 命令行入口 | 已实现 | Ops | Risk & Trader | `__main__.py` |
| 运行流程 | 部分实现 | Ops | Risk & Trader | `workflow/workflow_rb.py` |
| 运行流程 | 部分实现 | Ops | Risk & Trader | `workflow/workflow_pf.py` |
| 运行流程 | 已实现 | Researcher & PM | — | `backtest_returns.py` |
| 运行流程 | 已实现 | Risk & Trader | Researcher & PM | `simulation_results.py` |
| deployment 登记 | 已实现 | Ops | Researcher & PM | `deployments.py` |
| 券商接口 | 已实现 | Ops | Risk & Trader | `brokers/__init__.py` |
| 券商接口 | 已实现 | Risk & Trader | Researcher & PM、Ops | `brokers/ibkr.py` |
| 券商接口 | 计划 | Risk & Trader | — | 订单类型扩展 |
<!-- component-owners:end -->

## 02. Business Workflow

Business Workflow 指 deployment 的生命周期、一次调仓和一次表现评估怎么走。

**场景和步骤**：本 container 的代码执行 [Workflow_LC](../../../docs/3_architecture/System_architecture/C2_Container/9_Workflows/1_Manual/LC_Lifecycle/Workflow_LC.svg) 的 LC7，[Workflow_RB](../../../docs/3_architecture/System_architecture/C2_Container/9_Workflows/3_AWS/RB_Rebalance/Workflow_RB.svg) 的 RB2、RB7.3、RB8、RB15，[Workflow_PF](../../../docs/3_architecture/System_architecture/C2_Container/9_Workflows/3_AWS/PF_Performance/Workflow_PF.svg) 的 PF3–PF5、PF7；编号和每一步的转移数据见 [workflow_registry.md](../../../docs/2_Core_Entity/Workflow_Entity/workflow_registry.md)。

![C3 实盘交易](../../../docs/3_architecture/System_architecture/C3_Component/live/C3-live.svg)

**接口**：代码文件之间、和别的 container 之间调用哪些函数，见 [API-live](../../../docs/3_architecture/System_architecture/C3_Component/live/API-live.svg)；每个函数的输入、输出和出错见 [接口目录](../../../docs/3_architecture/System_architecture/render/api/interface-catalogue.md)。

### deployment：策略在哪个账户上运行

deployment 指一个策略在一个账户上的一段运行，有自己的 id、账户、资金、开始和结束时间、配置版本和状态，登记在 `strategy/deployments.yaml`。

```mermaid
stateDiagram-v2
    [*] --> created: deployment create
    created --> active: activate（账户没被占）
    active --> paused: pause
    paused --> active: resume
    active --> stopped: stop
    paused --> stopped: stop
    stopped --> closed: close（先结算成功）
    closed --> [*]
```

- **一个账户一个 deployment**：同一时间只有一个 deployment 占着账户（状态 active、paused、stopped），同一账户的时间段不重叠；一个策略可以先后或同时部署到多个账户。
- **只有 active 会下单**：paused、stopped 只跑 performance。
- **paper 和 live**：每个 deployment 都要写 `mode`，paper 是 IBKR paper 账户（DU 开头），live 是真钱账户，没有默认值。一个账户只有一种 mode。现在只接受 paper，live 的 deployment 在开放真钱交易之前都会被拒绝。
- **账户 fence**：账户上记着现在占着它的 deployment。`rebalance --submit` 和 `performance` 先核对它，写的是别的 deployment 时不撤单、不下单；下单前再核对一次。所以切换以后，旧版本的任务也不能再下单。
- **切换（flat switch）**：`stop` 旧的 → `flatten --yes` 平仓（成交和手续费算旧 deployment 的）→ 收盘后 `performance --settle`：没有持仓、没有挂单、手续费都到了，就写结算记录并释放 fence → `close` 旧的 → `activate` 新的。

### rebalance：一次调仓

![一次 rebalance](../../../docs/3_architecture/System_architecture/C2_Container/9_Workflows/3_AWS/RB_Rebalance/Workflow_RB.svg)

- **执行日和信号日**：执行日是正在交易的交易日，收盘了就是下一个；信号日是执行日的前一个交易日。CME 期货的交易日是前一天 17:00 到当天 16:00（芝加哥时间）。
- **直接结束**：`--submit` 时没有到期的调仓时间点，或信号日不是调仓日。
- **停下不下单**：任何一条 [Pre-trade 风控](../risk/pre_trade/README.md) 不通过、品种没有可交易的合约，或限价单缺限价。
- **干跑和提交**：两者做同样的检查。干跑不撤单、不下单、不写持仓快照；`--submit` 要求 `paper.enabled: true` 且市场开盘。
- **每次都留记录**：每次运行（包括被拦下的）都写一份调仓请求记录 JSON。同一调仓时间点再跑会覆盖，但已经提交（submitted / partial）的记录只会被另一次已提交的记录覆盖。

`config.yaml` 填了对应的块，才有下面几项：

- **回撤降仓**（`drawdown`）：算出权重后，先按实盘回撤缩小全部目标权重，再做风控检查，规则见 [Post-trade 风控](../risk/post_trade/README.md)。记录里写 `drawdown`。
- **成本估算**（`costs`）：记录里写 `cost_estimate`，不拦单。
- **共享特征**（`features`）：记录里写读过的文件 `feature_inputs`；特征比已收盘的日线旧时写进 `notes`。

### performance：收盘后的表现评估

流程图见 [Post-trade 风控](../risk/post_trade/README.md) 第 01 节。

- **什么时候跑**：必须在收盘之后，要用收盘价和当天的成交。限价单在 `rebalance` 结束后可能还挂着，所以成交核对放在这里。
- **起始日**：最早一份已提交的调仓请求记录，或用 `--start` 指定。
- **策略每日盈亏、收益归因、报告**：算法见 [Post-trade 风控](../risk/post_trade/README.md)。
- **和回测对比**：只在 paper 账户读 `records/backtest-returns.csv`，这里不跑回测；只能对比到那次回测的最后一个交易日。每日仿真跑稳以后删掉这项对比。
- **和每日仿真对比**：performance 把两边都有的最后一个交易日写成日志 `comparison`（收益、回撤、收益差的原因、tracking error）和 `position_gap`（每个品种的持仓差），dashboard `OXS-Strategy` 第 05 节读它们；performance 早于每日仿真运行，所以晚一个交易日。
- **IBKR 对账**：每个交易日的 OXS 盈亏和 IBKR 账户净值的变化并排写进对账表。
- **收盘价**：交易过的合约每个交易日的收盘价保存在 `ibkr-closes.csv`，下次只向 IBKR 要还持有或新交易过的合约、从最后一个已存收盘价前 5 天起的收盘价，同一天的新值覆盖旧值。

### IBKR 能给什么、不能给什么

| 方面 | IBKR 的做法 | OXS 怎么处理 |
| --- | --- | --- |
| 时钟、交易日历 | API 没有交易日历 | 用 exchange_calendars 的交易所日历（CME、CBOT、NYMEX、COMEX 为 `CMES`，含提前收盘），时间取 Gateway 的服务器时间 |
| 订单去重 | 不保证 `orderRef` 唯一，几天后查不到已完成的订单 | 每笔订单发送前先写进订单账本，再跑时用账本和 IBKR 的订单一起判断 |
| 每日净值 | API 没有净值历史 | 每个交易日开盘后连接时记上一交易日收盘净值（`PreviousDayEquityWithLoanValue`），收盘后记当天的 `NetLiquidation`，只用于对账 |
| 持仓历史 | API 只有当前持仓 | 往持仓快照追加：下单前一组（价格 = 算手数用的最新价），收盘后一组（价格 = 收盘价） |
| 账户状态 | API 没有冻结之类的字段 | 连上 paper 账户即视为正常 |
| 保证金 | what-if 订单（不会成交）给出 `initMarginChange` | 下单前检查，见 Pre-trade 风控 |
| 只做 paper 的保护 | — | 账户号必须 DU / DF 开头，Gateway 登录的所有账户都必须是 paper 账户，否则拒绝连接 |
| 收盘价 | 到期月合约的 TRADES 日线 | 成交对比和盈亏用它 |

## 03. Available Resources

Available Resources 指你能用的记录、报告、dashboard 和命令。实盘的文件都在 S3 `strategy/{策略}/deployments/{id}/records/`（`deployments.yaml` 出现之前的 deployment 在 `strategy/{策略}/records/`），找 Ops 取。

| 资源 | 内容 | 文件或位置 |
| --- | --- | --- |
| 调仓请求记录 | 每次调仓一份：目标权重、检查结果、计划订单、提交结果（格式见技术索引） | `{执行日}T{时间点}-rebalance.json` |
| 订单账本、成交账本 | 每笔订单的状态，每笔成交的价格和手续费 | `ibkr-orders.json`、`ibkr-fills.json` |
| 净值账本、持仓快照、收盘价 | IBKR 账户净值；下单前和收盘后的持仓 | `ibkr-equity.csv`、`ibkr-positions.csv`、`ibkr-closes.csv` |
| 表现评估报告、每日盈亏、收益归因、对账表 | 见 [Post-trade 风控](../risk/post_trade/README.md) | `*-live-trading.pdf` 等 |
| deployment 登记 | 哪个策略在哪个账户、哪段时间、什么状态 | [strategy/deployments.yaml](../../../strategy/deployments.yaml) |
| dashboard `OXS-Strategy` | 每个 deployment 的收益、风控、执行、对账 | AWS console → CloudWatch → Dashboards |
| dashboard `OXS-Infra` | 每种任务的运行结果、耗时、成本、错误日志 | 同上 |
| 告警邮件 | task 失败、Gateway 掉线、调仓没有运行审计、回撤、费用 | 邮件，[I6 监控](../../../docs/3_architecture/Infra_architecture/I6_Monitoring/README.md) 第 1 节 |
| 运行时间图 | 每天几点触发、每个环节多长时间 | [docs/4_Deployed_Schedule/](../../../docs/4_Deployed_Schedule/README.md) |
| 命令 | 第 01 节的命令表 | Ops 运行 |

## 04. Daily Operations

Daily Operations 指每天的节奏、出问题时怎么查和恢复、谁能做什么。

**strategy_example 的一天（芝加哥时间，工作日）：**

| 时间 | 发生什么 |
| --- | --- |
| 08:15 | IB Gateway 启动并用 paper 用户名登录（paper 阶段只在时间窗口内运行） |
| 08:30–15:00 每 30 分钟 | rebalance `--submit`，一天 14 次 |
| 16:00 | CME 收盘 |
| 16:15 | performance |
| 16:45 | data_update |
| 17:35 | IB Gateway 停止 |

**每天：**

1. 早上看告警邮件：前一天有没有 task 失败、data_update 没跑完、调仓没有运行审计。
2. 看 `OXS-Infra` 第 01 节：每种任务的运行结果。
3. 看 `OXS-Strategy`：收益、回撤、被挡住的调仓、被拒的订单。

**出问题时：**

| 现象 | 怎么恢复 |
| --- | --- |
| Gateway 掉线或没登录 | 这一轮不下单（返回 2）；等 Gateway 重启，10 分钟窗口内可以手动重跑，过了就跳过这一轮 |
| rebalance、performance 运行中出错 | 同一个调仓时间点重新运行，不会重复下单 |
| 锁被占用（返回 1） | 同一账户有别的任务在跑；任务被强制杀掉时锁 60 分钟后自动过期 |
| 回撤告警 | 看报告和 `OXS-Strategy`；要停策略就 `deployment pause`（马上生效）或按切换流程 `stop` |
| 需要马上停止下单 | `halt`（撤掉全部挂单）、`flatten --yes`（撤单并平仓）、`deployment pause` |

全部故障模式见 [基础设施架构](../../../docs/3_architecture/Infra_architecture/README.md) 第 4 节。

**权限边界：**

| 人 | 能做什么 |
| --- | --- |
| Ops | 运行全部命令、部署、改 `deployments.yaml` |
| Risk & Trader | 用手动交易用户名在 TWS 手动调仓、撤单 |
| Researcher & PM | 用只读用户名在 TWS 盯盘，不能下单 |
| Account Owner | 出入金、管理用户名和权限 |
| IB Gateway | 用自动交易用户名，只给定时任务下单 |

## 05. Current Status & Roadmap

Current Status & Roadmap 指已经能用的功能、现在的限制和计划。

| 类别 | 内容 |
| --- | --- |
| 已实现 | deployment 生命周期、rebalance、performance、IBKR 账本、对账、紧急命令；2026-12-23 起 strategy_example 在 AWS prod 用 paper 账户定时运行 |
| 现有限制 | 只支持 IBKR paper 账户；没有报价的合约用历史日线的最近收盘价，用真实资金前改成取不到就不下单；performance 还和回测收益对比；每月费用超过 $3 的停用线时，schedule 会被自动停用（[Infra README](../../../docs/3_architecture/Infra_architecture/README.md) AD-47） |
| 计划 | 每个调仓时间点也跑一次表现评估（[草案](../../../docs/8_Project_Management/Draft/llx/rebalance_time_points.md)）；账户保证金和流动性字段、IBKR realizedPNL、订单状态变化事件、Flex 结单对账、订单类型扩展（草案：[账户字段](../../../docs/8_Project_Management/Draft/llx/account_fields_order_events.md)、[Flex](../../../docs/8_Project_Management/Draft/llx/flex_reconciliation.md)、[订单类型](../../../docs/8_Project_Management/Draft/llx/order_types.md)） |
| 待确认 | 一个 IBKR 账户跑多个策略时持仓怎么分（registry R8）；$3 停用线是否提高 |

提出改进的方法见 [新员工阅读导航](../../../README.md) 第 4 部分。

## 技术索引

### C4 代码图

![C4 实盘交易](../../../docs/3_architecture/System_architecture/C4_Code/C4-live.svg)

### 命令

```bash
python -m oxs.live 命令 策略名 [选项]
```

| 命令 | 选项 | 做什么 |
| --- | --- | --- |
| `rebalance` | `--deployment ID`、`--submit`、`--asof YYYY-MM-DD`、`--force` | 算计划订单，做下单前风控，写运行记录。默认干跑，不下单；`--submit` 提交到 deployment 的 paper 账户；`--asof` 用过去某个信号日干跑；`--force` 不是调仓日也照跑 |
| `performance` | `--deployment ID`、`--start YYYY-MM-DD`、`--settle` | 收盘后核对成交，写表现评估报告 PDF 和 IBKR 对账表；`--settle` 检查 deployment 能不能关闭 |
| `status` | `--deployment ID` | 看账户、持仓和最近的订单 |
| `schedule` | — | 打印每个调仓时间点的 EventBridge Scheduler cron 表达式和时区 |
| `halt` | `--deployment ID` | 撤销 deployment 账户里的全部未成交订单 |
| `flatten` | `--deployment ID`、`--yes`（必填） | 撤单并清空 deployment 账户的全部持仓 |
| `history` | — | 把策略每个 deployment 在自己时间段内的盈亏连起来，写 `records/lifetime-pnl.csv` |
| `deployment` | `list`、`create ID 策略名 账户 --mode paper|live [--capital] [--start]`、`activate`、`pause`、`resume`、`stop`、`close ID` | 查看、新建和切换 deployment，改的是 `strategy/deployments.yaml` |

`--deployment` 不填时用这个策略唯一在运行的 deployment；有两个以上时必须填，不会默认用某个账户。回测是另一个命令，见 [oxs.simulation](../simulation/README.md)。

### 第一次使用 IBKR

1. 在 IBKR 账户管理里开 paper 账户，记下 DU 开头的账户号
2. 运行 IB Gateway（或 TWS），用 paper 账户登录；在 Configure → API → Settings 里勾选 Enable ActiveX and Socket Clients，取消 Read-Only API，端口与 `IBKR_账户名_PORT` 一致
3. .env 里加 `IBKR_账户名_ACCOUNT_ID=DU...`，config.yaml 改 `paper.broker: ibkr`
4. 先跑 `status`，再跑一次 dry run 的 `rebalance`，核对价格和订单后再 `--submit`

IB Gateway 每天会自动重启，每周需要重新登录，paper 账户一般不需要两步验证。

| 方面 | IBKR |
| --- | --- |
| 连接 | 先运行 TWS 或 IB Gateway 并登录 paper 账户，ib_async 走本机 socket |
| 账户配置（环境变量或 .env） | `IBKR_账户名_ACCOUNT_ID`（必填，DU 开头）；可选 `_HOST`（127.0.0.1）、`_PORT`（4002 = Gateway paper，TWS paper 是 7497）、`_CLIENT_ID`（1）、`_MARKET_DATA_TYPE`（3 = 有实时订阅用实时，否则 15 分钟延迟） |
| 合约 | 只做期货：持仓、价格、订单都以到期月合约的 `conId` 为键（gold 的 `instrument_id`） |
| 订单类型 | `paper.order_type: market` 发 `orderType=MKT`，`moc` 发 `orderType=MOC`，`limit` 发 `orderType=LMT`（`lmtPrice` = 订单的 `limit_price`）；`client_order_id` 写在 `orderRef` |
| 保证金 | 下单前对每笔订单发 what-if 订单，把 `initMarginChange` 加起来，加上账户现在的 `InitMarginReq` 和 `paper.limits.max_margin × capital` 比 |
| 每日净值 | 收盘后、重新开盘前（CME 周一到周四是 16:00–17:00 芝加哥时间）连接再记当天的 `NetLiquidation`；每个交易日都有定时任务连接，所以不缺天 |
| 持仓快照 | `ibkr-positions.csv` 只增不改，写完立刻上传 S3：`rebalance --submit` 下单前写一组，`slot` = 调仓时间点；`performance` 在当天收盘后写一组，`slot` 留空，还没上线也写，当天没收盘不写。品种池里没有持仓的品种写 `qty` = 0；没有价格的合约不写，在运行记录的 `notes` 或终端里说明 |
| 能否做空 | 期货都能做空；合约没到期且 IBKR 认得就算可交易 |
| 新增券商 | 在 `brokers/` 下加一个实现 [Broker 接口](../broker_interface/base.py)的文件，再在 `make_broker` 和 [oxs.broker_interface](../broker_interface/README.md) 的 `BROKERS` 里登记，其他代码不用改 |

### 调仓请求记录的格式

文件名 `records/执行日T时间点-rebalance.json`，例如 `2026-12-14T1445-rebalance.json`：

```json
{
  "strategy": "strategy_example",
  "mode": "dry_run",                 // dry_run 或 submit
  "signal_session": "2026-12-11",    // 算权重用的那一行日线
  "exec_session": "2026-12-14",      // 执行日
  "slot": "14:45",                   // 调仓时间点（rebalance.timezone）
  "run_at": "2026-12-14T15:50:02-05:00",
  "status": "dry_run",               // dry_run / blocked / submitted / partial（有订单被拒）
  "failures": [],                    // 没通过的风控检查，非空即不下单
  "notes": [],                       // 去掉的品种、跳过的小额交易等
  "targets": {"CONTFUT:MES:CME": 0.3},
  "orders": [{"instrument_id": "793356225", "symbol": "MESH7", "side": "buy", "qty": 13,
              "client_order_id": "strategy_example-2026-12-14T1445-MESH7-open",
              "target_weight": 0.3, "reason": "open", "multiplier": 5.0, "limit_price": null}],
  "margin": {"init_before": 0.0, "init_change": 32067.0, "equity_with_loan": 1001714.97},
  "submitted": [],                   // --submit：每个订单的 client_order_id 和提交结果
  "turnover": 0.4766,                // 本次换手率（名义金额）
  "data_as_of": "2026-12-14T20:50:01+00:00",
  "gold_inputs": [{"key": "gold/daily_bar/year=2026/daily_bar.parquet", "version_id": null},
                  {"key": "gold/instrument/instrument.parquet", "version_id": null}]
}
```

字段的完整定义见 [run-record.schema.json](../../../docs/3_architecture/Data_architecture/D3_physical/schemas/run-record.schema.json)。

### AWS 定时运行

IBKR 需要一个 IB Gateway 服务，任务在 VPC 内连它，由它转发到 IBKR；paper 阶段它只在任务前后的时间窗口内运行（基础设施架构 AD-55）。规格、网络、security group、IAM role、密钥和存储配置见 [基础设施架构](../../../docs/3_architecture/Infra_architecture/README.md)。

![AWS 定时运行：IBKR](../../../docs/3_architecture/Infra_architecture/I2_Compute/I2-compute.svg)

- **触发**：EventBridge Scheduler 发两种请求，每个请求启动一次 ECS Fargate 任务：
  - **实盘调仓请求**：运行 `rebalance --submit`。config.yaml `rebalance.times` 的每个时间点一条 EventBridge Scheduler schedule（`python -m oxs.live schedule 策略名` 打印 cron 表达式和时区），所以可以一天调仓多次，两个时间点最短相隔 5 分钟（AD-57）。同一个时间点可以重发（例如失败后重试），已发出的订单不会再发。cron 表达不了"每月 / 每周最后一个交易日"（遇到节假日会错开），所以规则每个工作日都触发，由 `rebalance` 按 config.yaml 的 `rebalance.days` 判断：不是调仓日就直接结束
  - **实盘表现评估请求**：运行 `performance`。每个交易日一次，必须在收盘之后：要用收盘价和当天的成交，并记下当天净值和收盘后的持仓
- **数据**：Fargate 任务的磁盘在任务结束后清空，所以共享数据（bronze、公有 gold）和 `records/` 长期存在 S3：(1) 任务开始时从 S3 下载 deployment 文件夹的 `records/` 到 container 磁盘（config.yaml 和代码用 image 里的），行情数据直接读写 S3 上的公有 gold，策略文件夹里不保存数据；(2) runner 像在本机一样运行；(3) runner 结束后（无论下单成功、被拦下还是报错）把 `records/` 上传回 S3。在本机跑之前也要先同步一次 `records/`
- **连接设置和密钥**：作为环境变量注入任务（`IBKR_账户名_ACCOUNT_ID / _HOST / _PORT / _CLIENT_ID`，`_HOST` 是 Gateway 的固定 private DNS name `ib-gateway.oxs.local`）；存在哪里、谁能读见[基础设施架构](../../../docs/3_architecture/Infra_architecture/I5_Security/README.md) I5 安全
- **日志**：任务和 Gateway 的输出写进 CloudWatch Logs，要长期留的运行记录、运行审计在 S3；alarm 见[I6 监控](../../../docs/3_architecture/Infra_architecture/I6_Monitoring/README.md) 第 1 节，日志保留期见第 5.6 节
- **策略 metric**：`rebalance --submit` 每一轮打印 `RebalanceFailed`，`performance` 打印 `DailyPnl`、`CumulativeReturn`、`Drawdown`，各一行 JSON 日志，变成 dashboard `OXS-Strategy` 的图和回撤 alarm；本机运行时不打印
- **账本同步**：`records/` 里的 `ibkr-orders.json`、`ibkr-fills.json`、`ibkr-equity.csv` 和 `ibkr-positions.csv` 在任务开始时下载，每次写完立刻上传，结束时再补传没传上的。丢了会重复下单，或缺成交、净值、持仓记录
- **登录**：Gateway 没登录时 runner 连不上，会报错退出、不下单。paper 账户一般没有两步验证；真钱账户大约每周要在 IBKR Mobile 上批准一次登录

存储后端由进程环境变量 `OXS_S3_BUCKET` 决定：有值就读写这个 S3 bucket，没有就用本机文件。S3 的读写在 [storage.py](../runtime/storage.py)，任务开始和结束的步骤在 [task.py](../runtime/task.py)：

- **依赖**：S3 后端要装 `aws` extra（`uv sync --extra live --extra aws`），代码版本从 `OXS_GIT_SHA` 读，没有就用仓库的 HEAD。`oxs` image 只装这些依赖，不装 `research` extra（AD-58），所以 live、etl、simulation、risk、execution、runtime 和策略包都不能导入 `oxs.research`、scipy、statsmodels、numba。
- **rebalance、performance**：先拿 deployment 账户的任务锁 `accounts/账户/_meta/lock`，再取回 deployment 文件夹的 `records/`；结束时保存文件、写运行审计、删除锁。锁被别的任务占用时直接退出，返回 1；出错时返回 2。
- **status、halt、flatten**：只取回 `records/`，不拿锁、不上传，S3 不通时用本机的记录。
- **本机的记录**：取回时，和 S3 不同的本机文件改名为 `{文件名}.bak` 留在原处。

### deployment 的文件

- **记录**：每个 deployment 的 `records/` 和 `_meta/` 在 `strategy/策略名/deployments/ID/`，订单号前缀是 deployment id。`deployments.yaml` 出现之前的 deployment 的 id 就是策略名、文件夹就是策略文件夹，原有的记录和订单号都不变；它的开始时间未知，记为 null，配置版本记为 UNKNOWN。
- **mode**：会写进策略的 `paper.mode`；run record、audit 和结算记录里的 `trading_mode` 就是这个 mode。账户 fence 也记着 mode，mode 不同的 deployment 不能接手。
- **账户 fence**：`accounts/账户/_meta/deployment.json`，在账户锁里读写。
- **切换的部署步骤**：`deployment stop` 后和 `deployment activate` 后都要 deploy `oxs-compute`，完整步骤见 [I6 监控](../../../docs/3_architecture/Infra_architecture/I6_Monitoring/README.md) 第 2 节。
- **策略全部历史**：`history` 只取每个 deployment 自己时间段内的盈亏，同一账户上其他策略的时间段不算进来。

### 策略加载

RB1 读取并校验策略配置的 `loader.py` 在 [oxs.strategy_loader](../strategy_loader/README.md)，和 [oxs.simulation](../simulation/README.md) 共用一份。
