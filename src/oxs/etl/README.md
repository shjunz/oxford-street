# 数据ETL（oxs.etl）

从数据供应商下载原始数据（bronze），统一格式后合并进公有 gold，再算多个策略共用的特征（feature）。现在只有 IBKR 一家，范围是账户免费能拿到的期货数据。

本文按从业务到技术的顺序分为 5 部分，技术索引附在文末：01. Business Overview、02. Business Workflow、03. Available Resources、04. Daily Operations、05. Current Status & Roadmap。

## 01. Business Overview

Business Overview 指这个模块替谁做什么、在整个系统的哪一步。

| 项目 | 内容 |
| --- | --- |
| 业务目标 | 给所有策略、回测、仿真提供同一份可追溯的历史行情：同一个日期、同一个 `data_as_of` 读到的永远是同一个值 |
| 适用岗位 | ETL / Quant Researcher（主）、Strategy / Portfolio Manager、Simulation / Performance |
| 职责 | MD1–MD3 从 IBKR 下载原始数据进 bronze；MD4–MD6 清洗、统一格式、按版本合并进公有 gold；MD7 算共享特征 |
| 不做的事 | 不下单、不读账户；不按策略保存数据（策略文件夹里不放数据）；不修补供应商的数据 |
| 什么时候运行 | 每个工作日芝加哥时间 16:45（CME 休市后）自动运行一次 data_update；每次调仓前策略的 `data.py` 只补本策略缺的部分 |

### 谁验收哪个 component

下表列出本模块 C3 图上每个 component 的验收岗位（审查它的业务规则、确认结果对不对）和协作岗位（用到它的结果），C3 图上每个框也标着验收岗位。各岗位的职责范围见 [根目录 README](../../../README.md) 第 3 部分。

<!-- component-owners:start（make diagrams 从 workspace.dsl 生成，不要手改） -->
| C3 分组 | 状态 | 验收岗位 | 协作岗位 | component |
| --- | --- | --- | --- | --- |
| 行情下载 | 已实现 | ETL / Researcher | Operations / Quant Developer | `extraction/market/extract_market.py` |
| 行情下载 | 已实现 | ETL / Researcher | Operations / Quant Developer | `extraction/market/ibkr/extract_ibkr.py` |
| 数据清洗 | 部分实现 | ETL / Researcher | Operations / Quant Developer | `transform/market/transform_market.py` |
| 数据清洗 | 已实现 | ETL / Researcher | — | `transform/market/ibkr/transform_ibkr.py` |
| 数据清洗 | 已实现 | ETL / Researcher | Execution / Trader | `transform/market/ibkr/instruments.py` |
| 数据清洗 | 已实现 | ETL / Researcher | — | `unify.py` |
| 数据清洗 | 已实现 | ETL / Researcher | Simulation / Performance | `gold.py` |
| 数据清洗 | 已实现 | ETL / Researcher | Execution / Trader | `transform/market/ibkr/calendars.py` |
| 运行流程 | 已实现 | ETL / Researcher | Operations / Quant Developer | `workflow/workflow_md.py` |
| 运行流程 | 已实现 | ETL / Researcher | Operations / Quant Developer | `workflow/workflow_fn.py` |
| 共享特征 | 部分实现 | ETL / Researcher | Strategy / Portfolio Manager | `feature.py` |
| 新闻下载 | 已实现 | ETL / Researcher | Strategy / Portfolio Manager | `extraction/news/extract_news.py` |
| 新闻下载 | 已实现 | ETL / Researcher | Strategy / Portfolio Manager | `extraction/news/fed/extract_fed.py` |
| 文件布局 | 已实现 | ETL / Researcher | Operations / Quant Developer | `paths.py` |
<!-- component-owners:end -->

## 02. Business Workflow

Business Workflow 指数据从供应商到策略经过的几层、每层保存什么、谁什么时候写。

**场景和步骤**：本 container 的代码执行 [Workflow_RB](../../../docs/3_architecture/System_architecture/C2_Container/RB_Rebalance/Workflow_RB.svg) 的 RB3，[Workflow_MD](../../../docs/3_architecture/System_architecture/C2_Container/MD_DataUpdate/Workflow_MD.svg) 的 MD1–MD7，[Workflow_FN](../../../docs/3_architecture/System_architecture/C2_Container/FN_FedNews/Workflow_FN.svg) 的 FN1–FN2；编号和每一步的转移数据见 [workflow_registry.md](../../../docs/2_Core_Entity/Workflow_Entity/workflow_registry.md)。

![C3 数据ETL](../../../docs/3_architecture/System_architecture/C3_Component/C3-etl.svg)

