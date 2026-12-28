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

域指一组属于同一业务范围、以同一个来源为准的实体。域 ID 是图上框名开头的大写缩写，域颜色在 [common/style.iuml](../Data_architecture/common/style.iuml) 里定义。

| 域 | ID | 实体 | 真相来源 | 写入步骤 | 负责人 |
|---|---|---|---|---|---|
| 参考数据 | `REF` | Instrument、InstrumentIdentifier、TradingSession、RollSchedule | Instrument、InstrumentIdentifier、TradingSession：数据供应商；RollSchedule：本系统（由合约信息和交易日历算出） | MD4 | 未定义 |
| 市场数据 | `MKT` | DailyBar、IntradayBar、FeatureValue | DailyBar、IntradayBar：数据供应商；FeatureValue：本系统（由公有 gold 算出） | MD6、MD7 | 未定义 |
| 策略与调仓 | `STR` | Strategy、UniverseMembership、Run、TargetWeight、SimPnl、SimPosition、Deployment | Strategy、UniverseMembership、Deployment：策略配置和 deployment 登记；Run、TargetWeight、SimPnl、SimPosition：本系统 | 人工、LC7、RB4.1、RB15、DS2 | 未定义 |
| 执行与账户 | `EXE` | Order、Fill、EquitySnapshot、PositionSnapshot、StrategyPnl、PerformanceAttribution、ClosePrice、Reconciliation、Settlement、MarginSnapshot、OrderEvent | 订单意图和去重：本系统；订单状态、订单状态变化、成交、净值、持仓、保证金、收盘价：IBKR；StrategyPnl、PerformanceAttribution、Reconciliation、Settlement：本系统（由其他实体算出） | RB2、RB7.3、RB8、RB14、PF3、PF4、PF6、PF8 | 未定义 |
| 研究 | `RES` | NewsArticle、NewsSummary、EconomicHypothesis、HypothesisReview | NewsArticle：新闻供应商；NewsSummary、EconomicHypothesis：本系统（经 Amazon Bedrock 由 LLM 写出）；HypothesisReview：Quant Researcher | FN2、HY3、HY5 | 未定义 |
| 数据目录与运行元数据 | `CAT` | Provider、ProviderDataset、ProviderField、FieldMap、DataFile、DownloadRecord、CleanRecord、FeatureRecord、AuditLog、ObjectEntry、Report | 供应商目录：人工维护的版本；其余：写数据的步骤 | 人工、MD3、MD4、MD6、MD7、BT2、PF9、TK6 | 未定义 |

外部系统的 ID 如下，名字和 C1-context 相同。C1 里不和本系统交换数据的元素和箭头（LC1–LC4、只登录 IBKR 的人）不列：

| 外部系统 | ID | C1 里的元素 | 和本系统交换的数据 |
|---|---|---|---|
| Oxford Street | `SYS` | Oxford Street（Software System） | — |
| Quant Researcher | `EXT-QR` | Quant Researcher（Person） | HY4 看经济假设；HY5 写回假设的状态；取数据到本机（C2 的无编号箭头） |
| Quant Developer | `EXT-QD` | Quant Developer（Person） | LC7 策略上线 / 下线；取数据到本机（C2 的无编号箭头） |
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

**共享特征和策略专属信号的分界**：FeatureValue 只放多个策略都会用的特征（收益、波动率、ADV 等），由 MD7 从公有 gold 算出；只有一个策略用的信号（例如 strategy_example 的 12-1 动量）留在策略的 `weights.py`（RB5），不进 feature 层。

**策略需要才进 R2**：策略和系统运行用不到的 IBKR 数据不提取，也不进 R2；IBKR 能给的数据不论采不采，都按四级记在 [IBKR 期货数据能力目录](../Data_architecture/provider/IBKR/futures-data-catalog.md)，供 Quant Researcher 参考。

**新闻全文只存 15 天**：NewsArticle 的全文在 bronze，15 天后由 S3 lifecycle 删掉；标题、链接、发布时间另存在新闻目录，长期保存，所以 15 天以后只能从链接回到原文。

**经济假设只追加**：EconomicHypothesis、HypothesisReview 写进去以后不改；改状态 = 追加一条 HypothesisReview，最新的一条就是当前状态，没有评审记录的假设是待看。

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
| `research.hypothesis_review` | 研究 | RES-4 HypothesisReview | 经济假设 × 评审时刻 | Quant Researcher 运行 review 时 |

## R4 步骤

步骤编号是 D4.2 的线、D4.1 的步骤、D4.3 的每一步共用的 ID。编号只有一套，全表在 [step-mapping.csv](step-mapping.csv)，C4 的任务流程图（C2_Container/ 的各任务文件夹）、I2 计算与调度图和 D 图直接用，同一个编号在各处是同一步。编号由场景前缀和序号组成，场景前缀如下：LC 策略生命周期、TK 任务启动和文件存取、RB rebalance、PF performance、MD data_update、FN data_update_fed、HY research_hypothesis、BT backtest、DS daily_sim。带小数点的是子步骤；只写 RB7 时指 RB7.1–RB7.3 全部。

