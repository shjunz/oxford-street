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
| 参考数据 | `REF` | Instrument、InstrumentIdentifier | 数据供应商 | Ⅱ | 未定义 |
| 市场数据 | `MKT` | DailyBar、FeatureValue | DailyBar：数据供应商；FeatureValue：本系统（由公有 gold 算出） | Ⅳ、Ⅴ | 未定义 |
| 策略与调仓 | `STR` | Strategy、UniverseMembership、Run、TargetWeight、SimPnl、SimPosition | Strategy、UniverseMembership：策略配置；Run、TargetWeight、SimPnl、SimPosition：本系统 | 人工、Ⅶ、㉔、⑮（daily_sim） | 未定义 |
| 执行与账户 | `EXE` | Order、Fill、EquitySnapshot、PositionSnapshot、StrategyPnl、PerformanceAttribution | 订单意图和去重：本系统；订单状态、成交、净值、持仓：IBKR；StrategyPnl、PerformanceAttribution：本系统（由其他实体算出） | ⑯.3、⑰、㉓、㉕.3、㉕.4、㉖.2、㉖.4 | 未定义 |
| 数据目录与运行元数据 | `CAT` | Provider、ProviderDataset、ProviderField、FieldMap、DataFile、DownloadRecord、CleanRecord、FeatureRecord、AuditLog、ObjectEntry、Report | 供应商目录：人工维护的版本；其余：写数据的步骤 | 人工、Ⅰ、Ⅱ、Ⅳ、Ⅷ、Ⅴ、⑮、㉗ | 未定义 |

外部系统的 ID 如下，名字和 C1-context 相同。C1 里不和本系统交换数据的元素和箭头（①-④、只登录 IBKR 的人）不列：

| 外部系统 | ID | C1 里的元素 | 和本系统交换的数据 |
|---|---|---|---|
| Oxford Street | `SYS` | Oxford Street（Software System） | — |
| Quant Researcher | `EXT-QR` | Quant Researcher（Person） | Ⅸ 取数据到本机 |
| Quant Developer | `EXT-QD` | Quant Developer（Person） | ⑥ 策略上线 / 下线；Ⅸ 取数据到本机 |
| QuantConnect | `EXT-QC` | QuantConnect（External） | ⑤ 移植策略，带来策略配置 |
| Oxford Street Data Provider API | `EXT-DP` | 同名（External） | ⑩ / Ⅰ 合约信息、行情 |
| IBKR TWS | `EXT-IBKR` | 同名（External） | ⑧ ⑯ ⑰ ㉕ 进，㉓ 出 |

## R2 实体

实体 ID 是英文名（PascalCase），D1-D4 和数据字典里写法完全一致。D1 列说明它在 D1 上是一个概念实体，还是 D1 某个概念实体的细化。

实体编号写成 `域-序号`，例如 `STR-3` = Run，在所有图、数据字典和下面的表里相同，用来从实体找到它的文件。新实体在本域末尾接着编；删掉的编号不再使用。

| 编号 | 实体 | 域 | 粒度 | D1 |
|---|---|---|---|---|
| REF-1 | Instrument | REF | 一个证券 | 概念实体 |
| REF-2 | InstrumentIdentifier | REF | 一个代码的一段有效期 | 概念实体 |
| MKT-1 | DailyBar | MKT | 证券 × 交易日 × 版本 | 概念实体 |
| MKT-2 | FeatureValue | MKT | 特征集 × 定义版本 × 证券 × 交易日 | 概念实体（D1、D2.1 还没画） |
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
| CAT-1 | Provider | CAT | 一个供应商 | 概念实体 |
| CAT-2 | ProviderDataset | CAT | 供应商 × 表 | 概念实体 |
| CAT-3 | ProviderField | CAT | 表 × 字段 | 概念实体 |
| CAT-4 | FieldMap | CAT | 表 × 供应商字段 | 概念实体 |
| CAT-5 | DataFile | CAT | 一个保存下来的数据文件 | 概念实体 |
| CAT-6 | DownloadRecord | CAT | 一个 bronze 文件 | 概念实体 |
| CAT-7 | CleanRecord | CAT | 一个 gold 文件 | 概念实体 |
| CAT-8 | FeatureRecord | CAT | 一个 feature 文件 | 细化 DataFile（D2.2 还没画） |
| CAT-9 | AuditLog | CAT | 一次任务 | 概念实体 |
| CAT-10 | ObjectEntry | CAT | 任务 × 写入的对象 | 概念实体 |
| CAT-11 | Report | CAT | 一份报告 | 概念实体 |

