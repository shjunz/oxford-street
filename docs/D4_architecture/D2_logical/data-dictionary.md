# 数据字典 实体数据字典

这里给出 D2.1（业务实体）和 D2.2（数据目录与运行元数据）里每个实体的字段定义，并展开图里没有单独画框的文件内部结构：DD 里的 DataDictionary / DictionaryDataset / ProviderField / ProviderCode，Run 里的 TargetWeight / OrderIntent / Submission。分四块：P 数据供应商层、A gold 文件、B 策略文件与运行记录、D 业务实体。数据之间的转换见 [D4.1 数据集血缘](D4-1-dataset-lineage.svg)，实体之间的关系见 [D2.1 业务实体](D2-1-logical-model-business.svg)、[D2.2 数据目录与运行元数据](D2-2-logical-model-metadata.svg)，存在哪、怎么分区见 [D3.1 存储布局](../D3_physical/D3-1-storage-layout.svg)，JSON 文件的机器可读定义见 [schemas/](../D3_physical/schemas/)。

**读法**

- **键**：PK = 主键，FK = 外键（指向哪个实体写在说明里）
- **必填**：✓ = 必须有；空 = 可以没有或为 null
- **类型**：`date` = `YYYY-MM-DD`；`datetime` = ISO 8601 带时区偏移；`timestamp UTC` = Parquet 里的 UTC 时间戳
- **粒度**：一行（或一个文件）代表什么
- **时间语义**：事件时间 = 值描述的时刻；知道时间 = 从什么时候起能知道这个值（D2.1 里的 `known_from` / `known_to`）。写"覆盖"的实体只留最新值，不能按时点回看

## 目录