**转移数据**列和 step-mapping.csv 的同名列逐字相同，`make diagrams`、`make data-diagrams` 会检查，不一样就报错。**旧编号**列是改用场景前缀之前的圈数字编号，只在本表出现，用来对照旧文档。**C4 视图**列出画了这一步的 C4 图（Workflow_* 在 `C2_Container/` 的各任务文件夹，C3-live-rebalance 按文件画 rebalance，I2 画 TK 步骤）。数据平台步骤的详细说明在 [common/steps.iuml](../Data_architecture/common/steps.iuml)。

| 编号 | 旧编号 | 转移数据 | 逻辑转换（D4.2） | 任务 · 请求（D4.1） | C4 视图 |
|---|---|---|---|---|---|
| LC1 | ① | 行情与基本面数据 | 不涉及数据集 | 人工 | Workflow_LC |
| LC2 | ②.8 | 研究和回测代码 | 不涉及数据集 | 人工 | Workflow_LC |
| LC3 | ③ | 策略通用函数 | 不涉及数据集 | 人工 | Workflow_LC |
| LC4 | ④ | 表现好的策略需要的数据清单 | 不涉及数据集 | 人工 | Workflow_LC |
| LC5 | ⑤ | 表现好的策略 | 移植策略 → src.strategy_config | 人工 | Workflow_LC |
| LC6 | — | 回测报告 PDF | LC6.1–LC6.2 的合称：读回测报告，不写数据集 | 人工 | 不单独画，写成子步骤 |
| LC6.1 | — | backtest 命令 | Quant Developer 在本机运行 python -m oxs.simulation backtest {name} | 人工 | Workflow_LC |
| LC6.2 | — | 回测报告 PDF | 写在本机的 records/，不上传 S3；上线前看回测报告 | 人工 | Workflow_LC |
| LC7 | ⑥ | 上线 / 下线指令 | 启用 / 停用策略的 EventBridge schedule（不是每轮的定时触发，定时触发是 TK1） | 人工 | Workflow_LC |
| TK1 | ㉘.1、㉘.1.1–㉘.1.6 | 启动请求 | 不涉及数据集；每个任务一条，箭头上写明任务 | (1) rebalance：EventBridge 按调仓频率定时<br>(2) performance：EventBridge 每个交易日收盘后<br>(3) data_update（含 data_update_fed）：EventBridge 每日休市后，每个数据供应商一条 schedule<br>(4) daily_sim：data_update 成功后（怎么触发：未定义）<br>(5) backtest：Quant Developer 在本机手动<br>(6) research_hypothesis：EventBridge 每个交易日 17:15 | I2 |
| TK2 | ㉘.2 | 连接设置（账户 ID、Gateway 地址） | 不涉及数据集 | (1) rebalance<br>(2) performance<br>(3) data_update | I2 |
| TK3 | ㉘.3 | IBKR 用户名、密码 | 不涉及数据集 | (1) rebalance<br>(2) performance<br>(3) data_update | I2 |
| TK4 | ㉘.4 | 登录信息、请求、订单 | 不涉及数据集 | (1) rebalance<br>(2) performance<br>(3) data_update | I2 |
| TK5 | ㉘.5 | 本策略上次保存的文件 | 取回策略文件 | (1) trading_round 两个请求<br>(2) daily_sim | I2 |
| TK6 | ㉙ | 本策略的文件、运行审计 | 任务结束保存策略文件（data_update：有变化的供应商目录）、写 AuditLog | (1) trading_round 两个请求<br>(2) data_update<br>(3) daily_sim | I2 |
| RB1 | ⑦ | 策略配置、取数和算权重的代码 | RB1.1–RB1.2 的合称：读 src.strategy_config | rebalance | 不单独画，写成子步骤 |
| RB1.1 | — | 策略配置、取数和算权重的代码 | 策略加载读取并校验策略配置，导入策略代码 | rebalance | Workflow_RB |
| RB1.2 | — | 校验过的策略 | 交给实盘交易运行这个策略 | rebalance | Workflow_RB、C3-live-rebalance |
| RB2 | ⑧ | GET 时钟和交易日历 | RB2.1–RB2.2 的合称：(1) 读 src.ibkr 的时钟、交易日历<br>(2) src.ibkr → equity_snapshot（上一交易日的收盘净值） | rebalance | 不单独画，写成子步骤 |
| RB2.1 | — | GET 时钟 | 经 IB Gateway 取 IBKR 的当前时间，定信号日 t、执行日 t+1 | rebalance | Workflow_RB、C3-live-rebalance |
| RB2.2 | — | 调仓日历 | 判断今天是不是调仓日，不是就结束 | rebalance | Workflow_RB、C3-live-rebalance |
| RB3 | ⑨–⑪.4 | 本策略要用的数据（品种池、数据字段） | RB3.1–RB3.4 的合称：MD1–MD6 的子集：只补本策略缺的数据（读 bronze 文件名 → src.provider_api → bronze → gold） | rebalance | 不单独画，写成子步骤 |
| RB3.1 | — | 本策略要用的数据（品种池、数据字段） | 策略包的 data.py 调用数据ETL 的 update() | rebalance | Workflow_RB、C3-live-rebalance |
| RB3.2 | — | 已有数据、下载记录 | 看下载记录，找出本策略缺哪些数据 | rebalance | Workflow_RB |
| RB3.3 | — | GET 本策略缺的期货合约信息和日线 | 只下本策略缺的数据，日内调仓也可以 | rebalance | Workflow_RB |
| RB3.4 | — | 原始数据（bronze）、公有 gold | 写进共享数据 | rebalance | Workflow_RB |
| RB4 | ⑫ | 公有 gold（价格表）、共享特征 | RB4.1–RB4.2 的合称 | rebalance | 不单独画，写成子步骤 |
| RB4.1 | ⑫.1 | 品种池有效期 | src.strategy_config → universe_membership | rebalance（策略包的数据获取） | C3-live-rebalance |
| RB4.2 | ⑫.2 | 公有 gold（价格表）、共享特征 | gold、feature → signal_panel（按时点取数） | rebalance | C3-live-rebalance |
| RB5 | ⑬ | 每日权重 | signal_panel → target_weight | rebalance | Workflow_RB、C3-live-rebalance |
| RB6 | — | 实盘每日盈亏（strategy-pnl.csv） | RB6.1–RB6.3 的合称：读 strategy_pnl；缩小 target_weight（缩小比例写进 run） | rebalance | 不单独画，写成子步骤 |
| RB6.1 | — | 实盘每日盈亏（strategy-pnl.csv） | 从运行记录读；文件没更新到信号日时，--submit 先跑一次 performance 再读 | rebalance | Workflow_RB、C3-live-rebalance |
| RB6.2 | — | 实盘每日盈亏 | 交给 Post-trade 风控算实盘回撤 | rebalance | Workflow_RB、C3-live-rebalance |
| RB6.3 | — | 回撤和缩放比例 | 到阈值就按比例缩小全部目标权重；比例写进调仓请求记录 | rebalance | Workflow_RB、C3-live-rebalance |
| RB7 | ⑯ | 上一轮本策略订单 | RB7.1–RB7.3 的合称 | rebalance | 不单独画，写成子步骤 |
| RB7.1 | ⑯.1 | GET 上一轮本策略订单的最新状态 | RB7.1.1–RB7.1.2 的合称：读 src.ibkr 的订单状态、成交 | rebalance | 不单独画，写成子步骤 |
| RB7.1.1 | — | GET 上一轮本策略订单的最新状态 | 经券商接口取回 | rebalance | Workflow_RB、C3-live-rebalance |
| RB7.1.2 | — | 上一轮订单的最新状态 | 交给上一轮订单核对：哪些已成交、哪些仍未成交 | rebalance | Workflow_RB、C3-live-rebalance |
| RB7.2 | ⑯.2 | 撤单请求 | RB7.2.1–RB7.2.2 的合称：撤单，不写数据集 | rebalance | 不单独画，写成子步骤 |
| RB7.2.1 | — | 要撤的订单 | 选出上一轮仍未成交的本策略订单（client_order_id 前缀是本策略），交给实盘交易 | rebalance | Workflow_RB、C3-live-rebalance |
| RB7.2.2 | — | 撤单请求 | 经券商接口发给 IBKR；不动人工下的单 | rebalance | Workflow_RB、C3-live-rebalance |
| RB7.3 | ⑯.3 | 上一轮订单的最新状态、成交 | src.ibkr → order、fill、order_event | rebalance | Workflow_RB、C3-live-rebalance |
| RB8 | ⑰ | GET 账户、持仓、最新价、可借券 | RB8.1–RB8.3 的合称：(1) 读账户、持仓、最新价<br>(2) src.ibkr → position_snapshot、margin_snapshot（下单前） | rebalance | 不单独画，写成子步骤 |
| RB8.1 | — | GET 账户、持仓、最新价、可借券 | 取撤单之后的账户快照 | rebalance | Workflow_RB、C3-live-rebalance |
| RB8.2 | — | 账户快照 | 交给 Pre-trade 检查账户 | rebalance | Workflow_RB、C3-live-rebalance |
| RB8.3 | — | 持仓、最新价、购买力 | 交给订单生成算订单 | rebalance | Workflow_RB、C3-live-rebalance |
| RB9 | ⑱ | 数据、信号日调仓权重、账户、上一轮核对结果（未成交订单已撤） | 风控，不写数据集 | rebalance | Workflow_RB、C3-live-rebalance |
| RB10 | ⑲ | 通过检查的调仓权重 | target_weight → 整数手订单（内存） | rebalance | Workflow_RB、C3-live-rebalance |
| RB11 | ⑳ | 整数手订单 | 风控，不写数据集 | rebalance | Workflow_RB、C3-live-rebalance |
| RB12 | ㉑ | 通过检查的整数手订单 | 风控，不写数据集 | rebalance | Workflow_RB、C3-live-rebalance |
| RB13 | ㉒ | IBKR 订单账本 + IBKR 当前订单 | 读 order，去重 | rebalance | Workflow_RB、C3-live-rebalance |
| RB14 | ㉓ | 整数手订单 | RB14.1–RB14.2 的合称：run → order、order_event（先记再发） | rebalance | 不单独画，写成子步骤 |
| RB14.1 | — | 整数手订单 | 逐笔交给券商接口提交（只在 --submit 时，干跑跳过） | rebalance | Workflow_RB、C3-live-rebalance |
| RB14.2 | — | 订单 | 先写进 IBKR 订单账本，再经 IB Gateway 发给 IBKR | rebalance | Workflow_RB、C3-live-rebalance |
| RB15 | ㉔ | 调仓请求记录 JSON | 写 run、target_weight | rebalance | Workflow_RB、C3-live-rebalance |
| PF1 | ㉕.1 | GET 上一轮本策略订单的最新状态 | PF1.1–PF1.2 的合称：读 src.ibkr 的订单状态、成交 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | 不单独画，写成子步骤 |
| PF1.1 | — | GET 上一轮本策略订单的最新状态 | 经券商接口取回 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | Workflow_PF |
| PF1.2 | — | 上一轮订单的最新状态 | 交给上一轮订单核对：哪些已成交、哪些仍未成交 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | Workflow_PF |
| PF2 | ㉕.2 | 撤单请求 | PF2.1–PF2.2 的合称：撤单，不写数据集 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | 不单独画，写成子步骤 |
| PF2.1 | — | 要撤的订单 | 选出上一轮仍未成交的本策略订单（client_order_id 前缀是本策略），交给实盘交易 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | Workflow_PF |
| PF2.2 | — | 撤单请求 | 经券商接口发给 IBKR；不动人工下的单 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | Workflow_PF |
| PF3 | ㉕.3 | 上一轮订单的最新状态、成交 | src.ibkr → order、fill、order_event | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | Workflow_PF |
| PF4 | ㉕.4 | GET 账户净值和收盘价 | PF4.1–PF4.2 的合称：src.ibkr → equity_snapshot、position_snapshot、margin_snapshot（收盘后） | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | 不单独画，写成子步骤 |
| PF4.1 | — | GET 账户净值、收盘价、收盘后的持仓 | 经券商接口取回 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | Workflow_PF |
| PF4.2 | — | 账户净值、收盘后的持仓和收盘价 | 净值追加写进 IBKR 净值账本；持仓和收盘价追加写进持仓快照 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | Workflow_PF |
| PF5 | ㉖.1 | 调仓请求记录 JSON | 读 run，找上线日 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | Workflow_PF |
| PF6 | ㉖.2 | IBKR 订单账本、成交账本 | order、fill、close_price → strategy_pnl | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | Workflow_PF |
| PF7 | ㉖.3 | 仿真盈亏、仿真持仓 | 读 sim_pnl、sim_position | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | Workflow_PF |
| PF8 | ㉖.4 | 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 | PF8.1–PF8.2 的合称：strategy_pnl、sim_pnl、sim_position、position_snapshot、order、fill → performance_attribution | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | 不单独画，写成子步骤 |
| PF8.1 | — | 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 | 交给 Post-trade 风控：核对成交质量；按持仓和成交算策略每日盈亏；做收益归因（实盘减仿真） | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | Workflow_PF |
| PF8.2 | — | 策略每日盈亏、收益归因 | 存进运行记录，每次重算覆盖 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | Workflow_PF |
| PF9 | ㉗ | 表现评估报告 PDF | order、fill、strategy_pnl、performance_attribution → report | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | Workflow_PF |
| MD1 | ⑨ | 已有数据、下载记录 | 读 bronze 的文件名（有同名 `.json` 的才算下载完，不读文件内容）：rebalance 找出本策略缺的数据，data_update 找出每张表上次下载到哪天 | (1) rebalance<br>(2) data_update | Workflow_MD |
| MD2 | ⑩ | GET 期货合约信息和日线 | src.provider_api → 内存 | (1) rebalance 增量<br>(2) data_update 增量，另合并还没写进 gold 的 bronze；第一次即全量 | Workflow_MD |
| MD3 | ⑪.1 | 原始数据（bronze）、下载记录 | src.provider_api → bronze | (1) rebalance<br>(2) data_update | Workflow_MD |
| MD4 | ⑪.2 | 期货合约信息 | MD4.1–MD4.3 的合称：bronze 合约信息 → gold.instrument、gold.instrument_identifier、gold.trading_session、gold.roll_schedule | (1) rebalance 只补新出现、有变化的证券<br>(2) data_update 同上；`--rebuild` 全量重建 | 不单独画，写成子步骤 |
| MD4.1 | — | 期货合约信息 | 交给 instruments.py 建证券主表和代码有效期 | (1) rebalance 只补新出现、有变化的证券<br>(2) data_update 同上；`--rebuild` 全量重建 | Workflow_MD |
| MD4.2 | — | 证券主表 | 交给 gold.py 合并 | (1) rebalance 只补新出现、有变化的证券<br>(2) data_update 同上；`--rebuild` 全量重建 | Workflow_MD |
| MD4.3 | — | 证券主表 | 写进 gold/instrument、gold/instrument_identifier | (1) rebalance 只补新出现、有变化的证券<br>(2) data_update 同上；`--rebuild` 全量重建 | Workflow_MD |
| MD5 | ⑪.3 | 原始数据（bronze） | MD5.1–MD5.2 的合称：bronze → silver | (1) rebalance<br>(2) data_update | 不单独画，写成子步骤 |
| MD5.1 | — | 原始数据（bronze） | 从 bronze 读回，交给 pipeline.py 清洗 | (1) rebalance<br>(2) data_update | Workflow_MD |
| MD5.2 | — | 原始数据（bronze） | unify.py 按字段映射改列名；时间换成 UTC；代码换成 instrument_id（silver，不落盘） | (1) rebalance<br>(2) data_update | Workflow_MD |
| MD6 | ⑪.4 | 公有 gold | MD6.1–MD6.2 的合称：silver → gold 事实（先加写锁，按主键合并、加版本） | (1) rebalance<br>(2) data_update | 不单独画，写成子步骤 |
| MD6.1 | — | 标准化后的日线（silver） | 交给 gold.py：先加写锁；按主键合并，值变了加新版本 | (1) rebalance<br>(2) data_update | Workflow_MD |
| MD6.2 | — | 公有 gold | 写进 gold/，只重写有变化的年分区 | (1) rebalance<br>(2) data_update | Workflow_MD |
| MD7 | ⑪.5 | 共享特征 | MD7.1–MD7.2 的合称：gold 事实 → feature（按时点算共享特征） | data_update（MD6 之后），只从 gold 变了的年份起重算 | 不单独画，写成子步骤 |
| MD7.1 | — | 公有 gold 的日线 | feature.py 按时点算共享特征，多个策略共用 | data_update（MD6 之后），只从 gold 变了的年份起重算 | Workflow_MD |
| MD7.2 | — | 共享特征 | 写进 feature/；只在 data_update 里算 | data_update（MD6 之后），只从 gold 变了的年份起重算 | Workflow_MD |
| FN1 | ②.1 | GET 新闻目录和正文 | src.news_feed → 内存 | data_update_fed | Workflow_FN |
| FN2 | ②.2 | 新闻全文（bronze）、新闻目录 | src.news_feed → bronze.fed.news、research.news_index | data_update_fed | Workflow_FN |
| HY1 | ②.3 | 当天的新闻、以前提出过的假设和状态 | HY1.1–HY1.3 的合称：读 bronze.fed.news、research.news_index、research.hypothesis、research.hypothesis_review | research_hypothesis | 不单独画，写成子步骤 |
| HY1.1 | — | run 命令 | __main__.py 经 run_task 运行 workflow.py | research_hypothesis | Workflow_HY |
| HY1.2 | — | 新闻目录和正文、当天以前的运行、最近 30 天的假设和最新评审 | 作为过滤、写摘要的输入；用以前提出过的假设去重 | research_hypothesis | Workflow_HY |
| HY1.3 | — | 当天有关新闻的正文、以前几天的摘要、连续合约的日线收盘价 | agent 的只读工具按需读取 | research_hypothesis | Workflow_HY |
| HY2 | ②.4 | 过滤、写摘要、提出经济假设的请求 | HY2.1–HY2.4 的合称：经 Amazon Bedrock 的 Converse API，不写数据集 | research_hypothesis | 不单独画，写成子步骤 |
| HY2.1 | — | 一批新闻（每批 10 篇） | 交给 llm.py 过滤、写摘要，指定工具 record_summaries | research_hypothesis | Workflow_HY |
| HY2.2 | — | 当天新的有关摘要 | 交给 agent，最多 10 轮 | research_hypothesis | Workflow_HY |
| HY2.3 | — | 对话和 5 个只读工具 | 交给 llm.py；最后一轮只能调用 record_hypotheses | research_hypothesis | Workflow_HY |
| HY2.4 | — | 过滤、写摘要、提出经济假设的请求 | 经 Converse API 调用 Amazon Nova Micro；toolConfig 指定一个工具，回答就是工具的输入，按 JSON schema 校验；每次输入不超过 10 万 token；当天的费用累计到 $3 ÷ 22 就不再发 | research_hypothesis | Workflow_HY、I2 |
| HY3 | ②.5 | 新闻摘要、经济假设 | → research.news_summary、research.hypothesis | research_hypothesis | Workflow_HY |
| HY4 | ②.6 | 待看的经济假设 | 读 research.hypothesis、research.hypothesis_review | 人工（review 命令） | Workflow_HY |
| HY5 | ②.7 | 假设的状态和否决原因 | HY5.1–HY5.3 的合称：→ research.hypothesis_review | 人工（review 命令） | 不单独画，写成子步骤 |
| HY5.1 | — | review 命令：假设的状态和否决原因 | Quant Researcher 运行 review 命令 | 人工（review 命令） | Workflow_HY |
| HY5.2 | — | 一条评审 | __main__.py 校验后交给 review.py | 人工（review 命令） | Workflow_HY |
| HY5.3 | — | 一条评审 | 追加写进 research/hypothesis_review/{hypothesis_id}/，以前的不改 | 人工（review 命令） | Workflow_HY |
| BT1 | ⑭（backtest） | 全部历史价格（gold）、每日权重（策略包） | BT1.1–BT1.7 的合称：读 gold、算权重、回测 | backtest（独立命令，手动） | 不单独画，写成子步骤 |
| BT1.1 | — | backtest 命令 | Quant Developer 在本机运行 python -m oxs.simulation backtest {name}，不需要账户 | backtest（独立命令，手动） | Workflow_BT |
| BT1.2 | — | 策略名 | __main__.py 交给 backtest_run.py | backtest（独立命令，手动） | Workflow_BT |
| BT1.3 | — | 校验过的策略 | loader.py 加载策略包、校验策略配置 | backtest（独立命令，手动） | Workflow_BT |
| BT1.4 | — | 全部历史价格（公有 gold） | 读到最近一个已收盘交易日，不下载、不连 IBKR | backtest（独立命令，手动） | Workflow_BT |
| BT1.5 | — | 每日权重 | 策略包的 weights.py 算每个交易日的目标权重 | backtest（独立命令，手动） | Workflow_BT |
| BT1.6 | — | 每日权重、价格 | 交给仿真引擎，从 backtest_start 跑到最近一个已收盘交易日：t 日信号，t+1 成交 | backtest（独立命令，手动） | Workflow_BT |
| BT1.7 | — | 调仓日历 | 和实盘同一个调仓日历 | backtest（独立命令，手动） | Workflow_BT |
| BT2 | ⑮（backtest） | 回测报告 PDF、每日回测收益 | BT2.1–BT2.4 的合称：signal_panel → report（回测报告、每日回测收益） | backtest | 不单独画，写成子步骤 |
| BT2.1 | — | 每日回测收益 | 交给 backtest_returns.py | backtest | Workflow_BT |
| BT2.2 | — | 每日回测收益（backtest-returns.csv） | 存进运行记录，每次覆盖 | backtest | Workflow_BT |
| BT2.3 | — | 仿真结果 | 交给 simulation_report.py 分段算指标、画图 | backtest | Workflow_BT |
| BT2.4 | — | 回测报告 PDF | 回测曲线、回撤、IS / OOS 指标存进运行记录；写在本机，不上传 S3 | backtest | Workflow_BT |
| DS1 | ⑭（daily_sim） | 更新到当天的历史价格（gold）、用当天代码算的每日权重（策略包） | DS1.1–DS1.5 的合称：读 gold、算权重、回测，只取当天 | daily_sim（每个交易日自动） | 不单独画，写成子步骤 |
| DS1.1 | — | daily-sim 命令 | python -m oxs.simulation daily-sim {name}；每个交易日 data_update 成功后自动运行 | daily_sim（每个交易日自动） | Workflow_DS |
| DS1.2 | — | 校验过的策略 | loader.py 加载策略包、校验策略配置 | daily_sim（每个交易日自动） | Workflow_DS |
| DS1.3 | — | 更新到当天的历史价格（公有 gold） | 从策略上线日起只读公有 gold | daily_sim（每个交易日自动） | Workflow_DS |
| DS1.4 | — | 每日权重 | 用当天的代码算 | daily_sim（每个交易日自动） | Workflow_DS |
| DS1.5 | — | 每日权重、价格 | 和 Backtest 同一个引擎跑一遍，只取当天的结果 | daily_sim（每个交易日自动） | Workflow_DS |
| DS2 | ⑮（daily_sim） | 当天的仿真盈亏、仿真持仓 | signal_panel → sim_pnl、sim_position（只写当天） | daily_sim | Workflow_DS |