**共享特征和策略专属信号的分界**：FeatureValue 只放多个策略都会用的特征（收益、波动率、ADV、市值、按财报发布日 `datekey` 对齐的基本面等），由 Ⅴ 从公有 gold 算出；只有一个策略用的信号（例如 strategy_example 的 12-1 动量）留在策略的 `weights.py`（⑬），不进 feature 层。

## R3 数据集

数据集 ID 写成 `层.名字`。名字和它实现的实体同名（snake_case）；没有对应实体的数据集写明"不对应实体"。

| 数据集 | 层 | 实现的实体 | 粒度 | 更新频率 |
|---|---|---|---|---|
| `src.provider_api` | 来源 | —（外部 `EXT-DP`） | 供应商的一行 | 调仓前增量；每日休市后全量对账 |
| `src.strategy_config` | 来源 | —（外部 `EXT-QC` ⑤、`EXT-QD` ⑥） | 一个策略 | 人工修改时 |
| `src.ibkr` | 来源 | —（外部 `EXT-IBKR`） | 账户、订单、成交、净值 | 实时 |
| `bronze.{provider}.{dataset}` | bronze | CAT-5 DataFile + CAT-6 DownloadRecord | 供应商的一行（原样） | 每个交易日 |
| `silver.{provider}.{dataset}` | silver | 不对应实体（不保存） | 供应商的一行（已标准化） | 随 bronze |
| `gold.instrument` | gold | REF-1 Instrument | 一个证券 | 每个交易日 |
| `gold.instrument_identifier` | gold | REF-2 InstrumentIdentifier | 一个代码的一段有效期 | 每个交易日 |
| `gold.daily_bar` | gold | MKT-1 DailyBar | 证券 × 交易日 × 版本 | 每个交易日 |
| `feature.{feature_set}` | feature | MKT-2 FeatureValue | 特征集 × 定义版本 × 证券 × 交易日 | 每个交易日（gold 更新后） |
| `strategy_input.universe_membership` | 策略输入 | STR-2 UniverseMembership | 策略 × 证券 × 有效期 | 修改策略配置时 |
| `strategy_input.signal_panel` | 策略输入 | 不对应实体（中间结果，不保存） | 交易日 × 证券 的矩阵 | 每次调仓 |
| `run_output.target_weight` | 运行输出 | STR-4 TargetWeight | 策略 × 执行日 × 调仓时间点 × 证券 | 每次调仓 |
| `run_output.run` | 运行输出 | STR-3 Run | 策略 × 执行日 × 调仓时间点 | 每次调仓 |
| `run_output.order` | 运行输出 | EXE-1 Order | 一个 client_order_id | 发单、同步券商时 |
| `run_output.fill` | 运行输出 | EXE-2 Fill | 券商的一笔成交 | 同步券商时 |
| `run_output.equity_snapshot` | 运行输出 | EXE-3 EquitySnapshot | 策略 × 交易日 × 版本 | 每个交易日收盘后 |
| `run_output.position_snapshot` | 运行输出 | EXE-4 PositionSnapshot | 策略 × 记录时刻 × 合约 | 每次调仓下单前；每个交易日收盘后 |
| `run_output.strategy_pnl` | 运行输出 | EXE-5 StrategyPnl | 策略 × 交易日 | 每个交易日收盘后 |
| `run_output.sim_pnl` | 运行输出 | STR-5 SimPnl | 策略 × 交易日 | 每个交易日，公有 gold 更新后 |
| `run_output.sim_position` | 运行输出 | STR-6 SimPosition | 策略 × 交易日 × 品种 | 每个交易日，公有 gold 更新后 |
| `run_output.performance_attribution` | 运行输出 | EXE-6 PerformanceAttribution | 策略 × 交易日 | 每个交易日（仿真和实盘都有的日子） |
| `run_output.report` | 运行输出 | CAT-11 Report | 一份报告（含每日回测收益） | 回测：手动运行时；表现评估：每个交易日 |

