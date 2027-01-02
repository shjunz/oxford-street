# 接口目录

本文由 `make api-diagrams` 生成，不手改。它列出图上两个程序之间的接口。接口编号 `IF-<被调用方>-<序号>` 固定，不重复使用。

怎么看：

- **输入、输出**：名字和类型摘自代码的 docstring。
- **出错**：只写专门的处理。写“—”的没有专门处理：抛出的异常一直传到命令的最外层，在 AWS 上运行的任务以 2 结束。数字是 exit code。
- **执行方式**：没有特别写的都是同步，函数返回后调用方才继续。
- **调用方**：代码里调用它的全部文件；签名和导入关系见 [internal-functions.md](internal-functions.md)。
- **步骤**：编号的意思见 [workflow_registry.md](../../../../2_Core_Entity/Workflow_Entity/workflow_registry.md)。

最后一节按图列出接口编号。

## 内部接口

### 任务运行与存储

| 编号 | 步骤 | 调用方 | 被调用方 | 接口 | 输入 | 输出 | 协议 | 执行方式 | 出错 | 代码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IF-RUN-01 | FS2.1 | 基金：`__main__.py`<br>实盘交易：`__main__.py` | 任务运行与存储 | `task.run_read_only` | `run`: callable<br>`strategy`: str<br>`folders`: list of Path or None | `code`: int | Python 函数 | 同步 | — | [task.py](../../../../../src/oxs/runtime/task.py) |
| IF-RUN-02 | — | 实盘交易：`workflow_pf.py`、`workflow_rb.py`<br>仿真交易：`workflow_ds.py`<br>数据ETL：`workflow_fn.py`<br>经济假设：`chat_agent.py`、`desk.py`、`llm.py`、`workflow_hy.py` | 任务运行与存储 | `task.print_event` | `kind`: str<br>`fields`: dict | — | 标准输出，JSON 日志行 | 同步 | 不影响任务结果 | [task.py](../../../../../src/oxs/runtime/task.py) |
| IF-RUN-03 | — | 实盘交易：`workflow_pf.py`、`workflow_rb.py` | 任务运行与存储 | `task.print_metric` | `strategy`: str<br>`name`: str<br>`value`: float<br>`deployment`: str or None<br>`account`: str or None | — | 标准输出，JSON 日志行 | 同步 | 名字不在 STRATEGY_METRICS 里：KeyError | [task.py](../../../../../src/oxs/runtime/task.py) |
| IF-RUN-04 | — | 经济假设：`llm.py` | 任务运行与存储 | `task.record_llm_call` | `call`: dict | — | Python 函数 | 同步 | — | [task.py](../../../../../src/oxs/runtime/task.py) |
| IF-RUN-05 | RB15、PF8.2、MD3、MD4.3、MD6.2、MD7.2、HY3、HY5.3、DS2 | 仿真交易：`workflow_ds.py`<br>经济假设：`review.py`、`workflow_hy.py`<br>数据ETL：`extract_ibkr.py`、`extract_news.py`、`feature.py`、`gold.py`<br>实盘交易：`deployments.py`、`operations.py`、`workflow_pf.py`、`workflow_rb.py`<br>券商接口的实现：`ibkr.py` | 任务运行与存储 | `storage.save` | `path`: Path<br>`body`: bytes or str<br>`producer`: str | — | Python 函数；里面调用 S3 | 同步 | 上传失败：StorageError；文件被别人改过：StorageConflict，不覆盖 | [storage.py](../../../../../src/oxs/runtime/storage.py) |
| IF-RUN-06 | — | 数据ETL：`extract_news.py`、`feature.py`、`gold.py`<br>经济假设：`desk.py`、`workflow_hy.py`<br>实盘交易：`deployments.py` | 任务运行与存储 | `storage.read` | `path`: Path | `body`: bytes or None<br>`version_id`: str or None | Python 函数；里面调用 S3 | 同步 | 没有这个文件：返回 None | [storage.py](../../../../../src/oxs/runtime/storage.py) |
| IF-RUN-07 | — | 数据ETL：`copy_local.py`、`extract_ibkr.py`、`transform_market.py` | 任务运行与存储 | `storage.fetch` | `files`: iterable of Path | — | Python 函数；里面调用 S3 | 同步；里面用 16 个线程 | bucket 里没有：FileNotFoundError | [storage.py](../../../../../src/oxs/runtime/storage.py) |
| IF-RUN-08 | TK5 | 数据ETL：`gold.py`<br>任务运行与存储：`task.py` | 任务运行与存储 | `storage.acquire_lock` | `path`: Path<br>`owner`: str<br>`ttl`: datetime.timedelta | `body`: bytes | Python 函数；里面调用 S3 | 同步 | 锁被占着而且没过期：LockHeld，任务不运行，1；S3 出错：StorageError | [storage.py](../../../../../src/oxs/runtime/storage.py) |
| IF-RUN-09 | TK6 | 数据ETL：`gold.py`<br>任务运行与存储：`task.py` | 任务运行与存储 | `storage.release_lock` | `path`: Path<br>`body`: bytes | `released`: bool | Python 函数；里面调用 S3 | 同步 | S3 出错：StorageError | [storage.py](../../../../../src/oxs/runtime/storage.py) |

### 实盘交易

| 编号 | 步骤 | 调用方 | 被调用方 | 接口 | 输入 | 输出 | 协议 | 执行方式 | 出错 | 代码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IF-LIVE-01 | RB1 | 实盘交易：`__main__.py`、`workflow_rb.py` | 实盘交易 | `workflow_rb.rebalance` | `name`: str<br>`submit`: bool<br>`asof`: date or None<br>`force`: bool<br>`deployment`: str or None | `code`: int | Python 函数 | 同步 | 返回 exit code：检查不通过或有订单被拒是 1；抛出异常是 2 | [workflow_rb.py](../../../../../src/oxs/live/workflow/workflow_rb.py) |
| IF-LIVE-02 | RB6.1 | 实盘交易：`__main__.py`、`workflow_rb.py` | 实盘交易 | `workflow_pf.performance` | `name`: str<br>`start`: date or None<br>`deployment`: str or None<br>`settle`: bool | `code`: int | Python 函数 | 同步 | 返回 exit code：没能结清是 1；抛出异常是 2 | [workflow_pf.py](../../../../../src/oxs/live/workflow/workflow_pf.py) |
| IF-LIVE-03 | LC7 | 实盘交易：`__main__.py` | 实盘交易 | `deployments.create_deployment` | `deployment_id`: str<br>`strategy`: str<br>`account`: str<br>`mode`: str<br>`capital`: float or None<br>`start`: str or None<br>`path`: Path or None | `deployment`: Deployment | Python 函数 | 同步 | 账户已被占用或规则不满足：ValueError，命令返回 1 | [deployments.py](../../../../../src/oxs/live/deployments.py) |
| IF-LIVE-04 | LC7 | 实盘交易：`__main__.py` | 实盘交易 | `deployments.change_status` | `deployment_id`: str<br>`action`: str<br>`now`: datetime or None<br>`path`: Path or None | `deployment`: Deployment | Python 函数 | 同步 | 编号不存在或不允许的状态变化：ValueError，命令返回 1 | [deployments.py](../../../../../src/oxs/live/deployments.py) |
| IF-LIVE-05 | — | 实盘交易：`workflow_pf.py`、`workflow_rb.py` | 实盘交易 | `deployments.claim_account` | `deployment`: Deployment<br>`deployments`: list of Deployment or None | `failures`: list of str | Python 函数；里面读写 S3 的 fence 文件 | 同步 | 不抛异常，返回不通过的原因：RB 不下单，PF 只警告、不撤单 | [deployments.py](../../../../../src/oxs/live/deployments.py) |
| IF-LIVE-06 | — | 实盘交易：`workflow_rb.py` | 实盘交易 | `deployments.fence_failures` | `deployment`: Deployment | `failures`: list of str | Python 函数；里面读 S3 的 fence 文件 | 同步 | 不抛异常，返回不通过的原因：不下单，1 | [deployments.py](../../../../../src/oxs/live/deployments.py) |
| IF-LIVE-07 | — | 实盘交易：`workflow_pf.py` | 实盘交易 | `deployments.release_account` | `deployment`: Deployment | `fence`: dict | Python 函数；里面写 S3 的 fence 文件 | 同步 | — | [deployments.py](../../../../../src/oxs/live/deployments.py) |
| IF-LIVE-08 | — | 实盘交易：`__main__.py`、`operations.py`、`workflow_rb.py`<br>基金：`__main__.py`、`strategy_results.py`、`workflow_fs.py` | 实盘交易 | `deployments.load_registry` | `path`: Path or None | `deployments`: list of Deployment | Python 函数 | 同步 | 登记表写错：ValueError | [deployments.py](../../../../../src/oxs/live/deployments.py) |
| IF-LIVE-09 | — | 实盘交易：`__main__.py` | 实盘交易 | `operations.status` | `name`: str<br>`deployment`: str or None | `code`: int | Python 函数 | 同步 | — | [operations.py](../../../../../src/oxs/live/operations.py) |
| IF-LIVE-10 | — | 实盘交易：`__main__.py` | 实盘交易 | `operations.halt` | `name`: str<br>`flatten`: bool<br>`deployment`: str or None | `code`: int | Python 函数；里面调用 IBKR | 同步 | — | [operations.py](../../../../../src/oxs/live/operations.py) |
| IF-LIVE-11 | — | 实盘交易：`__main__.py` | 实盘交易 | `operations.history` | `name`: str | `code`: int | Python 函数 | 同步 | 还没有任何实盘盈亏：返回 1 | [operations.py](../../../../../src/oxs/live/operations.py) |
| IF-LIVE-12 | — | 实盘交易：`__main__.py` | 实盘交易 | `workflow_rb.schedule` | `name`: str | `code`: int | Python 函数 | 同步 | — | [workflow_rb.py](../../../../../src/oxs/live/workflow/workflow_rb.py) |

