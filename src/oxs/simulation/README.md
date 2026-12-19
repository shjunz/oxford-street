# oxs.simulation：仿真交易（C3 + C4）

和 [oxs.live](../live/README.md) 对标：同一个策略，live 在账户里真的下单，这里只用历史数据模拟，不需要账户。包含两部分：

| 部分 | 做什么 | 状态 |
| --- | --- | --- |
| backtest | 手动运行，跑全部历史，写回测报告；上线前必须看过 | 已有 |
| Daily Sim | 每个交易日自动运行，只记当天的仿真盈亏、仿真持仓，用来和实盘做收益归因 | 只有设计，代码还没写，见 [2026_12_08.md](../../../docs/src_next_update/2026_12_08.md) 第 5 节 |

## backtest

对策略 `weights.py` 算出的目标权重做日度回测，并按 config.yaml `split` 分 IS / Embargo / OOS 统计指标。它是独立的命令，由 Quant Developer 手动运行，随时可跑；[oxs.live](../live/README.md) 不调用它。

```
python -m oxs.simulation backtest strategy_example
```

从 config.yaml `backtest_start`（没有就取最近 `lookback_sessions` 个交易日）回测到最近一个已收盘的交易日。只读公有 gold，不连 IBKR、不下载；gold 没覆盖这段时间会打印 WARNING，先运行数据更新再重跑。写到 `records/`：

| 文件 | 内容 |
| --- | --- |
| `最后交易日-backtest_IS-起止_OOS-起止.pdf`（没有 split 时是 `_FULL-起止`） | 回测报告，人看过后决定策略能否上线。换一种样本划分重跑会另存一份 |
| `backtest-returns.csv` | 策略、基准的日收益和换手，每次覆盖。paper 账户的 `python -m oxs.live performance` 用它和实盘对比 |

## C3 组件

![C3-simulation](../../../docs/C4_Architecture/simulation/C3-simulation.svg)

C4 代码（`make diagrams` 从 .py 文件自动生成：每个文件的公开函数和类，虚线箭头 = import）：

![C4-simulation](../../../docs/C4_Architecture/simulation/C4-simulation.svg)

| 文件 | 函数 | 做什么 |
| --- | --- | --- |
| [\_\_main\_\_.py](__main__.py)、[backtest_run.py](backtest_run.py) | `run_backtest(name)` | 命令行入口；一次回测：读 gold → 算权重 → 回测 → 写报告和日收益 |
| [simulation_engine.py](simulation_engine.py) | `simulate(bars, weights, rule, order_type, limit_prices)` | 策略和等权基准的日收益，以及单边换手；按订单类型算成交。backtest 和 Daily Sim 共用 |
| [sample_split.py](sample_split.py) | `split_segments(bt, split)` | 每个交易日标为 IS、Embargo 或 OOS |
| [simulation_report.py](simulation_report.py) | `write_backtest_report(path, strategy, bt)` | 回测报告 PDF：回测曲线、回撤、按 IS / OOS 分段的指标 |

[loader.py](loader.py) 和 [oxs/live/loader.py](../live/loader.py) 内容相同；[performance_metrics.py](performance_metrics.py)、[report_table.py](report_table.py) 和 [oxs/risk/post_trade/](../risk/post_trade/) 里的同名文件内容相同。改一份就要改另一份，`tests/unit_test/test_copies.py` 会检查。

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
