# 规范登记表 Registry

本文件给出 D1-D4 所有图共用的名字和 ID，以及它们之间的对应关系。图里出现的每个域、实体、数据集、步骤、任务、物理对象，都以这里的写法为准；改名时先改这里，再改图。

本文件按从上到下的顺序分为 8 部分：

| 部分 | 内容 | 对应的图 |
|---|---|---|
| R1 | 域 | D1 |
| R2 | 实体 | D1、D2.1、D2.2 |
| R3 | 数据集 | D4.2 |
| R4 | 步骤（逻辑转换 → 任务 → 代码） | D4.1、D4.2、D4.3 |
| R5 | 任务和基础设施 | D4.1、D4.3 |
| R6 | 追溯矩阵：实体 → 数据集 → 物理对象 → 步骤 | D2、D4.2、D3.1 |
| R7 | 术语统一 | 全部 |
| R8 | 未定义的信息 | 全部 |

**未定义**指还没有决定的信息，图和表里直接写"未定义"，不猜（见 R8）。

## R1 域

域指一组属于同一业务范围、以同一个来源为准的实体。域 ID 是图上框名开头的大写缩写，域颜色在 [common/style.iuml](common/style.iuml) 里定义。

| 域 | ID | 实体 | 真相来源 | 写入步骤 | 负责人 |
|---|---|---|---|---|---|
| 参考数据 | `REF` | Instrument、InstrumentIdentifier、TradingSession、RollSchedule | Instrument、InstrumentIdentifier、TradingSession：数据供应商；RollSchedule：本系统（由合约信息和交易日历算出） | ⑪.2 | 未定义 |
| 市场数据 | `MKT` | DailyBar、IntradayBar、FeatureValue | DailyBar、IntradayBar：数据供应商；FeatureValue：本系统（由公有 gold 算出） | ⑪.4、⑪.5 | 未定义 |
| 策略与调仓 | `STR` | Strategy、UniverseMembership、Run、TargetWeight、SimPnl、SimPosition、Deployment | Strategy、UniverseMembership、Deployment：策略配置和 deployment 登记；Run、TargetWeight、SimPnl、SimPosition：本系统 | 人工、⑥、⑫.1、㉔、⑮（daily_sim） | 未定义 |
| 执行与账户 | `EXE` | Order、Fill、EquitySnapshot、PositionSnapshot、StrategyPnl、PerformanceAttribution、ClosePrice、Reconciliation、Settlement、MarginSnapshot、OrderEvent | 订单意图和去重：本系统；订单状态、订单状态变化、成交、净值、持仓、保证金、收盘价：IBKR；StrategyPnl、PerformanceAttribution、Reconciliation、Settlement：本系统（由其他实体算出） | ⑧、⑯.3、⑰、㉓、㉕.3、㉕.4、㉖.2、㉖.4 | 未定义 |
| 研究 | `RES` | NewsArticle、NewsSummary、EconomicHypothesis、HypothesisReview | NewsArticle：新闻供应商；NewsSummary、EconomicHypothesis：本系统（经 Amazon Bedrock 由 LLM 写出）；HypothesisReview：Quant Researcher | ②.2、②.5、②.7 | 未定义 |
| 数据目录与运行元数据 | `CAT` | Provider、ProviderDataset、ProviderField、FieldMap、DataFile、DownloadRecord、CleanRecord、FeatureRecord、AuditLog、ObjectEntry、Report | 供应商目录：人工维护的版本；其余：写数据的步骤 | 人工、⑪.1、⑪.2、⑪.4、⑪.5、⑮、㉗、㉙ | 未定义 |

外部系统的 ID 如下，名字和 C1-context 相同。C1 里不和本系统交换数据的元素和箭头（①-④、只登录 IBKR 的人）不列：

| 外部系统 | ID | C1 里的元素 | 和本系统交换的数据 |
|---|---|---|---|
| Oxford Street | `SYS` | Oxford Street（Software System） | — |
| Quant Researcher | `EXT-QR` | Quant Researcher（Person） | ②.6 看经济假设；②.7 写回假设的状态；㉚ 取数据到本机 |
| Quant Developer | `EXT-QD` | Quant Developer（Person） | ⑥ 策略上线 / 下线；㉚ 取数据到本机 |
| QuantConnect | `EXT-QC` | QuantConnect（External） | ⑤ 移植策略，带来策略配置 |
| Oxford Street Data Provider | `EXT-DP` | 同名（External） | ⑩ 期货合约信息（含交易时段）、日线、日内 K 线 |
| IBKR TWS | `EXT-IBKR` | 同名（External） | ⑧ ⑯ ⑰ ㉕ 进，㉓ 出 |
| Federal Reserve Board | `EXT-FED` | 同名（External） | ②.1 新闻目录和正文 |
| Amazon Bedrock | `EXT-BDR` | 同名（External） | ②.4 过滤、写摘要、提出经济假设 |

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

