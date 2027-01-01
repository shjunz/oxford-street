# 数据登记表 Data Registry

本文件给出 D1-D4 所有图共用的名字和 ID，以及它们之间的对应关系。图里出现的每个域、实体、数据集、物理对象，都以这里的写法为准；改名时先改这里，再改图。

本文件按从上到下的顺序分为 6 部分；R4 步骤、R5 任务和基础设施在 [workflow_registry.md](../Workflow_Entity/workflow_registry.md)，两个文件用同一套 R 编号：

| 部分 | 内容 | 对应的图 |
|---|---|---|
| R1 | 域 | D1 |
| R2 | 实体 | D1、D2.1（每个业务域一张）、D2.2 |
| R3 | 数据集 | D4.2 |
| R6 | 追溯矩阵：实体 → 数据集 → 物理对象 → 步骤 | D2、D4.2、D3.1 |
| R7 | 术语统一 | 全部 |
| R8 | 未定义的信息 | 全部 |

**未定义**指还没有决定的信息，图和表里直接写"未定义"，不猜（见 R8）。

## R1 域

域指一组属于同一业务范围、以同一个来源为准的实体。域 ID 是图上框名开头的大写缩写，域颜色在 [common/style.iuml](../../3_architecture/Data_architecture/common/style.iuml) 里定义。

| 域 | ID | 实体 | 真相来源 | 写入步骤 | 负责人 |
|---|---|---|---|---|---|
| 参考数据 | `REF` | Instrument、InstrumentIdentifier、TradingSession、RollSchedule | Instrument、InstrumentIdentifier、TradingSession：数据供应商；RollSchedule：本系统（由合约信息和交易日历算出） | MD4 | 未定义 |
| 市场数据 | `MKT` | DailyBar、IntradayBar、FeatureValue | DailyBar、IntradayBar：数据供应商；FeatureValue：本系统（由公有 gold 算出） | MD6、MD7 | 未定义 |
| 策略与调仓 | `STR` | Strategy、UniverseMembership、Run、TargetWeight、SimPnl、SimPosition、Deployment | Strategy、UniverseMembership、Deployment：策略配置和 deployment 登记；Run、TargetWeight、SimPnl、SimPosition：本系统 | 人工、LC7、RB4.1、RB15、DS2 | 未定义 |
| 执行与账户 | `EXE` | Order、Fill、EquitySnapshot、PositionSnapshot、StrategyPnl、PerformanceAttribution、ClosePrice、Reconciliation、Settlement、MarginSnapshot、OrderEvent | 订单意图和去重：本系统；订单状态、订单状态变化、成交、净值、持仓、保证金、收盘价：IBKR；StrategyPnl、PerformanceAttribution、Reconciliation、Settlement：本系统（由其他实体算出） | RB2、RB7.3、RB8、RB14、PF3、PF4、PF6、PF8 | 未定义 |
| 研究 | `RES` | NewsArticle、NewsSummary、EconomicHypothesis、HypothesisReview | NewsArticle：新闻供应商；NewsSummary、EconomicHypothesis：本系统（经 Amazon Bedrock 由 LLM 写出）；HypothesisReview：Researcher | FN2、HY3、HY5 | 未定义 |
| 基金 | `FND` | Fund、Investor、CapitalFlow、FundDaily、InvestorLot、Allocation、IssuedReport | Fund、Investor、CapitalFlow：人工录入；FundDaily、InvestorLot、Allocation、IssuedReport：本系统（由策略的盈亏和资金进出算出） | 人工、FS1、FS3、FS4、FS5 | Account Owner |
| 数据目录与运行元数据 | `CAT` | Provider、ProviderDataset、ProviderField、FieldMap、DataFile、DownloadRecord、CleanRecord、FeatureRecord、AuditLog、ObjectEntry、Report | 供应商目录：人工维护的版本；其余：写数据的步骤 | 人工、MD3、MD4、MD6、MD7、BT2、PF9、TK6 | 未定义 |

外部系统的 ID 如下，名字和 C1-context 相同。C1 里不和本系统交换数据的元素和箭头（LC1–LC4、只登录 IBKR 的人）不列：