## R5 任务和基础设施

任务指一次被调度、作为整体成功或失败的执行单元。

**任务**（D4.1）

| 任务 | 每个 | 步骤 | 触发 |
|---|---|---|---|
| `data_update_{provider}` | 数据供应商 | TK1–TK4、MD1–MD7、TK6 | EventBridge，每个交易日 16:45（芝加哥时间），增量更新，第一次即全量；`--rebuild` 手动全量重建 |
| `data_update_fed` | 新闻供应商 Fed | TK1、FN1、FN2、TK6 | EventBridge（`oxs-live-sg`），每个交易日 16:45（芝加哥时间）；不连 ib-gateway；当天的正文到 1 MB 就停止下载，任务仍正常结束 |
| `research_hypothesis` | — | TK1、HY1–HY3、TK6 | EventBridge（`oxs-research-sg`），每个交易日 17:15（芝加哥时间），在新闻下载之后；当天的 token 到上限时标出触顶，任务仍正常结束 |
| `trading_round_{strategy}` · 请求 `rebalance` | 策略 | TK1–TK5、RB1–RB15、TK6 | EventBridge，按调仓频率定时触发 |
| `trading_round_{strategy}` · 请求 `performance` | 策略 | TK1–TK5、PF1–PF9、TK6 | EventBridge，每个交易日 16:15（芝加哥时间） |
| `backtest_{strategy}` | 策略 | TK1、BT1、BT2 | Quant Developer 在本机手动运行（不是 ECS task，结果写在本机），随时可跑，不需要账户；上线前必须看过报告 |
| `daily_sim_{strategy}` | 策略 | TK1、TK5、DS1、DS2（只写当天的 SimPnl、SimPosition）、TK6 | 每个交易日，data_update 成功后自动运行，从策略上线日起（部署：未定义） |

