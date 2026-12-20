# oxs.live：实盘交易（C3）

入口是 `python -m oxs.live 命令 策略名`（[__main__.py](__main__.py)）。上级架构图（C1、C2）见 [根目录 README](../../../README.md#架构c4)。

| 命令 | 选项 | 做什么 |
| --- | --- | --- |
| `rebalance` | `--submit`、`--asof YYYY-MM-DD`、`--force` | 做 pre-trade 风控、算计划订单，写运行记录 JSON（不跑回测）。默认干跑，不下单；`--submit` 提交到 `paper.broker` 的 paper 账户；`--asof` 用过去某个信号日干跑；`--force` 不是调仓日也照跑 |
| `status` | — | 账户、持仓和最近的订单 |
| `performance` | `--start YYYY-MM-DD` | **Post-trade，收盘后定时运行（实盘表现评估请求）**：核对成交，写表现评估报告 PDF 到 `records/`（实盘收益、成交质量；paper 账户另和已保存的回测收益对比，见第 3 节） |
| `halt` | — | 撤销全部未成交订单 |
| `flatten` | `--yes`（必填） | 撤单并清空全部持仓 |

回测不在这里：它是独立的命令 `python -m oxs.simulation backtest 策略名`，由 Quant Developer 在 paper 阶段手动运行（[oxs.simulation](../simulation/README.md)）。oxs.live 和 oxs.simulation 互不调用；两边都要用的 `loader.py` 各放一份，内容相同，要一起改。

图由 [docs/C4_Architecture/workspace.dsl](../../../docs/C4_Architecture/workspace.dsl) 生成，改图请改这个文件，然后运行 `make diagrams`。

## 1. 组件（C3）

![C3 Live trading](../../../docs/C4_Architecture/live/C3-live.svg)

C4 代码（`make diagrams` 从 .py 文件自动生成：每个文件的公开函数和类，虚线箭头 = import）：

![C4-live](../../../docs/C4_Architecture/live/C4-live.svg)

| 文件 | 职责 |
| --- | --- |
| [__main__.py](__main__.py) | 命令行入口，解析参数后调用 runner |
| [runner.py](runner.py) | 每个命令的步骤；rebalance 按顺序调用 [oxs.risk](../risk/README.md) pre_trade 和 [oxs.execution](../execution/README.md)，performance 调用 oxs.risk post_trade |
| [loader.py](loader.py) | 读取并校验 `strategy/{name}/config.yaml`，导入策略的 `data.py` 和 `weights.py` |
| [brokers/](brokers/__init__.py) | **唯一连接券商的地方**，按 config.yaml `paper.broker` 选一个：账户、持仓、价格、下单、净值和成交都通过它（见第 5 节） |
| [brokers/base.py](brokers/base.py) | 所有券商共用的记录（`OrderIntent`、`AccountState`、`AssetInfo`、`MarketClock`、`OrderRecord`）和 `Broker` 接口；runner、oxs.execution、oxs.risk 只认这些 |
| [brokers/ibkr.py](brokers/ibkr.py) | `IBKRBroker`：IBKR paper，经 TWS / IB Gateway（ib_async） |

## 2. 一次 rebalance（动态图）

![一次 rebalance](../../../docs/C4_Architecture/live/C3-live-rebalance.svg)

`rebalance` 由 `runner.py` 的 `rebalance` 依次执行（C4）：

| 步骤 | 文件 | 函数 | 做什么 |
| --- | --- | --- | --- |
| 0 | loader.py | `load_strategy` | 读 config.yaml（含 paper 块），检查必填字段，导入 data.py 和 weights.py |
| 1 | runner.py、brokers/；oxs/execution/rebalance_schedule.py | `_pick_sessions`、`_pick_slot`、`clock`、`sessions` | 读券商时钟和品种池交易所的日历（CME 期货用 `CMES`：前一天 17:00 到当天 16:00 芝加哥时间），定出执行日（正在交易的交易日，收盘了就是下一个）、信号日（执行日的前一个交易日）和调仓时间点（slot） |
| 2 | oxs/execution/rebalance_sessions.py | `execution_rebalance_sessions` | `--submit` 时没有到期的调仓时间点就结束；信号日不是调仓日（按 config.yaml `rebalance.days`）也结束 |
| 3 | 策略的 data.py、weights.py | `_strategy_weights`：`fetch`、`compute` | 补下载并读公有 gold 到运行时刻为止的日线（包括执行日当天到目前为止的那一根），算出每个交易日的权重 |
| 4 | brokers/；oxs/risk/pre_trade/data_freshness.py、weight_limits.py、previous_round.py、account_status.py；oxs/execution/futures_contracts.py | `_signal_weights`：`risk_input_data`、`risk_weights`；`risk_previous_round`；`_account_snapshot`：`execution_trade_contracts`；`risk_account`、`risk_previous_round_check` | 取最后一行的非零权重；核对更早的调仓时间点和交易日的订单（--submit 且 paper.enabled 时撤掉没成交的单，未成交比例写进记录）；按换月规则选每个品种的到期月合约；读账户、持仓、合约能否交易、最新价；`--submit` 时把持仓快照写进 `records/ibkr-positions.csv`（dry run 不写）；数据不新鲜、权重超限、品种没有可交易的合约、账户不正常、撤单后仍有挂单就停 |
| 5 | oxs/risk/pre_trade/order_limits.py、margin_limits.py；oxs/execution/tradable_assets.py、order_plan.py | `_plan`：`execution_remove_invalid_assets`、`execution_plan_orders`；`_limit_prices`、`execution_limit_prices`；`execution_turnover`；然后 `risk_orders`、`margin`、`risk_margin` | 用第 4 步的账户快照：算出整数手的买卖（先卖后买，换月的旧合约平仓）；`limit` 时填上按 `min_tick` 取整的限价；用 IBKR what-if 订单估算下单后的初始保证金；缺限价、订单数 / 名义金额 / 换手超限、IBKR 拒绝订单类型、保证金超过 `max_margin × capital` 就停 |
| 6 | runner.py | `_write_record` | **dry run**（不加 --submit）或被拦下：写运行记录 JSON，不下单 |
| 7 | oxs/execution/order_submit.py、brokers/ | `execution_submit_gate`、`execution_submit`、`submit` | **paper trading**（--submit）：确认 paper.enabled、市场开盘；`paper.order_type` 是 `moc` 时还要离收盘超过 moc_cutoff_minutes；`orders_with_prefix` 跳过今天已发过的订单，再用 `submit` 按 `paper.order_type` 逐笔提交（`market` 市价单、`moc` 收盘市价单或 `limit` 限价单），然后写运行记录 JSON。**live trading**（真实资金）暂不实现 |

每次运行（包括被拦下的）都写一条运行记录 JSON：`records/执行日T时间点-rebalance.json`（例如 `2026-12-14T1445-rebalance.json`）。dry run 和 --submit 的文件名相同，里面的 `mode` 区分干跑和提交。干跑不会覆盖同一调仓时间点已经提交（submitted / partial）的记录。

成交核对（post-trade）不在 rebalance 里：限价单在这次运行结束后可能还在挂着。它由收盘后的 `performance` 完成（第 3 节）。

运行记录 JSON（同一调仓时间点再跑会覆盖）：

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
  "gold_inputs": [{"key": "gold/daily_bar/year=2026/daily_bar.parquet", "version_id": null}]
}
```

## 3. Post-trade：收盘后核对成交（performance）

```mermaid
flowchart LR
    A["① 起始日<br/><small>首份已提交记录</small>"]
    B["② 策略盈亏<br/><small>持仓、成交、手续费</small>"]
    C["③ 已保存的回测收益<br/><small>仅 paper 账户</small>"]
    D["④ 成交质量<br/><small>成交价 vs 收盘价</small>"]
    P(["⚙️ oxs.live performance"])
    LIVE[["📄 live-trading.pdf"]]
    A & B & C & D --> P --> LIVE