## R4 步骤

步骤编号是 D4.2 的线、D4.1 的步骤、D4.3 的每一步共用的 ID。①-㉗ 和 C4 图（`docs/C4_Architecture/`）同一套编号、同一个含义，这里只列和数据有关的；Ⅰ-Ⅸ 是数据平台步骤，Ⅰ-Ⅳ、Ⅵ-Ⅸ C4 图也用同一套编号（Ⅴ 不画在 C4 上），说明文字在 [common/steps.iuml](common/steps.iuml)。**C4 视图**列出画了这一步的 C4 图（C2 = C2-containers）。

| 编号 | 逻辑转换（D4.2） | 任务 · 请求（D4.1） | C4 视图 |
|---|---|---|---|
| Ⅰ | src.provider_api → bronze | data_update；rebalance ⑩ 增量 | C2、C3-etl、C2-deployment |
| Ⅱ | bronze 代码表 → gold.instrument、gold.instrument_identifier | data_update 全量重建；rebalance ⑪ 只补新出现、有变化的证券 | C2、C3-etl、C2-deployment |
| Ⅲ | bronze → silver | data_update；rebalance ⑪ | C3-etl |
| Ⅳ | silver → gold 事实（先加写锁，按主键合并、加版本） | data_update；rebalance ⑪ | C2、C3-etl、C2-deployment |
| Ⅴ | gold 事实 → feature（按时点算共享特征；基本面按 `datekey` 对齐） | data_update（Ⅳ 之后） | 不画在 C4 上 |
| Ⅵ | 任务开始取回策略文件 | trading_round 两个请求 | C2-deployment |
| Ⅶ | src.strategy_config → universe_membership | rebalance（策略包的数据获取） | C3-strategy |
| Ⅷ | 任务结束保存策略文件、写 AuditLog | data_update、trading_round | C2-deployment |
| Ⅸ | gold、bronze → 使用者本机 | 不是任务 | C2 |
| ⑥ | 触发一轮 | trading_round | C2、C3-live |
| ⑦ | 读策略配置 | rebalance | C2、C3-strategy |
| ⑧ | 读时钟、交易日历 | rebalance | C2、C3-live |
| ⑨-⑪ | 调仓前看下载记录找出本策略缺的数据，增量跑 Ⅰ-Ⅳ 写进公有 gold | rebalance | C2、C3-etl |
| ⑫ | gold、feature → signal_panel（按时点取数） | rebalance | C2、C3-strategy |
| ⑬ | signal_panel → target_weight | rebalance | C2、C3-strategy |
| ⑭、⑮ | 读 gold、算权重、回测；backtest 写回测报告和每日回测收益，daily_sim 只写当天的 sim_pnl、sim_position | backtest（独立命令，手动）；daily_sim（每个交易日自动）；都不属于 rebalance | C2、C3-simulation、C2-deployment |
| ⑯.1-⑯.3 | src.ibkr → order、fill（核对上一轮、撤单） | rebalance | C2、C3-risk-pre-trade |
| ⑰ | 读账户、持仓、最新价；src.ibkr → position_snapshot（下单前） | rebalance | C2、C3-execution |
| ⑱-㉑ | 风控、整股订单 | rebalance | C2、C3-execution |
| ㉒、㉓ | run → order（去重、先记再发） | rebalance | C2、C3-execution |
| ㉔ | 写 run | rebalance | C2、C3-live |
| ㉖.1 | 读 run，找上线日 | performance | C2、C3-risk-post-trade |
| ㉕.1-㉕.4 | src.ibkr → order、fill、equity_snapshot、position_snapshot（收盘后） | performance | C2、C3-risk-pre-trade、C3-live |
| ㉖.2-㉖.4 | ㉖.2 order、fill、收盘价 → strategy_pnl；㉖.3 读 sim_pnl、sim_position；㉖.4 Post-trade 风控做收益归因，strategy_pnl、sim_pnl、sim_position、position_snapshot、order、fill → performance_attribution | performance | C2、C3-risk-post-trade |
| ㉗ | order、fill、strategy_pnl、performance_attribution → report | performance | C2、C3-risk-post-trade |

