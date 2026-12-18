# oxs.execution：执行（C3 + C4）

执行回答一个问题：**通过风控的目标权重，怎么变成期货订单并且提交？** 它从不改目标权重，只决定下哪个合约、下几手、什么时候下。改权重是 [oxs.risk](../risk/README.md) 的事。

**执行方法**：订单类型由 config.yaml 的 `paper.order_type` 决定，券商适配器（[brokers/](../live/brokers/__init__.py)）的 `submit` 按它下单：

- `market`（默认）：市价单，提交后立即成交。成交价是提交时的价格，不是回测假设的收盘价。
- `moc`：收盘市价单。CME 期货不接受（IBKR 错误 387），下单前的 what-if 检查会整次停下。
- `limit`：限价单，限价由策略 `weights.py` 的 `limit_prices` 给（按连续合约算），按同一比例换到实际下单的合约，再按合约的 `min_tick` 取整（买单向下、卖单向上）；没成交的单在下一个调仓时间点开始时撤掉。

**调仓时间**：config.yaml 的 `rebalance` 块。`days`（D / W / M）选哪些交易日，`times`（或 `every_minutes` + `start` / `end`）选当天几点，可以一天多次。每个时间点是一次调仓（slot），订单号带 `{执行日}T{HHMM}`。EventBridge Scheduler 每个时间点触发一次 `rebalance --submit`；`python -m oxs.live schedule {策略}` 打印 cron 表达式。

**合约**：品种池写的是连续合约 `CONTFUT:{代码}:{交易所}`，下单用这个品种的到期月合约：离换月日还有超过 `paper.roll_days`（默认 5）个交易日的最近一个合约。换月日是最后交易日；实物交割的品种（`FIRST_NOTICE_PRODUCTS`，如 COMEX 的 MGC）用第一通知日，即合约月份前一个月的最后一个交易日，因为 IBKR 会在第一通知日前强制平仓。换月时旧合约平仓（reason `roll`），新合约开仓。

它是共享库，自己不运行；只有 `order_submit.py` 接触券商（runner 把券商对象传进来）。由 [oxs.live](../live/README.md) 调用，`rebalance_sessions.py` 也被 [oxs.backtesting](../backtesting/README.md) 用来保证回测按同一个调仓日历。设计和决定见 [architecture_new.md §5.15](../../../architecture_new.md)。

## C3 组件

![C3 oxs.execution](../../../docs/C4_Architecture/execution/C3-execution.svg)

C4 代码（`make diagrams` 从 .py 文件自动生成：每个文件的公开函数和类，虚线箭头 = import）：

![C4-execution](../../../docs/C4_Architecture/execution/C4-execution.svg)

灰色虚线框是计划中的文件，还没写。

## C4 函数

| 顺序 | 文件 | 函数 | 做什么 |
| --- | --- | --- | --- |
| ① 第 1 步 | [rebalance_schedule.py](rebalance_schedule.py) | `execution_session_slots`、`execution_pick_slot` | 执行日的每个调仓时间点；定时运行只认时间点之后 `window_minutes` 分钟内启动的，干跑和 `--force` 取最近一个已经过去的时间点 |
| ② 第 2 步 | [rebalance_sessions.py](rebalance_sessions.py) | `execution_rebalance_sessions(sessions, rule)` | `rebalance.days`，作用在执行日的前一个交易日：D 每个交易日；W 每周最后一个交易日；M 每月最后一个交易日（遇到节假日自动往前挪） |
| ③ 第 4 步 | [futures_contracts.py](futures_contracts.py) | `execution_trade_contracts`、`execution_contract_info` | 每个品种这次下单的到期月合约（换月规则）；持仓合约的乘数、`min_tick`、所属品种，都从公有 gold 的 instrument 表取 |
| ④ 第 5 步 | [tradable_assets.py](tradable_assets.py) | `execution_remove_invalid_assets(weights, assets, allow_shorts)` | 去掉 NaN 和极小权重（< 1e-6）；合约不能交易的品种目标设为 0；不允许做空时空头目标设为 0。每去掉一个都写进 `notes` |
| ⑤ 第 5 步 | [order_plan.py](order_plan.py) | `execution_plan_orders(...)` | 见下面的规则 |
| ⑥ 第 5 步 | [order_plan.py](order_plan.py) | `execution_limit_prices(orders, limit_prices, min_ticks)` | 只在 `limit` 时调用：限价按 `min_tick` 取整写进每笔订单；缺限价的写进 failures，整次停下 |
| ⑦ 第 5 步 | [order_plan.py](order_plan.py) | `execution_turnover(orders, prices, capital)` | 单边换手 = 成交名义金额（手数 × 价格 × 乘数）÷ capital ÷ 2，交给 pre-trade 的 `risk_orders` 检查 |
| — | [rebalance_schedule.py](rebalance_schedule.py) | `execution_schedule` | 每个调仓时间点的 EventBridge Scheduler cron 表达式（`schedule` 命令） |
| ⑧ 第 7 步 | [order_submit.py](order_submit.py) | `execution_submit_gate(paper, clock)` | 不能提交的原因：`paper.enabled` 是 false、市场没开；订单类型是 `moc` 时还有离收盘不到 `moc_cutoff_minutes` |
| ⑨ 第 7 步 | [order_submit.py](order_submit.py) | `execution_submit(broker, orders, prefix, since, order_type, retries, retry_seconds)` | 按 `paper.order_type` 逐笔提交；这个调仓时间点已经发过的（同一个 `client_order_id`）跳过，一笔被拒不影响其他；连接断开、超时最多重试 `paper.submit_retries` 次，重试前先查券商有没有收到 |

`execution_plan_orders` 的规则（详见 architecture_new.md §5.4）：

```mermaid
flowchart TD
    A["目标手数 = 权重 × capital ÷（最新价 × 合约乘数），四舍五入成整数手<br/>同品种的旧合约目标为 0"] --> B{"目标 = 现有？"}
    B -- 是 --> X["不下单"]
    B -- 否 --> C{"多空方向翻转？"}
    C -- 是 --> D["拆成两笔：先平仓（close），再开仓（open）"]
    C -- 否 --> E["一笔：换月的旧合约记 roll，其他目标为 0 记 close，<br/>原来没有持仓记 open，否则记 adjust"]
    D & E --> F{"金额 < min_order_notional 且不是平仓？"}
    F -- 是 --> G["跳过，写进 notes"]
    F -- 否 --> H["生成 OrderIntent<br/>client_order_id = 策略-执行日T时间点-合约代码-原因"]
    H --> K["先卖后买；保证金由 pre-trade 的 risk_margin 用 IBKR what-if 检查"]
```

## 计划中（§5.15 第 2、3、5 步）

| 文件 | 函数 | 做什么 |
| --- | --- | --- |
| cost_estimate.py | `execution_estimate_costs` | 下单前按成本模型估算每笔订单的成本，和实际滑点一起写进记录 |