### 仿真交易

| 编号 | 步骤 | 调用方 | 被调用方 | 接口 | 输入 | 输出 | 协议 | 执行方式 | 出错 | 代码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IF-SIM-01 | DS1.1 | 仿真交易：`__main__.py` | 仿真交易 | `workflow_ds.run_daily_sim` | `name`: str<br>`session`: date or None<br>`now`: datetime or None<br>`deployment`: SimDeployment or None | `code`: int | Python 函数 | 同步 | 返回 exit code：gold 没有当天的数据是 1；抛出异常是 2 | [workflow_ds.py](../../../../../src/oxs/simulation/workflow/workflow_ds.py) |
| IF-SIM-02 | BT1.2 | 仿真交易：`__main__.py` | 仿真交易 | `workflow_bt.run_backtest` | `name`: str<br>`now`: datetime or None | `code`: int | Python 函数 | 同步 | 返回 exit code：没有 gold，或有持仓的交易日不到 2 天是 1 | [workflow_bt.py](../../../../../src/oxs/simulation/workflow/workflow_bt.py) |
| IF-SIM-03 | — | 仿真交易：`simulation_report.py`<br>基金：`workflow_fs.py` | 仿真交易 | `sample_split.split_segments` | `bt`: pd.DataFrame<br>`split`: dict or None | `segments`: pd.Series | Python 函数 | 同步 | — | [sample_split.py](../../../../../src/oxs/simulation/sample_split.py) |

### 策略加载

| 编号 | 步骤 | 调用方 | 被调用方 | 接口 | 输入 | 输出 | 协议 | 执行方式 | 出错 | 代码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IF-LOAD-01 | RB1、BT1.3、DS1.2 | 仿真交易：`workflow_bt.py`、`workflow_ds.py`<br>实盘交易：`operations.py`、`shared.py`、`workflow_rb.py`<br>基金：`strategy_results.py`、`workflow_fs.py` | 策略加载 | `loader.load_strategy` | `name`: str | `strategy`: Strategy | Python 函数 | 同步 | 缺文件：FileNotFoundError；配置不对：ValueError；缺函数：TypeError | [loader.py](../../../../../src/oxs/strategy_loader/loader.py) |

### 策略包

| 编号 | 步骤 | 调用方 | 被调用方 | 接口 | 输入 | 输出 | 协议 | 执行方式 | 出错 | 代码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IF-STR-01 | RB3.1、RB4、BT1.4、DS1.3 | 仿真交易：`workflow_bt.py`、`workflow_ds.py`<br>实盘交易：`workflow_rb.py` | 策略包 | `data.fetch` | `config`: dict<br>`start, end`: date | `bars`: pd.DataFrame | Python 函数，经 Strategy 对象 | 同步 | gold 里没有这段数据：ValueError | [data.py](../../../../../strategy/strategy_template/data.py) |
| IF-STR-02 | RB5、BT1.5、DS1.4 | 仿真交易：`workflow_bt.py`、`workflow_ds.py`<br>实盘交易：`workflow_rb.py` | 策略包 | `weights.compute` | `data`: pd.DataFrame<br>`params`: dict | `weights`: pd.DataFrame | Python 函数，经 Strategy 对象 | 同步 | — | [weights.py](../../../../../strategy/strategy_template/weights.py) |
| IF-STR-03 | — | 仿真交易：`workflow_bt.py`、`workflow_ds.py`<br>实盘交易：`workflow_rb.py` | 策略包 | `weights.limit_prices` | `data`: pd.DataFrame<br>`params`: dict | `limits`: pd.DataFrame | Python 函数，经 Strategy 对象 | 同步 | 只有限价单要写；缺了加载时就 TypeError | [weights.py](../../../../../strategy/strategy_template/weights.py) |

### 数据ETL

| 编号 | 步骤 | 调用方 | 被调用方 | 接口 | 输入 | 输出 | 协议 | 执行方式 | 出错 | 代码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IF-ETL-01 | — | 数据ETL：`workflow_md.py` | 数据ETL | `workflow_md.data_update_ibkr` | `account`: str<br>`products`: list of tuple<br>`start`: datetime.date<br>`rebuild`: bool | `counts`: dict | Python 函数 | 同步 | 没有品种：ValueError；IBKR 连不上或 gold 锁等太久：抛出异常，2 | [workflow_md.py](../../../../../src/oxs/etl/workflow/workflow_md.py) |
| IF-ETL-02 | — | 数据ETL：`workflow_fn.py` | 数据ETL | `workflow_fn.data_update_fed` | `today`: datetime.date or None<br>`get`: callable<br>`pause`: float | `count`: int | Python 函数 | 同步 | RSS 读不到：OSError，2 | [workflow_fn.py](../../../../../src/oxs/etl/workflow/workflow_fn.py) |
| IF-ETL-03 | RB3.1 | 策略包：`data.py`<br>AWS：`data.py` | 数据ETL | `workflow_md.update` | `ib`: ib_async.IB<br>`products`: list of tuple<br>`start`: datetime.date<br>`datasets`: tuple of str<br>`rebuild`: bool<br>`catch_up`: bool<br>`intraday`: dict or None | `counts`: dict | Python 函数 | 同步 | 下载或写 gold 的异常直接传给调用方 | [workflow_md.py](../../../../../src/oxs/etl/workflow/workflow_md.py) |
| IF-ETL-04 | RB4.2、FS2.6 | 策略包：`data.py`<br>基金：`workflow_fs.py`<br>AWS：`data.py`<br>经济假设：`desk.py` | 数据ETL | `gold.read_daily_bars` | `instrument_ids`: list of str<br>`start, end`: datetime.date<br>`as_of`: pd.Timestamp | `bars`: pd.DataFrame<br>`gold_inputs`: list of dict | Python 函数；里面读 S3 | 同步 | — | [gold.py](../../../../../src/oxs/etl/gold.py) |
| IF-ETL-05 | MD2 | 数据ETL：`workflow_md.py` | 数据ETL | `extract_market.download` | `source`: MarketSource<br>`products`: list of tuple<br>`start`: datetime.date<br>`datasets`: tuple of str<br>`today`: datetime.date<br>`intraday`: dict or None | `paths`: list of Path | Python 函数 | 同步 | 没有自动重试；已经写好的 bronze 留着，下次接着下 | [extract_market.py](../../../../../src/oxs/etl/extraction/market/extract_market.py) |
| IF-ETL-06 | MD2 | 数据ETL：`extract_ibkr.py` | 数据ETL | `extract_ibkr.download_contracts` | `ib`: ib_async.IB<br>`symbol`: str<br>`exchange`: str<br>`download_date`: datetime.date | `path`: Path | Python 函数；里面调用 IBKR | 同步 | 没有这个品种：ValueError | [extract_ibkr.py](../../../../../src/oxs/etl/extraction/market/ibkr/extract_ibkr.py) |
| IF-ETL-07 | MD2 | 数据ETL：`extract_ibkr.py` | 数据ETL | `extract_ibkr.download_contract_bars` | `ib`: ib_async.IB<br>`dataset`: str<br>`contract_row`: pd.Series<br>`start`: datetime.date<br>`download_date`: datetime.date | `path`: Path or None | Python 函数；里面调用 IBKR | 同步 | — | [extract_ibkr.py](../../../../../src/oxs/etl/extraction/market/ibkr/extract_ibkr.py) |
| IF-ETL-08 | MD2 | 数据ETL：`extract_ibkr.py` | 数据ETL | `extract_ibkr.download_contfut_bars` | `ib`: ib_async.IB<br>`symbol`: str<br>`exchange`: str<br>`start`: datetime.date<br>`download_date`: datetime.date | `path`: Path or None | Python 函数；里面调用 IBKR | 同步 | IBKR 没有这个连续合约：ValueError | [extract_ibkr.py](../../../../../src/oxs/etl/extraction/market/ibkr/extract_ibkr.py) |
| IF-ETL-09 | MD2 | 数据ETL：`extract_ibkr.py` | 数据ETL | `extract_ibkr.download_contfut_intraday_bars` | `ib`: ib_async.IB<br>`symbol`: str<br>`exchange`: str<br>`bar_minutes`: int<br>`start`: datetime.date<br>`now`: datetime or None | `path`: Path or None | Python 函数；里面调用 IBKR | 同步 | 不支持的 K 线长度：ValueError | [extract_ibkr.py](../../../../../src/oxs/etl/extraction/market/ibkr/extract_ibkr.py) |
| IF-ETL-10 | MD1 | 数据ETL：`extract_ibkr.py` | 数据ETL | `extract_ibkr.last_download` | `dataset`: str<br>`**identity` | `last`: datetime.date or None | Python 函数；里面列出 S3 文件 | 同步 | 没下载过：返回 None | [extract_ibkr.py](../../../../../src/oxs/etl/extraction/market/ibkr/extract_ibkr.py) |
| IF-ETL-11 | MD1 | 数据ETL：`extract_ibkr.py` | 数据ETL | `extract_ibkr.first_download` | `dataset`: str<br>`**identity` | `first`: datetime.date or None | Python 函数；里面列出 S3 文件 | 同步 | 没下载过：返回 None | [extract_ibkr.py](../../../../../src/oxs/etl/extraction/market/ibkr/extract_ibkr.py) |
| IF-ETL-12 | — | 数据ETL：`extract_ibkr.py`、`transform_ibkr.py` | 数据ETL | `extract_ibkr.read_bronze` | `path`: Path | `rows`: pd.DataFrame<br>`downloaded_at`: pd.Timestamp | Python 函数；里面读 S3 | 同步 | — | [extract_ibkr.py](../../../../../src/oxs/etl/extraction/market/ibkr/extract_ibkr.py) |
| IF-ETL-13 | — | 数据ETL：`workflow_md.py` | 数据ETL | `transform_market.build_gold` | `transform`: MarketTransform<br>`paths`: list of Path or None<br>`catch_up`: bool | `counts`: dict | Python 函数 | 同步 | 锁等了 10 分钟：TimeoutError，2 | [transform_market.py](../../../../../src/oxs/etl/transform/market/transform_market.py) |
| IF-ETL-14 | MD5.1 | 数据ETL：`transform_market.py` | 数据ETL | `gold.loaded_sources` | `table`: str | `sources`: set of str | Python 函数 | 同步 | — | [gold.py](../../../../../src/oxs/etl/gold.py) |
| IF-ETL-15 | MD6.1 | 数据ETL：`feature.py`、`transform_market.py` | 数据ETL | `gold.gold_lock` | `owner`: str<br>`wait_seconds`: float<br>`ttl`: timedelta | — | Python context manager；里面调用 S3 | 同步；每 2 秒试一次，最多 10 分钟 | 拿不到：TimeoutError，2；离开时一定放锁 | [gold.py](../../../../../src/oxs/etl/gold.py) |
| IF-ETL-16 | MD4.2、MD6.1 | 数据ETL：`transform_market.py` | 数据ETL | `gold.update_table` | `table`: str<br>`fresh`: pd.DataFrame<br>`sources`: list of Path<br>`stored`: pd.DataFrame or None | `added_rows`: int | Python 函数；里面写 S3 | 同步 | 文件被别人改过：StorageConflict，2 | [gold.py](../../../../../src/oxs/etl/gold.py) |
| IF-ETL-17 | — | 数据ETL：`feature.py`、`transform_market.py`<br>仿真交易：`workflow_bt.py`、`workflow_ds.py` | 数据ETL | `gold.read_table` | `table`: str<br>`partitions`: iterable of int or datetime.date | `rows`: pd.DataFrame<br>`files`: list of Path | Python 函数；里面读 S3 | 同步 | — | [gold.py](../../../../../src/oxs/etl/gold.py) |
| IF-ETL-18 | MD7.1 | 数据ETL：`workflow_md.py` | 数据ETL | `feature.update_features` | `strategy_root`: Path<br>`rebuild`: bool | `counts`: dict of str to int | Python 函数 | 同步 | 同一个版本的定义改了：ValueError，2 | [feature.py](../../../../../src/oxs/etl/feature.py) |
| IF-ETL-19 | FN1 | 数据ETL：`extract_news.py`、`workflow_fn.py` | 数据ETL | `extract_news.http_get` | `url`: str | `body`: bytes | Python 函数；里面发 HTTPS 请求 | 同步；最多等 30 秒 | 请求失败：OSError。RSS 失败任务停下，2；一篇新闻失败只跳过这一篇 | [extract_news.py](../../../../../src/oxs/etl/extraction/news/extract_news.py) |
| IF-ETL-20 | — | 数据ETL：`extract_news.py` | 数据ETL | `extract_news.known_ids` | `since`: datetime.date | `ids`: set of str | Python 函数；里面读 S3 | 同步 | — | [extract_news.py](../../../../../src/oxs/etl/extraction/news/extract_news.py) |
| IF-ETL-21 | FN2 | 数据ETL：`workflow_fn.py` | 数据ETL | `extract_news.save` | `source`: NewsSource<br>`today`: datetime.date<br>`articles`: dict<br>`capped`: bool | `count`: int | Python 函数；里面写 S3 | 同步 | — | [extract_news.py](../../../../../src/oxs/etl/extraction/news/extract_news.py) |
| IF-ETL-22 | — | AWS：`data.py` | 数据ETL | `feature.read_features` | `settings`: dict<br>`bars`: pd.DataFrame<br>`as_of`: pd.Timestamp | `features`: pd.DataFrame<br>`inputs`: list of dict<br>`notes`: list of str | Python 函数；里面读 S3 | 同步 | 没有保存过，或定义和配置不同：ValueError | [feature.py](../../../../../src/oxs/etl/feature.py) |
| IF-ETL-23 | — | 策略加载：`loader.py` | 数据ETL | `feature.feature_settings` | `config`: dict | `settings`: dict or None | Python 函数 | 同步 | 定义不对：ValueError | [feature.py](../../../../../src/oxs/etl/feature.py) |