**共享特征和策略专属信号的分界**：FeatureValue 只放多个策略都会用的特征（收益、波动率、ADV 等），由 ⑪.5 从公有 gold 算出；只有一个策略用的信号（例如 strategy_example 的 12-1 动量）留在策略的 `weights.py`（⑬），不进 feature 层。

**策略需要才进 R2**：策略和系统运行用不到的 IBKR 数据不提取，也不进 R2；IBKR 能给的数据不论采不采，都按四级记在 [IBKR 期货数据能力目录](provider/IBKR/futures-data-catalog.md)，供 Quant Researcher 参考。

**新闻全文只存 15 天**：NewsArticle 的全文在 bronze，15 天后由 S3 lifecycle 删掉；标题、链接、发布时间另存在新闻目录，长期保存，所以 15 天以后只能从链接回到原文。

**经济假设只追加**：EconomicHypothesis、HypothesisReview 写进去以后不改；改状态 = 追加一条 HypothesisReview，最新的一条就是当前状态，没有评审记录的假设是待看。

**特征只按最新 gold 算**：gold 修订后重算并覆盖，不像 gold 那样带 known_from，所以不能还原过去某一时刻算出的值。要保留旧结果就写新版本 `v{n}`。

## R3 数据集

数据集 ID 写成 `层.名字`。名字和它实现的实体同名（snake_case）；没有对应实体的数据集写明"不对应实体"。

| 数据集 | 层 | 实现的实体 | 粒度 | 更新频率 |
|---|---|---|---|---|
| `src.provider_api` | 来源 | —（外部 `EXT-DP`） | 供应商的一行 | 调仓前增量；每日休市后增量（第一次即全量） |
| `src.strategy_config` | 来源 | —（外部 `EXT-QC` ⑤、`EXT-QD` ⑥） | 一个策略 | 人工修改时 |
| `src.ibkr` | 来源 | —（外部 `EXT-IBKR`） | 账户、订单、成交、净值 | 实时 |
| `src.deployment_registry` | 来源 | STR-7 Deployment（外部 `EXT-QD` ⑥） | 一个 deployment | 上线、暂停、停止、关闭时 |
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
| `research.hypothesis_review` | 研究 | RES-4 HypothesisReview | 经济假设 × 评审时刻 | Quant Researcher 运行 review 时 |

## R4 步骤

步骤编号是 D4.2 的线、D4.1 的步骤、D4.3 的每一步共用的 ID。编号只有一套，定义在 C4 的 [workspace.dsl](../System_architecture/workspace.dsl)，D 图直接用，同一个编号在两边是同一步。带小数点的是子步骤；只写 ⑪ 时指 ⑪.1-⑪.5 全部。

**C4 转移数据**列和 C4 图里表格的同名列逐字相同，`make diagrams`、`make data-diagrams` 会检查，不一样就报错。**C4 视图**列出画了或在表格里写了这一步的 C4 图（C2 = C2-containers，C2-deployment = C2-deployment-ibkr）。数据平台步骤的详细说明在 [common/steps.iuml](common/steps.iuml)。