| 外部系统 | ID | C1 里的元素 | 和本系统交换的数据 |
|---|---|---|---|
| Oxford Street | `SYS` | Oxford Street（Software System） | — |
| Account Owner | `EXT-AO` | Account Owner（Person） | FS1 入金、赎回；看基金 Scorecard、对账单（C2 的无编号箭头） |
| Researcher & PM | `EXT-QR` | Researcher & PM（Person） | HY4 看经济假设；HY5 写回假设的状态；取数据到本机（C2 的无编号箭头） |
| Ops | `EXT-QD` | Ops（Person） | LC7 策略上线 / 下线；取数据到本机（C2 的无编号箭头） |
| QuantConnect | `EXT-QC` | QuantConnect（External） | LC5 移植策略，带来策略配置 |
| Oxford Street Data Provider | `EXT-DP` | 同名（External） | MD2 期货合约信息（含交易时段）、日线、日内 K 线 |
| IBKR TWS | `EXT-IBKR` | 同名（External） | RB2 RB7 RB8 PF1–PF4 进，RB14 出 |
| Federal Reserve Board | `EXT-FED` | 同名（External） | FN1 新闻目录和正文 |
| Amazon Bedrock | `EXT-BDR` | 同名（External） | HY2 过滤、写摘要、提出经济假设 |

## R2 实体

实体 ID 是英文名（PascalCase），D1-D4 和数据字典里写法完全一致。D1 列说明它在 D1 上是一个概念实体，还是 D1 某个概念实体的细化。

实体编号写成 `域-序号`，例如 `STR-3` = Run，在所有图、数据字典和下面的表里相同，用来从实体找到它的文件。新实体在本域末尾接着编；删掉的编号不再使用。

| 编号 | 实体 | 域 | 粒度 | D1 |
|---|---|---|---|---|
| REF-1 | Instrument | REF | 一个证券 | 概念实体 |
| REF-2 | InstrumentIdentifier | REF | 一个代码的一段有效期 | 概念实体 |
| MKT-1 | DailyBar | MKT | 证券 × 交易日 × 版本 | 概念实体 |
| MKT-2 | FeatureValue | MKT | 特征集 × 定义版本 × 证券 × 交易日 | 概念实体 |
| MKT-3 | IntradayBar | MKT | 证券 × K 线长度 × K 线结束时刻 × 版本 | 概念实体 |
| STR-1 | Strategy | STR | 一个策略 | 概念实体 |
| STR-2 | UniverseMembership | STR | 策略 × 证券 × 有效期 | 概念实体 |
| STR-3 | Run | STR | 策略 × 执行日 × 调仓时间点 | 概念实体 |
| STR-4 | TargetWeight | STR | 策略 × 执行日 × 调仓时间点 × 证券 | 概念实体 |
| STR-5 | SimPnl | STR | 策略 × 交易日 | 概念实体 |
| STR-6 | SimPosition | STR | 策略 × 交易日 × 品种 | 概念实体 |
| EXE-1 | Order | EXE | 一个 client_order_id | 概念实体 |
| EXE-2 | Fill | EXE | 券商 × 成交编号 | 概念实体 |
| EXE-3 | EquitySnapshot | EXE | 策略 × 交易日 × 版本 | 概念实体 |
| EXE-4 | PositionSnapshot | EXE | 策略 × 记录时刻 × 合约 | 概念实体 |
| EXE-5 | StrategyPnl | EXE | 策略 × 交易日 | 概念实体 |
| EXE-6 | PerformanceAttribution | EXE | 策略 × 交易日 | 概念实体 |
| EXE-7 | ClosePrice | EXE | 策略 × 合约 × 交易日 | 概念实体 |
| CAT-1 | Provider | CAT | 一个供应商 | 概念实体 |
| CAT-2 | ProviderDataset | CAT | 供应商 × 表 | 概念实体 |
| CAT-3 | ProviderField（含代码表 ProviderCode） | CAT | 表 × 字段；代码表：代码集 × 代码 | 概念实体 |
| CAT-4 | FieldMap | CAT | 表 × 供应商字段 | 概念实体 |
| CAT-5 | DataFile | CAT | 一个保存下来的数据文件 | 概念实体 |
| CAT-6 | DownloadRecord | CAT | 一个 bronze 文件 | 概念实体 |
| CAT-7 | CleanRecord | CAT | 一个 gold 文件 | 概念实体 |
| CAT-8 | FeatureRecord | CAT | 一个 feature 文件 | 概念实体 |
| CAT-9 | AuditLog | CAT | 一次任务 | 概念实体 |
| CAT-10 | ObjectEntry | CAT | 任务 × 写入的对象 | 概念实体 |
| CAT-11 | Report | CAT | 一份报告 | 概念实体 |
| STR-7 | Deployment | STR | 策略 × 账户 × 一段运行（账户是 paper 或 live，由 mode 标出） | 概念实体 |
| EXE-8 | Reconciliation | EXE | deployment × 交易日 | 概念实体 |
| EXE-9 | Settlement | EXE | 一个 deployment | 概念实体 |
| CAT-12 | AccountFence | CAT | 一个账户 | 概念实体 |
| REF-3 | TradingSession | REF | 品种 × 交易日 × 时段种类 × 时段 × 版本 | 概念实体 |
| REF-4 | RollSchedule | REF | 一个到期月合约 | 概念实体 |
| EXE-10 | MarginSnapshot | EXE | 策略 × 记录时刻 | 概念实体 |
| EXE-11 | OrderEvent | EXE | 订单 × 状态变化 | 概念实体 |
| RES-1 | NewsArticle | RES | 供应商 × 新闻 | 概念实体 |
| RES-2 | NewsSummary | RES | 新闻 × 运行 | 概念实体 |
| RES-3 | EconomicHypothesis | RES | 一条经济假设 | 概念实体 |
| RES-4 | HypothesisReview | RES | 经济假设 × 评审时刻 | 概念实体 |
| FND-1 | Fund（含费率 Fee） | FND | 一个基金；费率：基金 × 有效期 | 概念实体 |
| FND-2 | Investor | FND | 基金 × 投资人 | 概念实体 |
| FND-3 | CapitalFlow | FND | 一笔入金、赎回或更正 | 概念实体 |
| FND-4 | FundDaily | FND | 基金 × 交易日 | 概念实体 |
| FND-5 | InvestorLot | FND | 一笔入金 × 交易日 | 概念实体 |
| FND-6 | Allocation | FND | 基金 × 交易日 × 策略（现金也算一行） | 概念实体 |
| FND-7 | IssuedReport | FND | 一份发出去的报告 | 概念实体 |

