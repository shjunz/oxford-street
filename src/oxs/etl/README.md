# oxs.etl：数据ETL

从数据供应商下载原始数据（bronze），统一格式后合并进公有 gold，再算多个策略共用的特征（feature）。现在只有 IBKR 一家，范围是账户免费能拿到的期货数据。

## C3 Component

![C3 数据ETL](../../../docs/C4_System_architecture/etl/C3-etl.svg)

## C4 Code

![C4 数据ETL](../../../docs/C4_System_architecture/etl/C4-etl.svg)

## 运行

有两个调用方，写同一份公有 gold，用写锁 `gold/_meta/lock` 排队：

| 调用方 | 什么时候 | 下载什么 |
| --- | --- | --- |
| 策略的 `data.py` | 每次调仓前 | 本策略品种池的合约信息和连续合约日线，只补缺的部分 |
| `data_update_ibkr` | 每天休市后 | 所有策略品种池的全部数据集，增量写公有 gold，再算共享特征 |

手动运行每日更新前，先登录 TWS 或 IB Gateway 并配置账户，见[第一次使用 IBKR](../live/README.md#第一次使用-ibkr)：

```bash
# 所有策略品种池的全部数据集，增量写公有 gold
.venv/bin/python -m oxs.etl.provider.ibkr.pipeline --account STRATEGY_EXAMPLE

# 用全部 bronze 重建公有 gold（全量）
.venv/bin/python -m oxs.etl.provider.ibkr.pipeline --account STRATEGY_EXAMPLE --rebuild

# 只更新几个品种，从指定日期起
.venv/bin/python -m oxs.etl.provider.ibkr.pipeline --account STRATEGY_EXAMPLE --products ES:CME,GC:COMEX --start 2020-01-01
```

## 规则

- **增量下载**：按下载记录只下载上次之后的部分。要的起点早于已下载的最早起点时，从新起点重新下载；晚于上次下载时，从上次下载接着下，中间不留缺口。
- **合约信息和到期合约**：合约信息每天只下载一次，当天已经下载过就直接用 bronze 里的那份。到期合约的日线要等到期两天后的一次下载才算下载完，之后不再下载；多等一天，是因为文件名里的下载日期按运行下载的机器的时钟记，可能比交易所早一天。
- **增量写 gold**：data_update 只把这次下载的 bronze，和 gold 清洗记录的 `sources` 里还没有的 bronze 合并进 gold。第一次运行时 gold 为空，所有 bronze 都合并；上次下载后没写完 gold 的文件，下次补上。合约信息同样只读新的，和已有的证券主表合并，已见过的合约保留第一次出现的时间。数据没变时清洗记录也记下用过的 bronze，下次不再读。`--rebuild` 用全部 bronze 重建 gold，并重算全部特征。
- **证券代码**：到期月合约的 `instrument_id` 是 IBKR 的 `conId`，连续合约的是 `CONTFUT:{代码}:{交易所}`。
- **日内 K 线**：策略 config.yaml 设了 `data.bar_minutes` 时，下载品种池连续期货这个长度的日内 K 线（全部交易时段），写进 `gold.intraday_bar`，按 K 线结束时刻的 UTC 日期分区。IBKR 只给最近一段时间的日内 K 线（30 分钟及以上 30 天，更短的 7 天），所以不回补更早的历史；当天已经下载过时只再下当天，否则从上次下载前 OVERLAP_DAYS 天接着下。还在走的那根 K 线不保存。
- **日线版本**：值变了就加一个新版本，不覆盖旧值，所以可以按 `data_as_of` 读到当时的数据。比当前版本旧的下载不合并。
- **重建 gold**：删掉 gold 后，从全部 bronze 按下载先后重新合并，得到同样的版本。例外是同一天用同样的过滤条件下载两次，bronze 只留后一次。改了字段映射也要先删掉 gold 再重建，旧的行才会按新映射重算。
- **不留半个文件**：先写 `.part` 临时文件再改名。
- **记录文件**：每个 bronze 文件旁边有同名 `.json` 下载记录，每个 gold 文件旁边有同名 `.json` 清洗记录，每个 feature 文件旁边有同名 `.json` 特征记录。
- **共享特征**（[feature.py](feature.py)）：定义写在各策略 config.yaml 的 `features`，这里只有 `return`、`volatility`、`mean` 三个函数。相同的特征集和版本只算一次，品种取各策略品种池的并集；同名同版本但定义不同就报错，已保存的定义也不能改，要把 `version` 加 1。只按最新 gold 算，gold 修订后重算并覆盖。增量更新：特征记录存着算的时候每个 gold 文件的 ETag 和品种；只从 ETag 变了的最早一年起重算，并多读前面够最长窗口用的年份；新特征集、新品种、旧记录（没有 ETag）全量算一次。
- **读共享特征**：`data.py` 只读不算。晚于最近一次 data_update 的日线沿用最后一个值；已收盘的交易日缺特征时写进运行记录的 `notes`。
- **供应商元数据**：`provider/ibkr/metadata/` 里的字段映射、数据集和代码表由人工维护，进 git。
- **存储位置**：路径都相对于仓库的 `data/`，和 S3 的 key 一样。设了环境变量 `OXS_S3_BUCKET` 就读写 S3（[storage.py](../runtime/storage.py)）。

bronze 文件名里，开头是下载日期，后面是按名字排序的过滤条件，日期范围写成 `起-止`，一边可以空：

| 层 | 例子 | 含义 |
| --- | --- | --- |
| bronze | `providers/ibkr/bronze/CONTFUT/20261213_date=20240101-_exchange=COMEX_symbol=MGC.csv` | MGC 连续合约从 2024-01-01 起的日线 |
| bronze | `providers/ibkr/bronze/TRADES/20261213_conId=815824241_date=20261210-.csv` | 一个到期月合约从 2026-12-10 起的日线 |
| gold | `gold/instrument/instrument.parquet` | 证券主表 |
| gold | `gold/daily_bar/year=2026/daily_bar.parquet` | 2026 年的日线，带版本 |
| bronze | `providers/ibkr/bronze/CONTFUT_INTRADAY/20261224_bar=30_date=20261125-_exchange=CME_symbol=MES.csv` | MES 连续合约从 2026-11-25 起的 30 分钟 K 线 |
| gold | `gold/intraday_bar/date=2026-12-24/intraday_bar.parquet` | 2026-12-24（UTC）结束的日内 K 线，带版本 |
| feature | `feature/price_basic/v1/year=2026/feature.parquet` | 特征集 price_basic 第 1 版 2026 年的值 |

数据实体、文件布局见 [docs/D4_Data_architecture/](../../../docs/D4_Data_architecture/README.md)，接一个新供应商的步骤见[接入新数据供应商](../../../docs/D4_Data_architecture/README.md#7-接入新数据供应商)，IBKR 免费和付费数据的实测报告见 [provider/IBKR/](../../../docs/D4_Data_architecture/provider/IBKR/)。

## 计划中

- **定时运行**：每日更新随 AWS 部署一起上线，现在只能手动运行。