| 编号 | C4 转移数据 | 逻辑转换（D4.2） | 任务 · 请求（D4.1） | C4 视图 |
|---|---|---|---|---|
| ① | 行情与基本面数据 | 不涉及数据集 | 人工 | C1、C2 |
| ② | 新闻、经济假设、研究和回测代码 | ②.1-②.8 的合称 | (1) data_update_fed<br>(2) research_hypothesis<br>(3) 人工 | 不单独画，写成子步骤 |
| ②.1 | GET 新闻目录和正文 | src.news_feed → 内存 | data_update_fed | C1、C2 |
| ②.2 | 新闻全文（bronze）、新闻目录 | src.news_feed → bronze.fed.news、research.news_index | data_update_fed | C2 |
| ②.3 | 当天的新闻、以前提出过的假设和状态 | 读 bronze.fed.news、research.news_index、research.hypothesis、research.hypothesis_review | research_hypothesis | C2 |
| ②.4 | 过滤、写摘要、提出经济假设的请求 | 经 Amazon Bedrock 的 Converse API，不写数据集 | research_hypothesis | C1、C2 |
| ②.5 | 新闻摘要、经济假设 | → research.news_summary、research.hypothesis | research_hypothesis | C2 |
| ②.6 | 待看的经济假设 | 读 research.hypothesis、research.hypothesis_review | 人工（review 命令） | C2 |
| ②.7 | 假设的状态和否决原因 | → research.hypothesis_review | 人工（review 命令） | C1、C2 |
| ②.8 | 研究和回测代码 | 不涉及数据集 | 人工 | C1、C2、C3-research |
| ③ | 策略通用函数 | 不涉及数据集 | 人工 | C1、C2、C3-research |
| ④ | 表现好的策略需要的数据清单 | 不涉及数据集 | 人工 | C1、C2 |
| ⑤ | 表现好的策略 | 移植策略 → src.strategy_config | 人工 | C1、C2 |
| ⑥ | 上线 / 下线指令 | 启用 / 停用策略的 EventBridge schedule（不是每轮的定时触发，定时触发是 ㉘.1） | 人工 | C1、C2、C3-live |
| ⑦ | 策略配置、取数和算权重的代码 | 读 src.strategy_config | rebalance | C2、C2-deployment、C3-strategy、C3-live |
| ⑧ | GET 时钟和交易日历 | (1) 读 src.ibkr 的时钟、交易日历<br>(2) src.ibkr → equity_snapshot（上一交易日的收盘净值） | rebalance | C1、C2、C2-deployment、C3-live |
| ⑨ | 已有数据、下载记录 | 读 bronze 的文件名（有同名 `.json` 的才算下载完，不读文件内容）：rebalance 找出本策略缺的数据，data_update 找出每张表上次下载到哪天 | (1) rebalance<br>(2) data_update | C2、C2-deployment、C3-etl、C3-strategy |
| ⑩ | GET 期货合约信息和日线 | src.provider_api → 内存 | (1) rebalance 增量<br>(2) data_update 增量，另合并还没写进 gold 的 bronze；第一次即全量 | C1、C2、C2-deployment、C3-etl、C3-strategy |
| ⑪ | 下载到的原始数据 | ⑪.1-⑪.5 的合称 | (1) rebalance（到 ⑪.4）<br>(2) data_update | 不单独画，写成子步骤 |
| ⑪.1 | 原始数据（bronze）、下载记录 | src.provider_api → bronze | (1) rebalance<br>(2) data_update | C2、C2-deployment、C3-etl、C3-strategy |
| ⑪.2 | 期货合约信息 | bronze 合约信息 → gold.instrument、gold.instrument_identifier、gold.trading_session、gold.roll_schedule | (1) rebalance 只补新出现、有变化的证券<br>(2) data_update 同上；`--rebuild` 全量重建 | C2、C2-deployment、C3-etl、C3-strategy |
| ⑪.3 | 原始数据（bronze） | bronze → silver | (1) rebalance<br>(2) data_update | C2、C2-deployment、C3-etl、C3-strategy |
| ⑪.4 | 公有 gold | silver → gold 事实（先加写锁，按主键合并、加版本） | (1) rebalance<br>(2) data_update | C2、C2-deployment、C3-etl、C3-strategy |
| ⑪.5 | 共享特征 | gold 事实 → feature（按时点算共享特征） | data_update（⑪.4 之后），只从 gold 变了的年份起重算 | C2、C2-deployment、C3-etl、C3-strategy |
| ⑫ | 公有 gold（价格表）、共享特征 | ⑫.1-⑫.2 的合称 | rebalance | 不单独画 |
| ⑫.1 | 品种池有效期 | src.strategy_config → universe_membership | rebalance（策略包的数据获取） | C3-strategy |
| ⑫.2 | 公有 gold（价格表）、共享特征 | gold、feature → signal_panel（按时点取数） | rebalance | C2、C2-deployment、C3-etl、C3-strategy |
| ⑬ | 每日权重 | signal_panel → target_weight | rebalance | C2、C2-deployment、C3-strategy、C3-live |
| ⑭（backtest） | 全部历史价格（gold）、每日权重（策略包） | 读 gold、算权重、回测 | backtest（独立命令，手动） | C2、C2-deployment、C3-strategy、C3-simulation |
| ⑭（daily_sim） | 更新到当天的历史价格（gold）、用当天代码算的每日权重（策略包） | 读 gold、算权重、回测，只取当天 | daily_sim（每个交易日自动） | C2、C2-deployment、C3-strategy、C3-simulation |
| ⑮（backtest） | 回测报告 PDF、每日回测收益 | signal_panel → report（回测报告、每日回测收益） | backtest | C2、C2-deployment、C3-simulation |
| ⑮（daily_sim） | 当天的仿真盈亏、仿真持仓 | signal_panel → sim_pnl、sim_position（只写当天） | daily_sim | C2、C2-deployment、C3-simulation |
| ⑯ | 上一轮本策略订单 | ⑯.1-⑯.3 的合称 | rebalance | 不单独画，写成子步骤 |
| ⑯.1 | GET 上一轮本策略订单的最新状态 | 读 src.ibkr 的订单状态、成交 | rebalance | C1、C2、C2-deployment、C3-live、C3-risk-pre-trade |
| ⑯.2 | 撤单请求 | 撤单，不写数据集 | rebalance | C1、C2、C2-deployment、C3-live、C3-risk-pre-trade |
| ⑯.3 | 上一轮订单的最新状态、成交 | src.ibkr → order、fill、order_event | rebalance | C1、C2、C2-deployment、C3-live、C3-risk-pre-trade |
| ⑰ | GET 账户、持仓、最新价、可借券 | (1) 读账户、持仓、最新价<br>(2) src.ibkr → position_snapshot、margin_snapshot（下单前） | rebalance | C1、C2、C2-deployment、C3-live、C3-risk-pre-trade、C3-execution |
| ⑱ | 数据、信号日调仓权重、账户、上一轮核对结果（未成交订单已撤） | 风控，不写数据集 | rebalance | C2、C2-deployment、C3-live、C3-risk-pre-trade、C3-execution |
| ⑲ | 通过检查的调仓权重 | target_weight → 整数手订单（内存） | rebalance | C2、C2-deployment、C3-live、C3-risk-pre-trade、C3-execution |
| ⑳ | 整数手订单 | 风控，不写数据集 | rebalance | C2、C2-deployment、C3-live、C3-risk-pre-trade、C3-execution |
| ㉑ | 通过检查的整数手订单 | 风控，不写数据集 | rebalance | C2、C2-deployment、C3-live、C3-risk-pre-trade、C3-execution |
| ㉒ | IBKR 订单账本 + IBKR 当前订单 | 读 order，去重 | rebalance | C2、C2-deployment、C3-live、C3-execution |
| ㉓ | 整数手订单 | run → order、order_event（先记再发） | rebalance | C1、C2、C2-deployment、C3-live、C3-execution |
| ㉔ | 调仓请求记录 JSON | 写 run、target_weight | rebalance | C2、C2-deployment、C3-live |
| ㉕ | 上一轮本策略订单、账户净值和收盘价 | ㉕.1-㉕.4 的合称 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | 不单独画，写成子步骤 |
| ㉕.1 | GET 上一轮本策略订单的最新状态 | 读 src.ibkr 的订单状态、成交 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C1、C2、C2-deployment、C3-live、C3-risk-pre-trade |
| ㉕.2 | 撤单请求 | 撤单，不写数据集 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C1、C2、C2-deployment、C3-live、C3-risk-pre-trade |
| ㉕.3 | 上一轮订单的最新状态、成交 | src.ibkr → order、fill、order_event | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C1、C2、C2-deployment、C3-live、C3-risk-pre-trade |
| ㉕.4 | GET 账户净值和收盘价 | src.ibkr → equity_snapshot、position_snapshot、margin_snapshot（收盘后） | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C1、C2、C2-deployment、C3-live、C3-risk-pre-trade |
| ㉖ | 上线以来的运行记录 | ㉖.1-㉖.4 的合称 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | 不单独画，写成子步骤 |
| ㉖.1 | 调仓请求记录 JSON | 读 run，找上线日 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C2、C2-deployment、C3-live、C3-risk-post-trade |
| ㉖.2 | IBKR 订单账本、成交账本 | order、fill、close_price → strategy_pnl | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C2、C2-deployment、C3-live、C3-risk-post-trade |
| ㉖.3 | 仿真盈亏、仿真持仓 | 读 sim_pnl、sim_position | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C2、C2-deployment、C3-live、C3-risk-post-trade |
| ㉖.4 | 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 | strategy_pnl、sim_pnl、sim_position、position_snapshot、order、fill → performance_attribution | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C2、C2-deployment、C3-live、C3-risk-post-trade |
| ㉗ | 表现评估报告 PDF | order、fill、strategy_pnl、performance_attribution → report | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C2、C2-deployment、C3-live、C3-risk-post-trade |
| ㉘ | 启动请求、连接设置、本策略上次保存的文件 | ㉘.1-㉘.5 的合称 | 全部任务 | 不单独画，写成子步骤 |
| ㉘.1 | 启动请求 | 不涉及数据集 | (1) rebalance、performance、data_update：EventBridge 定时<br>(2) daily_sim：data_update 成功后<br>(3) backtest：手动 | C2-deployment |
| ㉘.2 | 连接设置（账户 ID、Gateway 地址） | 不涉及数据集 | (1) rebalance<br>(2) performance<br>(3) data_update | C2-deployment |
| ㉘.3 | IBKR 用户名、密码 | 不涉及数据集 | (1) rebalance<br>(2) performance<br>(3) data_update | C2-deployment |
| ㉘.4 | 登录信息、请求、订单 | 不涉及数据集 | (1) rebalance<br>(2) performance<br>(3) data_update | C2-deployment |
| ㉘.5 | 本策略上次保存的文件 | 取回策略文件 | (1) trading_round 两个请求<br>(2) daily_sim | C2、C2-deployment、C3-runtime |
| ㉙ | 本策略的文件、运行审计 | 任务结束保存策略文件（data_update：有变化的供应商目录）、写 AuditLog | (1) trading_round 两个请求<br>(2) data_update<br>(3) daily_sim | C2、C2-deployment、C3-runtime |
| ㉚ | gold、bronze | gold、bronze → 使用者本机 | 不是任务 | C2 |