## R5 任务和基础设施

任务指一次被调度、作为整体成功或失败的执行单元。

**任务**（D4.1）

| 任务 | 每个 | 步骤 | 触发 |
|---|---|---|---|
| `data_update_{provider}` | 数据供应商 | Ⅰ → Ⅱ → Ⅲ → Ⅳ → Ⅴ，Ⅷ | EventBridge，每个交易日 16:45（芝加哥时间），全量对账 |
| `trading_round_{strategy}` · 请求 `rebalance` | 策略 | Ⅵ、⑦-⑬、⑯-㉔、Ⅷ | EventBridge ⑥，按调仓频率定时触发 |
| `trading_round_{strategy}` · 请求 `performance` | 策略 | Ⅵ、㉕-㉗、Ⅷ | EventBridge ⑥，每个交易日 16:15（芝加哥时间） |
| `backtest_{strategy}` | 策略 | ⑭、⑮ | Quant Developer 在本机手动运行（不是 ECS 任务，结果写在本机），随时可跑，不需要账户；上线前必须看过报告 |
| `daily_sim_{strategy}` | 策略 | ⑭、⑮（只写当天的 SimPnl、SimPosition） | 每个交易日，data_update 成功后自动运行，从策略上线日起（部署：未定义） |

**基础设施组件**（只在 D3 出现）

| 组件 | 用途 | 出处 |
|---|---|---|
| Git 仓库 | 策略配置、供应商目录的真相来源 | D3.1 |
| Amazon S3 桶 `oxs-s3-bucket-1213` | 全部数据（版本控制、SSE-S3） | D3.1、D3.2、C2-deployment-ibkr |
| ECS Fargate | 运行 data_update、trading_round 的两个请求（backtest 在 Quant Developer 本机运行；daily_sim 的任务定义：未定义） | C2-deployment-ibkr |
| ECS 任务（data_update） | 运行 data_update；任务定义：未定义 | D4.1、C2-deployment-ibkr |
| EventBridge | 定时触发 data_update、trading_round（backtest 没有规则；daily_sim 怎么触发：未定义） | D4.1、C2-deployment-ibkr |
| AWS Secrets Manager | IBKR 用户名和密码（给 IB Gateway）、数据供应商的连接设置（IBKR 没有 API key） | C2-deployment-ibkr |
| IB Gateway | 连接 IBKR | C2-deployment-ibkr |
| 容器磁盘 `/tmp/` | 任务内的临时文件，任务结束清空 | D4.3 |
| AWS CDK（Python） | 定义上面的 AWS 资源，部署成 CloudFormation stack；代码在仓库根目录 `infra/`，每个策略的 EventBridge 规则（每个调仓时间点一条 rebalance，加一条 performance）从 `strategy/*/config.yaml` 生成 | — |

## R6 追溯矩阵

追溯矩阵指每个实体从 D2 的实体到 D4.2 的数据集、再到 D3.1 存放对象的对应。**存放对象**是 D3.1 的 key（省略桶名）。一个实体只有一个目标存放位置。

