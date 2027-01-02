# container 之间的公开函数

本文由 `make api-diagrams` 从代码生成，不手改。它列出每个 container 被别的 container 用到的函数和类：改其中一个的参数或返回值前，先看“谁在用”。通过对象调用的券商接口和策略包接口在最后两节。本文不列只在自己 container 里用的函数，见 [C4](../../C4_Code/)。

调用都在同一个进程里，是同步的：被调用的函数返回后，调用方才继续。“出错”一列是 docstring 写明会抛出的异常，空着表示没有写明。签名、说明和异常名摘自代码，是英文。

## 实盘交易 `src/oxs/live`

| 文件 | 函数或类 | 做什么 | 出错 | 谁在用 |
| --- | --- | --- | --- | --- |
| `live.brokers.ibkr` | `connect(s) → ib_async.IB` | Connect to TWS / IB Gateway, reusing this process's open socket with the same host, port … | `RuntimeError` | 数据ETL、策略包 |
| `live.brokers.ibkr` | `settings(account, command='rebalance') → dict` | Connection settings of one IBKR paper account, from the environment or .env: | `RuntimeError`、`KeyError` | 数据ETL、策略包 |
| `live.deployments` | `bind_deployment(strategy, deployment_id=None, deployments=None) → Strategy` | The strategy with its deployment's account, mode and capital in paper (and in config["pap… | `ValueError` | infra（CDK） |
| `live.deployments` | `load_registry(path=None) → list of Deployment` | Read and check the deployment registry. | `ValueError` | infra（CDK）、基金 |

## Pre-trade 风控 `src/oxs/risk/pre_trade`

