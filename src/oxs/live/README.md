# oxs.live：实盘交易

按调仓时间点给策略下单，收盘后评估表现。现在只支持 IBKR paper 账户，真实资金暂不实现。

## C3 Component

![C3 实盘交易](../../../docs/C4_System_architecture/live/C3-live.svg)

### 一次 rebalance

![一次 rebalance](../../../docs/C4_System_architecture/live/C3-live-rebalance.svg)

## C4 Code

![C4 实盘交易](../../../docs/C4_System_architecture/live/C4-live.svg)

## 运行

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

`--deployment` 不填时用这个策略唯一在运行的 deployment；有两个以上时必须填，不会默认用某个账户。

回测是另一个命令，见 [oxs.simulation](../simulation/README.md)。

### 第一次使用 IBKR

1. 在 IBKR 账户管理里开 paper 账户，记下 DU 开头的账户号
2. 运行 IB Gateway（或 TWS），用 paper 账户登录；在 Configure → API → Settings 里勾选 Enable ActiveX and Socket Clients，取消 Read-Only API，端口与 `IBKR_账户名_PORT` 一致
3. .env 里加 `IBKR_账户名_ACCOUNT_ID=DU...`，config.yaml 改 `paper.broker: ibkr`
4. 先跑 `status`，再跑一次 dry run 的 `rebalance`，核对价格和订单后再 `--submit`

IB Gateway 每天会自动重启，每周需要重新登录，paper 账户一般不需要两步验证。

### AWS 定时运行

这是已经决定的设计，还没部署。IBKR 需要一个 IB Gateway 服务，任务在 VPC 内连它，由它转发到 IBKR；paper 阶段它只在任务前后的时间窗口内运行（基础设施架构 AD-55）。规格、网络、security group、IAM role、密钥和存储配置见 [基础设施架构](../../../docs/I_Infra_architecture/README.md)。

![AWS 定时运行：IBKR](../../../docs/C4_System_architecture/C2-deployment-ibkr.svg)

- **触发**：EventBridge Scheduler 发两种请求，每个请求启动一次 ECS Fargate 任务：
  - **实盘调仓请求**：运行 `rebalance --submit`。config.yaml `rebalance.times` 的每个时间点一条 EventBridge Scheduler schedule（`python -m oxs.live schedule 策略名` 打印 cron 表达式和时区），所以可以一天调仓多次，两个时间点最短相隔 5 分钟（AD-57）。同一个时间点可以重发（例如失败后重试），已发出的订单不会再发。cron 表达不了"每月 / 每周最后一个交易日"（遇到节假日会错开），所以规则每个工作日都触发，由 `rebalance` 按 config.yaml 的 `rebalance.days` 判断：不是调仓日就直接结束
  - **实盘表现评估请求**：运行 `performance`（post-trade：核对当天的成交，写表现评估报告）。每个交易日一次，必须在收盘之后：要用收盘价和当天的成交，并记下当天净值和收盘后的持仓