| 实体 | 数据集（D4.2） | 存放对象（D3.1） | 写 | 读 |
|---|---|---|---|---|
| REF-1 Instrument | `gold.instrument` | `gold/instrument/instrument.parquet` | Ⅱ | Ⅲ |
| REF-2 InstrumentIdentifier | `gold.instrument_identifier` | `gold/instrument_identifier/instrument_identifier.parquet` | Ⅱ | Ⅲ、Ⅶ |
| MKT-1 DailyBar | `gold.daily_bar` | `gold/daily_bar/year={YYYY}/daily_bar.parquet` | Ⅳ、⑪ | ⑫、Ⅴ |
| MKT-2 FeatureValue | `feature.{feature_set}` | `feature/{feature_set}/v{n}/year={YYYY}/feature.parquet` | Ⅴ | ⑫ |
| STR-1 Strategy | `src.strategy_config` | `strategy/{name}/config.yaml` | 人工 | ⑦ |
| STR-2 UniverseMembership | `strategy_input.universe_membership` | `strategy/{name}/config.yaml` 的 `universe`（每个成员加 valid_from / valid_to） | 人工 | Ⅶ |
| STR-3 Run | `run_output.run` | `strategy/{name}/records/{exec_session}T{HHMM}-rebalance.json` | ㉔ | ㉖.1 |
| STR-4 TargetWeight | `run_output.target_weight` | 同 Run（内嵌） | ㉔ | — |
| STR-5 SimPnl | `run_output.sim_pnl` | `strategy/{name}/records/sim-pnl.csv` | ⑮（daily_sim） | ㉖.3 |
| STR-6 SimPosition | `run_output.sim_position` | `strategy/{name}/records/sim-positions.csv` | ⑮（daily_sim） | ㉖.3 |
| EXE-1 Order | `run_output.order` | `strategy/{name}/records/ibkr-orders.json` | ⑯.3、㉓、㉕.3 | ㉒、㉖.2、㉖.4 |
| EXE-2 Fill | `run_output.fill` | `strategy/{name}/records/ibkr-fills.json` | ⑯.3、㉕.3 | ㉖.2、㉖.4 |
| EXE-3 EquitySnapshot | `run_output.equity_snapshot` | `strategy/{name}/records/ibkr-equity.csv` | ㉕.4 | 人工对账 |
| EXE-4 PositionSnapshot | `run_output.position_snapshot` | `strategy/{name}/records/ibkr-positions.csv` | ⑰、㉕.4 | ㉖.4 |
| EXE-5 StrategyPnl | `run_output.strategy_pnl` | `strategy/{name}/records/strategy-pnl.csv` | ㉖.2 | ㉖.4、㉗ |
| EXE-6 PerformanceAttribution | `run_output.performance_attribution` | `strategy/{name}/records/performance-attribution.csv` | ㉖.4 | ㉗ |
| CAT-1 Provider、CAT-2 ProviderDataset、CAT-3 ProviderField、CAT-4 FieldMap | — | `providers/{provider}/metadata/` | 人工 | Ⅰ、Ⅲ |
| CAT-5 DataFile + CAT-6 DownloadRecord | `bronze.{provider}.{dataset}` | `providers/{provider}/bronze/{dataset}/{download_date}_{filters}.csv` + `.json` | Ⅰ、⑪ | ⑨、Ⅱ、Ⅲ、Ⅸ |
| CAT-5 DataFile + CAT-7 CleanRecord | `gold.*` | 每个 gold `.parquet` 旁的同名 `.json` | Ⅱ、Ⅳ | — |
| CAT-5 DataFile + CAT-8 FeatureRecord | `feature.*` | 每个 feature `.parquet` 旁的同名 `.json`（特征定义版本、代码版本、用到的 gold 文件） | Ⅴ | — |
| CAT-9 AuditLog + CAT-10 ObjectEntry | — | `providers/{provider}/_meta/audit/{run_id}.json`；`strategy/{name}/_meta/audit/{run_id}.json` | Ⅷ | Ⅵ |
| CAT-11 Report | `run_output.report` | `strategy/{name}/records/*.pdf`、`records/backtest-returns.csv` | ㉗、⑮ | 未定义 |

## R7 术语统一

旧文档里同一个东西有几种叫法。下表左列是以后统一使用的写法，右列的旧写法不再使用。