### 风控

| 编号 | 步骤 | 调用方 | 被调用方 | 接口 | 输入 | 输出 | 协议 | 执行方式 | 出错 | 代码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IF-RISK-01 | RB6.2 | 实盘交易：`workflow_rb.py` | 风控 | `drawdown.risk_live_drawdown` | `returns`: pd.Series<br>`rounds`: iterable of date<br>`threshold, scale, resume`: float | `drawdown`: float<br>`factor`: float | Python 函数 | 同步 | 参数不对：ValueError | [drawdown.py](../../../../../src/oxs/risk/post_trade/drawdown.py) |
| IF-RISK-02 | RB9 | 实盘交易：`workflow_rb.py` | 风控 | `data_freshness.risk_input_data` | `data`: pd.DataFrame or None<br>`signal_session`: date<br>`exec_session`: date or None | `failures`: list of str | Python 函数 | 同步 | 不抛异常，返回不通过的原因：不下单，1 | [data_freshness.py](../../../../../src/oxs/risk/pre_trade/data_freshness.py) |
| IF-RISK-03 | RB9 | 实盘交易：`workflow_rb.py` | 风控 | `weight_limits.risk_weights` | `weights`: pd.Series<br>`limits`: dict | `failures`: list of str | Python 函数 | 同步 | 不抛异常，返回不通过的原因：不下单，1 | [weight_limits.py](../../../../../src/oxs/risk/pre_trade/weight_limits.py) |
| IF-RISK-04 | RB7、PF1.1、PF1.2、PF2.1、PF2.2、PF3 | 实盘交易：`workflow_pf.py`、`workflow_rb.py` | 风控 | `previous_round.risk_previous_round` | `broker`: Broker<br>`strategy`: str<br>`before`: str or date<br>`since`: datetime<br>`cancel`: bool<br>`calendar`: str<br>`timezone`: str | `result`: dict | Python 函数 | 同步 | — | [previous_round.py](../../../../../src/oxs/risk/pre_trade/previous_round.py) |
| IF-RISK-05 | RB8.2、RB9 | 实盘交易：`workflow_rb.py` | 风控 | `account_status.risk_account` | `account`: AccountState<br>`capital`: float | `failures`: list of str | Python 函数 | 同步 | 不抛异常，返回不通过的原因：不下单，1 | [account_status.py](../../../../../src/oxs/risk/pre_trade/account_status.py) |
| IF-RISK-06 | RB9 | 实盘交易：`workflow_rb.py` | 风控 | `previous_round.risk_previous_round_check` | `result`: dict | `failures`: list of str | Python 函数 | 同步 | 不抛异常，返回不通过的原因：不下单，1 | [previous_round.py](../../../../../src/oxs/risk/pre_trade/previous_round.py) |
| IF-RISK-07 | RB11 | 实盘交易：`workflow_rb.py` | 风控 | `order_approval.risk_approve_orders` | `orders`: list of OrderIntent<br>`order_type`: {"market", "moc", "limit"}<br>`prices`: dict of str to float<br>`turnover`: float<br>`impact`: MarginImpact or None<br>`capital`: float<br>`limits`: dict<br>`earlier`: iterable of str | `checked`: CheckedOrders or None<br>`failures`: list of str | Python 函数 | 同步 | 不抛异常；不通过时 CheckedOrders 是 None，另外返回原因：不下单，1 | [order_approval.py](../../../../../src/oxs/risk/pre_trade/order_approval.py) |
| IF-RISK-08 | PF8.1 | 实盘交易：`workflow_pf.py` | 风控 | `strategy_pnl.risk_strategy_pnl` | `orders`: list of OrderRecord<br>`fills`: list of dict<br>`closes`: pd.DataFrame<br>`sessions`: list of date | `pnl`: pd.DataFrame | Python 函数 | 同步 | — | [strategy_pnl.py](../../../../../src/oxs/risk/post_trade/strategy_pnl.py) |
| IF-RISK-09 | RB6.2、PF8.1 | 实盘交易：`operations.py`、`workflow_pf.py`、`workflow_rb.py`<br>基金：`strategy_results.py` | 风控 | `strategy_pnl.risk_strategy_returns` | `pnl`: pd.Series<br>`capital`: float | `returns`: pd.Series | Python 函数 | 同步 | 资金不是正数：ValueError | [strategy_pnl.py](../../../../../src/oxs/risk/post_trade/strategy_pnl.py) |
| IF-RISK-10 | PF9 | 实盘交易：`workflow_pf.py` | 风控 | `strategy_pnl.risk_strategy_positions` | `orders`: list of OrderRecord<br>`fills`: list of dict<br>`closes`: pd.DataFrame<br>`equity`: float | `positions`: pd.DataFrame | Python 函数 | 同步 | — | [strategy_pnl.py](../../../../../src/oxs/risk/post_trade/strategy_pnl.py) |
| IF-RISK-11 | PF9 | 实盘交易：`workflow_pf.py` | 风控 | `strategy_pnl.risk_pnl_gaps` | `orders`: list of OrderRecord<br>`fills`: list of dict<br>`closes`: pd.DataFrame<br>`positions`: dict of str to int | `gaps`: list of str | Python 函数 | 同步 | 不抛异常，返回对不上的地方，写成警告 | [strategy_pnl.py](../../../../../src/oxs/risk/post_trade/strategy_pnl.py) |
| IF-RISK-12 | PF8.1 | 实盘交易：`workflow_pf.py` | 风控 | `attribution.risk_attribution` | `orders`: list of OrderRecord<br>`closes`: pd.DataFrame<br>`pnl`: pd.DataFrame<br>`sim_pnl`: pd.DataFrame<br>`sim_positions`: pd.DataFrame<br>`snapshots`: pd.DataFrame<br>`products`: dict of str to str<br>`capital`: float<br>`parts`: list of str or None<br>`rolling_sessions`: int or None<br>`threshold`: float or None<br>`calendar, timezone`: str | `table`: pd.DataFrame<br>`gaps`: list of str | Python 函数 | 同步 | — | [attribution.py](../../../../../src/oxs/risk/post_trade/attribution.py) |
| IF-RISK-13 | PF9 | 实盘交易：`workflow_pf.py` | 风控 | `fills.risk_fills` | `orders`: list of OrderRecord<br>`closes`: pd.DataFrame<br>`name`: str<br>`fills`: list of dict or None | `ex`: pd.DataFrame | Python 函数 | 同步 | — | [fills.py](../../../../../src/oxs/risk/post_trade/fills.py) |
| IF-RISK-14 | PF9 | 实盘交易：`workflow_pf.py`<br>风控：`live_report.py` | 风控 | `fills.risk_fill_summary` | `ex`: pd.DataFrame | `s`: dict | Python 函数 | 同步 | — | [fills.py](../../../../../src/oxs/risk/post_trade/fills.py) |
| IF-RISK-15 | PF9 | 实盘交易：`workflow_pf.py` | 风控 | `live_report.write_live_report` | `path`: Path<br>`strategy`: Strategy<br>`info`: list of str<br>`cmp`: pd.DataFrame<br>`ex`: pd.DataFrame<br>`attribution`: pd.DataFrame or None<br>`positions`: pd.DataFrame or None<br>`pnl`: pd.DataFrame or None<br>`equity`: float or None | `path`: Path | Python 函数 | 同步 | — | [live_report.py](../../../../../src/oxs/risk/post_trade/live_report.py) |