**共享特征和策略专属信号的分界**：FeatureValue 只放多个策略都会用的特征（收益、波动率、ADV 等），由 MD7 从公有 gold 算出；只有一个策略用的信号（例如 strategy_example 的 12-1 动量）留在策略的 `weights.py`（RB5），不进 feature 层。

**策略需要才进 R2**：策略和系统运行用不到的 IBKR 数据不提取，也不进 R2；IBKR 能给的数据不论采不采，都按四级记在 [IBKR 期货数据能力目录](../../3_architecture/Data_architecture/provider/IBKR/futures-data-catalog.md)，供 Researcher 参考。

**新闻全文只存 15 天**：NewsArticle 的全文在 bronze，15 天后由 S3 lifecycle 删掉；标题、链接、发布时间另存在新闻目录，长期保存，所以 15 天以后只能从链接回到原文。

**经济假设只追加**：EconomicHypothesis、HypothesisReview 写进去以后不改；改状态 = 追加一条 HypothesisReview，最新的一条就是当前状态，没有评审记录的假设是待看。

**资金进出只追加**：CapitalFlow 写进去以后不改；录错了追加一条更正（`voids` 写要撤掉的编号），再追加一条对的。FundDaily、InvestorLot、Allocation 每次都从第一天重算并覆盖，和上次保存的不同时打印从哪天起不同；已经发出去的报告（IssuedReport）不覆盖。

**基金的真实数据不进 git**：仓库是公开的，本机的基金文件夹是 `docs/6_fund_record/fund/{fund}/`，S3 上是 `fund_record/{fund}/`；只有示例基金 `fund_example` 进 git，它的客户A、客户B 是虚拟客户。

**基金报告只留位置**：募资报告、投资人报告的新内容和它们要用的数据（按品种的持仓和盈亏、敞口、成本、每期说明）现在不记录，也不进 R2；存放位置在 D3.1 上用灰色虚线框标出，开始做时再加实体。