| 文件 | 函数或类 | 做什么 | 出错 | 谁在用 |
| --- | --- | --- | --- | --- |
| `risk.pre_trade.account_status` | `risk_account(account, capital) → list of str` | Check the account is active, not blocked, and holds the strategy's capital. |  | 实盘交易 |
| `risk.pre_trade.data_freshness` | `risk_input_data(data, signal_session, exec_session=None) → list of str` | Check the data is not empty and its last row is the signal session (the session before th… |  | 实盘交易 |
| `risk.pre_trade.order_approval` | `risk_approve_orders(orders, order_type, prices, turnover, impact, capital, limits, earlier=()) → (CheckedOrders or None, list of str)` | Check the planned orders and their margin, and approve them if these checks and every ear… |  | 实盘交易 |
| `risk.pre_trade.previous_round` | `risk_previous_round(broker, strategy, before, since, cancel, calendar=CALENDAR, timezone=NY.key) → dict` | Get the latest status of the strategy's orders from rounds before this one (RB7.1), earli… |  | 实盘交易 |
| `risk.pre_trade.previous_round` | `risk_previous_round_check(result) → list of str` | Check the previous round: no earlier order still open after the cancel. |  | 实盘交易 |
| `risk.pre_trade.weight_limits` | `risk_weights(weights, limits) → list of str` | Check the signal session's target weights against the config.yaml paper.limits. |  | 实盘交易 |

## Post-trade 风控 `src/oxs/risk/post_trade`

| 文件 | 函数或类 | 做什么 | 出错 | 谁在用 |
| --- | --- | --- | --- | --- |
| `risk.post_trade.attribution` | `risk_attribution(orders, closes, pnl, sim_pnl, sim_positions, snapshots, products, capital, parts=None, rolling_sessions=None, threshold=None, calendar=CALENDAR, timezone=NY.key) → (pd.DataFrame, list of str)` | Split live_return - sim_return of each session both have. |  | 实盘交易 |
| `risk.post_trade.drawdown` | `risk_live_drawdown(returns, rounds, threshold, scale, resume) → (float, float)` | Drawdown after the last session and the factor on the next round's weights. | `ValueError` | 实盘交易 |
| `risk.post_trade.fills` | `risk_fill_summary(ex) → dict` | Order counts, fill rate and notional-weighted slippage. |  | 实盘交易 |
| `risk.post_trade.fills` | `risk_fills(orders, closes, name, fills=None) → pd.DataFrame` | One row per order: what was asked, what was filled, the fill price against the session cl… |  | 实盘交易 |
| `risk.post_trade.live_report` | `write_live_report(path, strategy, info, cmp, ex, attribution=None, positions=None, pnl=None, equity=None) → Path` | Write the live performance PDF. |  | 实盘交易 |
| `risk.post_trade.strategy_pnl` | `risk_pnl_gaps(orders, fills, closes, positions) → list of str` | Reasons the strategy P&L may be wrong, one line each. |  | 实盘交易 |
| `risk.post_trade.strategy_pnl` | `risk_strategy_pnl(orders, fills, closes, sessions) → pd.DataFrame` | Daily P&L of a strategy that starts with no position: |  | 实盘交易 |
| `risk.post_trade.strategy_pnl` | `risk_strategy_positions(orders, fills, closes, equity) → pd.DataFrame` | The strategy's open positions after its last fill, valued at the last close, with the ave… |  | 实盘交易 |
| `risk.post_trade.strategy_pnl` | `risk_strategy_returns(pnl, capital) → pd.Series` | Daily return of the strategy: the session's P&L over the equity before it, capital plus a… | `ValueError` | 基金、实盘交易 |

## 订单生成与提交 `src/oxs/execution`

| 文件 | 函数或类 | 做什么 | 出错 | 谁在用 |
| --- | --- | --- | --- | --- |
| `execution.cost_estimate` | `execution_estimate_costs(orders, prices, min_ticks, commission_per_contract, slippage_ticks) → pd.DataFrame` | Estimated cost of each order: | `ValueError` | 实盘交易 |
| `execution.futures_contracts` | `execution_contract_info(instruments, instrument_ids) → dict of str to dict` | _info of each dated contract found in the gold instrument table. |  | 实盘交易 |
| `execution.futures_contracts` | `execution_trade_contracts(members, instruments, exec_session, calendar, roll_days=ROLL_DAYS) → (dict of str to dict, list of str)` | The dated contract each member trades on the execution session: the nearest one with more… |  | 实盘交易 |
| `execution.order_plan` | `execution_limit_prices(orders, limit_prices, min_ticks) → (list of OrderIntent, list of str)` | Put the limit price on each order, on the contract's tick grid: a buy rounds down and a s… |  | 实盘交易 |
| `execution.order_plan` | `execution_plan_orders(targets, contracts, positions, held, prices, capital, min_order_notional, strategy, round_key) → (list of OrderIntent, list of str)` | Whole-contract orders that move the positions to the target weights. |  | 实盘交易 |
| `execution.order_plan` | `execution_turnover(orders, prices, capital) → float` | One-way turnover: half the traded notional, as a fraction of capital. |  | 实盘交易 |
| `execution.order_submit` | `execution_submit(broker, checked, prefix, since, retries=0, retry_seconds=0.0) → list of dict` | Send orders that passed the pre-trade checks, skipping any already sent and any on a cont… | `TypeError` | 实盘交易 |
| `execution.order_submit` | `execution_submit_gate(paper, clock) → list of str` | Reasons orders cannot be sent now: strategy disabled, market closed, or, for market-on-cl… |  | 实盘交易 |
| `execution.rebalance_schedule` | `execution_pick_slot(slots, now, window_minutes=WINDOW_MINUTES, scheduled=True) → tuple or None` | The rebalance slot of a run starting at `now`. |  | 实盘交易 |
| `execution.rebalance_schedule` | `execution_rebalance_label(rebalance, tz) → str` | One line describing a rebalance block, for reports and the terminal. |  | 实盘交易 |
| `execution.rebalance_schedule` | `execution_rebalance_times(rebalance) → list of datetime.time` | The times of day of a config.yaml rebalance block, ascending. | `ValueError` | infra（CDK）、策略加载 |
| `execution.rebalance_schedule` | `execution_schedule(rebalance, calendar, tz) → list of dict` | EventBridge Scheduler cron expressions that start one --submit run per rebalance time. |  | infra（CDK）、实盘交易 |
| `execution.rebalance_schedule` | `execution_session_slots(rebalance, session, open_, close, tz) → list of tuple` | The moment of each rebalance time in one session: the time on the session date, or on the… |  | 实盘交易 |
| `execution.rebalance_sessions` | `execution_rebalance_sessions(sessions, rule) → set of date` | Signal sessions on which the strategy rebalances. |  | 仿真交易、实盘交易 |
| `execution.tradable_assets` | `execution_remove_invalid_assets(weights, assets, allow_shorts) → (dict of str to float, list of str)` | Drop NaN, dust, members whose trade contract cannot be traded, and disallowed shorts from… |  | 实盘交易 |

## 仿真交易 `src/oxs/simulation`

| 文件 | 函数或类 | 做什么 | 出错 | 谁在用 |
| --- | --- | --- | --- | --- |
| `simulation.sample_split` | `split_segments(bt, split) → pd.Series` | Label each backtest session IS, Embargo or OOS by config.yaml split. |  | 基金 |

## 数据ETL `src/oxs/etl`

| 文件 | 函数或类 | 做什么 | 出错 | 谁在用 |
| --- | --- | --- | --- | --- |
| `etl.feature` | `feature_settings(config) → dict or None` | Check config.yaml features. | `ValueError` | 策略加载 |
| `etl.feature` | `read_features(settings, bars, as_of) → (pd.DataFrame, list of dict, list of str)` | Saved features of the same instruments and sessions as `bars`. | `ValueError` | 策略包 |
| `etl.gold` | `read_daily_bars(instrument_ids, start, end, as_of=None) → (pd.DataFrame, list of dict)` | DailyBar rows of some instruments between two dates, as known at `as_of`. |  | 基金、策略包、经济假设 |
| `etl.gold` | `read_instruments() → (pd.DataFrame, list of dict)` | The gold instrument table. |  | 基金、实盘交易、经济假设 |
| `etl.gold` | `read_table(table, partitions=None) → (pd.DataFrame, list of Path)` | All rows of a gold table, or of some year or day partitions of it. |  | 仿真交易 |
| `etl.paths` | `bronze_path(provider, dataset, download_date, filters, suffix='.csv') → Path` | Raw data file of one download, at providers/{provider}/bronze/{dataset}/{download_date}_{… |  | 经济假设 |
| `etl.paths` | `hypothesis_path(trading_day, run_id) → Path` | Economic hypotheses one run proposed from one trading day's news: research/hypothesis/dat… |  | 经济假设 |
| `etl.paths` | `hypothesis_review_path(hypothesis_id, reviewed_at) → Path` | One review of one economic hypothesis: research/hypothesis_review/{hypothesis_id}/{review… |  | 经济假设 |
| `etl.paths` | `news_index_path(download_date) → Path` | News index of the articles downloaded on one date (Chicago time): research/news/date={YYY… |  | 经济假设 |
| `etl.paths` | `news_summary_path(download_date) → Path` | News summaries of the articles downloaded on one date (Chicago time): research/news/date=… |  | 经济假设 |
| `etl.transform.market.ibkr.calendars` | `roll_by(row, cal) → date` | The date a dated contract must be rolled by: the first notice day for a product in FIRST_… |  | 订单生成与提交 |
| `etl.transform.market.ibkr.instruments` | `contfut_id(symbol, exchange) → str` | instrument_id of one product's continuous future. |  | 订单生成与提交 |
| `etl.transform.market.ibkr.instruments` | `contfut_product(instrument_id) → tuple of str` | Symbol and exchange of a continuous future id. | `ValueError` | 策略包、订单生成与提交 |
| `etl.transform.market.ibkr.instruments` | `universe_calendar(members) → str` | The one exchange calendar every universe member trades on: its sessions, trading hours an… | `ValueError` | 策略加载 |
| `etl.workflow.workflow_md` | `update(ib, products, start=DEFAULT_START, datasets=ALL_DATASETS, rebuild=False, catch_up=False, intraday=None) → dict` | Steps MD1–MD6 for some products. |  | 策略包 |

## 经济假设 `src/oxs/agent_hypothesis`

| 文件 | 函数或类 | 做什么 | 出错 | 谁在用 |
| --- | --- | --- | --- | --- |
| `agent_hypothesis.common.llm` | `load_config(path=CONFIG_PATH) → dict` | The oxs_hypothesis configuration, with the daily cost limit worked out. | `ValueError` | infra（CDK） |

## 任务运行与存储 `src/oxs/runtime`

| 文件 | 函数或类 | 做什么 | 出错 | 谁在用 |
| --- | --- | --- | --- | --- |
| `runtime.storage` | `class LockHeld` | Someone else holds the lock; `holder` is its content, None if unreadable. |  | 数据ETL |
| `runtime.storage` | `class StorageError` | An S3 request failed. |  | 实盘交易 |
| `runtime.storage` | `acquire_lock(path, owner, ttl) → bytes` | Create a lock file if there is none, or replace one past its expiry time. | `LockHeld`、`StorageError` | 数据ETL |
| `runtime.storage` | `code_version() → str` | Git commit of the running code: OXS_GIT_SHA (set in the image), otherwise the repository'… | `StorageError` | 仿真交易、基金、数据ETL |
| `runtime.storage` | `fetch(files)` | Download the bronze files this process has not downloaded yet. | `FileNotFoundError` | 数据ETL |
| `runtime.storage` | `file_etags(folder, pattern) → dict of Path to str` | ETag (quoted MD5 of the content) of each file of a folder that matches a glob pattern, wi… | `StorageError` | 数据ETL |
| `runtime.storage` | `list_files(folder, pattern) → list of Path` | Files of a folder in the backend that match a glob pattern, sorted. |  | 数据ETL、经济假设 |
| `runtime.storage` | `read(path) → (bytes or None, str or None)` | Content of a file from the backend. |  | 实盘交易、数据ETL、经济假设 |
| `runtime.storage` | `read_many(files) → list of tuple` | Content of several files from the backend, as read gives each; with S3 the requests run i… | `StorageError` | 数据ETL、经济假设 |
| `runtime.storage` | `release_lock(path, body) → bool` | Remove a lock file if it is still the one acquired. | `StorageError` | 数据ETL |
| `runtime.storage` | `s3_store() → S3Store or None` | The S3 store in use. |  | 基金、数据ETL、经济假设 |
| `runtime.storage` | `save(path, body, producer)` | Write a file and, with the S3 backend, upload it at once. | `StorageError` | 仿真交易、实盘交易、数据ETL、经济假设 |
| `runtime.storage` | `storage_key(path) → str` | S3 key of a file: its path relative to data/, or to the repository root for strategy/. | `ValueError` | 数据ETL |
| `runtime.storage` | `write_local(path, body)` | Write a local file through a .part file, so it is never half written. |  | 基金 |
| `runtime.task` | `account_folder(account) → Path` | Folder of one account's lock and fence (oxs.live.deployments). |  | 实盘交易 |
| `runtime.task` | `print_event(kind, fields)` | Print one event of a run as a JSON log line for the Logs Insights widgets. |  | 仿真交易、实盘交易、数据ETL、经济假设 |
| `runtime.task` | `print_metric(strategy, name, value, deployment=None, account=None)` | Print one strategy metric as a JSON log line. | `KeyError` | 实盘交易 |
| `runtime.task` | `print_provider_metric(provider, name, value)` | Print one data provider metric as a JSON log line. | `KeyError` | 数据ETL |
| `runtime.task` | `print_research_metric(research, name, value)` | Print one research metric as a JSON log line. | `ValueError` | 经济假设 |
| `runtime.task` | `record_llm_call(call)` | Keep one LLM call of the running research task for its audit log (llm_calls). |  | 经济假设 |
| `runtime.task` | `run_read_only(run, strategy, folders=None) → int` | Run a command on the saved records without a lock and without uploading, so it works whil… |  | 基金、实盘交易 |
| `runtime.task` | `run_task(run, command, strategy=None, provider=None, deployment=None, research=None) → int` | Run a command between steps TK5 and TK6; give one of `deployment`, `strategy`, `provider`… |  | 仿真交易、实盘交易、数据ETL、经济假设 |
| `runtime.timing` | `timed(step)` | Time the code inside the `with` block as one step of the run, also when it raises. |  | 仿真交易、实盘交易、数据ETL、经济假设 |

## 策略加载 `src/oxs/strategy_loader`

| 文件 | 函数或类 | 做什么 | 出错 | 谁在用 |
| --- | --- | --- | --- | --- |
| `strategy_loader.loader` | `load_strategy(name) → Strategy` | Load strategy/<name>, check its config and import its code. | `FileNotFoundError`、`ValueError`、`TypeError` | infra（CDK）、仿真交易、基金、实盘交易 |

## 券商接口定义 `src/oxs/broker_interface`

| 文件 | 函数或类 | 做什么 | 出错 | 谁在用 |
| --- | --- | --- | --- | --- |
| `broker_interface.base` | `class AccountState` | Summary of the account. |  | 实盘交易 |
| `broker_interface.base` | `class AssetInfo` | What the broker allows for one contract. |  | 实盘交易 |
| `broker_interface.base` | `class Broker` | What oxs.live's workflow_rb.py and workflow_pf.py need from a broker. |  | 实盘交易 |
| `broker_interface.base` | `class CheckedOrders` | Planned orders that passed every pre-trade check, the only thing oxs.execution sends. |  | Pre-trade 风控、订单生成与提交 |
| `broker_interface.base` | `class MarginImpact` | Initial margin of the account before and after the planned orders, from the broker's what… |  | 实盘交易 |
| `broker_interface.base` | `class MarketClock` | Market clock at one moment. |  | 实盘交易 |
| `broker_interface.base` | `class OrderIntent` | One planned order of whole futures contracts. |  | 实盘交易、订单生成与提交 |
| `broker_interface.base` | `class OrderRecord` | One order sent to the broker, any status. |  | 实盘交易 |
| `broker_interface.base` | `calendar_clock(now, calendar=CALENDAR) → MarketClock` | Market clock from an exchange calendar, for brokers without a clock API. |  | 实盘交易 |
| `broker_interface.base` | `calendar_sessions(start, end, calendar=CALENDAR) → list of date` | Trading sessions of an exchange calendar between two dates, for brokers without a calenda… |  | 实盘交易 |
| `broker_interface.base` | `is_strategy_order(client_order_id, strategy) → bool` | True if the client_order_id is one of this strategy's rebalance orders: {strategy}- follo… |  | Pre-trade 风控、实盘交易 |
| `broker_interface.base` | `order_id_parts(client_order_id) → (str or None, str or None)` | Execution session and reason written in a client_order_id. |  | Post-trade 风控、实盘交易 |
| `broker_interface.base` | `order_round(client_order_id) → str or None` | The rebalance round an order belongs to: execution session and slot. |  | Post-trade 风控、Pre-trade 风控 |
| `broker_interface.base` | `round_sort_key(round_key, calendar=CALENDAR, timezone=NY.key) → tuple` | Sort key that puts rounds in time order. |  | Post-trade 风控、Pre-trade 风控 |
| `broker_interface.base` | `session_closed(now, calendar=CALENDAR) → bool` | True if the New York date of `now` is a session and its close has passed. |  | 实盘交易 |
| `broker_interface.base` | `session_hours(session, calendar=CALENDAR)` | Open and close of one session of an exchange calendar. |  | 实盘交易 |

## 没有被别的 container 导入的

策略包、策略研究、基金。策略研究和基金从命令行启动；策略包由策略加载在运行时导入，接口见最后一节。

## 券商接口 Broker

实盘交易、Pre-trade 风控、订单生成与提交通过 `broker` 对象调用，实现是 `src/oxs/live/brokers/ibkr.py` 的 `IBKRBroker`。

| 文件 | 函数 | 做什么 |
| --- | --- | --- |
| `base.py` | `clock() → MarketClock` | Market clock now. |
| `base.py` | `sessions(start, end) → list[date]` | Trading sessions from start to end, inclusive, ascending. |
| `base.py` | `account() → AccountState` | Current account summary. |
| `base.py` | `positions() → dict[str, int]` | Contracts held per instrument_id (conId), negative for shorts. |
| `base.py` | `assets(instrument_ids) → dict[str, AssetInfo]` | Trading permissions of each contract; all False if unknown. |
| `base.py` | `latest_prices(instrument_ids) → dict[str, float]` | Latest price per contract; contracts without a price are left out. |
| `base.py` | `margin(intents, order_type) → MarginImpact` | Initial margin before and after the orders, from what-if orders; nothing is sent. |
| `base.py` | `orders_with_prefix(prefix, since) → list[OrderRecord]` | Orders whose client_order_id starts with prefix, sent after since, oldest first. |
| `base.py` | `fills_with_prefix(prefix) → list[dict]` | Fill ledger rows of the orders whose client_order_id starts with prefix, oldest first. |
| `base.py` | `equity_history(start)` | Closing account equity per session since start, as a pd.Series. |
| `base.py` | `record_positions(taken_at, session, slot, positions, multipliers, prices) → list[str]` | Add one position snapshot to the records; returns the contracts left out for lack of a pr… |
| `base.py` | `daily_closes(instrument_ids, start, end)` | Daily closing price per session and contract, as a pd.DataFrame. |
| `base.py` | `submit(intent, order_type) → str` | Send one order of the given ORDER_TYPES type; returns its OrderRecord-style status. |
| `base.py` | `cancel_orders(client_order_ids) → list[str]` | Cancel the open orders with these client_order_ids; returns the ones a cancel was sent fo… |
| `base.py` | `cancel_all() → list[str]` | Cancel every open order in the account. |
| `base.py` | `close_all_positions(prefix=None) → None` | Cancel open orders and close every position in the account. |
| `base.py` | `close() → None` | Release the connection, if any. |

## 策略包接口

实盘交易和仿真交易通过策略加载返回的 `Strategy` 对象调用；`limit_prices` 只有 `paper.order_type: limit` 的策略要写。

| 文件 | 函数 | 做什么 |
| --- | --- | --- |
| `data.py` | `fetch(config, start, end) → pd.DataFrame` | Daily bars of the universe between two sessions, one column per (field, member). |
| `weights.py` | `compute(data, params) → pd.DataFrame` | Target weights of every session. |
| `weights.py` | `limit_prices(data, params) → pd.DataFrame` | Limit price of every session. |