### 订单生成与提交

| 编号 | 步骤 | 调用方 | 被调用方 | 接口 | 输入 | 输出 | 协议 | 执行方式 | 出错 | 代码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IF-EXE-01 | RB2.2 | 实盘交易：`workflow_rb.py` | 订单生成与提交 | `rebalance_schedule.execution_pick_slot` | `slots`: list of tuple<br>`now`: datetime<br>`window_minutes`: float<br>`scheduled`: bool | `slot`: tuple or None | Python 函数 | 同步 | 没有到点的时间：返回 None，任务结束，0 | [rebalance_schedule.py](../../../../../src/oxs/execution/rebalance_schedule.py) |
| IF-EXE-02 | RB2.2、BT1.7 | 仿真交易：`simulation_engine.py`<br>实盘交易：`workflow_rb.py` | 订单生成与提交 | `rebalance_sessions.execution_rebalance_sessions` | `sessions`: list of date<br>`rule`: {"D", "W", "M"} | `rebalance`: set of date | Python 函数 | 同步 | — | [rebalance_sessions.py](../../../../../src/oxs/execution/rebalance_sessions.py) |
| IF-EXE-03 | RB10 | 实盘交易：`workflow_rb.py` | 订单生成与提交 | `order_plan.execution_plan_orders` | `targets`: dict of str to float<br>`contracts`: dict of str to dict<br>`positions`: dict of str to int<br>`held`: dict of str to dict<br>`prices`: dict of str to float<br>`capital`: float<br>`min_order_notional`: float<br>`strategy`: str<br>`round_key`: str | `orders`: list of OrderIntent<br>`notes`: list of str | Python 函数 | 同步 | — | [order_plan.py](../../../../../src/oxs/execution/order_plan.py) |
| IF-EXE-04 | RB10 | 实盘交易：`workflow_rb.py` | 订单生成与提交 | `order_plan.execution_turnover` | `orders`: list of OrderIntent<br>`prices`: dict of str to float<br>`capital`: float | `to`: float | Python 函数 | 同步 | — | [order_plan.py](../../../../../src/oxs/execution/order_plan.py) |
| IF-EXE-05 | RB12 | 实盘交易：`workflow_rb.py` | 订单生成与提交 | `order_submit.execution_submit_gate` | `paper`: dict<br>`clock`: MarketClock | `gate`: list of str | Python 函数 | 同步 | 不抛异常，返回不能提交的原因：不下单，1 | [order_submit.py](../../../../../src/oxs/execution/order_submit.py) |
| IF-EXE-06 | RB13、RB14 | 实盘交易：`workflow_rb.py` | 订单生成与提交 | `order_submit.execution_submit` | `broker`: Broker<br>`checked`: CheckedOrders<br>`prefix`: str<br>`since`: datetime<br>`retries`: int<br>`retry_seconds`: float | `submitted`: list of dict | Python 函数 | 同步 | 不是 CheckedOrders：TypeError；一笔被拒：记成 rejected，继续下一笔；断线按 submit_retries 重试，先查 IBKR 收到没有 | [order_submit.py](../../../../../src/oxs/execution/order_submit.py) |
| IF-EXE-07 | — | 策略加载：`loader.py` | 订单生成与提交 | `rebalance_schedule.execution_rebalance_times` | `rebalance`: dict | `times`: list of datetime.time | Python 函数 | 同步 | 时间写错，或两个时间点太近：ValueError | [rebalance_schedule.py](../../../../../src/oxs/execution/rebalance_schedule.py) |
| IF-EXE-08 | — | 实盘交易：`workflow_rb.py` | 订单生成与提交 | `rebalance_schedule.execution_session_slots` | `rebalance`: dict<br>`session`: date<br>`open_, close`: datetime<br>`tz`: str | `slots`: list of tuple | Python 函数 | 同步 | — | [rebalance_schedule.py](../../../../../src/oxs/execution/rebalance_schedule.py) |
| IF-EXE-09 | — | 实盘交易：`workflow_rb.py` | 订单生成与提交 | `rebalance_schedule.execution_schedule` | `rebalance`: dict<br>`calendar`: str<br>`tz`: str | `schedules`: list of dict | Python 函数 | 同步 | — | [rebalance_schedule.py](../../../../../src/oxs/execution/rebalance_schedule.py) |
| IF-EXE-10 | — | 实盘交易：`workflow_pf.py`、`workflow_rb.py` | 订单生成与提交 | `rebalance_schedule.execution_rebalance_label` | `rebalance`: dict<br>`tz`: str | `label`: str | Python 函数 | 同步 | — | [rebalance_schedule.py](../../../../../src/oxs/execution/rebalance_schedule.py) |
| IF-EXE-11 | — | 实盘交易：`shared.py`、`workflow_rb.py` | 订单生成与提交 | `futures_contracts.execution_trade_contracts` | `members`: list of str<br>`instruments`: pd.DataFrame<br>`exec_session`: date<br>`calendar`: str<br>`roll_days`: int | `contracts`: dict of str to dict<br>`failures`: list of str | Python 函数 | 同步 | 不抛异常，返回找不到合约的原因：不下单，1 | [futures_contracts.py](../../../../../src/oxs/execution/futures_contracts.py) |
| IF-EXE-12 | — | 实盘交易：`shared.py`、`workflow_pf.py`、`workflow_rb.py` | 订单生成与提交 | `futures_contracts.execution_contract_info` | `instruments`: pd.DataFrame<br>`instrument_ids`: list of str | `info`: dict of str to dict | Python 函数 | 同步 | — | [futures_contracts.py](../../../../../src/oxs/execution/futures_contracts.py) |
| IF-EXE-13 | — | 实盘交易：`workflow_rb.py` | 订单生成与提交 | `tradable_assets.execution_remove_invalid_assets` | `weights`: pd.Series<br>`assets`: dict of str to AssetInfo<br>`allow_shorts`: bool | `targets`: dict of str to float<br>`notes`: list of str | Python 函数 | 同步 | — | [tradable_assets.py](../../../../../src/oxs/execution/tradable_assets.py) |
| IF-EXE-14 | — | 实盘交易：`workflow_rb.py` | 订单生成与提交 | `order_plan.execution_limit_prices` | `orders`: list of OrderIntent<br>`limit_prices`: dict of str to float<br>`min_ticks`: dict of str to float | `priced`: list of OrderIntent<br>`failures`: list of str | Python 函数 | 同步 | 不抛异常，返回没有限价的订单：不下单，1 | [order_plan.py](../../../../../src/oxs/execution/order_plan.py) |
| IF-EXE-15 | — | 实盘交易：`workflow_rb.py` | 订单生成与提交 | `cost_estimate.execution_estimate_costs` | `orders`: list of OrderIntent<br>`prices`: dict of str to float<br>`min_ticks`: dict of str to float<br>`commission_per_contract`: float<br>`slippage_ticks`: float | `costs`: pd.DataFrame | Python 函数 | 同步 | 假设是负数，或合约没有价格：ValueError | [cost_estimate.py](../../../../../src/oxs/execution/cost_estimate.py) |