- **数据**：Fargate 任务的磁盘在任务结束后清空，所以共享数据（bronze、公有 gold）和 `records/` 长期存在 S3：① 任务开始时从 S3 下载 `strategy/策略名/records/` 到 container 磁盘（config.yaml 和代码用 image 里的），行情数据直接读写 S3 上的公有 gold，策略文件夹里不保存数据。两种请求都要读 `records/`：实盘调仓请求在 IBKR 下要读 `records/ibkr-orders.json` 去重、往 `ibkr-equity.csv` 写净值、往 `ibkr-positions.csv` 写持仓；实盘表现评估请求要读调仓请求记录 JSON（`-rebalance.json`）和两个 IBKR 账本；② runner 像在本机一样运行；③ runner 结束后（无论下单成功、被拦下还是报错）把 `records/` 上传回 S3；下次运行时数据更新按下载记录仍然只增量下载。在本机跑之前也要先同步一次 `records/`
- **连接设置和密钥**：作为环境变量注入任务（`IBKR_账户名_ACCOUNT_ID / _HOST / _PORT / _CLIENT_ID`，`_HOST` 是 Gateway 的固定 private DNS name `ib-gateway.oxs.local`）；存在哪里、谁能读见[基础设施架构](../../../docs/I_Infra_architecture/README.md) 的 I3
- **日志**：任务和 Gateway 的输出写进 CloudWatch Logs，要长期留的运行记录、运行审计在 S3；alarm 见[基础设施架构](../../../docs/I_Infra_architecture/README.md) 第 5.5 节，日志保留期见第 5.6 节
- **策略 metric**：`rebalance --submit` 每一轮打印 `RebalanceFailed`，`performance` 打印 `DailyPnl`、`CumulativeReturn`、`Drawdown`，各一行 JSON 日志，变成 dashboard `OXS-Strategy` 的图和回撤 alarm（[基础设施架构](../../../docs/I_Infra_architecture/README.md) 第 5.5 节）；本机运行时不打印
- **重复运行**：同一个调仓时间点跑两次不会重复下单（规则见 [oxs.execution](../execution/README.md#提交)）
- **IBKR 额外要求**：
  - **Gateway**：一个 ECS service 运行 IB Gateway + IBC，运行时一直保持登录；paper 阶段由 EventBridge Scheduler 在每个工作日的时间窗口开始、结束时启停；规格、重启时间、网络和 security group 见[基础设施架构](../../../docs/I_Infra_architecture/README.md) 的 I1、I2
  - **账本同步**：`records/` 里的 `ibkr-orders.json`、`ibkr-fills.json`、`ibkr-equity.csv` 和 `ibkr-positions.csv` 在任务开始时下载，每次写完立刻上传，结束时再补传没传上的（见“数据”）。丢了会重复下单，或缺成交、净值、持仓记录
  - **登录**：Gateway 没登录时 runner 连不上，会报错退出、不下单。paper 账户一般没有两步验证；真钱账户大约每周要在 IBKR Mobile 上批准一次登录

存储后端由进程环境变量 `OXS_S3_BUCKET` 决定：有值就读写这个 S3 bucket，没有就用本机文件。S3 的读写在 [storage.py](../runtime/storage.py)，任务开始和结束的步骤在 [task.py](../runtime/task.py)：

- **依赖**：S3 后端要装 `aws` extra（`uv sync --extra live --extra aws`），代码版本从 `OXS_GIT_SHA` 读，没有就用仓库的 HEAD。`oxs` image 只装这些依赖，不装 `research` extra（AD-58），所以 live、etl、simulation、risk、execution、runtime 和策略包都不能导入 `oxs.research`、scipy、statsmodels、numba。
- **rebalance、performance**：先拿 deployment 账户的任务锁 `accounts/账户/_meta/lock`，再取回 deployment 文件夹的 `records/`；结束时保存文件、写运行审计、删除锁。锁被别的任务占用时直接退出，返回 1；出错时返回 2。
- **status、halt、flatten**：只取回 `records/`，不拿锁、不上传，S3 不通时用本机的记录。
- **本机的记录**：取回时，和 S3 不同的本机文件改名为 `{文件名}.bak` 留在原处。

## 规则

### deployment

- **deployment**：一个策略在一个账户上的一段运行，有自己的 id、账户、资金、开始和结束时间、配置版本和状态，登记在 `strategy/deployments.yaml`（[deployments.py](deployments.py)）。一个账户同一时间只有一个 deployment 占着（状态 active、paused、stopped），同一账户的时间段不重叠；一个策略可以先后或同时部署到多个账户。
- **paper 和 live**：每个 deployment 都要写 `mode`，paper 是 IBKR paper 账户（DU 开头），live 是真钱账户，没有默认值。一个账户只有一种 mode：同一账户的 deployment 必须相同，账户 fence 也记着 mode，mode 不同的 deployment 不能接手。mode 会写进策略的 `paper.mode`，现在 broker 只接受 paper，所以 live 的 deployment 在开放真钱交易之前都会被拒绝。run record、audit 和结算记录里的 `trading_mode` 就是这个 mode。
- **状态**：`create` 后是 created；`activate` 变成 active（账户被别的 deployment 占着时拒绝）；`pause`、`resume` 在 active 和 paused 之间切换；`stop` 变成 stopped；`close` 变成 closed，要先有成功的结算记录。只有 active 会下单；paused、stopped 只跑 performance。
- **记录**：每个 deployment 的 `records/` 和 `_meta/` 在 `strategy/策略名/deployments/ID/`，订单号前缀是 deployment id。这个文件出现之前的 deployment 的 id 就是策略名、文件夹就是策略文件夹，原有的记录和订单号都不变；它的开始时间未知，记为 null，配置版本记为 UNKNOWN。
- **账户 fence**：`accounts/账户/_meta/deployment.json` 记着现在占着账户的 deployment，在账户锁里读写。`rebalance --submit` 和 `performance` 先核对它：写的是别的 deployment 时不撤单、不下单；下单前再核对一次。所以切换以后，旧 image 里的任务也不能再下单。
- **切换（flat switch）**：`deployment stop` 旧的并 deploy `oxs-compute` → `flatten --yes` 平仓（平仓单走订单账本，成交和手续费算旧 deployment 的） → 收盘后 `performance --settle`：没有持仓、没有挂单、手续费都到了，就写 `records/settlement.json` 并释放 fence → `deployment close` 旧的 → `deployment activate` 新的并 deploy `oxs-compute`。

### rebalance

- **干跑和提交**：两者做同样的检查。干跑不撤单、不下单、不写持仓快照；`--submit` 要求 `paper.enabled: true` 且市场开盘。
- **直接结束**：`--submit` 时没有到期的调仓时间点，或信号日不是调仓日。
- **停下不下单**：任何一条[下单前风控](../risk/pre_trade/README.md)不通过、品种没有可交易的合约，或限价单缺限价。
- **执行日和信号日**：执行日是正在交易的交易日，收盘了就是下一个；信号日是执行日的前一个交易日。CME 期货的交易日是前一天 17:00 到当天 16:00（芝加哥时间）。

每次运行（包括被拦下的）都写一份运行记录 `records/执行日T时间点-rebalance.json`，例如 `2026-12-14T1445-rebalance.json`。同一调仓时间点再跑会覆盖，但已经提交（submitted / partial）的记录只会被另一次已提交的记录覆盖，干跑和被拦下的运行都不覆盖它：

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

config.yaml 里填了对应的块，才有下面几项：

- **回撤降仓**（`drawdown`）：算出权重后，先按到信号日为止的实盘回撤缩小全部目标权重，再做风控检查。回撤取自 `performance` 写的 `strategy-pnl.csv`；这个文件没更新到信号日时，`--submit` 的 rebalance 先跑一次 performance（㉕–㉗）再读；performance 失败或仍没更新到就不下单（dry run 不跑 performance，直接不下单）。记录里写 `drawdown`。
- **成本估算**（`costs`）：记录里写 `cost_estimate`，不拦单。
- **共享特征**（`features`）：记录里写读过的文件 `feature_inputs`；特征比已收盘的日线旧时写进 `notes`。

### performance

- **什么时候跑**：必须在收盘之后，要用收盘价和当天的成交。限价单在 `rebalance` 结束后可能还挂着，所以成交核对放在这里。
- **起始日**：`records/` 里最早一份已提交的运行记录，或用 `--start` 指定。
- **和回测对比**：只在 paper 账户读 `records/backtest-returns.csv`，这里不跑回测。只能对比到那次回测的最后一个交易日，要延长就重跑回测；没有这个文件时，报告只有实盘收益和成交质量。
- **策略每日盈亏**：上线以来每个交易日的盈亏写进 `records/strategy-pnl.csv`，每次重算覆盖。
- **IBKR 对账**：每个交易日的 OXS 盈亏和 IBKR 账户净值的变化并排写进 `records/ibkr-reconciliation.csv`，差额包括账户里 OXS 以外的资金进出、利息和费用；IBKR 没有净值的交易日写 N/A，两边都不覆盖对方。
- **策略全部历史**：`history` 只取每个 deployment 自己时间段内的盈亏，同一账户上其他策略的时间段不算进来。
- **收盘价**：交易过的合约每个交易日的收盘价保存在 `records/ibkr-closes.csv`，下次只向 IBKR 要还持有或新交易过的合约、从最后一个已存收盘价前 5 天起的收盘价，同一天的新值覆盖旧值；已经平仓、最后一次交易那天已有收盘价的合约不再要。字段见[数据字典](../../../docs/D4_Data_architecture/D2_logical/data-dictionary.csv)。
- **收益归因**：有每日仿真（`sim-pnl.csv`、`sim-positions.csv`）的交易日，把实盘和仿真的收益差拆成各个原因，写进 `records/performance-attribution.csv` 和报告第 3 页；这里不跑仿真。拆哪几项、滚动天数和阈值由 config.yaml 的 `attribution` 定。
- **报告文件**：`records/最后交易日-live-trading.pdf`。盈亏和滑点的算法见 [oxs.risk.post_trade](../risk/post_trade/README.md)。

### IBKR

券商由 config.yaml 的 `paper.broker` 决定，目前只有 `ibkr`。新增券商：在 `brokers/` 下加一个实现 [Broker 接口](brokers/base.py)的文件，再在 `make_broker` 和 `BROKERS` 里登记，其他代码不用改。

| 方面 | IBKR |
| --- | --- |
| 连接 | 先运行 TWS 或 IB Gateway 并登录 paper 账户，ib_async 走本机 socket |
| 账户配置（环境变量或 .env） | `IBKR_账户名_ACCOUNT_ID`（必填，DU 开头）；可选 `_HOST`（127.0.0.1）、`_PORT`（4002 = Gateway paper，TWS paper 是 7497）、`_CLIENT_ID`（1）、`_MARKET_DATA_TYPE`（3 = 有实时订阅用实时，否则 15 分钟延迟） |
| 只做 paper 的保护 | 账户号必须 DU / DF 开头，且 Gateway 登录的所有账户都必须是 paper 账户，否则拒绝连接 |
| 时钟、交易日历 | 没有这类接口：用 exchange_calendars 里品种池交易所的日历（CME、CBOT、NYMEX、COMEX 为 `CMES`，含提前收盘），时间取 Gateway 的服务器时间 |
| 合约 | 只做期货：持仓、价格、订单都以到期月合约的 `conId` 为键（gold 的 `instrument_id`） |
| 订单类型 | `paper.order_type: market` 发 `orderType=MKT`，`moc` 发 `orderType=MOC`（CME 期货不支持，what-if 会拦下），`limit` 发 `orderType=LMT`（`lmtPrice` = 订单的 `limit_price`）；`client_order_id` 写在 `orderRef` |
| 保证金 | 下单前对每笔订单发 what-if 订单（不会成交），把 `initMarginChange` 加起来，加上账户现在的 `InitMarginReq` 和 `paper.limits.max_margin × capital` 比 |
| 不重复下单 | IBKR 不保证 `orderRef` 唯一，而且几天后就查不到已完成的订单，所以每笔订单**发送前**先写进 `records/ibkr-orders.json`，再跑时用这里和 IBKR 的订单判断哪些已经发过 |
| 每日净值（只用于对账，不算策略收益） | API 没有净值历史：每次在交易日开盘后连接时，把上一交易日收盘净值（`PreviousDayEquityWithLoanValue`）记进 `records/ibkr-equity.csv`，收盘后、重新开盘前（CME 周一到周四是 16:00–17:00 芝加哥时间）连接再记当天的 `NetLiquidation`。每个交易日都有定时任务连接，所以不缺天 |
| 持仓快照 | API 只有当前持仓，没有历史，所以往 `records/ibkr-positions.csv` 追加（只增不改，写完立刻上传 S3）：`rebalance --submit` 下单前写一组，`slot` = 调仓时间点，价格 = 算手数用的最新价；`performance` 在当天收盘后写一组，`slot` 留空，价格 = 当天收盘价，还没上线也写，当天没收盘不写。品种池里没有持仓的品种写 `qty` = 0；没有价格的合约不写，在运行记录的 `notes` 或终端里说明。字段见[数据字典](../../../docs/D4_Data_architecture/D2_logical/data-dictionary.csv) |
| 能否做空 | 期货都能做空；合约没到期且 IBKR 认得就算可交易 |
| 成交对比用的收盘价 | 到期月合约的 IBKR TRADES 日线（全部交易时段） |
| 账户状态 | API 没有这些字段：连上 paper 账户即视为正常 |

### 相同的文件

`loader.py` 和 [oxs.simulation](../simulation/README.md) 里的同名文件内容相同，要一起改，`tests/unit_test/test_copies.py` 会检查。

## 计划中

- **AWS 部署**：image、IB Gateway 服务和定时任务还没部署，现在只能在本机手动运行，见 [PR 计划](../../../docs/src_next_update/2026_12_13_pr_plan.md)的 PR 5。