| 规范写法 | 不再使用的写法 |
|---|---|
| D2.1 逻辑数据模型：业务实体 | 业务 ERD、domain-erd、D1a |
| D2.2 逻辑数据模型：数据目录与运行元数据 | 元数据 ERD、metadata-erd、D1b |
| D4.2 数据集血缘 | 数据血缘图、data-lineage、D0 |
| D3.1 存储布局 | 目标存储布局、storage-layout、物理设计、D3-physical-design |
| D4.1 任务 DAG | task-dag、D4-task-dag |
| `data_update_{provider}`（步骤 Ⅰ-Ⅴ） | 共享下载任务、建 gold 任务、`download_{provider}.{dataset}`、`build_gold.{表}`、任务一 |
| `trading_round_{strategy}` | 实盘交易轮（作 ID 用时）、任务二 |
| `gold.instrument` + `gold.instrument_identifier`（两个数据集） | `gold.instrument`（一个数据集同时指两张表） |
| Run | RunRecord、运行记录、调仓请求记录 |
| Order | OrderLedger、订单账本 |
| EquitySnapshot | EquityLedger、净值账本 |
| SimPnl、SimPosition | SimSnapshot、每日仿真结果、`{session}-sim.json` |
| 收益归因（PerformanceAttribution） | 收益差分解 |
| 仿真交易（C2 容器，`src/oxs/simulation/`）；包含 Backtest、Daily Sim | 回测（作容器名用时）、`src/oxs/backtesting/` |
| 仿真引擎、仿真报告（C3 分组，`simulation_engine.py`、`simulation_report.py`）；Backtest 写出的 PDF 仍叫回测报告 | 回测引擎、回测报告（作组件名用时）、`backtest_engine.py`、`backtest_report.py` |
| `daily_sim_{strategy}`（Daily Sim 每日仿真） | `simulation_{strategy}` |
| DailyBar | GoldPrices、sharadar_SEP、私有 gold |
| InstrumentIdentifier | InstrumentMap、代码映射 |
| Ⅰ-Ⅸ 数据平台步骤（Ⅰ-Ⅳ、Ⅵ-Ⅸ C4 和 D 图共用；Ⅴ 不画在 C4 上） | C4 还没覆盖的数据层步骤 |
| `feature.{feature_set}`（共享特征层，在 gold 之后） | 因子库、feature store、platinum 层；放在 silver 和 gold 之间的特征层 |

## R8 未定义的信息

下面的信息在现有文档和代码里都找不到，图上用橙色点线框或"未定义"标出，不猜。

| 项目 | 出现在 | 需要决定的内容 |
|---|---|---|
| 每个域的负责人 | D1、R1 | 每个域对哪个人负责 |
| 报告的读者 | R6 | 谁读回测报告和表现评估报告 |
| 供应商目录的维护人 | D1 | 谁维护数据字典、字段映射、provider.yaml |
| data_update 的部署 | R5 | ECS 任务定义 |
| 第一个特征集的内容 | R2 FeatureValue、D4.2 | 先放哪些共享特征；特征定义用什么格式写（代码 / 配置） |
| feature 是否双时态 | D3.1 | 特征只按最新 gold 算（gold 修订后重算），还是像 gold 一样带 known_from，可以还原过去某一时刻算出的值 |
| 多个供应商时 Ⅴ 放在哪 | D4.1、R5 | 特征用到多个供应商的 gold 时，Ⅴ 在哪个任务里跑、等哪些 data_update |
| Ⅴ 的代码 | D4.1、R4 | 由哪个模块实现 |
| daily_sim 的部署 | D4.1、R5 | 怎么触发（EventBridge 定时，还是 data_update 完成后触发）、ECS 任务定义；代码放在 `oxs.simulation`，还没写 |
| 仿真的成本假设 | SimPnl | 每手手续费、滑点几个最小价格变动；定下来之前都写 0，和现在的回测一样 |
| 收益差的滚动天数和阈值 | PerformanceAttribution | 看最近几个交易日、差多少算超出、超出后做什么 |
| 收益归因各部分的算式 | PerformanceAttribution | 每一部分怎么算、按什么顺序扣 |
| 一个 IBKR 账户跑多个策略时的持仓 | PositionSnapshot | IBKR 只给整个账户的持仓，怎么分到每个策略 |