### 券商接口

| 编号 | 步骤 | 调用方 | 被调用方 | 接口 | 输入 | 输出 | 协议 | 执行方式 | 出错 | 代码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IF-BRK-01 | RB2.1、PF1.1 | 实盘交易：`operations.py`、`workflow_pf.py`、`workflow_rb.py` | 券商接口 | `brokers.make_broker` | `strategy`: Strategy<br>`command`: str | `broker`: Broker | Python 函数 | 同步 | 不认识的 paper.broker：ValueError；连不上或不是 paper 账户：抛出异常，2 | [__init__.py](../../../../../src/oxs/live/brokers/__init__.py) |
| IF-BRK-02 | TK4、RB3.1 | 数据ETL：`workflow_md.py`<br>策略包：`data.py`<br>AWS：`data.py` | 券商接口 | `ibkr.connect` | `s`: dict | `ib`: ib_async.IB | Python 函数；里面连 IBKR | 同步；最多等 15 秒 | 登录的是 live 账户，或账户不对：RuntimeError | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-BRK-03 | RB2.1 | 实盘交易：`operations.py`、`workflow_pf.py`、`workflow_rb.py` | 券商接口 | `Broker.clock` | — | `clock`: MarketClock | Broker 接口 | 同步 | — | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-BRK-04 | PF6 | 实盘交易：`workflow_pf.py`、`workflow_rb.py` | 券商接口 | `Broker.sessions` | `start, end`: date | `sessions`: list of date | Broker 接口 | 同步 | — | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-BRK-05 | RB8.1 | 实盘交易：`operations.py`、`workflow_pf.py`、`workflow_rb.py` | 券商接口 | `Broker.account` | — | `state`: AccountState | Broker 接口 | 同步 | — | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-BRK-06 | RB8.1、PF4.1 | 实盘交易：`operations.py`、`workflow_pf.py`、`workflow_rb.py` | 券商接口 | `Broker.positions` | — | `positions`: dict of str to int | Broker 接口 | 同步 | — | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-BRK-07 | RB8.1 | 实盘交易：`workflow_rb.py` | 券商接口 | `Broker.assets` | `instrument_ids`: list of str | `assets`: dict of str to AssetInfo | Broker 接口 | 同步 | — | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-BRK-08 | RB8.1 | 实盘交易：`workflow_rb.py` | 券商接口 | `Broker.latest_prices` | `instrument_ids`: list of str | `prices`: dict of str to float | Broker 接口 | 同步；行情最多等 15 秒 | 等不到行情：改用日线 | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-BRK-09 | — | 实盘交易：`workflow_rb.py` | 券商接口 | `Broker.margin` | `intents`: list of OrderIntent<br>`order_type`: {"market", "moc", "limit"} | `impact`: MarginImpact | Broker 接口 | 同步 | — | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-BRK-10 | RB7.1、RB13、PF1.1、PF6 | 风控：`previous_round.py`<br>实盘交易：`operations.py`、`workflow_pf.py`、`workflow_rb.py`<br>订单生成与提交：`order_submit.py` | 券商接口 | `Broker.orders_with_prefix` | `prefix`: str<br>`since`: datetime | `orders`: list of OrderRecord | Broker 接口 | 同步 | — | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-BRK-11 | PF6 | 实盘交易：`workflow_pf.py` | 券商接口 | `Broker.fills_with_prefix` | `prefix`: str | `fills`: list of dict | Broker 接口 | 同步 | — | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-BRK-12 | PF8.2 | 实盘交易：`workflow_pf.py` | 券商接口 | `Broker.equity_history` | `start`: date | `equity`: pd.Series | Broker 接口 | 同步 | — | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-BRK-13 | RB8.1、PF4.2 | 实盘交易：`workflow_pf.py`、`workflow_rb.py` | 券商接口 | `Broker.record_positions` | `taken_at`: datetime<br>`session`: date<br>`slot`: str or None<br>`positions`: dict of str to int<br>`multipliers`: dict of str to float<br>`prices`: dict of str to float | `left_out`: list of str | Broker 接口 | 同步 | 不抛异常，返回没写进去的合约，只警告 | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-BRK-14 | PF4.1、PF6 | 实盘交易：`workflow_pf.py` | 券商接口 | `Broker.daily_closes` | `instrument_ids`: list of str<br>`start, end`: date | `closes`: pd.DataFrame | Broker 接口 | 同步 | 有合约没有收盘价：RuntimeError，2 | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-BRK-15 | RB14.1 | 订单生成与提交：`order_submit.py` | 券商接口 | `Broker.submit` | `intent`: OrderIntent<br>`order_type`: {"market", "moc", "limit"} | `status`: str | Broker 接口 | 同步等状态，最多 5 秒；成交是异步的 | 写不进账本：不发这笔；被拒：RuntimeError；订单类型不对：ValueError | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-BRK-16 | RB7.2、PF2.1 | 风控：`previous_round.py` | 券商接口 | `Broker.cancel_orders` | `client_order_ids`: list of str | `cancelled`: list of str | Broker 接口 | 同步 | — | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-BRK-17 | — | 数据ETL：`workflow_md.py`<br>AWS：`data.py` | 券商接口 | `ibkr.settings` | `account`: str<br>`command`: str | `s`: dict | Python 函数 | 同步 | 没设置账户编号，或不是 paper 账户：RuntimeError | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-BRK-18 | — | 实盘交易：`operations.py` | 券商接口 | `Broker.cancel_all` | — | `left`: list of str | Broker 接口 | 同步 | 不抛异常，返回仍没撤掉的订单 | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-BRK-19 | — | 实盘交易：`operations.py` | 券商接口 | `Broker.close_all_positions` | `prefix`: str or None | — | Broker 接口 | 同步 | 一笔没发出去：打印原因，继续下一笔 | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |

### 经济假设

| 编号 | 步骤 | 调用方 | 被调用方 | 接口 | 输入 | 输出 | 协议 | 执行方式 | 出错 | 代码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IF-HYP-01 | HY1.1 | 经济假设：`__main__.py` | 经济假设 | `workflow_hy.research_hypothesis` | `day`: datetime.date or None<br>`client`: object or None | `hypotheses`: list of dict | Python 函数 | 同步 | Bedrock 拒绝或回答格式不对：LlmError，2；结果不符合 schema：ValueError，2 | [workflow_hy.py](../../../../../src/oxs/agent_hypothesis/workflow_hy.py) |
| IF-HYP-02 | HY1.2 | 经济假设：`workflow_hy.py` | 经济假设 | `workflow_hy.todays_news` | `day`: datetime.date | `articles`: list of dict | Python 函数；里面读 S3 | 同步 | — | [workflow_hy.py](../../../../../src/oxs/agent_hypothesis/workflow_hy.py) |
| IF-HYP-03 | HY1.2 | 经济假设：`workflow_hy.py` | 经济假设 | `workflow_hy.earlier_runs` | `day`: datetime.date | `runs`: list of dict | Python 函数；里面读 S3 | 同步 | — | [workflow_hy.py](../../../../../src/oxs/agent_hypothesis/workflow_hy.py) |
| IF-HYP-04 | HY1.2 | 经济假设：`__main__.py`、`workflow_hy.py` | 经济假设 | `workflow_hy.past_hypotheses` | `day`: datetime.date<br>`lookback_days`: int | `hypotheses`: list of dict | Python 函数；里面读 S3 | 同步 | — | [workflow_hy.py](../../../../../src/oxs/agent_hypothesis/workflow_hy.py) |
| IF-HYP-05 | HY1.1 | 经济假设：`workflow_hy.py` | 经济假设 | `llm.load_config` | `path`: Path | `config`: dict | Python 函数 | 同步 | 缺配置项：ValueError | [llm.py](../../../../../src/oxs/agent_hypothesis/common/llm.py) |
| IF-HYP-06 | HY2.1 | 经济假设：`workflow_hy.py` | 经济假设 | `Llm.turn` | `step`: str<br>`system`: str<br>`messages`: list of dict<br>`tools`: list of dict<br>`final`: str or None<br>`agent`: str | `message`: dict or None | Python 函数；里面调用 Bedrock | 同步；每次请求最多等 120 秒 | 费用会超过当天上限：返回 None；ModelErrorException：再发，最多 2 次；其他错误：LlmError | [llm.py](../../../../../src/oxs/agent_hypothesis/common/llm.py) |
| IF-HYP-07 | HY2.2.1 | 经济假设：`workflow_hy.py` | 经济假设 | `Team.work` | — | `hypotheses`: list of dict or None | LangGraph | 同步 | 到了费用上限：返回 None；Bedrock 出错：LlmError，2 | [graph.py](../../../../../src/oxs/agent_hypothesis/engines/graph.py) |
| IF-HYP-08 | HY2.2.2 | 经济假设：`graph.py` | 经济假设 | `supervisor.choose` | `llm`: Llm<br>`desk`: Desk<br>`state`: dict | `move`: str<br>`instructions`: str<br>`overruled`: bool<br>`rounds`: int | Python 函数 | 同步 | 到了费用上限：Stopped；Bedrock 出错：LlmError | [supervisor.py](../../../../../src/oxs/agent_hypothesis/agents/supervisor.py) |
| IF-HYP-09 | HY2.2.3 | 经济假设：`graph.py` | 经济假设 | `hypothesis.propose` | `llm`: Llm<br>`desk`: Desk | `hypotheses`: list of dict or None<br>`rounds`: int | Python 函数 | 同步 | — | [hypothesis.py](../../../../../src/oxs/agent_hypothesis/agents/hypothesis.py) |
| IF-HYP-10 | HY2.2.4 | 经济假设：`graph.py` | 经济假设 | `critic.criticise` | `llm`: Llm<br>`desk`: Desk<br>`hypotheses`: list of dict | `critiques`: dict<br>`rounds`: int | Python 函数 | 同步 | 到了费用上限：Stopped；Bedrock 出错：LlmError | [critic.py](../../../../../src/oxs/agent_hypothesis/agents/critic.py) |
| IF-HYP-11 | HY2.2.3 | 经济假设：`graph.py` | 经济假设 | `hypothesis.revise` | `llm`: Llm<br>`desk`: Desk<br>`hypotheses`: list of dict<br>`instructions`: str | `rewritten`: dict<br>`rounds`: int | Python 函数 | 同步 | — | [hypothesis.py](../../../../../src/oxs/agent_hypothesis/agents/hypothesis.py) |
| IF-HYP-12 | HY2.3 | 经济假设：`critic.py`、`hypothesis.py`、`supervisor.py` | 经济假设 | `Desk.use` | `use`: dict<br>`own`: dict or None<br>`agent`: str<br>`round_number`: int | `block`: dict | Python 函数 | 同步 | 参数不对：不抛异常，返回错误文字，让模型重试 | [desk.py](../../../../../src/oxs/agent_hypothesis/common/desk.py) |
| IF-HYP-13 | HY1.3 | 经济假设：`desk.py` | 经济假设 | `Desk.search_news` | `days`: int<br>`keyword`: str or None | `result`: dict | Python 函数；里面读 S3 | 同步 | — | [desk.py](../../../../../src/oxs/agent_hypothesis/common/desk.py) |
| IF-HYP-14 | HY1.3 | 经济假设：`desk.py` | 经济假设 | `Desk.price_history` | `instrument`: str<br>`days`: int | `result`: dict | Python 函数；里面读 S3 | 同步 | 品种不在 config.yaml：ValueError，由 use() 改成错误文字 | [desk.py](../../../../../src/oxs/agent_hypothesis/common/desk.py) |
| IF-HYP-15 | HY5.1、HY5.2 | 经济假设：`__main__.py` | 经济假设 | `review.review` | `hypothesis_id`: str<br>`status`: str<br>`reason`: str or None<br>`reviewer`: str or None<br>`now`: datetime.datetime or None | `record`: dict | Python 函数 | 同步 | 没有这条假设：KeyError；否决时没写原因：ValueError；命令返回 1 | [review.py](../../../../../src/oxs/agent_hypothesis/review.py) |