## R5 任务和基础设施

任务指一次被调度、作为整体成功或失败的执行单元。

**任务**（D4.1）

| 任务 | 每个 | 步骤 | 触发 |
|---|---|---|---|
| `data_update_{provider}` | 数据供应商 | ㉘.1-㉘.4、⑨、⑩、⑪.1-⑪.5、㉙ | EventBridge，每个交易日 16:45（芝加哥时间），增量更新，第一次即全量；`--rebuild` 手动全量重建 |
| `data_update_fed` | 新闻供应商 Fed | ㉘.1、⑨、②.1、②.2、㉙ | EventBridge（`oxs-live-sg`），每个交易日 16:45（芝加哥时间）；不连 ib-gateway；当天的正文到 1 MB 就停止下载，任务仍正常结束 |
| `research_hypothesis` | — | ㉘.1、②.3-②.5、㉙ | EventBridge（`oxs-research-sg`），每个交易日 17:15（芝加哥时间），在新闻下载之后；当天的 token 到上限时标出触顶，任务仍正常结束 |
| `trading_round_{strategy}` · 请求 `rebalance` | 策略 | ㉘、⑦-⑬、⑯-㉔、㉙ | EventBridge，按调仓频率定时触发 |
| `trading_round_{strategy}` · 请求 `performance` | 策略 | ㉘、㉕-㉗、㉙ | EventBridge，每个交易日 16:15（芝加哥时间） |
| `backtest_{strategy}` | 策略 | ㉘.1、⑭、⑮ | Quant Developer 在本机手动运行（不是 ECS task，结果写在本机），随时可跑，不需要账户；上线前必须看过报告 |
| `daily_sim_{strategy}` | 策略 | ㉘.1、㉘.5、⑭、⑮（只写当天的 SimPnl、SimPosition）、㉙ | 每个交易日，data_update 成功后自动运行，从策略上线日起（部署：未定义） |