**基础设施组件**（只在 D3 出现；规格、权限、网络等配置以基础设施 [README](../Infra_architecture/README.md) 和 I1–I7 各 domain 为准）

| 组件 | 用途 | 出处 |
|---|---|---|
| Git 仓库 | 策略配置、供应商目录的真相来源 | D3.1 |
| Amazon S3 bucket `oxs-s3-bucket-1213` | 全部数据 | D3.1、I3 |
| ECS Fargate | 运行 data_update、trading_round、research_hypothesis 的 task | I2 |
| ECS task（data_update） | 运行 data_update，task definition `oxs-data-update` | D4.1、I2 |
| ECS task（research_hypothesis） | 运行 research_hypothesis，task definition `oxs-research` | I2 |
| EventBridge | 定时触发任务 | D4.1、I2 |
| SSM Parameter Store | IBKR 用户名、密码（SecureString）和连接设置（String） | I5、I2 |
| IB Gateway | 连接 IBKR | I1、I2 |
| VPC | ECS task 的网络 | I1 |
| CloudWatch Logs | task 的标准输出、错误输出，只用来排查问题 | I6 |
| container 磁盘 `/tmp/` | 任务内的临时文件，任务结束清空 | D4.3 |
| AWS CDK（Python） | 定义上面的 AWS 资源；schedule 从 `strategy/deployments.yaml` 和 `strategy/*/config.yaml` 生成 | I2（环境与 stack） |