### 基金

| 编号 | 步骤 | 调用方 | 被调用方 | 接口 | 输入 | 输出 | 协议 | 执行方式 | 出错 | 代码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IF-FUND-01 | FS2.2 | 基金：`__main__.py`、`workflow_fs.py` | 基金 | `fund_files.load_fund` | `fund`: str | `settings`: Fund | Python 函数；里面读 S3 | 同步 | 没有这个基金或设置不对：ValueError，1 | [fund_files.py](../../../../../src/oxs/fund/fund_files.py) |
| IF-FUND-02 | FS2.2 | 基金：`fund_files.py`、`workflow_fs.py` | 基金 | `fund_files.read_investors` | `fund`: str | `investors`: pd.DataFrame | Python 函数；里面读 S3 | 同步 | — | [fund_files.py](../../../../../src/oxs/fund/fund_files.py) |
| IF-FUND-03 | FS2.2 | 基金：`fund_files.py`、`workflow_fs.py` | 基金 | `fund_files.read_flows` | `fund`: str | `flows`: pd.DataFrame | Python 函数；里面读 S3 | 同步 | — | [fund_files.py](../../../../../src/oxs/fund/fund_files.py) |
| IF-FUND-04 | FS1.3、FS4.3、FS5.3 | 基金：`fund_files.py`、`workflow_fs.py` | 基金 | `fund_files.save_file` | `path`: Path<br>`body`: bytes or str<br>`producer`: str | — | Python 函数；里面写 S3 | 同步 | — | [fund_files.py](../../../../../src/oxs/fund/fund_files.py) |
| IF-FUND-05 | FS3.3、FS3.4 | 基金：`workflow_fs.py` | 基金 | `fund_files.save_table` | `fund`: str<br>`name`: str<br>`table`: pd.DataFrame | `changed`: str or None | Python 函数；里面写 S3 | 同步 | — | [fund_files.py](../../../../../src/oxs/fund/fund_files.py) |
| IF-FUND-06 | FS4.3、FS5.3 | 基金：`workflow_fs.py` | 基金 | `fund_files.issue_report` | `fund`: str<br>`path`: Path<br>`body`: bytes<br>`details`: dict<br>`git_sha`: str | `issued`: Path | Python 函数；里面写 S3 | 同步 | — | [fund_files.py](../../../../../src/oxs/fund/fund_files.py) |
| IF-FUND-07 | FS1.2 | 基金：`__main__.py` | 基金 | `workflow_fs.record_flow` | `fund`: str<br>`**flow` | `code`: int | Python 函数 | 同步 | 投资人、类型或金额不对：ValueError，命令返回 1 | [workflow_fs.py](../../../../../src/oxs/fund/workflow_fs.py) |
| IF-FUND-08 | FS2.1 | 基金：`__main__.py` | 基金 | `workflow_fs.run_scorecard` | `fund`: str<br>`asof`: date or None<br>`issue`: bool | `code`: int | Python 函数 | 同步 | 没有入金或没有盈亏：ValueError，命令返回 1 | [workflow_fs.py](../../../../../src/oxs/fund/workflow_fs.py) |
| IF-FUND-09 | FS2.1 | 基金：`__main__.py` | 基金 | `workflow_fs.run_statement` | `fund`: str<br>`investor`: str<br>`asof`: date or None<br>`issue`: bool | `code`: int | Python 函数 | 同步 | 投资人不存在或还没入金：ValueError，命令返回 1 | [workflow_fs.py](../../../../../src/oxs/fund/workflow_fs.py) |

## 外部接口

### EventBridge Scheduler、ECS

| 编号 | 步骤 | 调用方 | 被调用方 | 接口 | 输入 | 输出 | 协议 | 执行方式 | 出错 | 代码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IF-SCH-01 | TK1 | AWS | EventBridge Scheduler、ECS | `RunTask` | task definition、命令 | 新的 ECS task | AWS API（ECS） | 异步，不等任务做完 | 没发成功：10 分钟内最多重试 10 次；task 启动以后不再重试 | [compute_stack.py](../../../../../infra/compute_stack.py) |

### SSM Parameter Store

| 编号 | 步骤 | 调用方 | 被调用方 | 接口 | 输入 | 输出 | 协议 | 执行方式 | 出错 | 代码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IF-SSM-01 | TK2、TK3 | AWS | SSM Parameter Store | `from_ssm_parameter` | 参数名 | 环境变量 | AWS API（Fargate 在 container 启动前调用） | 同步 | 读不到：task 启动失败，发告警邮件 | [compute_stack.py](../../../../../infra/compute_stack.py) |

### IBKR

| 编号 | 步骤 | 调用方 | 被调用方 | 接口 | 输入 | 输出 | 协议 | 执行方式 | 出错 | 代码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IF-IBKR-01 | TK4、RB2.1 | 券商接口的实现 | IBKR | `ib.connect`、`reqCurrentTime`、`reqMarketDataType` | host、port、client id | IB 连接、账户列表、当前时间 | IBKR TWS API（ib_async，TCP） | 同步；连接最多等 15 秒 | 连不上或不是 paper 账户：抛出异常，2 | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-IBKR-02 | RB8.1、PF4.1 | 券商接口的实现 | IBKR | `accountSummary`、`positions`、`qualifyContracts` | 账户、合约 | 净值、资金、持仓、合约信息 | IBKR TWS API（ib_async，TCP） | 同步；我们的代码没有设超时 | — | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-IBKR-03 | RB8.1 | 券商接口的实现 | IBKR | `reqTickersAsync` | 合约 | 最新行情 | IBKR TWS API（ib_async，TCP） | 同步等，最多 15 秒 | 等不到：改用日线 | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-IBKR-04 | PF4.1、PF6 | 券商接口的实现 | IBKR | `reqHistoricalData` | 合约、起止日期 | 日线收盘价 | IBKR TWS API（ib_async，TCP） | 同步；用 ib_async 的默认超时 | 有合约没有收盘价：RuntimeError，2 | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-IBKR-05 | RB10、RB11 | 券商接口的实现 | IBKR | `whatIfOrder` | 订单（只试算，不下单） | 保证金变化 | IBKR TWS API（ib_async，TCP） | 同步；我们的代码没有设超时 | — | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-IBKR-06 | RB14.2 | 券商接口的实现 | IBKR | `placeOrder` | 合约、订单 | 订单状态 | IBKR TWS API（ib_async，TCP） | 同步等状态，最多 5 秒；成交是异步的 | 被拒：RuntimeError；断线：先查 IBKR 收到没有，没有才重发 | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-IBKR-07 | RB7.2、PF2.2 | 券商接口的实现 | IBKR | `cancelOrder` | 本策略没成交的订单 | 无；状态下次再查 | IBKR TWS API（ib_async，TCP） | 异步；发出后等 1 秒 | — | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-IBKR-08 | RB7.1、RB13、PF1.1、PF6 | 券商接口的实现 | IBKR | `openTrades`、`trades`、`fills` | 无 | 订单、成交、手续费 | IBKR TWS API（ib_async，TCP） | 同步；读 ib_async 已经收到的内容 | — | [ibkr.py](../../../../../src/oxs/live/brokers/ibkr.py) |
| IF-IBKR-09 | RB3.3、MD2 | 数据ETL | IBKR | `reqContractDetails`、`qualifyContracts` | 品种、交易所 | 合约代码、到期日、乘数、交易时间 | IBKR TWS API（ib_async，TCP） | 同步；我们的代码没有设超时 | 没有这个品种：ValueError，2 | [extract_ibkr.py](../../../../../src/oxs/etl/extraction/market/ibkr/extract_ibkr.py) |
| IF-IBKR-10 | RB3.3、MD2 | 数据ETL | IBKR | `reqHistoricalData` | 合约、起止日期、K 线长度 | 日线、日内 K 线 | IBKR TWS API（ib_async，TCP） | 同步；最多等 60 秒 | 没有自动重试；已经写好的 bronze 留着 | [extract_ibkr.py](../../../../../src/oxs/etl/extraction/market/ibkr/extract_ibkr.py) |