**特征只按最新 gold 算**：gold 修订后重算并覆盖，不像 gold 那样带 known_from，所以不能还原过去某一时刻算出的值。要保留旧结果就写新版本 `v{n}`。

## R3 数据集

数据集 ID 写成 `层.名字`。名字和它实现的实体同名（snake_case）；没有对应实体的数据集写明"不对应实体"。

| 数据集 | 层 | 实现的实体 | 粒度 | 更新频率 |
|---|---|---|---|---|
| `src.provider_api` | 来源 | —（外部 `EXT-DP`） | 供应商的一行 | 调仓前增量；每日休市后增量（第一次即全量） |
| `src.strategy_config` | 来源 | —（外部 `EXT-QC` LC5、`EXT-QD` LC7） | 一个策略 | 人工修改时 |
| `src.ibkr` | 来源 | —（外部 `EXT-IBKR`） | 账户、订单、成交、净值 | 实时 |
| `src.deployment_registry` | 来源 | STR-7 Deployment（外部 `EXT-QD` LC7） | 一个 deployment | 上线、暂停、停止、关闭时 |
| `bronze.{provider}.{dataset}` | bronze | CAT-5 DataFile + CAT-6 DownloadRecord | 供应商的一行（原样） | 每个交易日 |
| `silver.{provider}.{dataset}` | silver | 不对应实体（不保存） | 供应商的一行（已标准化） | 随 bronze |
| `gold.instrument` | gold | REF-1 Instrument | 一个证券 | 每个交易日 |
| `gold.instrument_identifier` | gold | REF-2 InstrumentIdentifier | 一个代码的一段有效期 | 每个交易日 |
| `gold.daily_bar` | gold | MKT-1 DailyBar | 证券 × 交易日 × 版本 | 每个交易日 |
| `gold.intraday_bar` | gold | MKT-3 IntradayBar | 证券 × K 线长度 × K 线结束时刻 × 版本 | 每次调仓；每个交易日 |
| `gold.trading_session` | gold | REF-3 TradingSession | 品种 × 交易日 × 时段种类 × 时段 × 版本 | 每次调仓；每个交易日 |
| `gold.roll_schedule` | gold | REF-4 RollSchedule | 一个到期月合约 | 每次调仓；每个交易日 |
| `feature.{feature_set}` | feature | MKT-2 FeatureValue | 特征集 × 定义版本 × 证券 × 交易日 | 每个交易日（gold 更新后） |
| `strategy_input.universe_membership` | 策略输入 | STR-2 UniverseMembership | 策略 × 证券 × 有效期 | 修改策略配置时 |
| `strategy_input.signal_panel` | 策略输入 | 不对应实体（中间结果，不保存） | 交易日 × 证券 的矩阵 | 每次调仓 |
| `run_output.target_weight` | 运行输出 | STR-4 TargetWeight | 策略 × 执行日 × 调仓时间点 × 证券 | 每次调仓 |
| `run_output.run` | 运行输出 | STR-3 Run | 策略 × 执行日 × 调仓时间点 | 每次调仓 |
| `run_output.order` | 运行输出 | EXE-1 Order | 一个 client_order_id | 发单、同步券商时 |
| `run_output.fill` | 运行输出 | EXE-2 Fill | 券商的一笔成交 | 同步券商时 |
| `run_output.equity_snapshot` | 运行输出 | EXE-3 EquitySnapshot | 策略 × 交易日 × 版本 | 每次调仓连接 IBKR 时；每个交易日收盘后 |
| `run_output.position_snapshot` | 运行输出 | EXE-4 PositionSnapshot | 策略 × 记录时刻 × 合约 | 每次调仓下单前；每个交易日收盘后 |
| `run_output.strategy_pnl` | 运行输出 | EXE-5 StrategyPnl | 策略 × 交易日 | 每个交易日收盘后 |
| `run_output.sim_pnl` | 运行输出 | STR-5 SimPnl | 策略 × 交易日 | 每个交易日，公有 gold 更新后 |
| `run_output.sim_position` | 运行输出 | STR-6 SimPosition | 策略 × 交易日 × 品种 | 每个交易日，公有 gold 更新后 |
| `run_output.performance_attribution` | 运行输出 | EXE-6 PerformanceAttribution | 策略 × 交易日 | 每个交易日（仿真和实盘都有的日子） |
| `run_output.close_price` | 运行输出 | EXE-7 ClosePrice | 策略 × 合约 × 交易日 | 每个交易日收盘后（有变化时） |
| `run_output.report` | 运行输出 | CAT-11 Report | 一份报告（含每日回测收益） | 回测：手动运行时；表现评估：每个交易日 |
| `run_output.reconciliation` | 运行输出 | EXE-8 Reconciliation | deployment × 交易日 | 每个交易日收盘后 |
| `run_output.settlement` | 运行输出 | EXE-9 Settlement | 一个 deployment | `performance --settle` 时 |
| `run_output.margin_snapshot` | 运行输出 | EXE-10 MarginSnapshot | 策略 × 记录时刻 | 每次调仓下单前；每个交易日收盘后 |
| `run_output.order_event` | 运行输出 | EXE-11 OrderEvent | 订单 × 状态变化 | 发单、同步券商时 |
| `src.news_feed` | 来源 | —（外部 `EXT-FED`） | 一篇新闻 | 每个交易日 |
| `bronze.fed.news` | bronze | RES-1 NewsArticle（全文）+ CAT-6 DownloadRecord | 一篇新闻（原样） | 每个交易日 |
| `research.news_index` | 研究 | RES-1 NewsArticle（标题、链接、发布时间） | 一篇新闻 | 每个交易日 |
| `research.news_summary` | 研究 | RES-2 NewsSummary | 新闻 × 运行 | 每个交易日，新闻下载之后 |
| `research.hypothesis` | 研究 | RES-3 EconomicHypothesis | 一条经济假设 | 每个交易日，新闻下载之后 |
| `research.hypothesis_review` | 研究 | RES-4 HypothesisReview | 经济假设 × 评审时刻 | Researcher 运行 review 时 |
| `fund.fund` | 基金 | FND-1 Fund | 一个基金 | 人工修改时 |
| `fund.investor` | 基金 | FND-2 Investor | 基金 × 投资人 | 人工修改时 |
| `fund.capital_flow` | 基金 | FND-3 CapitalFlow | 一笔入金、赎回或更正 | 运行 flow 命令时 |
| `fund.fund_daily` | 基金 | FND-4 FundDaily | 基金 × 交易日 | 生成报告时（不带 `--asof`） |
| `fund.investor_lot` | 基金 | FND-5 InvestorLot | 一笔入金 × 交易日 | 生成报告时（不带 `--asof`） |
| `fund.allocation` | 基金 | FND-6 Allocation | 基金 × 交易日 × 策略 | 生成报告时（不带 `--asof`） |
| `fund.issued_report` | 基金 | FND-7 IssuedReport | 一份发出去的报告 | 生成报告并带 `--issue` 时 |

