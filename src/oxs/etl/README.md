# oxs.etl：数据更新（C3）

从数据供应商下载原始数据（bronze），统一格式后合并进公有 gold。MVP 只有 IBKR 一家，数据范围是账户免费能拿到的期货数据：合约信息、到期月合约日线、连续合约 `CONTFUT` 日线。

本包有两个调用方，都执行 Ⅰ–Ⅳ：

| 调用方 | 什么时候 | 下载什么 |
| --- | --- | --- |
| 策略的 `data.py`（调仓第 ⑩ 步） | 每次调仓前 | 本策略品种池的合约信息和连续合约日线，只补缺的部分 |
| `data_update_ibkr`（`oxs-data-update`） | 每天休市后 | 所有策略品种池的全部数据集，并重建公有 gold（全量对账） |

两个调用方写同一份公有 gold，用写锁 `gold/_meta/lock` 排队。策略在第 ⑫ 步用 `read_daily_bars` 按 `data_as_of` 读 gold，运行记录里写 `data_as_of` 和 `gold_inputs`。策略文件夹里不保存数据。

上级架构图（C1、C2）见 [根目录 README](../../../README.md#架构c4)；数据实体、文件布局和元数据见 [docs/D4_architecture/](../../../docs/D4_architecture/README.md)；IBKR 免费和付费数据的实测报告见 [docs/D4_architecture/provider/IBKR/](../../../docs/D4_architecture/provider/IBKR/)。

## C3 组件

![C3 数据下载](../../../docs/C4_Architecture/etl/C3-etl.svg)

C4 代码（`make diagrams` 从 .py 文件自动生成：每个文件的公开函数和类，虚线箭头 = import）：

![C4-etl](../../../docs/C4_Architecture/etl/C4-etl.svg)

## 文件

数据供应商专属的代码和元数据放在 `provider/{provider}/`，每个供应商一个子包；和供应商无关的放在根目录。

```
src/oxs/etl/
├── paths.py              bronze、gold 的目录和文件名规则（本地 data/ 的布局和 S3 桶一样）
├── unify.py              字段名改成标准名，日期换成收盘时间戳
├── gold.py               公有 gold：写锁、按主键合并加版本、按时点读
└── provider/
    └── ibkr/
        ├── extract.py        Ⅰ 下载合约信息和日线到 bronze，读回 bronze
        ├── instruments.py    Ⅱ 从合约信息建 Instrument、InstrumentIdentifier
        ├── pipeline.py       Ⅰ–Ⅳ 的完整流程和命令行入口 data_update_ibkr
        └── metadata/         provider.yaml、datasets.csv、fields.csv、codes.csv、field_map.csv（人工维护，进 git）
```

## 步骤和函数

| 步骤 | 文件 | 函数 | 做什么 |
| --- | --- | --- | --- |
| Ⅰ 下载 | [provider/ibkr/extract.py](provider/ibkr/extract.py) | `download_contracts` | 一个品种的全部合约信息（含已到期合约）→ `CONTRACT_DETAILS` |
| Ⅰ 下载 | [provider/ibkr/extract.py](provider/ibkr/extract.py) | `download_contract_bars` | 一个到期月合约的日线：`TRADES`（原始收盘价）或 `ADJUSTED_LAST`（调整后收盘价） |
| Ⅰ 下载 | [provider/ibkr/extract.py](provider/ibkr/extract.py) | `download_contfut_bars` | 一个品种的连续合约日线 → `CONTFUT` |
| Ⅰ 缺什么 | [provider/ibkr/extract.py](provider/ibkr/extract.py) | `download_records`、`last_download`、`first_download` | 读下载记录（DownloadRecord）判断上次下载到哪天，只下载之后的部分；要的起点早于已下载的最早起点时，从起点重新下载（补历史） |
| Ⅱ 证券主表 | [provider/ibkr/instruments.py](provider/ibkr/instruments.py) | `build_instruments` | 到期月合约以 `conId` 为 `instrument_id`；每个品种另加一行连续合约 `CONTFUT:{symbol}:{exchange}` |
| Ⅱ 证券主表 | [provider/ibkr/instruments.py](provider/ibkr/instruments.py) | `contfut_id`、`contfut_product`、`universe_calendar` | 连续合约代码和品种互转；品种池用的交易所日历（CME 系为 `CMES`） |
| Ⅲ 标准化 | [provider/ibkr/pipeline.py](provider/ibkr/pipeline.py) | `clean_bars` | bronze 日线 → DailyBar 行：`instrument_id`、`timestamp`（收盘 UTC 时间）、OHLC、`close_raw`、`close_adj`、`volume` |
| Ⅲ 标准化 | [unify.py](unify.py) | `rename_fields`、`map_date_timestamps` | 按 `metadata/field_map.csv` 改字段名；日期换成交易所收盘的 UTC 时间戳 |
| Ⅳ 公有 gold | [gold.py](gold.py) | `gold_lock`、`update_table` | 拿写锁后合并：`instrument`、`instrument_identifier` 按主键覆盖；`daily_bar` 值变了就加新版本（`known_from`、`known_to`），一年一个文件 |
| 读 gold | [gold.py](gold.py) | `read_table`、`read_daily_bars`、`as_of_rows` | 读整张表；按 `data_as_of` 读某段时间的日线，返回用到的 gold 文件 |
| 流程 | [provider/ibkr/pipeline.py](provider/ibkr/pipeline.py) | `update`、`data_update_ibkr` | 调仓时 `update` 只跑 `REBALANCE_DATASETS`（合约信息和连续合约）；每日更新跑全部数据集 |

所有写文件的函数都先写 `.part` 临时文件再改名，中途中断不会留下半个文件。每个 bronze 文件旁边有一份同名 `.json` 下载记录，每个 gold 文件旁边有一份同名 `.json` 清洗记录（格式见 `docs/D4_architecture/D3_physical/schemas/`）。

## 文件名示例

| 层 | 例子 | 含义 |
| --- | --- | --- |
| bronze | `providers/ibkr/bronze/CONTFUT/20261213_date=20240101-_exchange=COMEX_symbol=MGC.csv` | 2026-12-13 下载，MGC 连续合约从 2024-01-01 起的日线 |
| bronze | `providers/ibkr/bronze/TRADES/20261213_conId=815824241_date=20261210-.csv` | 2026-12-13 下载，一个到期月合约从 2026-12-10 起的日线 |
| gold | `gold/instrument/instrument.parquet` | 证券主表 |
| gold | `gold/daily_bar/year=2026/daily_bar.parquet` | 2026 年的日线，带版本 |

路径都相对于仓库的 `data/`，和 S3 的 key 一样；设了环境变量 `OXS_S3_BUCKET` 时读写 S3（[storage.py](../storage.py)），gold 不落盘。过滤条件按名字排序，日期写成 `YYYYMMDD`，范围写成 `起-止`（一边可以空）。

## 运行

需要 TWS 或 IB Gateway 登录 paper 账户，`.env` 里有 `IBKR_{ACCOUNT}_ACCOUNT_ID`（`_PORT`、`_CLIENT_ID` 可选）。

```bash
# 每日更新：所有策略品种池的全部数据集，重建公有 gold
.venv/bin/python -m oxs.etl.provider.ibkr.pipeline --account STRATEGY_EXAMPLE

# 只更新几个品种，从指定日期起
.venv/bin/python -m oxs.etl.provider.ibkr.pipeline --account STRATEGY_EXAMPLE --products ES:CME,GC:COMEX --start 2020-01-01
```

接一个新数据供应商的步骤见 [docs/D4_architecture/README.md](../../../docs/D4_architecture/README.md#7-接入新数据供应商)。