**基础设施组件**（只在 D3 出现）

| 组件 | 用途 | 出处 |
|---|---|---|
| Git 仓库 | 策略配置、供应商目录的真相来源 | D3.1 |
| Amazon S3 bucket `oxs-s3-bucket-1213` | 全部数据（versioning、SSE-S3） | D3.1、C2-deployment-ibkr、I4 |
| ECS Fargate | 运行 data_update、trading_round 的两个请求（backtest 在 Quant Developer 本机运行；daily_sim 的 task definition：未定义）；image oxs 用 ARM64（Graviton），ib-gateway 用 x86_64（IBKR 只有 x64 安装包） | C2-deployment-ibkr、I2 |
| CloudWatch Logs | ECS task 和 ib-gateway 的标准输出、错误输出，只用来排查问题（运行记录和审计在 S3）；每个 log group 保留 30 天 | I2、基础设施 README 5.6 |
| ECS task（data_update） | 运行 data_update；task definition `oxs-data-update` 在 `infra/compute_stack.py`，1 vCPU / 4 GB，部署后按实际用量调整 | D4.1、C2-deployment-ibkr、I2 |
| EventBridge | 定时触发 data_update、trading_round（backtest 没有规则；daily_sim 怎么触发：未定义） | D4.1、C2-deployment-ibkr、I2 |
| AWS SSM Parameter Store（SecureString） | IBKR 用户名和密码 `/oxs/ibkr/{PAPER,LIVE}_TWS_*`（给 IB Gateway）；IBKR 没有 API key；`oxs-research` 调用 Amazon Bedrock 用 task role，不存 API key；以后要自动 rotation 时再换成 Secrets Manager（I 文档 AD-9） | C2-deployment-ibkr、I3 |
| ECS task（research_hypothesis） | 运行 research_hypothesis；task definition `oxs-research`，0.5 vCPU / 2 GB ARM64；image 和 `oxs` 相同，不装 research extra | I2 |
| SSM Parameter Store | standard parameter（免费）：IBKR 账户 ID、Gateway 地址和端口、client ID，作为环境变量注入 ECS task | C2-deployment-ibkr、I3 |
| IB Gateway | 连接 IBKR；private DNS name `ib-gateway.oxs.local` | C2-deployment-ibkr、I1 |
| VPC | 两个 AZ 各一个 public subnet，没有 NAT Gateway；S3 走 S3 gateway endpoint；inbound 靠 security group 挡住 | I1 |
| container 磁盘 `/tmp/` | 任务内的临时文件，任务结束清空 | D4.3 |
| AWS CDK（Python） | 定义上面的 AWS 资源，部署成 CloudFormation stack；代码在仓库根目录 `infra/`，每个占着账户的 deployment 的 EventBridge schedule（每个调仓时间点一条 rebalance，加一条 performance）从 `strategy/deployments.yaml` 和 `strategy/*/config.yaml` 生成 | 基础设施 README 5.7 |