### S3

| 编号 | 步骤 | 调用方 | 被调用方 | 接口 | 输入 | 输出 | 协议 | 执行方式 | 出错 | 代码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IF-S3-01 | TK5、MD1 | 任务运行与存储 | S3 | `list_objects_v2` | bucket、前缀 | 文件名、ETag | AWS API（boto3） | 同步 | 最多试 5 次，仍失败：StorageError | [storage.py](../../../../../src/oxs/runtime/storage.py) |
| IF-S3-02 | TK5 | 任务运行与存储 | S3 | `get_object` | 文件名 | 内容、ETag | AWS API（boto3） | 同步；批量下载用 16 个线程 | 最多试 5 次，仍失败：StorageError | [storage.py](../../../../../src/oxs/runtime/storage.py) |
| IF-S3-03 | TK5、TK6 | 任务运行与存储 | S3 | `put_object` | 文件名、内容、IfMatch 或 IfNoneMatch | ETag | AWS API（boto3） | 同步 | 最多试 5 次，仍失败：StorageError；ETag 不对：StorageConflict | [storage.py](../../../../../src/oxs/runtime/storage.py) |
| IF-S3-04 | TK6 | 任务运行与存储 | S3 | `delete_object` | 锁文件、IfMatch | 无 | AWS API（boto3） | 同步 | 只删自己的锁 | [storage.py](../../../../../src/oxs/runtime/storage.py) |

### CloudWatch Logs

| 编号 | 步骤 | 调用方 | 被调用方 | 接口 | 输入 | 输出 | 协议 | 执行方式 | 出错 | 代码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IF-CW-01 | TK6 | 任务运行与存储 | CloudWatch Logs | `print_event`、`print_metric` | 一行 JSON | 无；dashboard 和告警从日志里查 | 标准输出，由 awslogs 送到 CloudWatch Logs | 异步 | 不影响任务结果 | [task.py](../../../../../src/oxs/runtime/task.py) |

### Amazon Bedrock

| 编号 | 步骤 | 调用方 | 被调用方 | 接口 | 输入 | 输出 | 协议 | 执行方式 | 出错 | 代码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IF-BED-01 | HY2.1、HY2.4 | 经济假设 | Amazon Bedrock | `client.converse` | prompt、工具定义 | 工具的输入、token 数 | AWS API（Bedrock Converse） | 同步；最多等 120 秒 | boto3 最多试 5 次；ModelErrorException 再发最多 2 次；其他：LlmError | [llm.py](../../../../../src/oxs/agent_hypothesis/common/llm.py) |
| IF-BED-02 | HY2.4 | 经济假设 | Amazon Bedrock | `ChatBedrockConverse` | 对话、工具定义 | 要用的工具和参数、token 数 | AWS API（Bedrock Converse，经 LangChain） | 同步；最多等 120 秒 | ModelErrorException 再发最多 2 次；到了费用上限：Stopped；其他：LlmError | [chat_agent.py](../../../../../src/oxs/agent_hypothesis/common/chat_agent.py) |

### Fed 网站

| 编号 | 步骤 | 调用方 | 被调用方 | 接口 | 输入 | 输出 | 协议 | 执行方式 | 出错 | 代码 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IF-FED-01 | FN1 | 数据ETL | Fed 网站 | `urlopen` | 网址 | RSS、网页 | HTTPS GET | 同步；最多等 30 秒 | RSS 失败：任务停下，2；一篇新闻失败：跳过 | [extract_news.py](../../../../../src/oxs/etl/extraction/news/extract_news.py) |

## 按图查接口

