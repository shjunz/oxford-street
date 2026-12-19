# oxs.risk：风控（C3 + C4）

风控回答两个问题：下单前，**这次调仓允许长什么样？** 下单后，**订单成交得怎么样？** 下单前的每个函数读 config.yaml `paper.limits` 里的上限，返回一个失败原因列表。只要有一条失败，runner 就**整次不下单**，失败原因写进运行记录 JSON 的 `failures`。所以坏数据、代码 bug 或者不正常的账户都不会变成真实订单。

按订单是否已经提交分成两块：

| 子包 | 什么时候跑 | 检查什么 | C2 箭头 |
| --- | --- | --- | --- |
| [pre_trade/](pre_trade/) | 算出权重之后、**提交订单之前**（rebalance 第 4、5 步） | 上一轮订单核对（撤单、写账本，performance 也调用）；数据、调仓权重、账户；订单执行算出整数手的期货订单后，再查订单数、金额、换手和保证金 | ⑯ 核对上一轮（performance 里是 ㉕），⑱ 权重 → Pre-trade 风控，⑲ → 订单执行，⑳ 期货订单回来检查，㉑ → 订单执行 |
| [post_trade/](post_trade/) | **performance 实盘表现评估请求**（现在收盘后单独运行） | 上一轮每笔订单的成交、成交价 vs 收盘价；写表现评估报告 PDF。计划：按实盘回撤降仓 | ㉖.4 实盘交易 → Post-trade 风控（上线以来的成交、手续费、收盘价），㉗ 表现评估报告 PDF → 运行记录 |

它是共享库，自己不运行。pre_trade 全部是纯函数；post_trade 的 `fills.py`、`strategy_pnl.py` 是纯函数，`live_report.py` 写 PDF（要 matplotlib）。检查函数都可以直接 `from oxs.risk import ...`。现在由 [oxs.live](../live/README.md) 调用；等 adjust 和回撤降仓做好后，[oxs.simulation](../simulation/README.md) 也要调用同一套函数，回测才和实盘一致。设计和决定见 [architecture_new.md §5.15](../../../architecture_new.md)。

## C3 组件

![C3 Pre-trade 风控](../../../docs/C4_Architecture/risk-pre-trade/C3-risk-pre-trade.svg)

C4 代码（`make diagrams` 从 .py 文件自动生成：每个文件的公开函数和类，虚线箭头 = import）：

![C4-risk-pre-trade](../../../docs/C4_Architecture/risk-pre-trade/C4-risk-pre-trade.svg)

![C3 Post-trade 风控](../../../docs/C4_Architecture/risk-post-trade/C3-risk-post-trade.svg)

C4 代码（`make diagrams` 从 .py 文件自动生成：每个文件的公开函数和类，虚线箭头 = import）：

![C4-risk-post-trade](../../../docs/C4_Architecture/risk-post-trade/C4-risk-post-trade.svg)

灰色虚线框是计划中的文件，还没写。

## C4 函数

按 runner 的调用顺序：

| 顺序 | 文件 | 函数 | 输入 | 读取的 config | 不通过时 |
| --- | --- | --- | --- | --- | --- |
| ① 第 4 步，算出权重后 | [pre_trade/data_freshness.py](pre_trade/data_freshness.py) | `risk_input_data(data, signal_session, exec_session)` | data.fetch 的输出、信号日、执行日 | — | 数据为空，或最后一行既不是信号日也不是执行日（日内调仓时执行日当天到目前为止的日线也算）→ 停 |
| ② 第 4 步 | [pre_trade/weight_limits.py](pre_trade/weight_limits.py) | `risk_weights(weights, limits)` | 信号日的目标权重 | `max_gross`、`max_net`、`max_weight`、`allow_shorts` | 有 inf；Σ\|w\| > max_gross；\|Σw\| > max_net；单个品种 \|w\| > max_weight；不允许做空却有负权重 → 停 |
| ③ 第 4 步，读账户后 | [pre_trade/account_status.py](pre_trade/account_status.py) | `risk_account(account, capital)` | 券商账户状态（`AccountState`） | `paper.capital` | 账户不是 active、被冻结，或 capital > 账户净值 → 停 |
| ④ 第 5 步，订单执行算出订单后 | [pre_trade/order_limits.py](pre_trade/order_limits.py) | `risk_orders(orders, prices, turnover, limits)` | 计划订单、到期月合约的最新价、换手率 | `max_orders`、`max_order_notional`、`max_turnover` | 订单数超限、单笔金额（手数 × 价格 × 合约乘数）超限、单边换手超限 → 停 |
| ⑤ 第 5 步，订单检查后 | [pre_trade/margin_limits.py](pre_trade/margin_limits.py) | `risk_margin(impact, capital, limits)` | 券商 `margin()` 的结果：现有初始保证金、每笔订单 IBKR what-if 的保证金变化之和、含贷款净值 | `max_margin`、`paper.capital` | 有订单被 what-if 拒绝（如 CME 期货不接受 `moc`）；现有加新增保证金 > max_margin × capital；或 > 账户含贷款净值 → 停 |

performance 实盘表现评估请求（现在是收盘后单独运行的 `performance` 命令）：

| 文件 | 函数 | 做什么 |
| --- | --- | --- |
| [post_trade/fills.py](post_trade/fills.py) | `risk_fills(orders, closes, name)` | 每笔订单一行：下单手数、成交手数、成交价、当天收盘价、滑点（正数 = 比收盘价差） |
| [post_trade/fills.py](post_trade/fills.py) | `risk_fill_summary(ex)` | 订单数、全部成交 / 没全部成交的笔数、按手数的成交率、按金额加权的滑点 |
| [post_trade/strategy_pnl.py](post_trade/strategy_pnl.py) | `risk_strategy_pnl(orders, fills, closes, sessions)` | 策略每日盈亏（美元）：持仓盈亏 + 成交盈亏 − 手续费；不用账户净值 |
| [post_trade/strategy_pnl.py](post_trade/strategy_pnl.py) | `risk_pnl_gaps(orders, fills, closes, positions)` | 盈亏可能不准的原因：缺手续费、缺收盘价、由成交推出的持仓和账户不一致 |
| [post_trade/live_report.py](post_trade/live_report.py) | `write_live_report(path, strategy, info, cmp, ex)` | 表现评估报告 PDF：第 1 页实盘收益，第 2 页成交；paper 账户有已保存的回测时，另有实盘 vs 回测和跟踪误差 |

## 计划中（§5.15 第 4 步）

| 文件 | 函数 | 做什么 |
| --- | --- | --- |
| pre_trade/weight_limits.py | `risk_adjust_weights` | 策略开启后，`max_weight` 超限就把单票裁到上限（多出的留作现金），`max_gross` 超限就按比例缩小全部权重，不再整次拦下。其他上限仍然一律拦下 |
| post_trade/drawdown.py | `risk_drawdown_scale` | 回撤 ≥ `threshold` 时全部权重乘以 `scale`，回撤回到 `resume` 以下才恢复；只在调仓日生效 |

新增的 config 字段见 architecture_new.md §5.15.6。