## R6 追溯矩阵

追溯矩阵指每个实体从 D2 的实体到 D4.2 的数据集、再到 D3.1 存放对象的对应。**存放对象**是 D3.1 的 key（省略桶名）。一个实体只有一个目标存放位置。只想查一个实体在哪个文件夹时，看 [data-location.csv](data-location.csv)。

实盘的实体（Run、TargetWeight、Order、OrderEvent、Fill、EquitySnapshot、PositionSnapshot、MarginSnapshot、StrategyPnl、PerformanceAttribution、ClosePrice、Reconciliation、Settlement 和表现评估报告）按 deployment 存放：下表的 `strategy/{name}/records/` 对它们指 deployment 文件夹 `strategy/{name}/deployments/{id}/records/`，运行审计同样在 `deployments/{id}/_meta/audit/`；`strategy/deployments.yaml` 出现之前的 deployment 的 id 就是策略名，文件夹就是策略文件夹，所以原有文件的 key 不变。SimPnl、SimPosition 和回测报告属于策略，仍在策略文件夹。

| 实体 | 数据集（D4.2） | 存放对象（D3.1） | 写 | 读 |
|---|---|---|---|---|
| REF-1 Instrument | `gold.instrument` | `gold/instrument/instrument.parquet` | MD4 | MD5、BT1、DS1、RB8、RB10、PF4、PF8、人工下载 |
| REF-2 InstrumentIdentifier | `gold.instrument_identifier` | `gold/instrument_identifier/instrument_identifier.parquet` | MD4 | MD5、RB4.1、人工下载 |
| REF-3 TradingSession | `gold.trading_session` | `gold/trading_session/year={YYYY}/trading_session.parquet` | MD4 | MD4（算换月日历）、人工下载 |
| REF-4 RollSchedule | `gold.roll_schedule` | `gold/roll_schedule/roll_schedule.parquet` | MD4 | 人工下载 |
| MKT-1 DailyBar | `gold.daily_bar` | `gold/daily_bar/year={YYYY}/daily_bar.parquet` | MD6 | MD7、RB4.2、BT1、DS1、FS2、FS4、FS5、人工下载 |
| MKT-3 IntradayBar | `gold.intraday_bar` | `gold/intraday_bar/date={YYYY-MM-DD}/intraday_bar.parquet` | MD6 | — |
| MKT-2 FeatureValue | `feature.{feature_set}` | `feature/{feature_set}/v{n}/year={YYYY}/feature.parquet` | MD7 | RB4.2、BT1、DS1 |
| STR-1 Strategy | `src.strategy_config` | `strategy/{name}/config.yaml` | 人工 | RB1、MD7（特征定义） |
| STR-2 UniverseMembership | `strategy_input.universe_membership` | `strategy/{name}/config.yaml` 的 `universe`（每个成员加 valid_from / valid_to） | 人工 | RB4.1 |
| STR-3 Run | `run_output.run` | `strategy/{name}/records/{exec_session}T{HHMM}-rebalance.json` | RB15 | PF5 |
| STR-4 TargetWeight | `run_output.target_weight` | 同 Run（内嵌） | RB15 | — |
| STR-5 SimPnl | `run_output.sim_pnl` | `strategy/{name}/records/sim-pnl.csv` | DS2 | PF7 |
| STR-6 SimPosition | `run_output.sim_position` | `strategy/{name}/records/sim-positions.csv` | DS2 | PF7、FS4、FS5（只有回测基金） |
| EXE-1 Order | `run_output.order` | `strategy/{name}/records/ibkr-orders.json` | RB7.3、RB14、PF3 | RB13、PF6、PF8 |
| EXE-2 Fill | `run_output.fill` | `strategy/{name}/records/ibkr-fills.json` | RB7.3、PF3 | PF6、PF8 |
| EXE-3 EquitySnapshot | `run_output.equity_snapshot` | `strategy/{name}/records/ibkr-equity.csv` | RB2、PF4 | 人工对账 |
| EXE-4 PositionSnapshot | `run_output.position_snapshot` | `strategy/{name}/records/ibkr-positions.csv` | RB8、PF4 | PF8、FS4、FS5 |
| EXE-5 StrategyPnl | `run_output.strategy_pnl` | `strategy/{name}/records/strategy-pnl.csv` | PF6 | RB6、PF8、PF9、FS2 |
| EXE-6 PerformanceAttribution | `run_output.performance_attribution` | `strategy/{name}/records/performance-attribution.csv` | PF8 | PF9 |
| EXE-7 ClosePrice | `run_output.close_price` | `strategy/{name}/records/ibkr-closes.csv` | PF6 | PF6、PF8、PF9 |
| CAT-1 Provider、CAT-2 ProviderDataset、CAT-3 ProviderField、CAT-4 FieldMap | — | `providers/{provider}/metadata/` | 人工、TK6（data_update，上传副本） | MD2、MD5 |
| CAT-5 DataFile + CAT-6 DownloadRecord | `bronze.{provider}.{dataset}` | `providers/{provider}/bronze/{dataset}/{download_date}_{filters}.csv` + `.json` | MD3 | MD1、MD4、MD5、人工下载 |
| CAT-5 DataFile + CAT-7 CleanRecord | `gold.*` | 每个 gold `.parquet` 旁的同名 `.json` | MD4、MD6 | — |
| CAT-5 DataFile + CAT-8 FeatureRecord | `feature.*` | 每个 feature `.parquet` 旁的同名 `.json`（特征定义版本、代码版本、用到的 gold 文件和它们的 ETag、品种） | MD7 | — |
| CAT-9 AuditLog + CAT-10 ObjectEntry | — | `providers/{provider}/_meta/audit/{run_id}.json`；`strategy/{name}/_meta/audit/{run_id}.json`；`research/_meta/audit/{run_id}.json`（含每次 LLM 调用的输入、输出、token 数、费用） | TK6 | — |
| CAT-11 Report | `run_output.report` | `strategy/{name}/records/*.pdf`、`records/backtest-returns.csv` | PF9、BT2 | FS2（只读 backtest-returns.csv，其他未定义） |
| STR-7 Deployment | `src.deployment_registry` | `strategy/deployments.yaml`（Git 仓库，不在 S3） | 人工（LC7，`python -m oxs.live deployment …`） | LC7、TK5、RB7、RB14、PF1–PF4、TK6、FS2 |
| EXE-8 Reconciliation | `run_output.reconciliation` | `strategy/{name}/records/ibkr-reconciliation.csv` | PF6 | 人工对账 |
| EXE-9 Settlement | `run_output.settlement` | `strategy/{name}/records/settlement.json` | PF9（`--settle`） | LC7（`deployment close`） |
| EXE-10 MarginSnapshot | `run_output.margin_snapshot` | `strategy/{name}/records/ibkr-margin.csv` | RB8、PF4 | 人工对账 |
| EXE-11 OrderEvent | `run_output.order_event` | `strategy/{name}/records/ibkr-order-events.csv` | RB7.3、RB14、PF3 | 人工对账 |
| RES-1 NewsArticle（全文）+ CAT-6 DownloadRecord | `bronze.fed.news` | `providers/fed/bronze/news/{download_date}_feed={feed}.jsonl` + `.json`（15 天后删掉） | FN2 | HY1 |
| RES-1 NewsArticle（标题、链接、发布时间） | `research.news_index` | `research/news/date={YYYY-MM-DD}/index.jsonl`（Glacier Instant Retrieval） | FN2 | HY1 |
| RES-2 NewsSummary | `research.news_summary` | `research/news/date={YYYY-MM-DD}/summary.jsonl`（Glacier Instant Retrieval） | HY3 | HY1（agent 阶段查以前的新闻） |
| RES-3 EconomicHypothesis | `research.hypothesis` | `research/hypothesis/date={YYYY-MM-DD}/{run_id}.json` | HY3 | HY1、HY4 |
| RES-4 HypothesisReview | `research.hypothesis_review` | `research/hypothesis_review/{hypothesis_id}/{reviewed_at}.json` | HY5 | HY1、HY4 |
| FND-1 Fund | `fund.fund` | `fund_record/{fund}/fund.yaml` | 人工 | FS2、FS4、FS5 |
| FND-2 Investor | `fund.investor` | `fund_record/{fund}/investors.csv` | 人工 | FS1、FS2 |
| FND-3 CapitalFlow | `fund.capital_flow` | `fund_record/{fund}/flows.csv` | FS1 | FS2 |
| FND-4 FundDaily | `fund.fund_daily` | `fund_record/{fund}/records/fund-daily.csv` | FS3 | FS4、FS5 |
| FND-5 InvestorLot | `fund.investor_lot` | `fund_record/{fund}/records/investor-lots.csv` | FS3 | FS5 |
| FND-6 Allocation | `fund.allocation` | `fund_record/{fund}/records/allocation.csv` | FS3 | FS4、FS5 |
| FND-7 IssuedReport | `fund.issued_report` | `fund_record/{fund}/records/issued/{最后交易日}-scorecard.pdf`、`{最后交易日}-statement-{投资人}.pdf`，各带一个同名 `.json`；没有发出去的报告在 `records/` 里，随时可以重算，不算实体 | FS4、FS5（`--issue`） | 人工 |
| CAT-12 AccountFence | — | `accounts/{account}/_meta/deployment.json`；账户锁 `accounts/{account}/_meta/lock` | RB7、PF1–PF4（第一次运行时占用）、PF9（结算后释放） | RB7、RB14、PF1–PF4 |