### 数据分层

```mermaid
flowchart LR
    IB[IBKR<br>TWS / IB Gateway] -->|MD1–MD3 下载| B[bronze<br>原样保存的 CSV<br>每个文件一份下载记录]
    B -->|MD4–MD6 清洗、统一格式| G[公有 gold<br>证券主表、日线、日内 K 线<br>值变了加新版本]
    G -->|MD7 共享特征| F[feature<br>return、volatility、mean]
    G --> S[策略 data.py<br>回测、每日仿真]
    F --> S
```

| 层 | 保存什么 | 能不能改 |
| --- | --- | --- |
| bronze | 供应商返回的原样数据，文件名带下载日期和过滤条件 | 不改，只新增 |
| silver | 统一列名、类型后的中间结果 | 不保存 |
| gold | 多个策略共用的证券主表、日线、日内 K 线 | 只加版本，不覆盖旧值 |
| feature | 多个策略共用的特征 | 按最新 gold 重算并覆盖 |

### 两个调用方

两个调用方写同一份公有 gold，用写锁 `gold/_meta/lock` 排队：

| 调用方 | 什么时候 | 下载什么 |
| --- | --- | --- |
| 策略的 `data.py` | 每次调仓前 | 本策略品种池的合约信息和连续合约日线，只补缺的部分 |
| `data_update_ibkr` | 每天休市后 | 所有策略品种池的全部数据集，增量写公有 gold，再算共享特征 |

Fed 新闻由另一个任务 `data_update_fed` 下载（FN1–FN2），不写 gold、不用写锁，见技术索引的规则。

### 日线版本：为什么能复现"当时看到的数据"

gold 的日线 `daily_bar` 每一行带 `known_from`（第一次下载到这一行的时刻）。IBKR 事后改了某天的价格（例如 `ADJUSTED_LAST` 重新复权），gold 不覆盖旧值，而是加一个新版本。

**数值示例**（示例数字）：某品种 2026-12-10 的收盘价第一次下载是 6050.25，两天后 IBKR 改成 6051.00：

| date | close | known_from |
| --- | --- | --- |
| 2026-12-10 | 6050.25 | 2026-12-10T22:45:00Z |
| 2026-12-10 | 6051.00 | 2026-12-12T22:45:00Z |

按 `data_as_of = 2026-12-11T20:00:00Z` 读，只取 `known_from` 不晚于它的版本，得到 6050.25（当时调仓看到的值）；按最新读，得到 6051.00。回测、收益归因用这一点区分"数据修订"和"策略问题"。

### 共享特征

共享特征的定义写在各策略 `config.yaml` 的 `features`，例如 strategy_example 的特征集 `price_basic` 第 1 版：

| 特征 | 函数 | 含义 |
| --- | --- | --- |
| `ret_21` | `return` | 21 天涨跌幅 |
| `vol_21` | `volatility` | 21 天波动 |

相同的特征集和版本只算一次，品种取各策略品种池的并集。要改定义，把 `version` 加 1，旧版本保留。

## 03. Available Resources

Available Resources 指你能用的数据、字段、文件和工具。

### 能拿到的数据

下表是 `extraction/market/ibkr/metadata/datasets.csv` 里登记、现在在采集的数据集：

| 数据集 | 内容 | 频率 | gold 表 |
| --- | --- | --- | --- |
| `CONTRACT_DETAILS` | 合约信息，含已到期合约；时区、最后交易时刻、交易时段 | 每天一次 | `instrument`、`instrument_identifier`、`trading_session`、`roll_schedule` |
| `TRADES` | 到期月合约的成交价日线：open、high、low、close、volume | 日线 | `daily_bar` |
| `ADJUSTED_LAST` | 复权价日线：close | 日线 | `daily_bar` |
| `CONTFUT` | 连续合约日线（回测用）：open、high、low、close、volume | 日线 | `daily_bar` |
| `CONTFUT_INTRADAY` | 连续合约日内 K 线，长度按策略的 `data.bar_minutes` | 日内 | `intraday_bar` |

- **合约信息的字段**：`conId`、`symbol`、`localSymbol`、`tradingClass`、`longName`、`exchange`、`currency`、`multiplier`（合约乘数）、`minTick`（最小变动价位）、`contractMonth`、`lastTradeDateOrContractMonth`（最后交易日）。完整列表见 `extraction/market/ibkr/metadata/fields.csv`。
- **历史长度**：IBKR 免费数据的历史很短，各品种不同；日内 K 线只给最近一段（30 分钟及以上 30 天，更短的 7 天），不回补更早的历史。逐个品种的实测结果见 [provider/IBKR/](../../../docs/3_architecture/Data_architecture/provider/IBKR/)。现在的数据只适合演示，不能用于真实研究。
- **品种范围**：所有已登记策略的品种池（`universe`）的并集。strategy_example 是 6 个微型期货：MES、MNQ、M2K、MYM、MGC、MCL。