## R6 追溯矩阵

追溯矩阵指每个实体从 D2 的实体到 D4.2 的数据集、再到 D3.1 存放对象的对应。**存放对象**是 D3.1 的 key（省略桶名）。一个实体只有一个目标存放位置。

实盘的实体（Run、TargetWeight、Order、OrderEvent、Fill、EquitySnapshot、PositionSnapshot、MarginSnapshot、StrategyPnl、PerformanceAttribution、ClosePrice、Reconciliation、Settlement 和表现评估报告）按 deployment 存放：下表的 `strategy/{name}/records/` 对它们指 deployment 文件夹 `strategy/{name}/deployments/{id}/records/`，运行审计同样在 `deployments/{id}/_meta/audit/`；`strategy/deployments.yaml` 出现之前的 deployment 的 id 就是策略名，文件夹就是策略文件夹，所以原有文件的 key 不变。SimPnl、SimPosition 和回测报告属于策略，仍在策略文件夹。

| 实体 | 数据集（D4.2） | 存放对象（D3.1） | 写 | 读 |
|---|---|---|---|---|
| REF-1 Instrument | `gold.instrument` | `gold/instrument/instrument.parquet` | MD4 | MD5、BT1、DS1、RB8、RB10、PF4、PF8、人工下载 |
| REF-2 InstrumentIdentifier | `gold.instrument_identifier` | `gold/instrument_identifier/instrument_identifier.parquet` | MD4 | MD5、RB4.1、人工下载 |
| REF-3 TradingSession | `gold.trading_session` | `gold/trading_session/year={YYYY}/trading_session.parquet` | MD4 | MD4（算换月日历）、人工下载 |
| REF-4 RollSchedule | `gold.roll_schedule` | `gold/roll_schedule/roll_schedule.parquet` | MD4 | 人工下载 |
| MKT-1 DailyBar | `gold.daily_bar` | `gold/daily_bar/year={YYYY}/daily_bar.parquet` | MD6 | MD7、RB4.2、BT1、DS1、人工下载 |
| MKT-3 IntradayBar | `gold.intraday_bar` | `gold/intraday_bar/date={YYYY-MM-DD}/intraday_bar.parquet` | MD6 | — |
| MKT-2 FeatureValue | `feature.{feature_set}` | `feature/{feature_set}/v{n}/year={YYYY}/feature.parquet` | MD7 | RB4.2、BT1、DS1 |
| STR-1 Strategy | `src.strategy_config` | `strategy/{name}/config.yaml` | 人工 | RB1、MD7（特征定义） |
| STR-2 UniverseMembership | `strategy_input.universe_membership` | `strategy/{name}/config.yaml` 的 `universe`（每个成员加 valid_from / valid_to） | 人工 | RB4.1 |
| STR-3 Run | `run_output.run` | `strategy/{name}/records/{exec_session}T{HHMM}-rebalance.json` | RB15 | PF5 |
| STR-4 TargetWeight | `run_output.target_weight` | 同 Run（内嵌） | RB15 | — |
| STR-5 SimPnl | `run_output.sim_pnl` | `strategy/{name}/records/sim-pnl.csv` | DS2 | PF7 |
| STR-6 SimPosition | `run_output.sim_position` | `strategy/{name}/records/sim-positions.csv` | DS2 | PF7 |
| EXE-1 Order | `run_output.order` | `strategy/{name}/records/ibkr-orders.json` | RB7.3、RB14、PF3 | RB13、PF6、PF8 |
| EXE-2 Fill | `run_output.fill` | `strategy/{name}/records/ibkr-fills.json` | RB7.3、PF3 | PF6、PF8 |
| EXE-3 EquitySnapshot | `run_output.equity_snapshot` | `strategy/{name}/records/ibkr-equity.csv` | RB2、PF4 | 人工对账 |
| EXE-4 PositionSnapshot | `run_output.position_snapshot` | `strategy/{name}/records/ibkr-positions.csv` | RB8、PF4 | PF8 |
| EXE-5 StrategyPnl | `run_output.strategy_pnl` | `strategy/{name}/records/strategy-pnl.csv` | PF6 | RB6、PF8、PF9 |
| EXE-6 PerformanceAttribution | `run_output.performance_attribution` | `strategy/{name}/records/performance-attribution.csv` | PF8 | PF9 |
| EXE-7 ClosePrice | `run_output.close_price` | `strategy/{name}/records/ibkr-closes.csv` | PF6 | PF6、PF8、PF9 |
| CAT-1 Provider、CAT-2 ProviderDataset、CAT-3 ProviderField、CAT-4 FieldMap | — | `providers/{provider}/metadata/` | 人工、TK6（data_update，上传副本） | MD2、MD5 |
| CAT-5 DataFile + CAT-6 DownloadRecord | `bronze.{provider}.{dataset}` | `providers/{provider}/bronze/{dataset}/{download_date}_{filters}.csv` + `.json` | MD3 | MD1、MD4、MD5、人工下载 |
| CAT-5 DataFile + CAT-7 CleanRecord | `gold.*` | 每个 gold `.parquet` 旁的同名 `.json` | MD4、MD6 | — |
| CAT-5 DataFile + CAT-8 FeatureRecord | `feature.*` | 每个 feature `.parquet` 旁的同名 `.json`（特征定义版本、代码版本、用到的 gold 文件和它们的 ETag、品种） | MD7 | — |
| CAT-9 AuditLog + CAT-10 ObjectEntry | — | `providers/{provider}/_meta/audit/{run_id}.json`；`strategy/{name}/_meta/audit/{run_id}.json`；`research/_meta/audit/{run_id}.json`（含每次 LLM 调用的输入、输出、token 数、费用） | TK6 | — |
| CAT-11 Report | `run_output.report` | `strategy/{name}/records/*.pdf`、`records/backtest-returns.csv` | PF9、BT2 | 未定义 |
| STR-7 Deployment | `src.deployment_registry` | `strategy/deployments.yaml`（Git 仓库，不在 S3） | 人工（LC7，`python -m oxs.live deployment …`） | LC7、TK5、RB7、RB14、PF1–PF4、TK6 |
| EXE-8 Reconciliation | `run_output.reconciliation` | `strategy/{name}/records/ibkr-reconciliation.csv` | PF6 | 人工对账 |
| EXE-9 Settlement | `run_output.settlement` | `strategy/{name}/records/settlement.json` | PF9（`--settle`） | LC7（`deployment close`） |
| EXE-10 MarginSnapshot | `run_output.margin_snapshot` | `strategy/{name}/records/ibkr-margin.csv` | RB8、PF4 | 人工对账 |
| EXE-11 OrderEvent | `run_output.order_event` | `strategy/{name}/records/ibkr-order-events.csv` | RB7.3、RB14、PF3 | 人工对账 |
| RES-1 NewsArticle（全文）+ CAT-6 DownloadRecord | `bronze.fed.news` | `providers/fed/bronze/news/{download_date}_feed={feed}.jsonl` + `.json`（15 天后删掉） | FN2 | HY1 |
| RES-1 NewsArticle（标题、链接、发布时间） | `research.news_index` | `research/news/date={YYYY-MM-DD}/index.jsonl`（Glacier Instant Retrieval） | FN2 | HY1 |
| RES-2 NewsSummary | `research.news_summary` | `research/news/date={YYYY-MM-DD}/summary.jsonl`（Glacier Instant Retrieval） | HY3 | HY1（agent 阶段查以前的新闻） |
| RES-3 EconomicHypothesis | `research.hypothesis` | `research/hypothesis/date={YYYY-MM-DD}/{run_id}.json` | HY3 | HY1、HY4 |
| RES-4 HypothesisReview | `research.hypothesis_review` | `research/hypothesis_review/{hypothesis_id}/{reviewed_at}.json` | HY5 | HY1、HY4 |
| CAT-12 AccountFence | — | `accounts/{account}/_meta/deployment.json`；账户锁 `accounts/{account}/_meta/lock` | RB7、PF1–PF4（第一次运行时占用）、PF9（结算后释放） | RB7、RB14、PF1–PF4 |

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
| daily_sim 的部署 | D4.1、R5 | 触发方式和 ECS task definition（I 文档 PD-22，待办见 `next_update/src_update/2026_12_28_plan.md` 第 6 部分） |
| 收益归因各部分的算式 | PerformanceAttribution | 代码里是第一版（`oxs.risk.post_trade.attribution`，算式见 `src/oxs/risk/post_trade/README.md`），要确认 |
| 一个 IBKR 账户跑多个策略时的持仓 | PositionSnapshot | IBKR 只给整个账户的持仓，怎么分到每个策略 |
| 交易日历、换月日历的使用方 | TradingSession、RollSchedule | 调仓时间点、换月改成读这两张表的步骤和时间；现在调仓时间点用 `exchange_calendars`，换月日期由 `oxs.execution.futures_contracts` 当场算出 |