## R7 术语统一

旧文档里同一个东西有几种叫法。下表左列是以后统一使用的写法，右列的旧写法不再使用。

C4 图上的"调仓请求记录 JSON""IBKR 订单账本""IBKR 成交账本""IBKR 净值账本"是文件的叫法，继续使用；它们保存的实体依次是 Run（含 TargetWeight）、Order、Fill、EquitySnapshot。

| 规范写法 | 不再使用的写法 |
|---|---|
| D2.1-REF、D2.1-MKT、D2.1-STR、D2.1-EXE、D2.1-RES、D2.1-FND 逻辑数据模型（每个业务域一张，合称 D2.1） | 逻辑数据模型：业务实体、业务 ERD、domain-erd、D1a |
| D2.2 逻辑数据模型：数据目录与运行元数据 | 元数据 ERD、metadata-erd、D1b |
| D4.2 数据集血缘 | 数据血缘图、data-lineage、D0 |
| D3.1 存储布局 | 目标存储布局、storage-layout、物理设计、D3-physical-design |
| D4.1 任务 DAG | task-dag、D4-task-dag |
| `data_update_{provider}`（步骤 MD1、MD2、MD3–MD7） | 共享下载任务、建 gold 任务、`download_{provider}.{dataset}`、`build_gold.{表}`、任务一 |
| `trading_round_{strategy}` | 实盘交易轮（作 ID 用时）、任务二 |
| `gold.instrument` + `gold.instrument_identifier`（两个数据集） | `gold.instrument`（一个数据集同时指两张表） |
| Run | RunRecord、运行记录 |
| Order | OrderLedger |
| EquitySnapshot | EquityLedger |
| SimPnl、SimPosition | SimSnapshot、每日仿真结果、`{session}-sim.json` |
| 收益归因（PerformanceAttribution） | 收益差分解 |
| 仿真交易（C2 container，`src/oxs/simulation/`）；包含 Backtest、Daily Sim | 回测（作 container 名用时）、`src/oxs/backtesting/` |
| 仿真引擎、仿真报告（C3 分组，`simulation_engine.py`、`simulation_report.py`）；Backtest 写出的 PDF 仍叫回测报告 | 回测引擎、回测报告（作组件名用时）、`backtest_engine.py`、`backtest_report.py` |
| `daily_sim_{strategy}`（Daily Sim 每日仿真） | `simulation_{strategy}` |
| DailyBar | GoldPrices、sharadar_SEP、私有 gold |
| InstrumentIdentifier | InstrumentMap、代码映射 |
| 步骤编号 LC1、RB5、TK1 这类场景前缀加序号（C4 和 D 图共用一套，见 R4） | D 图单独用的罗马数字编号 1-9 |
| 整数手订单 | 按股数叫的订单 |
| 期货合约信息 | 代码表、ticker 列表 |
| `feature.{feature_set}`（共享特征层，在 gold 之后） | 因子库、feature store、platinum 层；放在 silver 和 gold 之间的特征层 |

