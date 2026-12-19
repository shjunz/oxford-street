# 数据字典 实体数据字典

这里给出 D1 和 D2 里每个实体的字段定义，分块和顺序跟 [D1 领域模型](../D1_domain/D1-domain-model.svg)、[D2.1 业务实体](D2-1-logical-model-business.svg)、[D2.2 数据目录与运行元数据](D2-2-logical-model-metadata.svg) 一致：REF、MKT、STR、EXE 是 D2.1，CAT 是 D2.2。图里没有单独画框的文件内部结构也写在这里，放在所属实体后面：ProviderField / ProviderCode、OrderIntent / Submission、gold 文件（通用）、S3 对象元数据。数据之间的转换见 [D4.1 数据集血缘](../D4_lineage/D4-1-dataset-lineage.svg)，存在哪、怎么分区见 [D3.1 存储布局](../D3_physical/D3-1-storage-layout.svg)，JSON 文件的机器可读定义见 [schemas/](../D3_physical/schemas/)。

**读法**

- **键**：PK = 主键，FK = 外键（指向哪个实体写在说明里）
- **必填**：✓ = 必须有；空 = 可以没有或为 null
- **类型**：`date` = `YYYY-MM-DD`；`datetime` = ISO 8601 带时区偏移；`timestamp UTC` = Parquet 里的 UTC 时间戳
- **粒度**：一行（或一个文件）代表什么
- **时间语义**：事件时间 = 值描述的时刻；知道时间 = 从什么时候起能知道这个值。写"覆盖"的实体只留最新值，不能按时点回看
- **两个时间**：带 `known_from` / `known_to` 的实体（InstrumentIdentifier、DailyBar、EquitySnapshot）不覆盖旧值。`known_from` 是从什么时候起能知道这个值，`known_to` 是它被新版本取代的时间（空 = 当前版本），两列都是 UTC datetime。合并新数据时，主键相同、值没变的行不动；值变了就给旧行写 `known_to`，再加一行新版本。在时刻 `t` 按时点取数 = `known_from ≤ t` 且（`known_to` 为空或 `t < known_to`）。各实体的 `known_from` 取值写在它自己的字段表里

## 目录