| 图 | 接口编号 |
| --- | --- |
| [API_BT](../../C2_Container/9_Workflows/2_Local/BT_Backtest/API_BT.svg) | IF-ETL-04、IF-EXE-02、IF-LOAD-01、IF-STR-01、IF-STR-02 |
| [API_DS](../../C2_Container/9_Workflows/3_AWS/DS_DailySim/API_DS.svg) | IF-ETL-04、IF-LOAD-01、IF-RUN-05、IF-SIM-01、IF-STR-01、IF-STR-02 |
| [API_FN](../../C2_Container/9_Workflows/3_AWS/FN_FedNews/API_FN.svg) | IF-ETL-02、IF-ETL-19、IF-ETL-20、IF-ETL-21 |
| [API_FS](../../C2_Container/9_Workflows/2_Local/FS_FundReport/API_FS.svg) | IF-ETL-04、IF-FUND-01、IF-FUND-02、IF-FUND-03、IF-FUND-04、IF-FUND-05、IF-FUND-06、IF-RUN-01 |
| [API_HY](../../C2_Container/9_Workflows/3_AWS/HY_Hypothesis/API_HY.svg) | IF-BED-01、IF-HYP-01、IF-HYP-02、IF-HYP-04、IF-HYP-15、IF-RUN-05 |
| [API_HY_1_summaries](../../C2_Container/9_Workflows/3_AWS/HY_Hypothesis/API_HY_1_summaries.svg) | IF-BED-01、IF-HYP-02、IF-HYP-03、IF-HYP-04、IF-HYP-05、IF-HYP-06、IF-RUN-04、IF-RUN-05 |
| [API_HY_2_agents](../../C2_Container/9_Workflows/3_AWS/HY_Hypothesis/API_HY_2_agents.svg) | IF-BED-02、IF-HYP-07、IF-HYP-08、IF-HYP-09、IF-HYP-10、IF-HYP-11、IF-HYP-12、IF-HYP-13、IF-HYP-14、IF-RUN-05 |
| [API_LC](../../C2_Container/9_Workflows/1_Manual/LC_Lifecycle/API_LC.svg) | IF-LIVE-02、IF-LIVE-03、IF-LIVE-04 |
| [API_MD](../../C2_Container/9_Workflows/3_AWS/MD_DataUpdate/API_MD.svg) | IF-BRK-02、IF-ETL-01、IF-ETL-06、IF-ETL-08、IF-ETL-10、IF-RUN-05 |
| [API_MD_1_download](../../C2_Container/9_Workflows/3_AWS/MD_DataUpdate/API_MD_1_download.svg) | IF-ETL-05、IF-ETL-06、IF-ETL-07、IF-ETL-08、IF-ETL-09、IF-ETL-10、IF-ETL-11、IF-ETL-12、IF-IBKR-09、IF-IBKR-10、IF-RUN-05 |
| [API_MD_2_gold](../../C2_Container/9_Workflows/3_AWS/MD_DataUpdate/API_MD_2_gold.svg) | IF-ETL-13、IF-ETL-14、IF-ETL-15、IF-ETL-16、IF-ETL-17、IF-ETL-18、IF-RUN-05、IF-RUN-07、IF-RUN-08、IF-RUN-09 |
| [API_PF](../../C2_Container/9_Workflows/3_AWS/PF_Performance/API_PF.svg) | IF-BRK-06、IF-BRK-10、IF-BRK-11、IF-BRK-13、IF-BRK-14、IF-BRK-16、IF-LIVE-02、IF-RISK-04、IF-RISK-08、IF-RISK-12、IF-RISK-15、IF-RUN-05 |
| [API_PF_1_snapshot](../../C2_Container/9_Workflows/3_AWS/PF_Performance/API_PF_1_snapshot.svg) | IF-BRK-01、IF-BRK-03、IF-BRK-06、IF-BRK-10、IF-BRK-13、IF-BRK-14、IF-BRK-16、IF-IBKR-01、IF-IBKR-04、IF-IBKR-07、IF-LIVE-05、IF-RISK-04 |
| [API_PF_2_pnl_report](../../C2_Container/9_Workflows/3_AWS/PF_Performance/API_PF_2_pnl_report.svg) | IF-BRK-04、IF-BRK-06、IF-BRK-10、IF-BRK-11、IF-BRK-12、IF-BRK-14、IF-IBKR-04、IF-LIVE-07、IF-RISK-08、IF-RISK-09、IF-RISK-10、IF-RISK-11、IF-RISK-12、IF-RISK-13、IF-RISK-14、IF-RISK-15、IF-RUN-02、IF-RUN-03、IF-RUN-05 |
| [API_RB](../../C2_Container/9_Workflows/3_AWS/RB_Rebalance/API_RB.svg) | IF-BRK-01、IF-BRK-03、IF-BRK-05、IF-BRK-06、IF-BRK-08、IF-BRK-15、IF-EXE-01、IF-EXE-02、IF-EXE-03、IF-EXE-06、IF-LIVE-01、IF-RISK-01、IF-RISK-02、IF-RISK-03、IF-RISK-04、IF-RISK-05、IF-RISK-07、IF-RUN-05、IF-STR-01、IF-STR-02 |
| [API_RB_0_full](../../C2_Container/9_Workflows/3_AWS/RB_Rebalance/API_RB_0_full.svg) | IF-BRK-01、IF-BRK-02、IF-BRK-03、IF-BRK-05、IF-BRK-06、IF-BRK-07、IF-BRK-08、IF-BRK-09、IF-BRK-10、IF-BRK-13、IF-BRK-15、IF-BRK-16、IF-ETL-03、IF-ETL-04、IF-EXE-01、IF-EXE-02、IF-EXE-03、IF-EXE-04、IF-EXE-05、IF-EXE-06、IF-IBKR-01、IF-IBKR-05、IF-IBKR-06、IF-IBKR-07、IF-IBKR-10、IF-LIVE-01、IF-LIVE-05、IF-LIVE-06、IF-LOAD-01、IF-RISK-01、IF-RISK-02、IF-RISK-03、IF-RISK-04、IF-RISK-05、IF-RISK-06、IF-RISK-07、IF-RISK-09、IF-RUN-02、IF-RUN-03、IF-RUN-05、IF-STR-01、IF-STR-02 |
| [API_RB_1_clock](../../C2_Container/9_Workflows/3_AWS/RB_Rebalance/API_RB_1_clock.svg) | IF-BRK-01、IF-BRK-03、IF-EXE-01、IF-EXE-02、IF-IBKR-01、IF-LOAD-01 |
| [API_RB_2_market_data](../../C2_Container/9_Workflows/3_AWS/RB_Rebalance/API_RB_2_market_data.svg) | IF-BRK-02、IF-ETL-03、IF-ETL-04、IF-IBKR-10、IF-STR-01 |
| [API_RB_3_weights](../../C2_Container/9_Workflows/3_AWS/RB_Rebalance/API_RB_3_weights.svg) | IF-RISK-01、IF-STR-02 |
| [API_RB_4_checks](../../C2_Container/9_Workflows/3_AWS/RB_Rebalance/API_RB_4_checks.svg) | IF-BRK-05、IF-BRK-06、IF-BRK-07、IF-BRK-08、IF-BRK-10、IF-BRK-13、IF-BRK-16、IF-IBKR-07、IF-LIVE-05、IF-RISK-02、IF-RISK-03、IF-RISK-04、IF-RISK-05、IF-RISK-06、IF-RISK-09 |
| [API_RB_5_orders](../../C2_Container/9_Workflows/3_AWS/RB_Rebalance/API_RB_5_orders.svg) | IF-BRK-09、IF-BRK-10、IF-BRK-15、IF-EXE-03、IF-EXE-04、IF-EXE-05、IF-EXE-06、IF-IBKR-05、IF-IBKR-06、IF-LIVE-06、IF-RISK-07 |
| [API_RB_6_result](../../C2_Container/9_Workflows/3_AWS/RB_Rebalance/API_RB_6_result.svg) | IF-RUN-02、IF-RUN-03、IF-RUN-05 |
| [API_TK](../../C2_Container/9_Workflows/3_AWS/API_TK.svg) | IF-RUN-02、IF-RUN-03、IF-RUN-05、IF-RUN-06、IF-RUN-08、IF-RUN-09、IF-S3-01、IF-S3-02、IF-S3-03 |
| [API-live](../../C3_Component/live/API-live.svg) | IF-BRK-01、IF-BRK-02、IF-BRK-03、IF-BRK-04、IF-BRK-05、IF-BRK-06、IF-BRK-07、IF-BRK-08、IF-BRK-09、IF-BRK-10、IF-BRK-11、IF-BRK-12、IF-BRK-13、IF-BRK-14、IF-BRK-17、IF-BRK-18、IF-BRK-19、IF-EXE-01、IF-EXE-02、IF-EXE-03、IF-EXE-04、IF-EXE-05、IF-EXE-06、IF-EXE-08、IF-EXE-09、IF-EXE-10、IF-EXE-11、IF-EXE-12、IF-EXE-13、IF-EXE-14、IF-EXE-15、IF-LIVE-01、IF-LIVE-02、IF-LIVE-03、IF-LIVE-04、IF-LIVE-05、IF-LIVE-06、IF-LIVE-07、IF-LIVE-08、IF-LIVE-09、IF-LIVE-10、IF-LIVE-11、IF-LIVE-12、IF-LOAD-01、IF-RISK-01、IF-RISK-02、IF-RISK-03、IF-RISK-04、IF-RISK-05、IF-RISK-06、IF-RISK-07、IF-RISK-08、IF-RISK-09、IF-RISK-10、IF-RISK-11、IF-RISK-12、IF-RISK-13、IF-RISK-14、IF-RISK-15、IF-RUN-01、IF-RUN-02、IF-RUN-03、IF-RUN-05、IF-RUN-06、IF-STR-01、IF-STR-02、IF-STR-03 |
| [API-risk-pre-trade](../../C3_Component/risk-pre-trade/API-risk-pre-trade.svg) | IF-BRK-10、IF-BRK-16、IF-RISK-02、IF-RISK-03、IF-RISK-04、IF-RISK-05、IF-RISK-06、IF-RISK-07 |
| [API-risk-post-trade](../../C3_Component/risk-post-trade/API-risk-post-trade.svg) | IF-RISK-01、IF-RISK-08、IF-RISK-09、IF-RISK-10、IF-RISK-11、IF-RISK-12、IF-RISK-13、IF-RISK-14、IF-RISK-15 |
| [API-execution](../../C3_Component/execution/API-execution.svg) | IF-BRK-10、IF-BRK-15、IF-EXE-01、IF-EXE-02、IF-EXE-03、IF-EXE-04、IF-EXE-05、IF-EXE-06、IF-EXE-07、IF-EXE-08、IF-EXE-09、IF-EXE-10、IF-EXE-11、IF-EXE-12、IF-EXE-13、IF-EXE-14、IF-EXE-15 |
| [API-simulation](../../C3_Component/simulation/API-simulation.svg) | IF-ETL-17、IF-EXE-02、IF-LOAD-01、IF-RUN-02、IF-RUN-05、IF-SIM-01、IF-SIM-02、IF-SIM-03、IF-STR-01、IF-STR-02、IF-STR-03 |
| [API-etl](../../C3_Component/etl/API-etl.svg) | IF-BRK-02、IF-BRK-17、IF-ETL-03、IF-ETL-04、IF-ETL-05、IF-ETL-12、IF-ETL-13、IF-ETL-14、IF-ETL-15、IF-ETL-16、IF-ETL-17、IF-ETL-18、IF-ETL-21、IF-ETL-22、IF-ETL-23、IF-RUN-02、IF-RUN-05、IF-RUN-06、IF-RUN-07、IF-RUN-08、IF-RUN-09 |
| [API-strategy](../../C3_Component/strategy/API-strategy.svg) | IF-BRK-02、IF-BRK-17、IF-ETL-03、IF-ETL-04、IF-ETL-22、IF-STR-01、IF-STR-02、IF-STR-03 |
| [API-agent_hypothesis](../../C3_Component/agent_hypothesis/API-agent_hypothesis.svg) | IF-ETL-04、IF-HYP-01、IF-HYP-04、IF-HYP-05、IF-HYP-06、IF-HYP-07、IF-HYP-08、IF-HYP-09、IF-HYP-10、IF-HYP-11、IF-HYP-12、IF-HYP-15、IF-RUN-02、IF-RUN-04、IF-RUN-05、IF-RUN-06 |
| [API-fund](../../C3_Component/fund/API-fund.svg) | IF-ETL-04、IF-FUND-01、IF-FUND-02、IF-FUND-03、IF-FUND-04、IF-FUND-05、IF-FUND-06、IF-FUND-07、IF-FUND-08、IF-FUND-09、IF-LIVE-08、IF-LOAD-01、IF-RISK-09、IF-RUN-01、IF-SIM-03 |
| [API-runtime](../../C3_Component/runtime/API-runtime.svg) | IF-RUN-01、IF-RUN-02、IF-RUN-03、IF-RUN-04、IF-RUN-05、IF-RUN-06、IF-RUN-07、IF-RUN-08、IF-RUN-09 |
| [API-strategy-loader](../../C3_Component/strategy-loader/API-strategy-loader.svg) | IF-ETL-23、IF-EXE-07、IF-LOAD-01 |
| [API-broker-interface](../../C3_Component/broker-interface/API-broker-interface.svg) | IF-BRK-03、IF-BRK-04、IF-BRK-05、IF-BRK-06、IF-BRK-07、IF-BRK-08、IF-BRK-09、IF-BRK-10、IF-BRK-11、IF-BRK-12、IF-BRK-13、IF-BRK-14、IF-BRK-15、IF-BRK-16、IF-BRK-18、IF-BRK-19 |