## R8 未定义的信息

下面的信息在现有文档和代码里都找不到，图上用橙色点线框或"未定义"标出，不猜。

| 项目 | 出现在 | 需要决定的内容 |
|---|---|---|
| 每个域的负责人 | D1、R1 | 每个域对哪个人负责 |
| 报告的读者 | R6 | 谁读回测报告和表现评估报告 |
| 供应商目录的维护人 | D1 | 谁维护数据字典、字段映射、provider.yaml |
| 第一个特征集的内容 | R2 FeatureValue、D4.2 | 先放哪些共享特征。定义写在策略 config.yaml 的 `features`（特征集、版本、每个特征的函数、价格字段、窗口） |
| 多个供应商时 MD7 放在哪 | D4.1、R5 | 特征用到多个供应商的 gold 时，MD7 在哪个任务里跑、等哪些 data_update |
| daily_sim 的部署 | D4.1、R5 | 触发方式和 ECS task definition（I 文档 PD-22，待办见 `docs/8_Project_Management/Draft/llx/deploy_daily_sim.md`） |
| 收益归因各部分的算式 | PerformanceAttribution | 代码里是第一版（`oxs.risk.post_trade.attribution`，算式见 `src/oxs/risk/post_trade/README.md`），要确认 |
| 一个 IBKR 账户跑多个策略时的持仓 | PositionSnapshot | IBKR 只给整个账户的持仓，怎么分到每个策略 |
| 交易日历、换月日历的使用方 | TradingSession、RollSchedule | 调仓时间点、换月改成读这两张表的步骤和时间；现在调仓时间点用 `exchange_calendars`，换月日期由 `oxs.execution.futures_contracts` 当场算出，规则和换月日历是同一份代码（`oxs.etl.transform.market.ibkr.calendars`） |