### 文件和工具

| 资源 | 内容 | 位置 |
| --- | --- | --- |
| 公有 gold | 证券主表、日线、日内 K 线 | S3 `gold/`；本机 `data/gold/` |
| 共享特征 | 按特征集、版本、年份分文件 | S3 `feature/` |
| 记录文件 | 每个 bronze、gold、feature 文件旁边的同名 `.json`：下载、清洗、特征记录 | 和数据文件放在一起 |
| 数据字典 | 每张表、每个字段的含义 | [data-dictionary.csv](../../../docs/2_Core_Entity/Data_Entity/data-dictionary.csv) |
| 数据登记表 | 实体、数据集、存储路径、任务 | [data_registry.md](../../../docs/2_Core_Entity/Data_Entity/data_registry.md) |
| dashboard `OXS-Infra` 第 06 节 ETL | 每次运行的秒数、退出码、错误日志 | AWS console → CloudWatch → Dashboards |
| dashboard `OXS-Strategy` 第 04 节 ETL & Data Quality | 最近一次成功的 data update（数据新鲜度） | AWS console → CloudWatch → Dashboards |
| 提醒邮件 | data_update 失败；24 小时内没有成功运行（alarm `oxs-data-update-missing`） | 订阅的邮箱 |

## 04. Daily Operations

Daily Operations 指每天要看什么、异常怎么查。

**每天（data_update 16:45 之后）：**

1. 看 dashboard `OXS-Strategy` 第 04 节：最近一次成功的 data update 是今天。
2. 没收到提醒邮件就不用处理；收到了按下表查。

**研究要用数据时：**

1. 先确认要用的品种在某个策略的 `universe` 里；不在的品种 data_update 不下载。
2. 读 gold 时写明 `data_as_of`，结果才能复现。

**异常怎么查：**

| 现象 | 先查什么 |
| --- | --- |
| 收到 data_update 失败邮件 | 邮件里的处理办法；第二天会整体重跑，每一步幂等，只少了一天的共享数据 |
| `oxs-data-update-missing` alarm | task 没启动：查 EventBridge Scheduler 的 schedule group `oxs-live-sg` |
| 退出码 2 | ETL 出错后停下了：看 `/ecs/oxs-data-update` 的错误日志 |
| 策略运行记录的 `notes` 写了缺特征 | 已收盘的交易日没有共享特征：data_update 当天没跑完 |
| 某个品种没有数据 | 不在任何策略的 `universe` 里，或 IBKR 免费数据不给这个品种（见实测报告） |

**权限边界：** gold 只能由 ETL 写；研究、策略、仿真都只读。`extraction/market/ibkr/metadata/` 里的字段映射由人工维护、进 git，改了以后要删掉 gold 再重建。

## 05. Current Status & Roadmap

Current Status & Roadmap 指已经能用的功能、现在的限制和计划。

| 类别 | 内容 |
| --- | --- |
| 已实现 | IBKR 合约信息、交易日历、换月日历、到期月合约日线、复权日线、连续合约日线、连续合约日内 K 线；增量下载、增量写 gold、按版本保存；共享特征；data_update 已部署，每个工作日自动运行；Fed 新闻稿和讲话的全文、新闻目录（data_update_fed） |
| 现有限制 | 只有 IBKR 免费数据，历史很短；没有逐项的数据完整性、覆盖率指标（出错就停下）；交易日历只从开始采集那天攒起，没有更早的历史；调仓时间点和换月还没有改成读这两张日历 |
| 计划 | 持仓量、结算价（[Researcher 的 next_update](../../../docs/5_CICD/1_Researcher/next_update/next_update.md) 期货 PR 7，先在 paper 账户验证）；以后接 Tushare、BaoStock 等供应商，沿用同样的 bronze / gold / feature 分层 |
| 待确认 | 持仓量、结算价能不能免费取到（PR 7）；IBKR 其余数据按四级记在 [IBKR 期货数据能力目录](../../../docs/3_architecture/Data_architecture/provider/IBKR/futures-data-catalog.md)，不采集 |

提出改进的方法见 [新员工阅读导航](../../../README.md) 第 4 部分。

## 技术索引

### C4 代码图

![C4 数据ETL](../../../docs/3_architecture/System_architecture/C4_Code/C4-etl.svg)

### 命令