物理存放位置（存储、S3 key）和写入步骤见 [registry.md R6](../registry.md#r6-追溯矩阵)、[D3.1](../D3_physical/D3-1-storage-layout.svg)。

| 实体 | 粒度 | 时间语义 |
|---|---|---|
| **REF 参考数据（D2.1）** | | |
| [Instrument 证券](#instrument) | 一个证券 | 无（属性变化少，覆盖） |
| [InstrumentIdentifier 代码有效期](#instrumentidentifier) | 代码 × 有效期起 | `valid_from` / `valid_to` = 事件时间；`known_from` |
| **MKT 市场数据（D2.1）** | | |
| [DailyBar 日线](#dailybar) | 证券 × 交易日 × 版本 | `timestamp` = 事件时间；`known_from` / `known_to` |
| **STR 策略与调仓（D2.1）** | | |
| [Strategy 策略配置](#strategy) | 一个策略 | 无；变更看 git 历史 |
| [UniverseMembership 品种池成员](#universemembership) | 策略 × 证券 × 有效期起 | `valid_from` / `valid_to` |
| [Run 调仓请求记录](#run) | 策略 × 执行日 × 调仓时间点 | `exec_session` + `slot` = 事件时间；`data_as_of` = 读 gold 的时点 |
| [OrderIntent / Submission](#orderintent) | 一个 client_order_id | 随 Run |
| [TargetWeight 目标权重](#targetweight) | 策略 × 执行日 × 调仓时间点 × 品种 | `exec_session` + `slot` = 事件时间 |
| [SimPnl 仿真盈亏](#simpnl) | 策略 × 交易日 | `session` = 事件时间；`data_as_of` = 读 gold 的时点；只增不改 |
| [SimPosition 仿真持仓](#simposition) | 策略 × 交易日 × 品种 | `taken_at` = 事件时间；只增不改 |
| **EXE 执行与账户（D2.1）** | | |
| [Order 订单](#order) | 策略 × client_order_id | `submitted_at` = 事件时间；`updated_at` = 最后同步；状态覆盖 |
| [Fill 成交](#fill) | 券商 × 成交编号 | `filled_at` = 事件时间；只增不改 |
| [EquitySnapshot 账户净值](#equitysnapshot) | 策略 × 交易日 × 版本 | `session` = 事件时间；`known_from` / `known_to` |
| [PositionSnapshot 持仓快照](#positionsnapshot) | 策略 × 记录时刻 × 合约 | `taken_at` = 事件时间；只增不改 |
| [StrategyPnl 策略每日盈亏](#strategypnl) | 策略 × 交易日 | `session` = 事件时间；每次重算，覆盖 |
| [PerformanceAttribution 收益归因](#performanceattribution) | 策略 × 交易日 | `session` = 事件时间；每次重算，覆盖 |
| **CAT 数据目录与运行元数据（D2.2）** | | |
| [Provider 数据供应商](#provider) | 一个供应商 | 无；变更看 git 历史 |
| [ProviderDataset 数据表](#providerdataset) | 供应商 × 表 | 无；变更看 git 历史 |
| [ProviderField / ProviderCode 字段与代码表](#providerfield) | 表 × 字段；代码表 × 代码 | 无；变更看 git 历史 |
| [FieldMap 字段映射](#fieldmap) | 表 × 供应商字段 | 无；变更看 git 历史 |
| [DataFile 原始下载文件（bronze）](#bronze) | 一次下载 | `download_date` = 知道时间；只增不改 |
| [DownloadRecord 下载记录](#downloadrecord) | 一个下载文件 | `downloaded_at` = 这批行的知道时间 |
| [gold 文件（通用）](#goldfile) | 表 × 年分区 | 见各实体 |
| [CleanRecord 清洗记录](#cleanrecord) | 一个 gold 文件 | `start` / `end` = 事件时间范围 |
| [AuditLog / ObjectEntry 审计日志](#auditlog) | 一次任务；任务 × 对象 | `started_at` / `finished_at` |
| [Report 报告](#report) | 一个 PDF | 文件名里的日期 = 事件时间 |
| [S3 对象元数据](#s3-object-metadata) | 一个对象版本 | 上传时间 |

---

<a id="ref"></a>
# REF 参考数据

证券和代码，全系统一份，存在公有 gold，所有策略只读。由 Ⅱ 从 IBKR 合约信息写入。

- **instrument_id 用 IBKR 的 `conId`**：IBKR 给每个合约的永久编号，一个期货合约（一个到期月）一个 `conId`；代码只出现在 Instrument 和 InstrumentIdentifier 里。
- **连续合约的 instrument_id 是 `CONTFUT:{symbol}:{exchange}`**（例 `CONTFUT:ES:CME`）：IBKR 的 `ContFuture` 解析出来的 `conId` 是当前到期月合约的，换月后会变，所以不用它。

<a id="instrument"></a>
## Instrument 证券

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| instrument_id | PK | string | ✓ | 到期月合约：IBKR `conId`；连续合约：`CONTFUT:{symbol}:{exchange}` | `515416632`、`CONTFUT:ES:CME` |
| sec_type | | string | ✓ | IBKR `secType`：`FUT` = 单个到期月合约，`CONTFUT` = 连续合约（回测用） | `FUT` |
| symbol | | string | ✓ | 品种代码，IBKR `symbol` | `ES` |
| local_symbol | | string | ✓ | 交易所的合约代码，IBKR `localSymbol` | `ESH5` |
| trading_class | | string | ✓ | IBKR `tradingClass` | `ES` |
| name | | string | ✓ | IBKR `longName` | E-mini S&P 500 |
| exchange | | string | ✓ | IBKR `exchange` | `CME` |
| currency | | string | ✓ | IBKR `currency` | `USD` |
| multiplier | | float | ✓ | 合约乘数，IBKR `multiplier` | `50` |
| min_tick | | float | ✓ | 最小价格变动，IBKR `minTick` | `0.25` |
| contract_month | | string | ✓ | 合约月份 `YYYYMM`，IBKR `contractMonth` | `202503` |
| last_trade_date | | date | ✓ | 最后交易日，IBKR `lastTradeDateOrContractMonth` | `2025-03-21` |

<a id="instrumentidentifier"></a>
## InstrumentIdentifier 代码有效期

期货合约代码大约每十年重复一次（2015 年和 2025 年的 3 月 E-mini 标普合约都叫 `ESH5`），所以代码 → instrument_id 要带有效期，按交易日查。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| id_type | PK | string | ✓ | 代码类型，IBKR 合约信息里的字段名 | `local_symbol` |
| id_value | PK | string | ✓ | | `ESH5` |
| valid_from | PK | date | ✓ | 这个代码从哪天起指向这个合约 | |
| valid_to | | date | | 这个合约的最后交易日；空 = 还没定 | `2025-03-21` |
| instrument_id | FK→Instrument | string | ✓ | 这个合约的 IBKR `conId` | |
| known_from | | datetime | ✓ | 第一次在 IBKR 合约信息里看到这个代码有效期的 `downloaded_at` | |

---

<a id="mkt"></a>
# MKT 市场数据

价格事实，全系统一份，存在公有 gold，所有策略只读。由 Ⅳ 从 IBKR 历史数据写入，带两个时间（见读法）。

<a id="dailybar"></a>
## DailyBar 日线

全系统一份，策略读的时候按品种池过滤。单个到期月合约的一行由同一个合约、同一个交易日的两次 IBKR 历史数据请求合成：`TRADES`（成交价）和 `ADJUSTED_LAST`（复权价）。连续合约（`sec_type = CONTFUT`）的一行来自 `CONTFUT` 请求，回测用它。

| 字段 | 键 | 类型 | 必填 | 说明 |
|---|---|---|---|---|
| instrument_id | PK, FK→Instrument | string | ✓ | IBKR `conId` |
| timestamp | PK | timestamp UTC | ✓ | 交易日收盘时间，按合约交易所的交易日历，换成 UTC |
| known_from | PK | datetime | ✓ | 第一次下载到这一行的 `downloaded_at`；IBKR 改了历史价格后（例如 `ADJUSTED_LAST` 重新复权），新版本取改动后那次下载的 `downloaded_at` |
| known_to | | datetime | | 空 = 当前版本 |
| provider | | string | ✓ | `ibkr` |
| open / high / low / close | | float | | 成交价，`TRADES` 的开盘、最高、最低、收盘价 |
| close_raw | | float | | 未调整收盘价，`TRADES` 的收盘价 |
| close_adj | | float | | 复权收盘价，`ADJUSTED_LAST` 的收盘价 |
| volume | | float | | 成交量，`TRADES` 的成交量 |

约束：主键唯一，行按 `(instrument_id, timestamp, known_from)` 排序。

---

<a id="str"></a>
# STR 策略与调仓

每个策略一份，在 `strategy/{name}/`；S3 key = 仓库里的相对路径。策略配置以 git 为准，调仓结果由本系统产生。

<a id="strategy"></a>
## Strategy 策略配置

`strategy/{name}/config.yaml`，git 里的版本为准，S3 上只是任务运行时的副本。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| strategy | PK | string | ✓ | 文件夹名 `{name}`；其他实体的 `strategy` 外键都指向这里 | `strategy_example` |
| universe | | list | ✓ | 品种池；每个成员带 `valid_from` / `valid_to`（[UniverseMembership](#universemembership)），YAML 写法：未定义 | |
| rebalance | | object | ✓ | 调仓时间：`days`（`D` \| `W` \| `M`，哪些交易日调仓）、`times`（当天的时间点 `HH:MM` 列表）或 `every_minutes` + `start` / `end`、`timezone`（默认交易所日历的时区）、`window_minutes`（默认 10）；每个时间点是一次调仓 | `{days: M, times: ["14:45"]}` |
| lookback_sessions | | int | ✓ | 每次往前取多少个交易日 | `300` |
| backtest_start | | date | | 手动回测（`python -m oxs.simulation backtest`）的起点；不填则取最近 `lookback_sessions` 个交易日 | `2018-01-01` |
| split | | object | | `is_end`（date）、`embargo_sessions`（int） | |
| params | | object | | 策略自己的参数，`weights.py` 读 | |
| data.download | | bool | | 调仓前是否先补下载品种池缺的数据（默认 true）；`data.fetch` 返回 DailyBar 的 open、high、low、close | `true` |
| paper | | object | | `enabled`、`mode`、`account`、`capital`、`order_type`、`moc_cutoff_minutes`、`submit_retries`、`submit_retry_seconds`、`roll_days`（换月日前几个交易日换月，默认 5）、`limits`（含 `max_margin`：初始保证金上限 / capital） | |

<a id="universemembership"></a>
## UniverseMembership 品种池成员

放在 `config.yaml` 里（2026-12-05 决定），`universe` 的每个成员带 `valid_from` / `valid_to`，每个成员是一个品种的连续合约（`sec_type = CONTFUT`），回测时按日期取当时的品种池，避免幸存者偏差；实盘下单时换成这个品种当前交易的到期月合约；YAML 的具体写法：未定义。

| 字段 | 键 | 类型 | 必填 | 说明 |
|---|---|---|---|---|
| strategy | PK, FK→Strategy | string | ✓ | |
| instrument_id | PK, FK→Instrument | string | ✓ | |
| valid_from | PK | date | ✓ | 加入品种池的日期 |
| valid_to | | date | | 空 = 还在品种池里 |

<a id="run"></a>
## Run 调仓请求记录

一次 rebalance 请求（一个调仓时间点）的结果，`records/{exec_session}T{HHMM}-rebalance.json`。Schema：[run-record.schema.json](../D3_physical/schemas/run-record.schema.json)。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| strategy | PK, FK→Strategy | string | ✓ | | `strategy_example` |
| exec_session | PK | date | ✓ | 下单的交易日（CME 期货：前一天 17:00 到当天 16:00 芝加哥时间） | `2026-12-14` |
| slot | PK | string `HH:MM` | ✓ | 执行日的哪个调仓时间点（`rebalance.times`，`rebalance.timezone` 时区） | `14:45` |
| mode | | `dry_run` \| `submit` | ✓ | 干跑和提交共用一个文件名，靠它区分；干跑不覆盖已提交的记录 | `dry_run` |
| backtest_report | | string | | 旧字段：2026-12-18 以前每次 rebalance 先跑回测，这里是同一次运行的回测报告文件名；现在回测是独立命令，新记录不写 | `2026-12-14T1445-backtest_IS-20240701-20250630_OOS-20250731-20261211.pdf` |
| signal_session | | date | ✓ | 算信号用的交易日 | `2025-12-31` |
| run_at | | datetime | ✓ | 运行时间，America/New_York | `2026-01-02T15:00:12-05:00` |
| status | | `dry_run` \| `blocked` \| `submitted` \| `partial` | ✓ | partial = 部分订单被拒 | `dry_run` |
| failures | | string[] | ✓ | 失败原因；非空 = 不下单 | `[]` |
| notes | | string[] | ✓ | 提示，例如缩量、跳过的小单 | `[]` |
| targets | | object | ✓ | 品种池成员 → 目标权重（名义金额 / capital；每个键值对 = 一条 [TargetWeight](#targetweight)）；键是连续合约 `CONTFUT:{symbol}:{exchange}`，下单时换成当前交易的到期月合约 | `{"CONTFUT:MES:CME": 0.3}` |
| orders | | OrderIntent[] | ✓ | 计划订单 | |
| submitted | | Submission[] | ✓ | 提交结果；dry run 为空 | |
| turnover | | float | | 单边换手（手数 × 价格 × 合约乘数之和 / 2 / capital）；数据检查失败时没有 | `0.4766` |
| margin | | object | | IBKR what-if 订单估算的初始保证金（不会真的下单），美元：`init_before`（现在的初始保证金）、`init_change`（每笔订单的变化之和）、`equity_with_loan`（含贷款净值）；账户基础货币不是美元时按 CME 微型外汇期货换算；没有订单或前面的检查失败时没有 | `{"init_before": 0.0, "init_change": 36277.62, "equity_with_loan": 1293714.88}` |
| data_as_of | | datetime | ✓ | 读 gold 的截止时刻（⑪ 写完、⑫ 开始读的时刻），只取 known_from ≤ 它的版本 | `2026-01-02T20:00:05Z` |
| gold_inputs | | GoldInput[] | ✓ | 读过的 gold 对象，`key`、`version_id`、`clean_run_id` | |
| previous_round | | object | | ⑯ 上一轮订单核对的结果：`round`（上一个调仓时间点 `YYYY-MM-DDTHHMM`）、`orders`、`unfilled_ratio`、`cancelled`、`open`、`cancel`；2026-12-18 以前的记录里，回测没通过时没有 | |

<a id="orderintent"></a>
## OrderIntent / Submission

图里没有单独画框，内嵌在 [Run](#run) 里；[Order](#order) 由 OrderIntent 生成。

**OrderIntent**

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| client_order_id | PK | string | ✓ | `{strategy}-{exec_session}T{HHMM}-{symbol}-{reason}`，同一个调仓时间点重跑不变，保证同一订单不会发两次 | `strategy_example-2026-12-14T1445-MESH7-open` |
| instrument_id | FK→Instrument | string | ✓ | 下单的到期月合约的 IBKR `conId` | `840227391` |
| symbol | | string | ✓ | 到期月合约代码，IBKR `localSymbol` | `ESZ6` |
| side | | `buy` \| `sell` | ✓ | | `buy` |
| qty | | int ≥ 1 | ✓ | 合约手数 | `2` |
| target_weight | | float | ✓ | 这个合约所属品种的目标权重；平掉的合约为 0 | `0.3` |
| reason | | `open` \| `close` \| `adjust` \| `roll` | ✓ | `roll` = 换月时平掉旧合约 | `open` |
| multiplier | | float | ✓ | 合约乘数：名义金额 = 手数 × 价格 × 乘数 | `5.0` |
| limit_price | | float \| null | | 限价，来自策略的 `weights.limit_prices`；`paper.order_type` 不是 `limit` 时为 null；按合约的 `min_tick` 取整 | `6012.25` |

**Submission**

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| client_order_id | PK, FK→OrderIntent | string | ✓ | | |
| status | | string | ✓ | 券商订单状态（小写）、`already_present`，或 `rejected: {原因}` | `accepted` |

<a id="targetweight"></a>
## TargetWeight 目标权重

D2.1 里单独画框，文件里内嵌在 [Run](#run) 的 `targets` 里，以 instrument_id 为键。

| 字段 | 键 | 类型 | 必填 | 说明 |
|---|---|---|---|---|
| strategy / exec_session / slot | PK, FK→Run | | ✓ | |
| instrument_id | PK, FK→Instrument | string | ✓ | 品种池成员，连续合约 `CONTFUT:{symbol}:{exchange}` |
| weight | | float | ✓ | |

<a id="simpnl"></a>
## SimPnl 仿真盈亏

`records/sim-pnl.csv`，从策略上线日（第一次 submitted / partial 的调仓）起每个交易日一行，升序。任务 `daily_sim_{strategy}` 在每个交易日的公有 gold 更新后，用当天的代码和数据跑一遍现有的回测（⑭），只追加当天这一行（⑮）。

**和实盘同一套列**：前七列和 [StrategyPnl](#strategypnl) 的列名、顺序、单位、正负号完全相同，按 `session` 对上就能直接相减。后五列只有仿真有，记这一行是怎么算出来的。

**和 `backtest-returns.csv` 的区别**：`backtest-returns.csv` 每次回测都把全部历史重算并覆盖，改了代码或数据被修订后，过去的收益也跟着变；SimPnl 写下后不改，记的是当天就能算出来的结果。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| strategy | PK, FK→Strategy | string | ✓ | 不在文件里，从路径解析 | `strategy_example` |
| session | PK | date | ✓ | 仿真的交易日，事件时间 | `2026-12-14` |
| position_pnl | | number | ✓ | 隔夜仿真持仓的盈亏，USD | `361.0` |
| trade_pnl | | number | ✓ | 当天仿真成交的盈亏 = 成交手数 ×（收盘价 − 仿真成交价）× 合约乘数，已含假设的滑点，USD | `-12.0` |
| commission | | number | ✓ | 假设的手续费，USD，正数 = 付出 | `0` |
| pnl | | number | ✓ | position_pnl + trade_pnl − commission，USD | `349.0` |
| return | | float | ✓ | pnl / `paper.capital` | `0.0035` |
| commission_per_contract | | number ≥ 0 | ✓ | 假设的每手手续费，USD；取值未定义，定下来之前写 0 | `0` |
| slippage_ticks | | number ≥ 0 | ✓ | 假设的滑点，几个最小价格变动；取值未定义，定下来之前写 0 | `0` |
| data_as_of | | datetime | ✓ | 读 gold 的截止时刻，只取 known_from ≤ 它的版本 | `2026-12-14T23:30:00Z` |
| git_sha | | string | ✓ | 运行时的代码版本（策略配置也在 git 里） | `c7cdd1a…` |
| run_at | | datetime | ✓ | 运行时间，America/New_York | `2026-12-14T18:30:12-05:00` |

**写入规则**（SimPnl 和 SimPosition 一起写）

- 只追加当天的行；这个交易日已经有行就不写，重跑不会改掉原来的结果。
- 漏跑的日子可以补，`run_at` 会晚于那个交易日，从这里能看出是事后补的；补完仍按 `session` 升序。
- 没有 JSON Schema（CSV 的定义就是上表）。当天的代码和数据版本以后不一定能还原，所以 S3 上永不过期。

<a id="simposition"></a>
## SimPosition 仿真持仓

`records/sim-positions.csv`，按 (taken_at, instrument_id) 升序，只增不改，和 [SimPnl](#simpnl) 一起写。每个交易日收盘时，品种池每个品种一行。

**和实盘同一套列**：列名、顺序、单位和 [PositionSnapshot](#positionsnapshot) 完全相同，和它收盘后的行（`slot` 为空）对比。只有取值有三处不同：

| 字段 | 键 | 类型 | 必填 | 和 PositionSnapshot 不同的地方 | 示例 |
|---|---|---|---|---|---|
| strategy | PK, FK→Strategy | string | ✓ | 相同 | `strategy_example` |
| taken_at | PK | datetime | ✓ | 这个交易日的收盘时刻（不是读 IBKR 的时刻） | `2026-12-14T22:00:00Z` |
| instrument_id | PK, FK→Instrument | string | ✓ | 连续合约（实盘是到期月合约），因为回测用连续合约 | `CONTFUT:ES:CME` |
| session | | date | ✓ | 相同 | `2026-12-14` |
| slot | | string | | 总是空（只记收盘后） | |
| qty | | number | ✓ | 不取整，可以是小数 = 权重 × `paper.capital` /（price × multiplier） | `1.83` |
| price | | number > 0 | ✓ | 连续合约的收盘价 | `6012.25` |
| multiplier | | number > 0 | ✓ | 相同 | `50` |
| market_value | | number | ✓ | 相同：qty × price × multiplier，USD | `550120.9` |

两边的 `instrument_id` 不同，对比时按品种对上：都用 `instrument_id` 查 [Instrument](#instrument) 的 `symbol` 和 `exchange`；实盘换月期间同一品种有两个合约，先加起来。

---

<a id="exe"></a>
# EXE 执行与账户

每个策略一份，在 `strategy/{name}/records/`。下单意图和去重以本系统为准，订单状态、成交、净值和持仓以 IBKR 为准，策略每日盈亏和收益归因由本系统算出。Order、Fill、EquitySnapshot、PositionSnapshot 这四个文件丢了 IBKR 都补不回来，所以每次写完立刻上传 S3，S3 上永不过期；StrategyPnl、PerformanceAttribution 可以重算。

<a id="order"></a>
## Order 订单

`records/ibkr-orders.json`，下单意图和券商状态都在这里，也是 ㉒ 去重的依据。**为什么需要它**：IBKR 把 `client_order_id` 放在 `orderRef` 里，**不检查重复**，**已完成的订单几天后就查不到**。只问 IBKR 的话，重跑或崩溃后再跑可能把同一笔单发两次，performance 也会少统计成交。Schema：[order-ledger.schema.json](../D3_physical/schemas/order-ledger.schema.json)。

文件是一个 JSON 对象，key = `client_order_id`，value = 一条订单（按 key 排序，缩进 2）：

```json
{
  "strategy_example-2026-11-21T1445-ESZ6-adjust": {
    "client_order_id": "strategy_example-2026-11-21T1445-ESZ6-adjust",
    "symbol": "ESZ6", "side": "buy", "qty": 2.0, "filled_qty": 2.0,
    "filled_avg_price": 6012.25, "status": "filled",
    "submitted_at": "2026-11-21T15:00:14.218000-05:00",
    "exec_session": "2026-11-21", "instrument_id": "515416632",
    "reason": "adjust", "multiplier": 50.0, "updated_at": "2026-11-21T16:05:02-05:00"
  }
}
```

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| strategy | PK, FK→Strategy | string | ✓ | 不在文件里，从路径 `strategy/{name}/records/` 解析 | `strategy_example` |
| client_order_id | PK, FK→OrderIntent | string | ✓ | 同时是外层 key；`{strategy}-{exec_session}T{HHMM}-{symbol}-{reason}`，通过 exec_session 和时间点对应 Run | `strategy_example-2026-11-21T1445-ESZ6-adjust` |
| symbol | | string | ✓ | 到期月合约代码，IBKR `localSymbol` | `ESZ6` |
| side | | `buy` \| `sell` | ✓ | | `buy` |
| qty | | number > 0 | ✓ | 下单手数 | `2.0` |
| filled_qty | | number ≥ 0 | ✓ | 已成交手数 | `2.0` |
| filled_avg_price | | number \| null | ✓ | 成交均价（每份合约的报价，不乘合约乘数）；没成交为 null | `6012.25` |
| status | | string | ✓ | 统一用小写状态：`pending_new`、`accepted`、`new`、`partially_filled`、`filled`、`canceled`、`rejected`… | `filled` |
| submitted_at | | datetime \| null | ✓ | 发单时间（America/New_York）；IBKR 同步回来的订单保留账本里的原值 | `2026-11-21T15:00:14.218000-05:00` |
| exec_session | FK→Run | date | ✓ | 下单的交易日 | `2026-11-21` |
| instrument_id | FK→Instrument | string | ✓ | 到期月合约的 IBKR `conId` | `515416632` |
| reason | | `open` \| `close` \| `adjust` \| `roll` | ✓ | 来自 OrderIntent | `adjust` |
| multiplier | | float | | 合约乘数，来自 OrderIntent；算成交金额和滑点用 | `50.0` |
| updated_at | | datetime | ✓ | 最后一次从券商同步的时间 | |

**读写规则**

| 时机 | 步骤 | 动作 |
|---|---|---|
| 核对上一轮（实盘调仓请求的 ⑯、实盘表现评估请求的 ㉕） | ⑯.1-⑯.3、㉕.1-㉕.3 | 账本里有、IBKR 还查得到的订单：用 IBKR 当前的状态、成交覆盖，`submitted_at` 保留账本的；撤掉仍未成交的本策略订单后写回状态 |
| 下单前 | ㉒ | 再同步一次，并把 IBKR 上 `orderRef` 以 `{strategy}-` 开头、账本里没有的订单也加进来；返回的 id 不再下单 |
| 发单 | ㉓ | **先写账本**（`status = pending_new`）再发单；发送直接抛错 = IBKR 没收到 → 删掉这条；IBKR 确认后写回状态 |
| 收盘后 | ㉖.2 | performance 统计上线以来的成交（post-trade 成交核对），并和 Fill 的手续费、收盘价一起算 [StrategyPnl](#strategypnl) |

- **只增不删**：除了发送直接失败的那一条，账本里的订单永远不删，IBKR 忘掉的订单靠它留下来。
- **丢了会怎样**：重跑同一天可能重复下单；performance 少算早期成交。所以每次写完立刻上传 S3，不等任务结束（D3 物理规则），S3 上永不过期（保留规则）。
- 每个策略一份（`state_dir = strategy/{name}/records`）；同一个 IBKR 账户跑多个策略时，靠 `client_order_id` 的策略前缀区分。
- `x-amz-meta-layer` = `state`。

<a id="fill"></a>
## Fill 成交

`records/ibkr-fills.json`，订单的每一笔成交，部分成交和手续费都按笔记下；⑯.3、㉕.3 写，㉖.2 读，写完立刻上传。

| 字段 | 键 | 类型 | 必填 | 说明 |
|---|---|---|---|---|
| broker | PK | string | ✓ | `ibkr` |
| exec_id | PK | string | ✓ | IBKR 的成交编号 `execId` |
| client_order_id | FK→Order | string | ✓ | |
| qty | | number | ✓ | |
| price | | number | ✓ | |
| filled_at | | datetime | ✓ | 事件时间 |
| commission | | number \| null | | 手续费，美元；null = IBKR 还没回报，同一天再同步时补上 |

<a id="equitysnapshot"></a>
## EquitySnapshot 账户净值

`records/ibkr-equity.csv`。IBKR 没有“历史净值”接口，所以每次连接 IBKR（实盘调仓请求、status、实盘表现评估请求的 ㉕.4）都把净值记下来，只用于和账户对账；策略收益由 Order、Fill 和收盘价计算，不读这个文件。次日修正不覆盖，而是加一个新版本，所以能看到当天收盘后记的数和结算后的数各是多少。

文件是 CSV，按 (session, known_from) 升序：

```csv
session,known_from,known_to,equity,source
2026-11-20,2026-11-20T21:05:00Z,2026-11-21T21:05:00Z,100000.0,NetLiquidation
2026-11-20,2026-11-21T21:05:00Z,,100003.5,PreviousDayEquityWithLoanValue
2026-11-21,2026-11-21T21:05:00Z,,100412.37,NetLiquidation
```

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| strategy | PK, FK→Strategy | string | ✓ | 不在文件里，从路径解析 | `strategy_example` |
| session | PK | date | ✓ | 交易日，事件时间 | `2026-11-21` |
| known_from | PK | datetime | ✓ | 写入时刻 | `2026-11-21T21:05:00Z` |
| known_to | | datetime | | 空 = 当前版本 | |
| equity | | number > 0 | ✓ | 收盘后的账户净值，USD | `100412.37` |
| source | | `NetLiquidation` \| `PreviousDayEquityWithLoanValue` | ✓ | | `NetLiquidation` |

**写入规则**（每次在交易日开盘后连接 IBKR）

- 收盘后连接、当天还没有当前版本时，写一行 `NetLiquidation`。
- 上一个交易日用 IBKR 的 `PreviousDayEquityWithLoanValue`（结算后的数）：和当前版本不同就给当前版本写 `known_to`，再加一行新版本；相同就不写。
- 只有连接过 IBKR 的交易日才有行；连续几天没连接，就会缺那几天。

没有 JSON Schema（CSV 的定义就是上表）。丢了的后果：丢失那段不能和账户对账，IBKR 也补不回来，所以写完立刻上传、S3 上永不过期。`x-amz-meta-layer` = `state`。

<a id="positionsnapshot"></a>
## PositionSnapshot 持仓快照

`records/ibkr-positions.csv`，按 (taken_at, instrument_id) 升序，只增不改。记两种时刻：

- **下单前**：每次调仓的 ⑰，撤单之后、下单之前。`price` 就是算订单手数用的价格，和 Fill 的 `price` 相减得到成交价差。
- **收盘后**：每个交易日的 ㉕.4，`price` 是当天收盘价。用来核对按成交算出来的持仓和 IBKR 的持仓是否一致。

每次写入账户里持有的合约，加上品种池每个品种当前交易的到期月合约；没有持仓的写 `qty` = 0，所以"没有持仓"和"那天没记"分得开。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| strategy | PK, FK→Strategy | string | ✓ | 不在文件里，从路径解析 | `strategy_example` |
| taken_at | PK | datetime | ✓ | 从 IBKR 读到持仓的时刻，事件时间 | `2026-12-14T19:45:03Z` |
| instrument_id | PK, FK→Instrument | string | ✓ | 到期月合约的 IBKR `conId` | `515416632` |
| session | | date | ✓ | 交易日 | `2026-12-14` |
| slot | | string `HH:MM` | | 下单前：调仓时间点，和 session 一起对应 Run；空 = 收盘后 | `14:45` |
| qty | | number | ✓ | 持仓手数，负 = 空头，0 = 没有持仓 | `2` |
| price | | number > 0 | ✓ | 下单前：最新价；收盘后：收盘价 | `6012.25` |
| multiplier | | number > 0 | ✓ | 合约乘数 | `50` |
| market_value | | number | ✓ | 名义市值 = qty × price × multiplier，USD | `601225.0` |

- 同一个调仓时间点重跑会多一组行；算成交价差时，取这笔订单 `submitted_at` 之前最近的一组。
- IBKR 给的是整个账户的持仓，所以一个账户只跑一个策略时才等于这个策略的持仓；一个账户跑多个策略怎么分：未定义。
- 仿真那边的 [SimPosition](#simposition) 用同样的列：改这里的列要同时改 SimPosition。
- 没有 JSON Schema（CSV 的定义就是上表）。`x-amz-meta-layer` = `state`。

<a id="strategypnl"></a>
## StrategyPnl 策略每日盈亏

`records/strategy-pnl.csv`，从上线日起每个交易日一行，升序。㉖.2 由 Order、Fill 和收盘价算出，不用账户净值，所以不受入金、出金和账户基础货币汇率的影响。每次 performance 全部重算并覆盖，晚到的手续费会补进原来那天。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| strategy | PK, FK→Strategy | string | ✓ | 不在文件里，从路径解析 | `strategy_example` |
| session | PK | date | ✓ | 交易日，事件时间 | `2026-12-14` |
| position_pnl | | number | ✓ | 隔夜持仓的盈亏 = 手数 ×（收盘价 − 前一天收盘价）× 合约乘数，USD | `350.0` |
| trade_pnl | | number | ✓ | 当天成交的盈亏 = 成交手数 ×（收盘价 − 成交价）× 合约乘数，USD | `-25.0` |
| commission | | number | ✓ | 当天的手续费，USD，正数 = 付出 | `4.5` |
| pnl | | number | ✓ | position_pnl + trade_pnl − commission，USD | `320.5` |
| return | | float | ✓ | pnl / `paper.capital` | `0.0032` |

仿真那边的 [SimPnl](#simpnl) 用同样的列：改这里的列要同时改 SimPnl。没有 JSON Schema（CSV 的定义就是上表）。

<a id="performanceattribution"></a>
## PerformanceAttribution 收益归因

`records/performance-attribution.csv`，每个交易日一行，升序。㉖.4 由 [StrategyPnl](#strategypnl)、[SimPnl](#simpnl)、[SimPosition](#simposition)、[PositionSnapshot](#positionsnapshot)、[Order](#order)、[Fill](#fill) 算出，每次 performance 全部重算并覆盖。

只有 StrategyPnl 和 SimPnl 都有的交易日才有行。performance 在收盘后跑，当天的仿真要等公有 gold 更新，所以当天这一行一般在下一个交易日的 performance 里补上。

所有收益和差额都是除以 `paper.capital` 之后的数；六个部分加起来 = `diff`，负数 = 让实盘比仿真差。

| 字段 | 键 | 类型 | 必填 | 说明 |
|---|---|---|---|---|
| strategy | PK, FK→Strategy | string | ✓ | 不在文件里，从路径解析 |
| session | PK, FK→StrategyPnl、SimPnl | date | ✓ | 交易日，事件时间 |
| live_return | | float | ✓ | StrategyPnl 的 `return` |
| sim_return | | float | ✓ | SimPnl 的 `return` |
| diff | | float | ✓ | live_return − sim_return |
| fill_price | | float | ✓ | 成交价差：实际成交价和下单前价格的差，减去仿真假设的滑点 |
| commission | | float | ✓ | 手续费：实际手续费和仿真假设的差 |
| unfilled | | float | ✓ | 未成交：没成交或只成交一部分的订单 |
| rounding | | float | ✓ | 整数手取整：目标权重换成整数手带来的差；仿真持仓的 `qty` 不取整，和实盘同一天的 `qty` 相减得到 |
| roll_basis | | float | ✓ | 换月：实盘持有的到期月合约和仿真用的连续合约涨跌不同 |
| residual | | float | ✓ | 剩余项 = diff − 上面五项；一直很大说明有没解释到的原因 |
| rolling_diff | | float | | 最近 m 个交易日的 diff 之和；m：未定义；不足 m 天为空 |
| within_threshold | | bool | | rolling_diff 的绝对值是否在阈值以内；阈值：未定义，定下来之前为空 |

各部分的具体算式：未定义（registry R8）。没有 JSON Schema（CSV 的定义就是上表）。

---

<a id="cat"></a>
# CAT 数据目录与运行元数据

关于数据的数据。本节按 D2.2 的三个包分为 3 部分：

- **供应商目录**（人工维护）：Provider、ProviderDataset、ProviderField / ProviderCode、FieldMap
- **数据文件目录**（写文件时生成）：DataFile（bronze）、DownloadRecord、gold 文件（通用）、CleanRecord
- **运行元数据**（每次任务生成）：AuditLog / ObjectEntry、Report、S3 对象元数据

供应商目录和 bronze 每个数据供应商一份，所有策略共享。**MVP 只有 IBKR 一个供应商**，以后接别的数据 API 照同样结构加一个 `providers/{provider}/`，下面的实体都不用改。

- 本地：`src/oxs/etl/provider/{provider}/`。`metadata/` 进 git；`Raw_Data_Sample/` 是 bronze 的本地小样本，不 commit（`.gitignore`）
- S3：`providers/{provider}/`。这是唯一一个 **S3 key ≠ 仓库路径** 的前缀：代码和小样本留在 `src/`，S3 上只放 `metadata/` 和完整的 `bronze/`

IBKR 没有可下载的数据字典，供应商目录按 IBKR TWS API 文档人工维护；哪些数据账户免费能取到，见 [IBKR 期货数据报告](../provider/IBKR/ibkr_futures_data.pdf)。

<a id="provider"></a>
## Provider 数据供应商

`src/oxs/etl/provider/{provider}/metadata/provider.yaml`，`oxs.etl.provider.{provider}.extract` 下载时读取。一个供应商 = `src/oxs/etl/provider/{provider}/` 一个文件夹（Python 子包），至少有 `extract.py`（下载和读取）和 `metadata/`。

**这里不放任何密钥。** `connection_env` 只是环境变量名的前缀；值本地放仓库根目录 `.env`（gitignore），生产放 AWS Secrets Manager，作为同名环境变量注入 ECS 任务。代码只按名字读环境变量，不管值从哪来。IBKR 的登录凭据只在 IB Gateway 里，下载代码只连 IB Gateway。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例（IBKR） |
|---|---|---|---|---|---|
| provider | PK | string | ✓ | 小写，用于目录名和文件名 | `ibkr` |
| vendor | | string | ✓ | 数据从哪个平台来 | Interactive Brokers |
| api | | string | ✓ | 接口 | TWS API，经 IB Gateway（`ib_async`）：`reqContractDetails`、`reqHistoricalData` |
| connection_env | | string | ✓ | 连接设置的**环境变量名前缀**（不是值） | `IBKR_{ACCOUNT}_`（`HOST`、`PORT`、`CLIENT_ID`、`ACCOUNT_ID`） |
| extractor | | string | ✓ | 下载代码 | `oxs.etl.provider.ibkr.extract` |

<a id="providerdataset"></a>
## ProviderDataset 数据表

一张供应商数据表，`src/oxs/etl/provider/{provider}/metadata/datasets.csv` 一行。对 IBKR 来说，一张表 = 一种请求：合约信息、一种 `whatToShow` 的日线，或连续合约的日线。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| provider | PK, FK→Provider | string | ✓ | | `ibkr` |
| dataset | PK | string | ✓ | 供应商表名 | `TRADES` |
| title | | string | ✓ | 一句话说明 | 成交价日线 |
| request | | string | ✓ | 下载用的 API 请求和参数 | `reqHistoricalData(whatToShow="TRADES", barSizeSetting="1 day")` |
| primary_key | | string[] | ✓ | 一行的主键 | `[conId, date]` |
| date_filter | | string | | 增量下载用的列；空 = 参考表，每次全量 | `date` |
| asset_class / category / frequency | | string | | 进 gold 时的目录层级 | `FUT` / `bar` / `daily` |

**IBKR 的 4 张表**（期货；2026-12-13 用 paper 账户实测，都不用订阅）

| dataset | 内容 | 请求 | primary_key | date_filter | 写入 |
|---|---|---|---|---|---|
| CONTRACT_DETAILS | 合约信息，含已到期合约 | `reqContractDetails(Future(symbol, exchange, includeExpired=True))` | conId | 无（全量） | Instrument、InstrumentIdentifier |
| TRADES | 成交价日线 | `reqHistoricalData(whatToShow="TRADES")` | conId, date | date | DailyBar 的 OHLC、`close_raw`、volume |
| ADJUSTED_LAST | 复权价日线 | `reqHistoricalData(whatToShow="ADJUSTED_LAST")` | conId, date | date | DailyBar 的 `close_adj` |
| CONTFUT | 连续合约日线，回测用 | `reqHistoricalData(ContFuture(symbol, exchange), whatToShow="TRADES")` | symbol, exchange, date | date | 连续合约的 DailyBar |

注意事项：

- **已到期合约只能查到期 2 年内的**：更早的合约取不到合约信息和日线，所以要按时下载，下载过的 bronze 不能删。
- **一个请求只返回一个合约**：日线按 `conId` 逐个请求，IBKR 对历史数据请求有频率限制。

<a id="providerfield"></a>
## ProviderField / ProviderCode 字段与代码表

**ProviderField**（一张表的一个字段，`metadata/fields.csv` 一行）：字段名用 `ib_async` 里的属性名，合约信息来自 `ContractDetails` 和它的 `contract`，日线来自 `BarData`。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| provider / dataset | PK, FK→ProviderDataset | string | ✓ | | `ibkr` / `CONTRACT_DETAILS` |
| source_field | PK | string | ✓ | `ib_async` 的属性名 | `multiplier` |
| title | | string | ✓ | | Contract multiplier |
| description | | string | | | |
| unittype | | string | | 单位，例 `currency`、`date (YYYYMMDD)`、`text` | `text` |
| isfilter | | `Y` \| `N` | ✓ | 下载请求能不能按它过滤 | `N` |
| isprimarykey | | `Y` \| `N` | ✓ | 是否主键的一部分 | `N` |

**ProviderCode**（代码表的一个代码，`metadata/codes.csv` 一行）：某些字段和请求参数的取值是代码，含义要查这里。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| provider | PK, FK→Provider | string | ✓ | | `ibkr` |
| code_set | PK | string | ✓ | 代码表名，即字段或参数名 | `secType`、`whatToShow` |
| code | PK | string | ✓ | | `FUT`、`CONTFUT`、`TRADES`、`ADJUSTED_LAST` |
| title | | string | ✓ | | Future |

<a id="fieldmap"></a>
## FieldMap 字段映射

供应商字段名 → 标准字段名。`oxs.etl.unify.rename_fields` 读取。本地 `src/oxs/etl/provider/{provider}/metadata/field_map.csv`。接新供应商时，只要在它自己的 `field_map.csv` 里把字段映射到同一组标准字段，gold 和引擎都不用改。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| provider | PK, FK→ProviderDataset | string | ✓ | 数据供应商，小写 | `ibkr` |
| dataset | PK, FK→ProviderDataset | string | ✓ | 数据表 | `ADJUSTED_LAST` |
| source_field | PK | string | ✓ | 供应商字段名 | `close` |
| field | | string | ✓ | 标准字段名，成为 gold 表的列 | `close_adj` |

<a id="bronze"></a>
## DataFile 原始下载文件（bronze）

供应商原样返回的文件，每张表一个文件夹，所有策略共享，**只增不改**：每次下载都是一个新文件，同一天同样的过滤条件才会覆盖。由 Ⅰ 写：data_update 每日休市后全量对账，rebalance 在 ⑩ 增量下载本策略缺的数据。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| filename | PK | string | ✓ | 完整路径（= S3 key） | `providers/ibkr/bronze/TRADES/20261211_conId=515416632_date=20251215-.csv` |
| provider / dataset | FK→ProviderDataset | string | ✓ | | `ibkr` / `TRADES` |
| download_date | | date | ✓ | 文件名里写成 `YYYYMMDD` | `20261211` |
| filters_token | | string | ✓ | 过滤条件按列名排序，`列=值` 用 `_` 连接；范围写 `起-止`，列表用 `,` 连接；不过滤写 `ALL` | `conId=515416632_date=20251215-`、`exchange=CME_symbol=ES` |
| suffix | | string | ✓ | | `.csv` |

> 本地样本 `src/oxs/etl/provider/ibkr/Raw_Data_Sample/{dataset}/` 只用来测试，文件名是 `{dataset}_{filters}.csv`（例 `TRADES_conId=515416632_date=20251215-20261211.csv`）。

<a id="downloadrecord"></a>
## DownloadRecord 下载记录

每个 bronze 文件旁边的同名 `.json`，⑨ 靠它判断本策略缺哪些数据。Schema：[download-record.schema.json](../D3_physical/schemas/download-record.schema.json)。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| filename | PK, FK→DataFile | string | ✓ | 隐含：数据文件的 filename，扩展名换成 `.json` | |
| provider | | string | ✓ | 供应商 | `ibkr` |
| table | | string | ✓ | 供应商表名（= dataset） | `TRADES` |
| filters | | object | ✓ | 下载时的过滤条件，原样记录 | `{"conId": 515416632, "date": {"gte": "2025-12-15"}}` |
| columns | | string[] \| null | ✓ | 选取的列；null = 全部 | `null` |
| downloaded_at | | datetime | ✓ | UTC，精确到秒 | `2026-01-02T03:04:05+00:00` |

<a id="goldfile"></a>
## gold 文件（通用）

公有 gold：全系统一份，所有策略只读，读的时候按品种池和年份过滤。每张 gold 表是 [REF 参考数据](#ref) 里的一个参考实体（Instrument、InstrumentIdentifier）或 [MKT 市场数据](#mkt) 里的一个事实实体（DailyBar），列定义见各实体。

规则（所有 gold 表共用）：

- 路径：`gold/{表}/year={YYYY}/{表}.parquet`（按事件时间的年分区）；行数少的表不分区，写成 `gold/{表}/{表}.parquet`
- 数据列 = [FieldMap](#fieldmap) 里该 `(provider, dataset)` 的 `field`（标准字段名）
- `timestamp` 按 frequency 对齐：日线 = 交易日收盘时间（XNYS 16:00 New York 换成 UTC）
- 写之前先建 `gold/_meta/lock` 写锁；按主键合并，主键相同、值没变的行不动，值变了就给旧行写 `known_to`，再加一行新版本；只重写有变化的年分区
- 每个 `.parquet` 旁边写一份同名 `.json`（[CleanRecord](#cleanrecord)）

<a id="cleanrecord"></a>
## CleanRecord 清洗记录

每个 gold `.parquet` 旁边的同名 `.json`，Ⅱ、Ⅳ 写。Schema：[clean-record.schema.json](../D3_physical/schemas/clean-record.schema.json)。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| filename | PK, FK→DataFile | string | ✓ | 隐含：gold 文件的 filename，扩展名换成 `.json` | |
| start | | date | ✓ | 最早一行的日期 | `2018-01-02` |
| end | | date | ✓ | 最晚一行的日期 | `2026-01-02` |
| sources | FK→DataFile | string[] | ✓ | 用到的 bronze 文件 key | `["providers/ibkr/bronze/TRADES/20261211_conId=515416632_date=20251215-.csv"]` |

<a id="auditlog"></a>
## AuditLog / ObjectEntry 审计日志

每个 ECS 任务结束时写一份，**成功和失败都写**。Schema：[audit-log.schema.json](../D3_physical/schemas/audit-log.schema.json)。作用：知道每个 S3 对象是哪次运行、哪个代码版本写的；用 `version_id` 可以把策略文件夹还原到任意一次运行结束时的状态。

**AuditLog**

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| schema | | const | ✓ | `urn:oxs:schema:audit-log:1` | |
| run_id | PK | string | ✓ | 任务开始时间 UTC，`YYYYMMDDTHHMMSSZ` | `20260102T200012Z` |
| strategy | FK→Strategy | string | 二选一 | 策略任务写 | `strategy_example` |
| provider | FK→Provider | string | 二选一 | 数据更新任务写 | `ibkr` |
| command | | string | | 容器命令 | `python -m oxs.live rebalance strategy_example --submit` |
| started_at / finished_at | | datetime | ✓ | | |
| exit_code | | int | ✓ | 0 正常；1 blocked 或部分拒单；其他 = 异常 | `0` |
| git_sha | | string | ✓ | 镜像里的代码版本 | `3eaab8d` |
| image_digest | | string | | | `sha256:…` |
| run_record | FK→Run | string \| null | | 这次写出的调仓请求记录 key | |
| objects | | ObjectEntry[] | ✓ | 新增或改动的对象 | |
| deleted | | string[] | ✓ | 在 S3 上删掉的 key（例如被替换的旧 gold 文件） | |

**ObjectEntry**

| 字段 | 键 | 类型 | 必填 | 说明 |
|---|---|---|---|---|
| run_id | PK, FK→AuditLog | string | ✓ | 隐含 |
| key | PK | string | ✓ | S3 key |
| sha256 | | string(64 hex) | ✓ | 文件内容哈希 |
| size | | int | ✓ | 字节 |
| version_id | | string | ✓ | S3 PutObject 返回的 VersionId |
| content_type | | string | | |

<a id="report"></a>
## Report 报告

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| filename | PK | string | ✓ | 完整路径（= S3 key） | `strategy/{name}/records/2026-12-11-backtest_IS-20240701-20250630_OOS-20250731-20261211.pdf` |
| kind | | `backtest` \| `backtest_returns` \| `live_trading` | ✓ | backtest = 每次手动回测一份，`{last_session}-backtest_IS-{起止}_OOS-{起止}.pdf`（没有 split 时 `_FULL-{起止}`）；backtest_returns = `backtest-returns.csv`，每次回测覆盖；live_trading = `{last_session}-live-trading.pdf` | |
| strategy | FK→Strategy | string | ✓ | 从路径解析；回测是独立命令，不对应 Run | `strategy_example` |

`backtest-returns.csv` 的列（一行 = 一个交易日，升序）；给人看和画图用，performance 不读（和实盘对比用 [SimPnl](#simpnl)）：

| 列 | 类型 | 说明 |
|---|---|---|
| session | date | 交易日 |
| strategy | float | 策略当天的回测收益 |
| benchmark | float | 品种池等权基准当天的收益 |
| turnover | float | 当天的单边换手 |

<a id="s3-object-metadata"></a>
## S3 对象元数据

每个对象上传时附带的用户元数据头。Schema：[s3-object-metadata.schema.json](../D3_physical/schemas/s3-object-metadata.schema.json)。S3 限制用户元数据总共 ≤ 2 KB，所以这里只放定位和校验字段，详细内容在同名 `.json` 和 AuditLog 里。

| 头 | 必填 | 说明 | 示例 |
|---|---|---|---|
| `x-amz-meta-sha256` | ✓ | 文件内容 SHA-256 | `9f86d0…` |
| `x-amz-meta-producer` | ✓ | 写出文件的模块 | `oxs.etl.provider.ibkr.extract` |
| `x-amz-meta-run-id` | ✓ | 对应 AuditLog.run_id | `20260102T200012Z` |
| `x-amz-meta-git-sha` | ✓ | | `3eaab8d` |
| `x-amz-meta-schema` | | JSON 文件对应的 schema `$id` | `urn:oxs:schema:run-record:1` |
| `x-amz-meta-layer` | | `bronze` \| `gold` \| `state` \| `records` \| `meta` \| `config` \| `metadata`（供应商目录：provider.yaml、field_map 等） | `bronze` |
| `x-amz-meta-sidecar` | | 同名 `.json` 元数据的 key | |