## R6 追溯矩阵

追溯矩阵指每个实体从 D2 的实体到 D4.2 的数据集、再到 D3.1 存放对象的对应。**存放对象**是 D3.1 的 key（省略桶名）。一个实体只有一个目标存放位置。

实盘的实体（Run、TargetWeight、Order、OrderEvent、Fill、EquitySnapshot、PositionSnapshot、MarginSnapshot、StrategyPnl、PerformanceAttribution、ClosePrice、Reconciliation、Settlement 和表现评估报告）按 deployment 存放：下表的 `strategy/{name}/records/` 对它们指 deployment 文件夹 `strategy/{name}/deployments/{id}/records/`，运行审计同样在 `deployments/{id}/_meta/audit/`；`strategy/deployments.yaml` 出现之前的 deployment 的 id 就是策略名，文件夹就是策略文件夹，所以原有文件的 key 不变。SimPnl、SimPosition 和回测报告属于策略，仍在策略文件夹。

| 实体 | 数据集（D4.2） | 存放对象（D3.1） | 写 | 读 |
|---|---|---|---|---|
| REF-1 Instrument | `gold.instrument` | `gold/instrument/instrument.parquet` | ⑪.2 | ⑪.3、⑭（backtest）、⑭（daily_sim）、⑰、⑲、㉕.4、㉖.4、㉚ |
| REF-2 InstrumentIdentifier | `gold.instrument_identifier` | `gold/instrument_identifier/instrument_identifier.parquet` | ⑪.2 | ⑪.3、⑫.1、㉚ |
| REF-3 TradingSession | `gold.trading_session` | `gold/trading_session/year={YYYY}/trading_session.parquet` | ⑪.2 | ⑪.2（算换月日历）、㉚ |
| REF-4 RollSchedule | `gold.roll_schedule` | `gold/roll_schedule/roll_schedule.parquet` | ⑪.2 | ㉚ |
| MKT-1 DailyBar | `gold.daily_bar` | `gold/daily_bar/year={YYYY}/daily_bar.parquet` | ⑪.4 | ⑪.5、⑫.2、⑭（backtest）、⑭（daily_sim）、㉚ |
| MKT-3 IntradayBar | `gold.intraday_bar` | `gold/intraday_bar/date={YYYY-MM-DD}/intraday_bar.parquet` | ⑪.4 | — |
| MKT-2 FeatureValue | `feature.{feature_set}` | `feature/{feature_set}/v{n}/year={YYYY}/feature.parquet` | ⑪.5 | ⑫.2、⑭（backtest）、⑭（daily_sim） |
| STR-1 Strategy | `src.strategy_config` | `strategy/{name}/config.yaml` | 人工 | ⑦、⑪.5（特征定义） |
| STR-2 UniverseMembership | `strategy_input.universe_membership` | `strategy/{name}/config.yaml` 的 `universe`（每个成员加 valid_from / valid_to） | 人工 | ⑫.1 |
| STR-3 Run | `run_output.run` | `strategy/{name}/records/{exec_session}T{HHMM}-rebalance.json` | ㉔ | ㉖.1 |
| STR-4 TargetWeight | `run_output.target_weight` | 同 Run（内嵌） | ㉔ | — |
| STR-5 SimPnl | `run_output.sim_pnl` | `strategy/{name}/records/sim-pnl.csv` | ⑮（daily_sim） | ㉖.3 |
| STR-6 SimPosition | `run_output.sim_position` | `strategy/{name}/records/sim-positions.csv` | ⑮（daily_sim） | ㉖.3 |
| EXE-1 Order | `run_output.order` | `strategy/{name}/records/ibkr-orders.json` | ⑯.3、㉓、㉕.3 | ㉒、㉖.2、㉖.4 |
| EXE-2 Fill | `run_output.fill` | `strategy/{name}/records/ibkr-fills.json` | ⑯.3、㉕.3 | ㉖.2、㉖.4 |
| EXE-3 EquitySnapshot | `run_output.equity_snapshot` | `strategy/{name}/records/ibkr-equity.csv` | ⑧、㉕.4 | 人工对账 |
| EXE-4 PositionSnapshot | `run_output.position_snapshot` | `strategy/{name}/records/ibkr-positions.csv` | ⑰、㉕.4 | ㉖.4 |
| EXE-5 StrategyPnl | `run_output.strategy_pnl` | `strategy/{name}/records/strategy-pnl.csv` | ㉖.2 | ⑱（回撤降仓）、㉖.4、㉗ |
| EXE-6 PerformanceAttribution | `run_output.performance_attribution` | `strategy/{name}/records/performance-attribution.csv` | ㉖.4 | ㉗ |
| EXE-7 ClosePrice | `run_output.close_price` | `strategy/{name}/records/ibkr-closes.csv` | ㉖.2 | ㉖.2、㉖.4、㉗ |
| CAT-1 Provider、CAT-2 ProviderDataset、CAT-3 ProviderField、CAT-4 FieldMap | — | `providers/{provider}/metadata/` | 人工、㉙（data_update，上传副本） | ⑩、⑪.3 |
| CAT-5 DataFile + CAT-6 DownloadRecord | `bronze.{provider}.{dataset}` | `providers/{provider}/bronze/{dataset}/{download_date}_{filters}.csv` + `.json` | ⑪.1 | ⑨、⑪.2、⑪.3、㉚ |
| CAT-5 DataFile + CAT-7 CleanRecord | `gold.*` | 每个 gold `.parquet` 旁的同名 `.json` | ⑪.2、⑪.4 | — |
| CAT-5 DataFile + CAT-8 FeatureRecord | `feature.*` | 每个 feature `.parquet` 旁的同名 `.json`（特征定义版本、代码版本、用到的 gold 文件和它们的 ETag、品种） | ⑪.5 | — |
| CAT-9 AuditLog + CAT-10 ObjectEntry | — | `providers/{provider}/_meta/audit/{run_id}.json`；`strategy/{name}/_meta/audit/{run_id}.json`；`research/_meta/audit/{run_id}.json`（含每次 LLM 调用的输入、输出、token 数、费用） | ㉙ | — |
| CAT-11 Report | `run_output.report` | `strategy/{name}/records/*.pdf`、`records/backtest-returns.csv` | ㉗、⑮（backtest） | 未定义 |
| STR-7 Deployment | `src.deployment_registry` | `strategy/deployments.yaml`（Git 仓库，不在 S3） | 人工（⑥，`python -m oxs.live deployment …`） | ⑥、㉘.5、⑯、㉓、㉕、㉙ |
| EXE-8 Reconciliation | `run_output.reconciliation` | `strategy/{name}/records/ibkr-reconciliation.csv` | ㉖.2 | 人工对账 |
| EXE-9 Settlement | `run_output.settlement` | `strategy/{name}/records/settlement.json` | ㉗（`--settle`） | ⑥（`deployment close`） |
| EXE-10 MarginSnapshot | `run_output.margin_snapshot` | `strategy/{name}/records/ibkr-margin.csv` | ⑰、㉕.4 | 人工对账 |
| EXE-11 OrderEvent | `run_output.order_event` | `strategy/{name}/records/ibkr-order-events.csv` | ⑯.3、㉓、㉕.3 | 人工对账 |
| RES-1 NewsArticle（全文）+ CAT-6 DownloadRecord | `bronze.fed.news` | `providers/fed/bronze/news/{download_date}_{feed}.jsonl` + `.json`（15 天后删掉） | ②.2 | ②.3 |
| RES-1 NewsArticle（标题、链接、发布时间） | `research.news_index` | `research/news/date={YYYY-MM-DD}/index.jsonl`（Glacier Instant Retrieval） | ②.2 | ②.3 |
| RES-2 NewsSummary | `research.news_summary` | `research/news/date={YYYY-MM-DD}/summary.jsonl`（Glacier Instant Retrieval） | ②.5 | ②.3（agent 阶段查以前的新闻） |
| RES-3 EconomicHypothesis | `research.hypothesis` | `research/hypothesis/date={YYYY-MM-DD}/{run_id}.json` | ②.5 | ②.3、②.6 |
| RES-4 HypothesisReview | `research.hypothesis_review` | `research/hypothesis_review/{hypothesis_id}/{reviewed_at}.json` | ②.7 | ②.3、②.6 |
| CAT-12 AccountFence | — | `accounts/{account}/_meta/deployment.json`；账户锁 `accounts/{account}/_meta/lock` | ⑯、㉕（第一次运行时占用）、㉗（结算后释放） | ⑯、㉓、㉕ |