物理存放位置（存储、S3 key）和写入步骤见 [registry.md R6](../registry.md#r6-追溯矩阵)、[D3.1](../D3_physical/D3-1-storage-layout.svg)。

| 实体 | 粒度 | 时间语义 |
|---|---|---|
| **P 数据供应商层** | | |
| [Provider 数据供应商](#provider) | 一个供应商 | 无；变更看 git 历史 |
| [DataDictionary 数据字典快照](#datadictionary) | 供应商 × 版本 | `as_of` = 供应商导出日期；旧版保留 |
| [ProviderDataset 数据表](#providerdataset) | 供应商 × 表 | 以最新一版 DD 为准，覆盖 |
| [ProviderField / ProviderCode 字段与代码表](#providerfield) | 表 × 字段；代码表 × 代码 | 以最新一版 DD 为准，覆盖 |
| [FieldMap 字段映射](#fieldmap) | 表 × 供应商字段 | 无；变更看 git 历史 |
| [DataFile 原始下载文件（bronze）](#bronze) | 一次下载 | `download_date` = 知道时间；只增不改 |
| [DownloadRecord 下载记录](#downloadrecord) | 一个下载文件 | `downloaded_at` = 这批行的知道时间 |
| **A gold 文件** | | |
| [gold 文件（通用）](#goldfile) | 表 × 年分区 | 见各实体 |
| [CleanRecord 清洗记录](#cleanrecord) | 一个 gold 文件 | `start` / `end` = 事件时间范围 |
| **B 策略文件与运行记录** | | |
| [Strategy 策略配置](#strategy) | 一个策略 | 无；变更看 git 历史 |
| [Run 调仓请求记录](#run) | 策略 × 执行日 | `exec_session` = 事件时间；`data_as_of` = 读 gold 的时点 |
| [OrderIntent / Submission](#orderintent) | 一个 client_order_id | 随 Run |
| [Order 订单](#order) | 策略 × client_order_id | `submitted_at` = 事件时间；`updated_at` = 最后同步；状态覆盖 |
| [Fill 成交](#fill) | 券商 × 成交编号 | `filled_at` = 事件时间；只增不改 |
| [EquitySnapshot 账户净值](#equitysnapshot) | 策略 × 交易日 × 版本 | `session` = 事件时间；`known_from` / `known_to` |
| [Report 报告](#report) | 一个 PDF | 文件名里的日期 = 事件时间 |
| [AuditLog / ObjectEntry 审计日志](#auditlog) | 一次任务；任务 × 对象 | `started_at` / `finished_at` |
| [S3 对象元数据](#s3-object-metadata) | 一个对象版本 | 上传时间 |
| **D 业务实体（D2.1）** | | |
| [Instrument 证券](#instrument) | 一个证券 | 无（属性变化少，覆盖） |
| [InstrumentIdentifier 代码有效期](#instrumentidentifier) | 代码 × 有效期起 | `valid_from` / `valid_to` = 事件时间；`known_from` |
| [DailyBar 日线](#dailybar) | 证券 × 交易日 × 版本 | `timestamp` = 事件时间；`known_from` / `known_to` |
| [Fundamental 财报](#fundamental) | 证券 × dimension × 报告期 × 版本 | `report_period` = 事件时间；`known_from` / `known_to` |
| [CorporateAction 公司行动](#corporateaction) | 证券 × 生效日 × 行动类型 × 版本 | `effective_date` = 事件时间；`known_from` / `known_to` |
| [UniverseMembership 股票池成员](#universemembership) | 策略 × 证券 × 有效期起 | `valid_from` / `valid_to` |
| [TargetWeight 目标权重](#targetweight) | 策略 × 执行日 × 证券 | `exec_session` = 事件时间 |

---

# P 数据供应商层

每个数据供应商一份，所有策略共享。**Sharadar 是第一个例子**，之后接别的数据 API 照同样结构加一个 `providers/{provider}/`，下面的实体都不用改。

- 本地：`src/oxs/etl/provider/{provider}/`。`metadata/` 进 git；`Raw_Data_Sample/` 是 bronze 的本地小样本，不 commit（`.gitignore`）
- S3：`providers/{provider}/`。这是唯一一个 **S3 key ≠ 仓库路径** 的前缀：代码和小样本留在 `src/`，S3 上只放 `metadata/` 和完整的 `bronze/`

<a id="provider"></a>
## Provider 数据供应商

`src/oxs/etl/provider/{provider}/metadata/provider.yaml`，`oxs.etl.provider.{provider}.extract` 下载时读取。一个供应商 = `src/oxs/etl/provider/{provider}/` 一个文件夹（Python 子包），至少有 `extract.py`（下载和读取）和 `metadata/`。

**这里不放任何密钥。** `api_key_env` 只是环境变量的名字；key 的值本地放仓库根目录 `.env`（gitignore），生产放 AWS Secrets Manager，作为同名环境变量注入 ECS 任务。代码只按名字读环境变量，不管值从哪来。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例（Sharadar） |
|---|---|---|---|---|---|
| provider | PK | string | ✓ | 小写，用于目录名和文件名 | `sharadar` |
| vendor | | string | ✓ | 数据从哪个平台来 | Nasdaq Data Link |
| api | | string | ✓ | 接口 | datatables `SHARADAR/{dataset}`，`export_table` 导出 zip |
| api_key_env | | string | ✓ | API key 的**环境变量名**（不是 key）。值：本地 `.env`，生产 Secrets Manager | `NASDAQ_DATA_LINK_API_KEY` |
| extractor | | string | ✓ | 下载代码 | `oxs.etl.provider.sharadar.extract.download_table` |

<a id="datadictionary"></a>
## DataDictionary 数据字典快照

供应商导出的数据字典，原样保存，**新版本另存一份**（文件名里带 `as_of`），旧的保留，方便查字段什么时候变过。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| provider | PK, FK→Provider | string | ✓ | | `sharadar` |
| as_of | PK | date | ✓ | 文件名里写成 `YYYYMMDD` | `20261101` |
| filename | | string | ✓ | 完整路径（= S3 key） | `providers/sharadar/metadata/DD_20261101_ALL.csv` |

Sharadar 的 DD 是一张长表，列为 `table, indicator, isfilter, isprimarykey, title, description, unittype`。`table` 列有三种值：

- 数据表名（SF1、SEP…）：每行一个字段 → [ProviderField](#providerfield)
- `TABLE-DESCRIPTIONS`：每行一张表 → [ProviderDataset](#providerdataset)
- `ACTIONTYPES`、`EVENTCODES`：代码表 → [ProviderCode](#providerfield)

别的供应商的数据字典格式不同时，转成同样四个实体即可。

**DD 和表是多对多**：一张表（例 SEP）出现在每一版 DD 里，一版 DD 也列出很多张表。所以表归属于 Provider，不归属于某一版 DD；ProviderDataset / ProviderField 的内容以**最新一版** DD 为准，旧版 DD 只用来查字段什么时候变过。

**DictionaryDataset 字典收录的表**（DD 和表之间的对照表）：每一版 DD 的 `TABLE-DESCRIPTIONS` 里的一行，记录"哪一版 DD 收录了哪张表"。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| provider | PK, FK→DataDictionary / ProviderDataset | string | ✓ | | `sharadar` |
| as_of | PK, FK→DataDictionary | date | ✓ | 哪一版 DD | `2026-11-01` |
| dataset | PK, FK→ProviderDataset | string | ✓ | 哪张表 | `SEP` |
| title | | string | ✓ | 这一版 DD 里写的表名 | Sharadar Equity Prices Table (SEP) |

<a id="providerdataset"></a>
## ProviderDataset 数据表

一张供应商数据表。取代原来 `data/data_library.md` 里的数据卡片（那里的 asset_class 等分类字段并到这里）。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| provider | PK, FK→Provider | string | ✓ | | `sharadar` |
| dataset | PK | string | ✓ | 供应商表名 | `SEP` |
| title | | string | ✓ | DD `TABLE-DESCRIPTIONS.title` | Sharadar Equity Prices Table (SEP) |
| primary_key | | string[] | ✓ | DD 里 `isprimarykey=Y` 的字段 | `[ticker, date]` |
| date_filter | | string | | 增量下载用的列，必须 `isfilter=Y`；空 = 参考表，每次全量 | `date` |
| asset_class / category / frequency | | string | | 进 gold 时的目录层级 | `EQ` / `spot` / `daily` |

**Sharadar 的 14 张表**（来自 `DD_20261101_ALL.csv`；样本 = `Raw_Data_Sample/` 里 2026-06-21 起 5 个月的下载）

| dataset | 内容 | 字段数 | primary_key | date_filter | 样本行数 | 样本 zip |
|---|---|---:|---|---|---:|---:|
| SEP | 股票日线价格 | 10 | ticker, date | date | 682,771 | 14.3 MB |
| SFP | 基金 / ETF 日线价格 | 10 | ticker, date | date | 676,678 | 14.1 MB |
| DAILY | 每日估值指标（市值、PE 等） | 10 | ticker, date | date | 596,695 | 11.4 MB |
| METRICS | 价格类指标（beta、均线、52 周高低） | 22 | ticker, date | date | 13,128 | 0.6 MB |
| SF1 | 财报基本面 | 112 | ticker, dimension, datekey, reportperiod | lastupdated | 1,173,519 | 246.5 MB |
| SF2 | 内部人交易 | 24 | ticker, filingdate, formtype, ownername, rownum | filingdate | 167,531 | 3.9 MB |
| SF3 | 机构持仓明细（13F） | 6 | ticker, investorid, securitytype, date | date（季末） | 5,047,190 | 37.3 MB |
| SF3A | 机构持仓按股票汇总 | 29 | date, ticker | date（季末） | 28,857 | 0.8 MB |
| SF3B | 机构持仓按机构汇总 | 29 | date, investorid | date（季末） | 17,814 | 0.7 MB |
| ACTIONS | 公司行动（拆股、分红、更名、退市…） | 7 | date, action, ticker, name, contraticker, contraname | date | 22,310 | 0.3 MB |
| EVENTS | 8-K 重大事件 | 3 | date, ticker | date | 42,662 | 0.2 MB |
| SP500 | S&P 500 成分变动 | 7 | date, action, ticker | date | 1,531 | <0.1 MB |
| TICKERS | 证券代码和元数据（参考表） | 28 | table, permaticker, ticker | 无（全量） | 74,680 | 4.9 MB |
| INDICATORS | 各表字段说明（参考表） | 7 | table, indicator | 无（全量） | 430 | <0.1 MB |

从样本看到的注意事项：

- **METRICS 实际上是快照**：每个 ticker 只有最新一行，不能当 5 个月的时间序列用。
- **SF1 按 `lastupdated` 增量**：会带回有更新的旧报告期，不只是最近的季度。
- **SF3 / SF3A / SF3B 的 `date` 是季末日**：5 个月只覆盖 2 个季度；SF3 行数最多。
- **ACTIONS 有未来日期**：已公告、还没生效的公司行动。
- **参考表（TICKERS、INDICATORS）没有日期维度**，每次全量下载，靠 `lastupdated` 判断变化。

<a id="providerfield"></a>
## ProviderField / ProviderCode 字段与代码表

**ProviderField**（DD 里数据表的一行）

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| provider / dataset | PK, FK→ProviderDataset | string | ✓ | | `sharadar` / `SEP` |
| source_field | PK | string | ✓ | DD `indicator` | `closeadj` |
| title | | string | ✓ | | Close Price (Adjusted) |
| description | | string | | | |
| unittype | | string | | 单位，例 `currency`、`USD millions`、`date (YYYY-MM-DD)`、`text` | `currency` |
| isfilter | | `Y` \| `N` | ✓ | 下载时能不能按它过滤 | `N` |
| isprimarykey | | `Y` \| `N` | ✓ | 是否主键的一部分 | `N` |

**ProviderCode**（DD 里 `ACTIONTYPES`、`EVENTCODES` 的一行）：某些字段的取值是代码，含义要查这里。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| provider | PK, FK→Provider | string | ✓ | | `sharadar` |
| code_set | PK | string | ✓ | 代码表名 | `ACTIONTYPES`（ACTIONS.action，75 个）、`EVENTCODES`（EVENTS.eventcodes，37 个） |
| code | PK | string | ✓ | DD `indicator` | `acquisitionby`、`11` |
| title | | string | ✓ | | Acquisition By |

<a id="fieldmap"></a>
## FieldMap 字段映射

供应商字段名 → 标准字段名。`oxs.etl.unify.rename_fields` 读取。本地 `src/oxs/etl/provider/{provider}/metadata/field_map.csv`。接新供应商时，只要在它自己的 `field_map.csv` 里把字段映射到同一组标准字段，gold 和引擎都不用改。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| provider | PK, FK→ProviderDataset | string | ✓ | 数据供应商，小写 | `sharadar` |
| dataset | PK, FK→ProviderDataset | string | ✓ | 数据表 | `SEP` |
| source_field | PK | string | ✓ | 供应商字段名 | `closeadj` |
| field | | string | ✓ | 标准字段名，成为 gold 表的列 | `close_adj` |

<a id="bronze"></a>
## DataFile 原始下载文件（bronze）

供应商原样返回的文件，每张表一个文件夹，所有策略共享，**只增不改**：每次下载都是一个新文件，同一天同样的过滤条件才会覆盖。由 Ⅰ 写：data_update 每日休市后全量对账，rebalance 在 ⑩ 增量下载本策略缺的数据。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| filename | PK | string | ✓ | 完整路径（= S3 key） | `providers/sharadar/bronze/SEP/20261121_date=20260621-.zip` |
| provider / dataset | FK→ProviderDataset | string | ✓ | | `sharadar` / `SEP` |
| download_date | | date | ✓ | 文件名里写成 `YYYYMMDD` | `20261121` |
| filters_token | | string | ✓ | 过滤条件按列名排序，`列=值` 用 `_` 连接；范围写 `起-止`，列表用 `,` 连接；不过滤写 `ALL` | `date=20260621-`、`date=20240101-_ticker=QQQ,SPY` |
| suffix | | string | ✓ | | `.zip` |

> 本地样本 `src/oxs/etl/provider/sharadar/Raw_Data_Sample/{dataset}/` 只用来测试，文件名是 `{dataset}_{date_filter}={起}-{止}.zip`（例 `SEP_date=20260621-20261121.zip`）。

<a id="downloadrecord"></a>
## DownloadRecord 下载记录

每个 bronze 文件旁边的同名 `.json`，⑨ 靠它判断本策略缺哪些数据。Schema：[download-record.schema.json](../D3_physical/schemas/download-record.schema.json)。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| filename | PK, FK→DataFile | string | ✓ | 隐含：数据文件的 filename，扩展名换成 `.json` | |
| provider | | string | ✓ | 供应商 | `sharadar` |
| table | | string | ✓ | 供应商表名（= dataset） | `SEP` |
| filters | | object | ✓ | 下载时的过滤条件，原样记录 | `{"ticker": ["AAPL"], "date": {"gte": "2024-01-01"}}` |
| columns | | string[] \| null | ✓ | 选取的列；null = 全部 | `null` |
| downloaded_at | | datetime | ✓ | UTC，精确到秒 | `2026-01-02T03:04:05+00:00` |

---

# A gold 文件

<a id="goldfile"></a>
## gold 文件（通用）

公有 gold：全系统一份，所有策略只读，读的时候按股票池和年份过滤。每张 gold 表是 [D 业务实体](#d-业务实体d31) 里的一个事实实体（DailyBar、Fundamental、CorporateAction）或参考实体（Instrument、InstrumentIdentifier），列定义见各实体。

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
| sources | FK→DataFile | string[] | ✓ | 用到的 bronze 文件 key | `["providers/sharadar/bronze/SEP/20260102_ALL.zip"]` |

---

# B 策略文件与运行记录

每个策略一份，在 `strategy/{name}/`；S3 key = 仓库里的相对路径。

<a id="strategy"></a>
## Strategy 策略配置

`strategy/{name}/config.yaml`，git 里的版本为准，S3 上只是任务运行时的副本。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| strategy | PK | string | ✓ | 文件夹名 `{name}`；其他实体的 `strategy` 外键都指向这里 | `strategy_example` |
| universe | | list | ✓ | 股票池；每个成员带 `valid_from` / `valid_to`（[UniverseMembership](#universemembership)），YAML 写法：未定义 | |
| rebalance | | `D` \| `W` \| `M` | ✓ | 调仓频率 | `M` |
| lookback_sessions | | int | ✓ | 每次往前取多少个交易日 | `300` |
| backtest_start | | date | | 回测报告的回测起点 | `2018-01-01` |
| split | | object | | `is_end`（date）、`embargo_sessions`（int） | |
| params | | object | | 策略自己的参数，`weights.py` 读 | |
| data.field | | string | ✓ | 传给 `weights.py` 的 DailyBar 列 | `close_adj` |
| paper | | object | | `enabled`、`mode`、`account`、`capital`、`order_type`、`moc_cutoff_minutes`、`submit_retries`、`submit_retry_seconds`、`limits` | |

<a id="run"></a>
## Run 调仓请求记录

一次 rebalance 请求的结果，`records/{exec_session}-rebalance.json`。Schema：[run-record.schema.json](../D3_physical/schemas/run-record.schema.json)。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| strategy | PK, FK→Strategy | string | ✓ | | `strategy_example` |
| exec_session | PK | date | ✓ | 下单（收盘市价）的交易日 | `2026-01-02` |
| mode | | `dry_run` \| `submit` | ✓ | 干跑和提交共用一个文件名，靠它区分；干跑不覆盖已提交的记录 | `dry_run` |
| backtest_report | | string | | 同一次运行的回测报告文件名；回测没通过时没有 | `2026-11-20-backtest_IS-20260901-20260930_OOS-20261008-20261119.pdf` |
| signal_session | | date | ✓ | 算信号用的交易日 | `2025-12-31` |
| run_at | | datetime | ✓ | 运行时间，America/New_York | `2026-01-02T15:00:12-05:00` |
| status | | `dry_run` \| `blocked` \| `submitted` \| `partial` | ✓ | partial = 部分订单被拒 | `dry_run` |
| failures | | string[] | ✓ | 失败原因；非空 = 不下单 | `[]` |
| notes | | string[] | ✓ | 提示，例如缩量、跳过的小单 | `[]` |
| targets | | object | ✓ | instrument_id → 目标权重（每个键值对 = 一条 [TargetWeight](#targetweight)） | `{"BBG000B9XRY4": 0.095}` |
| orders | | OrderIntent[] | ✓ | 计划订单 | |
| submitted | | Submission[] | ✓ | 提交结果；dry run 为空 | |
| turnover | | float | | 单边换手 / capital；数据检查失败时没有 | `0.4766` |
| data_as_of | | datetime | ✓ | 读 gold 的截止时刻（⑪ 写完、⑫ 开始读的时刻），只取 known_from ≤ 它的版本 | `2026-01-02T20:00:05Z` |
| gold_inputs | | GoldInput[] | ✓ | 读过的 gold 对象，`key`、`version_id`、`clean_run_id` | |
| previous_round | | object | | ⑯ 上一轮订单核对的结果：`round`、`orders`、`unfilled_ratio`、`cancelled`、`open`、`cancel`；回测没通过时没有 | |

<a id="orderintent"></a>
## OrderIntent / Submission

内嵌在 Run 里。

**OrderIntent**

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| client_order_id | PK | string | ✓ | `{strategy}-{exec_session}-{symbol}-{reason}`，重跑不变，保证同一订单不会发两次 | `strategy_example-2026-01-02-AAPL-adjust` |
| symbol | | string | ✓ | 股票代码，股票类别用点号（`BRK.B`） | `AAPL` |
| side | | `buy` \| `sell` | ✓ | | `buy` |
| qty | | int ≥ 1 | ✓ | 整股 | `27` |
| target_weight | | float | ✓ | | `0.095` |
| reason | | `open` \| `close` \| `adjust` | ✓ | | `adjust` |
| limit_price | | float \| null | | 限价，来自策略的 `weights.limit_prices`；`paper.order_type` 不是 `limit` 时为 null | `512.35` |

**Submission**

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| client_order_id | PK, FK→OrderIntent | string | ✓ | | |
| status | | string | ✓ | 券商订单状态（小写）、`already_present`，或 `rejected: {原因}` | `accepted` |

<a id="order"></a>
## Order 订单

`records/ibkr-orders.json`，下单意图和券商状态都在这里，也是 ㉒ 去重的依据。**为什么需要它**：IBKR 把 `client_order_id` 放在 `orderRef` 里，**不检查重复**，**已完成的订单几天后就查不到**。只问 IBKR 的话，重跑或崩溃后再跑可能把同一笔单发两次，performance 也会少统计成交。Schema：[order-ledger.schema.json](../D3_physical/schemas/order-ledger.schema.json)。

文件是一个 JSON 对象，key = `client_order_id`，value = 一条订单（按 key 排序，缩进 2）：

```json
{
  "strategy_example-2026-11-21-AAPL-adjust": {
    "client_order_id": "strategy_example-2026-11-21-AAPL-adjust",
    "symbol": "AAPL", "side": "buy", "qty": 27.0, "filled_qty": 27.0,
    "filled_avg_price": 228.52, "status": "filled",
    "submitted_at": "2026-11-21T15:00:14.218000-05:00",
    "exec_session": "2026-11-21", "instrument_id": "BBG000B9XRY4",
    "reason": "adjust", "updated_at": "2026-11-21T16:05:02-05:00"
  }
}
```

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| strategy | PK, FK→Strategy | string | ✓ | 不在文件里，从路径 `strategy/{name}/records/` 解析 | `strategy_example` |
| client_order_id | PK, FK→OrderIntent | string | ✓ | 同时是外层 key；`{strategy}-{exec_session}-{symbol}-{reason}`，通过 exec_session 对应 Run | `strategy_example-2026-11-21-AAPL-adjust` |
| symbol | | string | ✓ | config.yaml 里的写法（`BRK.B`，不是 IBKR 的 `BRK B`） | `AAPL` |
| side | | `buy` \| `sell` | ✓ | | `buy` |
| qty | | number > 0 | ✓ | 下单股数 | `27.0` |
| filled_qty | | number ≥ 0 | ✓ | 已成交股数 | `27.0` |
| filled_avg_price | | number \| null | ✓ | 成交均价；没成交为 null | `228.52` |
| status | | string | ✓ | 统一用小写状态：`pending_new`、`accepted`、`new`、`partially_filled`、`filled`、`canceled`、`rejected`… | `filled` |
| submitted_at | | datetime \| null | ✓ | 发单时间（America/New_York）；IBKR 同步回来的订单保留账本里的原值 | `2026-11-21T15:00:14.218000-05:00` |
| exec_session | FK→Run | date | ✓ | 下单的交易日 | `2026-11-21` |
| instrument_id | FK→Instrument | string | ✓ | | `BBG000B9XRY4` |
| reason | | `open` \| `close` \| `adjust` | ✓ | 来自 OrderIntent | `adjust` |
| updated_at | | datetime | ✓ | 最后一次从券商同步的时间 | |

**读写规则**

| 时机 | 步骤 | 动作 |
|---|---|---|
| 核对上一轮（调仓请求的 ⑯、表现评估请求的 ㉖） | ⑯.1-⑯.3、㉖.1-㉖.3 | 账本里有、IBKR 还查得到的订单：用 IBKR 当前的状态、成交覆盖，`submitted_at` 保留账本的；撤掉仍未成交的本策略订单后写回状态 |
| 下单前 | ㉒ | 再同步一次，并把 IBKR 上 `orderRef` 以 `{strategy}-` 开头、账本里没有的订单也加进来；返回的 id 不再下单 |
| 发单 | ㉓ | **先写账本**（`status = pending_new`）再发单；发送直接抛错 = IBKR 没收到 → 删掉这条；IBKR 确认后写回状态 |
| 收盘后 | ㉗.1 | performance 统计上线以来的成交（post-trade 成交核对） |

- **只增不删**：除了发送直接失败的那一条，账本里的订单永远不删，IBKR 忘掉的订单靠它留下来。
- **丢了会怎样**：重跑同一天可能重复下单；performance 少算早期成交。所以每次写完立刻上传 S3，不等任务结束（D3 物理规则），S3 上永不过期（保留规则）。
- 每个策略一份（`state_dir = strategy/{name}/records`）；同一个 IBKR 账户跑多个策略时，靠 `client_order_id` 的策略前缀区分。
- `x-amz-meta-layer` = `state`。

<a id="fill"></a>
## Fill 成交

`records/ibkr-fills.json`，订单的每一笔成交，部分成交和手续费都按笔记下；⑯.3、㉖.3 写，㉗.1 读，写完立刻上传。

| 字段 | 键 | 类型 | 必填 | 说明 |
|---|---|---|---|---|
| broker | PK | string | ✓ | `ibkr` |
| exec_id | PK | string | ✓ | IBKR 的成交编号 `execId` |
| client_order_id | FK→Order | string | ✓ | |
| qty | | number | ✓ | |
| price | | number | ✓ | |
| filled_at | | datetime | ✓ | 事件时间 |
| commission | | number | | |

<a id="equitysnapshot"></a>
## EquitySnapshot 账户净值

`records/ibkr-equity.csv`。IBKR 没有“历史净值”接口，所以每次连接 IBKR（调仓请求、status、表现评估请求的 ㉖.4）都把净值记下来，㉗.2 算实盘收益只读这个文件。次日修正不覆盖，而是加一个新版本，所以能看到当天收盘后记的数和结算后的数各是多少。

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

没有 JSON Schema（CSV 的定义就是上表）。丢了的后果：performance 算不出丢失那段的收益，IBKR 也补不回来，所以写完立刻上传、S3 上永不过期。`x-amz-meta-layer` = `state`。

<a id="report"></a>
## Report 报告

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| filename | PK | string | ✓ | 完整路径（= S3 key） | `strategy/{name}/records/2026-01-02-backtest_IS-20180102-20221230_OOS-20230202-20251231.pdf` |
| kind | | `backtest` \| `live_trading` | ✓ | backtest = 每次运行一份，`{exec_session}-backtest_IS-{起止}_OOS-{起止}.pdf`；live_trading = `{last_session}-live-trading.pdf` | |
| run | FK→Run | | | 只有 backtest 类型有 | |

<a id="auditlog"></a>
## AuditLog / ObjectEntry 审计日志

每个 ECS 任务结束时写一份，**成功和失败都写**。Schema：[audit-log.schema.json](../D3_physical/schemas/audit-log.schema.json)。作用：知道每个 S3 对象是哪次运行、哪个代码版本写的；用 `version_id` 可以把策略文件夹还原到任意一次运行结束时的状态。

**AuditLog**

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| schema | | const | ✓ | `urn:oxs:schema:audit-log:1` | |
| run_id | PK | string | ✓ | 任务开始时间 UTC，`YYYYMMDDTHHMMSSZ` | `20260102T200012Z` |
| strategy | FK→Strategy | string | 二选一 | 策略任务写 | `strategy_example` |
| provider | FK→Provider | string | 二选一 | 数据更新任务写 | `sharadar` |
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

<a id="s3-object-metadata"></a>
## S3 对象元数据

每个对象上传时附带的用户元数据头。Schema：[s3-object-metadata.schema.json](../D3_physical/schemas/s3-object-metadata.schema.json)。S3 限制用户元数据总共 ≤ 2 KB，所以这里只放定位和校验字段，详细内容在同名 `.json` 和 AuditLog 里。

| 头 | 必填 | 说明 | 示例 |
|---|---|---|---|
| `x-amz-meta-sha256` | ✓ | 文件内容 SHA-256 | `9f86d0…` |
| `x-amz-meta-producer` | ✓ | 写出文件的模块 | `oxs.etl.provider.sharadar.extract` |
| `x-amz-meta-run-id` | ✓ | 对应 AuditLog.run_id | `20260102T200012Z` |
| `x-amz-meta-git-sha` | ✓ | | `3eaab8d` |
| `x-amz-meta-schema` | | JSON 文件对应的 schema `$id` | `urn:oxs:schema:run-record:1` |
| `x-amz-meta-layer` | | `bronze` \| `gold` \| `state` \| `records` \| `meta` \| `config` \| `metadata`（供应商层的 DD、field_map） | `bronze` |
| `x-amz-meta-sidecar` | | 同名 `.json` 元数据的 key | |

---

# D 业务实体（D2.1）

D2.1 的业务实体（Order、Fill、EquitySnapshot 是文件，定义在 B 块）。

- **instrument_id 用 composite FIGI**：ticker 只出现在 [InstrumentIdentifier](#instrumentidentifier) 里。
- **事实表带两个时间**：`known_from` 是从什么时候起能知道这个值，`known_to` 是它被新版本取代的时间（空 = 当前版本），两列都是 UTC datetime。合并新数据时，主键相同、值没变的行不动；值变了就给旧行写 `known_to`，再加一行新版本。在时刻 `t` 按时点取数 = `known_from ≤ t` 且（`known_to` 为空或 `t < known_to`）。
- **不出现路径**：存在哪见 [gold 文件](#goldfile)、D3.1 和 registry.md R6。

各实体的 `known_from` 取值如下：

- **DailyBar**：第一次下载到这一行的 `downloaded_at`；Sharadar 改历史价格后，新版本取改动后那次下载的 `downloaded_at`。
- **Fundamental**：首版取 SF1 的 `datekey`（公告日）收盘后；修订版取 `lastupdated`。
- **CorporateAction**：第一次下载到这一行的 `downloaded_at`（ACTIONS 里有生效日在未来、已经公告的行动）。
- **InstrumentIdentifier**：第一次在 TICKERS 里看到这个代码有效期的 `downloaded_at`。
- **EquitySnapshot**：写入时刻，见 [EquitySnapshot](#equitysnapshot)。

<a id="instrument"></a>
## Instrument 证券

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| instrument_id | PK | string | ✓ | composite FIGI | `BBG000B9XRY4` |
| permaticker | UK | int | ✓ | Sharadar 永久 ID，TICKERS `permaticker` | |
| name | | string | ✓ | | Apple Inc |
| asset_class | | string | ✓ | 和 ProviderDataset 的 `asset_class` 同一套值 | `EQ` |
| exchange | | string | | | `NASDAQ` |
| listed_date / delisted_date | | date | | 空 = 未知 / 未退市 | |

<a id="instrumentidentifier"></a>
## InstrumentIdentifier 代码有效期

ticker 会改名、会被别的公司复用，所以 ticker → instrument_id 要带有效期，按交易日查。

| 字段 | 键 | 类型 | 必填 | 说明 | 示例 |
|---|---|---|---|---|---|
| id_type | PK | string | ✓ | 代码类型 | `ticker` |
| id_value | PK | string | ✓ | | `FB` |
| valid_from | PK | date | ✓ | 这个代码从哪天起指向这个证券 | `2012-05-18` |
| valid_to | | date | | 空 = 现在还有效 | `2022-06-08` |
| instrument_id | FK→Instrument | string | ✓ | Meta 的 composite FIGI | |
| known_from | | datetime | ✓ | | |

<a id="dailybar"></a>
## DailyBar 日线

全系统一份，策略读的时候按股票池过滤；标准字段由 `oxs.etl.unify.STANDARD_FIELDS["EQ"]` 定义。

| 字段 | 键 | 类型 | 必填 | 说明 |
|---|---|---|---|---|
| instrument_id | PK, FK→Instrument | string | ✓ | composite FIGI |
| timestamp | PK | timestamp UTC | ✓ | 交易日收盘时间（XNYS 16:00 New York 换成 UTC） |
| known_from | PK | datetime | ✓ | 见本节开头 |
| known_to | | datetime | | 空 = 当前版本 |
| provider / dataset | FK→ProviderDataset | string | ✓ | `sharadar` / `SEP` |
| open / high / low / close | | float | | 原始价格（Sharadar 已做拆股调整） |
| close_raw | | float | | 未调整收盘价（Sharadar `closeunadj`） |
| close_adj | | float | | 拆股和分红都调整的收盘价（Sharadar `closeadj`） |
| volume | | float | | 成交量 |

约束：主键唯一，行按 `(instrument_id, timestamp, known_from)` 排序。

<a id="fundamental"></a>
## Fundamental 财报

| 字段 | 键 | 类型 | 必填 | 说明 |
|---|---|---|---|---|
| instrument_id | PK, FK→Instrument | string | ✓ | |
| dimension | PK | string | ✓ | SF1 `dimension`（ARQ、ART、MRQ…） |
| report_period | PK | date | ✓ | 事件时间，SF1 `reportperiod` |
| known_from | PK | datetime | ✓ | 见本节开头 |
| known_to | | datetime | | |
| provider / dataset | | string | ✓ | `sharadar` / `SF1` |
| 指标列 | | float | | FieldMap 里 SF1 的标准字段 |

<a id="corporateaction"></a>
## CorporateAction 公司行动

| 字段 | 键 | 类型 | 必填 | 说明 |
|---|---|---|---|---|
| instrument_id | PK, FK→Instrument | string | ✓ | |
| effective_date | PK | date | ✓ | 事件时间，ACTIONS `date`，可以在未来 |
| action | PK | string | ✓ | ProviderCode `ACTIONTYPES` 里的代码 |
| known_from | PK | datetime | ✓ | 见本节开头 |
| known_to | | datetime | | |
| value | | float | | 拆股比例或分红金额 |
| contra_instrument_id | FK→Instrument | string | | 并购、换代码时的对手证券 |

<a id="universemembership"></a>
## UniverseMembership 股票池成员

放在 `config.yaml` 里（2026-12-05 决定），`universe` 的每个成员带 `valid_from` / `valid_to`，回测时按日期取当时的股票池，避免幸存者偏差；YAML 的具体写法：未定义。

| 字段 | 键 | 类型 | 必填 | 说明 |
|---|---|---|---|---|
| strategy | PK, FK→Strategy | string | ✓ | |
| instrument_id | PK, FK→Instrument | string | ✓ | |
| valid_from | PK | date | ✓ | 加入股票池的日期 |
| valid_to | | date | | 空 = 还在股票池里 |

<a id="targetweight"></a>
## TargetWeight 目标权重

内嵌在 [Run](#run) 的 `targets` 里，以 instrument_id 为键。

| 字段 | 键 | 类型 | 必填 | 说明 |
|---|---|---|---|---|
| strategy / exec_session | PK, FK→Run | | ✓ | |
| instrument_id | PK, FK→Instrument | string | ✓ | |
| weight | | float | ✓ | |