```

- **① 起始日**：`records/` 里最早一份已提交的 `-rebalance.json`，或用 `--start` 指定
- **② 策略盈亏**：只用本策略的成交算，不用账户净值（账户净值还会随基础货币汇率、出入金和同账户的其他策略变化）。全部是美元，从第一次成交的当天算起，由 [oxs.risk.post_trade](../risk/README.md) 的 `risk_strategy_pnl` 计算：
  - 每日盈亏 = 昨日持仓手数 ×（今日收盘价 − 昨日收盘价）× 合约乘数 + 当日成交手数 ×（今日收盘价 − 成交价）× 合约乘数 − 手续费
  - 每日收益 = 每日盈亏 ÷ `paper.capital`
  - 缺手续费、缺收盘价，或由成交推出的持仓和账户不一致（例如运行过 `flatten`、在 TWS 手动交易过）时，终端和 PDF 里写 `WARNING`
- **③ 已保存的回测收益**：只在 paper 账户读 `records/backtest-returns.csv`（最近一次手动回测写的，[oxs.simulation](../simulation/README.md)），这里不跑回测。只能对比到那次回测的最后一个交易日，要延长就重跑回测；没有这个文件时报告只有实盘收益和成交质量
- **④ 成交质量**：GET 本策略订单和每日收盘价，对比成交价与收盘价（[oxs.risk.post_trade](../risk/README.md) 的 `risk_fills`）

PDF 由 `oxs/risk/post_trade/live_report.py` 的 `write_live_report` 写。上线后每个交易日收盘后定时运行一次（第 4 节），也可以在本机手动运行。

| PDF | 谁生成 | 何时 | 内容 |
| --- | --- | --- | --- |
| `最后交易日-backtest_IS-起止_OOS-起止.pdf` | `python -m oxs.simulation backtest`（oxs.simulation） | paper 阶段，Quant Developer 手动运行 | 回测报告：历史回测（IS / Embargo / OOS） |
| `最后交易日-live-trading.pdf` | performance（oxs.risk.post_trade） | 上线后每个交易日收盘后 | 表现评估报告：实盘收益、成交质量；paper 账户另和已保存的回测对比 |

## 4. 部署：AWS 定时运行

IBKR（`paper.broker: ibkr`）需要一个常驻的 IB Gateway 服务，runner 在 VPC 内网连它，由它转发到 IBKR。

![AWS 定时运行：IBKR](../../../docs/C4_Architecture/C2-deployment-ibkr.svg)

- **触发**：EventBridge Scheduler 发两种请求，每个请求启动一次 ECS Fargate 任务：
  - **实盘调仓请求**：运行 `rebalance --submit`。config.yaml `rebalance.times` 的每个时间点一条 EventBridge Scheduler 规则（`python -m oxs.live schedule 策略名` 打印 cron 表达式和时区），所以可以一天调仓多次。同一个时间点可以重发（例如失败后重试），但只下一次单（见“重复运行”）。cron 表达不了"每月 / 每周最后一个交易日"（遇到节假日会错开），所以规则每个工作日都触发，由第 2 步按 config.yaml 的 `rebalance.days` 判断：不是调仓日就直接结束
  - **实盘表现评估请求**：运行 `performance`（post-trade：核对当天的成交，写表现评估报告）。每个交易日一次，必须在收盘之后：要用收盘价和当天的成交，并记下当天净值和收盘后的持仓
- **数据**：Fargate 任务的磁盘在任务结束后清空，所以共享数据（bronze、公有 gold）和 `records/` 长期存在 S3：① 任务开始时从 S3 下载 `strategy/策略名/records/` 到容器磁盘（config.yaml 和代码用镜像里的），行情数据直接读写 S3 上的公有 gold，策略文件夹里不保存数据。两种请求都要读 `records/`：实盘调仓请求在 IBKR 下要读 `records/ibkr-orders.json` 去重、往 `ibkr-equity.csv` 写净值、往 `ibkr-positions.csv` 写持仓；实盘表现评估请求要读调仓请求记录 JSON（`-rebalance.json`）和两个 IBKR 账本；② runner 像在本机一样运行；③ runner 结束后（无论下单成功、被拦下还是报错）把 `records/` 上传回 S3；下次运行时数据更新按下载记录仍然只增量下载。在本机跑之前也要先同步一次 `records/`
- **密钥**：存在 Secrets Manager，作为环境变量注入，不用 .env。`IBKR_账户名_ACCOUNT_ID / _HOST / _PORT` 注入任务（`_HOST` 是 Gateway 服务的内网地址），IBKR 用户名、密码注入 Gateway 服务；行情数据也经 Gateway 下载，不需要另外的数据 API key
- **重复运行**：同一个调仓时间点跑两次不会重复下单（订单的 `client_order_id` 相同，已发出的会跳过）
- **IBKR 额外要求**：
  - **常驻 Gateway**：一个 ECS 服务（desired count = 1）运行 IB Gateway + IBC 镜像，一直保持登录；每天自动重启的时间设在收盘后、实盘表现评估请求之后，避开实盘调仓请求。Gateway 只放行 VPC 内网连接，不暴露公网
  - **账本同步**：`records/` 里的 `ibkr-orders.json`、`ibkr-fills.json`、`ibkr-equity.csv` 和 `ibkr-positions.csv` 在任务开始时下载，每次写完立刻上传，结束时再补传没传上的（见“数据”）。丢了会重复下单，或缺成交、净值、持仓记录
  - **登录**：Gateway 没登录时 runner 连不上，会报错退出、不下单。paper 账户一般没有两步验证；真钱账户大约每周要在 IBKR Mobile 上批准一次登录（见第 5 节）

存储后端由进程环境变量 `OXS_S3_BUCKET` 决定：有值就读写这个 S3 桶，没有就用本机文件。S3 的读写在 [storage.py](../storage.py)，任务开始和结束的步骤在 [task.py](../task.py)：

- **依赖**：S3 后端要装 `aws` extra（`uv sync --extra live --extra aws`），代码版本从 `OXS_GIT_SHA` 读，没有就用仓库的 HEAD。
- **rebalance、performance**：先拿这个策略的任务锁，再取回 `records/`；结束时保存文件、写运行审计、删除锁。锁被别的任务占用时直接退出，返回 1；出错时返回 2。
- **status、halt、flatten**：只取回 `records/`，不拿锁、不上传，S3 不通时用本机的记录。
- **本机的记录**：取回时，和 S3 不同的本机文件改名为 `{文件名}.bak` 留在原处。

## 5. 券商：IBKR

config.yaml 里 `paper.broker: ibkr`（目前唯一的券商，不填即 ibkr）。runner 通过 `make_broker` 拿到券商对象，只调用 [brokers/base.py](brokers/base.py) 里 `Broker` 接口的方法，所以换券商不用改 runner、oxs.execution 和 oxs.risk。新增券商：在 `brokers/` 下加一个实现同样方法的文件，再在 `make_broker` 和 `BROKERS` 里登记。

| 方面 | IBKR |
| --- | --- |
| 连接 | 先运行 TWS 或 IB Gateway 并登录 paper 账户，ib_async 走本机 socket |
| 账户配置（环境变量或 .env） | `IBKR_账户名_ACCOUNT_ID`（必填，DU 开头）；可选 `_HOST`（127.0.0.1）、`_PORT`（4002 = Gateway paper，TWS paper 是 7497）、`_CLIENT_ID`（1）、`_MARKET_DATA_TYPE`（3 = 有实时订阅用实时，否则 15 分钟延迟） |
| 只做 paper 的保护 | 账户号必须 DU / DF 开头，且 Gateway 登录的所有账户都必须是 paper 账户，否则拒绝连接 |
| 时钟、交易日历 | 没有这类接口：用 exchange_calendars 里品种池交易所的日历（CME、CBOT、NYMEX、COMEX 为 `CMES`，含提前收盘），时间取 Gateway 的服务器时间 |
| 合约 | 只做期货：持仓、价格、订单都以到期月合约的 `conId` 为键（gold 的 `instrument_id`） |
| 订单类型 | `paper.order_type: market` 发 `orderType=MKT`，`moc` 发 `orderType=MOC`（CME 期货不支持，what-if 会拦下），`limit` 发 `orderType=LMT`（`lmtPrice` = 订单的 `limit_price`）；`client_order_id` 写在 `orderRef` |
| 保证金 | 下单前对每笔订单发 what-if 订单（不会成交），把 `initMarginChange` 加起来，加上账户现在的 `InitMarginReq` 和 `paper.limits.max_margin × capital` 比 |
| 不重复下单 | IBKR 不保证 `orderRef` 唯一，而且几天后就查不到已完成的订单，所以每笔订单**发送前**先写进 `records/ibkr-orders.json`，再跑时这里或 IBKR 有同一个 id 就跳过 |
| 每日净值（只用于对账，不算策略收益） | API 没有净值历史：每次在交易日开盘后连接时，把上一交易日收盘净值（`PreviousDayEquityWithLoanValue`）记进 `records/ibkr-equity.csv`，收盘后、重新开盘前（CME 周一到周四是 16:00–17:00 芝加哥时间）连接再记当天的 `NetLiquidation`。每个交易日都有定时任务连接，所以不缺天 |
| 持仓快照 | API 只有当前持仓，没有历史，所以往 `records/ibkr-positions.csv` 追加（只增不改，写完立刻上传 S3）：`rebalance --submit` 下单前写一组，`slot` = 调仓时间点，价格 = 算手数用的最新价；`performance` 在当天收盘后写一组，`slot` 留空，价格 = 当天收盘价，还没上线也写，当天没收盘不写。品种池里没有持仓的品种写 `qty` = 0；没有价格的合约不写，在运行记录的 `notes` 或终端里说明。字段见[数据字典](../../../docs/D4_architecture/D2_logical/data-dictionary.csv) |
| 能否做空 | 期货都能做空；合约没到期且 IBKR 认得就算可交易 |
| 成交对比用的收盘价 | 到期月合约的 IBKR TRADES 日线（全部交易时段） |
| 账户状态 | API 没有这些字段：连上 paper 账户即视为正常 |

IBKR 第一次使用：
1. 在 IBKR 账户管理里开 paper 账户，记下 DU 开头的账户号
2. 运行 IB Gateway（或 TWS），用 paper 账户登录；在 Configure → API → Settings 里勾选 Enable ActiveX and Socket Clients，取消 Read-Only API，端口与 `IBKR_账户名_PORT` 一致
3. .env 里加 `IBKR_账户名_ACCOUNT_ID=DU...`，config.yaml 改 `paper.broker: ibkr`
4. 先跑 `status`，再跑一次 dry run 的 `rebalance`，核对价格和订单后再 `--submit`

IB Gateway 每天会自动重启，每周需要重新登录（paper 账户一般不需要两步验证）；无人值守部署通常用 IBC 自动登录。
