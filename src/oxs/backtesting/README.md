# oxs.backtesting：回测（C3 + C4）

对策略 `weights.py` 算出的目标权重做日度回测，并按 config.yaml `split` 分 IS / Embargo / OOS 统计指标。它是每次 rebalance 的第一道门槛（[oxs.live](../live/README.md) 第 4 步）：回测算不出来或回测报告写不出来，这次运行就停下，不做风控、不下单。performance 命令也用它算表现评估报告里的同期回测。

## C3 组件

![C3 Backtesting](../../../docs/C4_Architecture/backtesting/C3-backtesting.svg)

C4 代码（`make diagrams` 从 .py 文件自动生成：每个文件的公开函数和类，虚线箭头 = import）：

![C4-backtesting](../../../docs/C4_Architecture/backtesting/C4-backtesting.svg)

| 文件 | 函数 | 做什么 |
| --- | --- | --- |
| [backtest_engine.py](backtest_engine.py) | `backtest(bars, weights, rule, order_type, limit_prices)` | 策略和等权基准的日收益，以及单边换手；按订单类型算成交 |
| [performance_metrics.py](performance_metrics.py) | `metrics(r)`、`BARS_PER_YEAR` | 年化收益、年化波动、Sharpe、最大回撤 |
| [sample_split.py](sample_split.py) | `split_segments(bt, split)` | 每个交易日标为 IS、Embargo 或 OOS |
| [backtest_report.py](backtest_report.py) | `write_backtest_report(path, strategy, bt)` | 回测报告 PDF：回测曲线、回撤、按 IS / OOS 分段的指标；rebalance 第 4 步写进 records/。另有 `pdf_table`、`A4`，表现评估报告也用 |

## C4 时间模型

用连续合约 `CONTFUT` 的日线（data.fetch 返回的开盘价、最高价、最低价、收盘价）。信号日 t 的权重在 t+1（= 实盘的执行日）按 config.yaml `paper.order_type` 成交：

```
收盘 t                    t+1                                         收盘 t+2
  │ 用到 t 为止的数据        │ market：开盘价成交                          │
  │ 算出信号日 t 的权重       │ moc：收盘价成交                             │
  │                         │ limit：最低价 ≤ 限价（买）或最高价 ≥ 限价（卖）  │
  │                         │        才成交，按限价；没成交保持原仓位          │
```

- t+1 当天，成交的品种收益 = 旧权重 × (成交价 / t 收盘价 − 1) + 新权重 × (t+1 收盘价 / 成交价 − 1)；没交易或没成交的品种按持有权重 × 收盘到收盘的收益。
- 限价来自策略 `weights.limit_prices` 在信号日 t 那一行。
- 实盘在 t+1 的某个调仓时间点（`rebalance.times`）下单，还能看到 t+1 到当时为止的日线；回测只用日线，不模拟日内时间点，也不用 t+1 当天的数据算权重。
- 权重只在 config.yaml `rebalance.days` 规定的调仓日更新（用 [oxs.execution](../execution/README.md) 的 `execution_rebalance_sessions`），其余日子沿用上次的权重。
- 不计交易成本；调仓日之间不考虑权重随价格漂移。
- 从第一次成交的那天起统计。

样本划分：

| 段 | 范围 | 用途 |
| --- | --- | --- |
| IS | `backtest_start` 到 `split.is_end` | 选 params |
| Embargo | `is_end` 之后的 `embargo_sessions` 个交易日 | 不参与评价，隔开 IS 和 OOS |
| OOS | Embargo 之后到信号日 | 只做报告，不能拿来改 params |

## 计划中

- 回撤降仓和权重 adjust 实现后（architecture_new.md §5.15 第 4 步），回测要按日循环，并调用 [oxs.risk](../risk/README.md) 的同一套函数，否则回测和实盘对不上。
- 指标改用 [oxs.research.eval](../research/eval/README.md) 的共享实现。