手动运行每日更新前，先登录 TWS 或 IB Gateway 并配置账户，见[第一次使用 IBKR](../live/README.md#第一次使用-ibkr)：

```bash
# 所有策略品种池的全部数据集，增量写公有 gold
.venv/bin/python -m oxs.etl.workflow.workflow_md --account STRATEGY_EXAMPLE

# 用全部 bronze 重建公有 gold（全量）
.venv/bin/python -m oxs.etl.workflow.workflow_md --account STRATEGY_EXAMPLE --rebuild

# 只更新几个品种，从指定日期起
.venv/bin/python -m oxs.etl.workflow.workflow_md --account STRATEGY_EXAMPLE --products ES:CME,GC:COMEX --start 2020-01-01

# 不连 IBKR，从已有的全部 bronze 重放 MD4–MD7（新加字段或新表以后用）
.venv/bin/python -m oxs.etl.workflow.workflow_md --no-download
```

把 S3 上的数据取到本机的 `data/`（先设好 `OXS_S3_BUCKET` 并登录 AWS；只读 S3，本机的同名文件会被覆盖）：

```bash
.venv/bin/python -m oxs.etl.copy_local gold daily_bar --years 2025,2026
.venv/bin/python -m oxs.etl.copy_local bronze ibkr CONTFUT --since 2026-12-01
```

```bash
# Fed 新闻：读 RSS，下载当天还没下载过的新闻正文（不用 IBKR 账户）
.venv/bin/python -m oxs.etl.workflow.workflow_fn
```

AWS 上由 EventBridge Scheduler 的 `oxs-data-update-ibkr`、`oxs-data-update-fed` 在每个工作日芝加哥时间 16:45 启动 ECS task `oxs-data-update`（`infra/compute_stack.py`）。

### 规则

- **增量下载**：按下载记录只下载上次之后的部分。要的起点早于已下载的最早起点时，从新起点重新下载；晚于上次下载时，从上次下载接着下，中间不留缺口。
- **合约信息和到期合约**：合约信息每天只下载一次，当天已经下载过就直接用 bronze 里的那份。到期合约的日线要等到期两天后的一次下载才算下载完，之后不再下载；多等一天，是因为文件名里的下载日期按运行下载的机器的时钟记，可能比交易所早一天。
- **增量写 gold**：data_update 只把这次下载的 bronze，和 gold 清洗记录的 `sources` 里还没有的 bronze 合并进 gold。第一次运行时 gold 为空，所有 bronze 都合并；上次下载后没写完 gold 的文件，下次补上。合约信息同样只读新的，和已有的证券主表合并，已见过的合约保留第一次出现的时间。数据没变时清洗记录也记下用过的 bronze，下次不再读。`--rebuild` 用全部 bronze 重建 gold，并重算全部特征。
- **证券代码**：到期月合约的 `instrument_id` 是 IBKR 的 `conId`，连续合约的是 `CONTFUT:{代码}:{交易所}`。
- **交易日历**：每次读合约信息时，把 IBKR 给的今后几天的交易时段写进 `gold.trading_session`，时段变了就加新版本。一段时段归它结束的那一天，结束在周末或休市日的归下一个开市的工作日。同一品种的合约时段不同时（到期合约最后一天提早收盘），取多数合约的时段。时段的写法读不懂时只打印一行 `MD4 no … sessions of …`，不影响证券主表和 K 线。
- **换月日历**：每次读合约信息时，用证券主表里的全部到期月合约重算 `gold.roll_schedule`。实物交割品种按合约月份前一个月的最后一个交易日，其余按最后交易日；规则在 `calendars.py`，`oxs.execution` 选合约用的也是它。
- **日内 K 线**：策略 config.yaml 设了 `data.bar_minutes` 时，下载品种池连续期货这个长度的日内 K 线（全部交易时段），写进 `gold.intraday_bar`，按 K 线结束时刻的 UTC 日期分区。IBKR 只给最近一段时间的日内 K 线（30 分钟及以上 30 天，更短的 7 天），所以不回补更早的历史；当天已经下载过时只再下当天，否则从上次下载前 OVERLAP_DAYS 天接着下。还在走的那根 K 线不保存。
- **日线版本**：值变了就加一个新版本，不覆盖旧值，所以可以按 `data_as_of` 读到当时的数据。比当前版本旧的下载不合并。
- **重建 gold**：删掉 gold 后，从全部 bronze 按下载先后重新合并，得到同样的版本。例外是同一天用同样的过滤条件下载两次，bronze 只留后一次。改了字段映射也要先删掉 gold 再重建，旧的行才会按新映射重算。
- **不留半个文件**：先写 `.part` 临时文件再改名。
- **记录文件**：每个 bronze 文件旁边有同名 `.json` 下载记录，每个 gold 文件旁边有同名 `.json` 清洗记录，每个 feature 文件旁边有同名 `.json` 特征记录。
- **共享特征**（[feature.py](feature.py)）：定义写在各策略 config.yaml 的 `features`，这里只有 `return`、`volatility`、`mean` 三个函数。相同的特征集和版本只算一次，品种取各策略品种池的并集；同名同版本但定义不同就报错，已保存的定义也不能改，要把 `version` 加 1。只按最新 gold 算，gold 修订后重算并覆盖。增量更新：特征记录存着算的时候每个 gold 文件的 ETag 和品种；只从 ETag 变了的最早一年起重算，并多读前面够最长窗口用的年份；新特征集、新品种、旧记录（没有 ETag）全量算一次。
- **读共享特征**：`data.py` 只读不算。晚于最近一次 data_update 的日线沿用最后一个值；已收盘的交易日缺特征时写进运行记录的 `notes`。
- **Fed 新闻**（[extraction/news/extract_news.py](extraction/news/extract_news.py)，Fed 专用的部分在 [extraction/news/fed/extract_fed.py](extraction/news/fed/extract_fed.py)）：读 `press_all.xml`、`speeches.xml` 两个 RSS，按顺序下载每篇新闻的网页，取 `id="article"` 一块的正文。RSS 里有约 6 周的旧新闻，用新闻目录里已有的 `news_id` 去重。当天的正文（含同一天前几次运行的）到 1 MB 就停，下载记录写 `capped: true`，并推 metric `NewsBytes`、`NewsCapped`。某篇网页下载失败就跳过，下次运行再下；RSS 本身下载失败时任务返回失败。同一天再运行只追加新的行。全文 15 天后由 S3 lifecycle 删掉，新闻目录写入时用 Glacier Instant Retrieval，长期保存。
- **供应商元数据**：`extraction/market/ibkr/metadata/` 里的字段映射、数据集和代码表由人工维护，进 git。
- **存储位置**：路径都相对于仓库的 `data/`，和 S3 的 key 一样。设了环境变量 `OXS_S3_BUCKET` 就读写 S3（[storage.py](../runtime/storage.py)）。

### 文件名

bronze 文件名里，开头是下载日期，后面是按名字排序的过滤条件，日期范围写成 `起-止`，一边可以空：

| 层 | 例子 | 含义 |
| --- | --- | --- |
| bronze | `providers/ibkr/bronze/CONTFUT/20261213_date=20240101-_exchange=COMEX_symbol=MGC.csv` | MGC 连续合约从 2024-01-01 起的日线 |
| bronze | `providers/ibkr/bronze/TRADES/20261213_conId=815824241_date=20261210-.csv` | 一个到期月合约从 2026-12-10 起的日线 |
| gold | `gold/instrument/instrument.parquet` | 证券主表 |
| gold | `gold/trading_session/year=2026/trading_session.parquet` | 每个品种 2026 年的交易时段，带版本 |
| gold | `gold/roll_schedule/roll_schedule.parquet` | 每个到期月合约最晚哪天换月、换到哪个合约 |
| gold | `gold/daily_bar/year=2026/daily_bar.parquet` | 2026 年的日线，带版本 |
| bronze | `providers/ibkr/bronze/CONTFUT_INTRADAY/20261224_bar=30_date=20261125-_exchange=CME_symbol=MES.csv` | MES 连续合约从 2026-11-25 起的 30 分钟 K 线 |
| gold | `gold/intraday_bar/date=2026-12-24/intraday_bar.parquet` | 2026-12-24（UTC）结束的日内 K 线，带版本 |
| feature | `feature/price_basic/v1/year=2026/feature.parquet` | 特征集 price_basic 第 1 版 2026 年的值 |
| bronze | `providers/fed/bronze/news/20261227_feed=speeches.jsonl` | 2026-12-27 下载的 Fed 讲话全文，一篇一行 |
| research | `research/news/date=2026-12-27/index.jsonl` | 2026-12-27 下载的新闻目录：标题、链接、发布时间，没有正文 |

### 相关文档

数据实体、文件布局见 [docs/3_architecture/Data_architecture/](../../../docs/3_architecture/Data_architecture/README.md)，接一个新供应商的步骤见[接入新数据供应商](../../../docs/3_architecture/Data_architecture/README.md#7-接入新数据供应商)，IBKR 免费和付费数据的实测报告见 [provider/IBKR/](../../../docs/3_architecture/Data_architecture/provider/IBKR/)。