## R7 术语统一

旧文档里同一个东西有几种叫法。下表左列是以后统一使用的写法，右列的旧写法不再使用。

C4 图上的"调仓请求记录 JSON""IBKR 订单账本""IBKR 成交账本""IBKR 净值账本"是文件的叫法，继续使用；它们保存的实体依次是 Run（含 TargetWeight）、Order、Fill、EquitySnapshot。

| 规范写法 | 不再使用的写法 |
|---|---|
| D2.1 逻辑数据模型：业务实体 | 业务 ERD、domain-erd、D1a |
| D2.2 逻辑数据模型：数据目录与运行元数据 | 元数据 ERD、metadata-erd、D1b |
| D4.2 数据集血缘 | 数据血缘图、data-lineage、D0 |
| D3.1 存储布局 | 目标存储布局、storage-layout、物理设计、D3-physical-design |
| D4.1 任务 DAG | task-dag、D4-task-dag |
| `data_update_{provider}`（步骤 ⑨、⑩、⑪.1-⑪.5） | 共享下载任务、建 gold 任务、`download_{provider}.{dataset}`、`build_gold.{表}`、任务一 |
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
| 步骤编号 ①-㉚（C4 和 D 图共用一套） | D 图单独用的罗马数字编号 1-9 |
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
| 多个供应商时 ⑪.5 放在哪 | D4.1、R5 | 特征用到多个供应商的 gold 时，⑪.5 在哪个任务里跑、等哪些 data_update |
| daily_sim 的部署 | D4.1、R5 | data_update 成功后用什么方式触发、ECS task definition；代码是 `python -m oxs.simulation daily-sim {name}` |
| 收益归因各部分的算式 | PerformanceAttribution | 代码里是第一版（`oxs.risk.post_trade.attribution`，算式见 `src/oxs/risk/post_trade/README.md`），要确认 |
| 一个 IBKR 账户跑多个策略时的持仓 | PositionSnapshot | IBKR 只给整个账户的持仓，怎么分到每个策略 |
| 交易日历、换月日历的使用方 | TradingSession、RollSchedule | 调仓时间点、换月改成读这两张表的步骤和时间；现在调仓时间点用 `exchange_calendars`，换月日期由 `oxs.execution.futures_contracts` 当场算出 |
