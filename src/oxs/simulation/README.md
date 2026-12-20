# oxs.simulation：仿真交易

用历史数据模拟策略的表现，不需要账户。它和 [oxs.live](../live/README.md) 用同一份策略代码，但互不调用。

## C3 组件

![C3 仿真交易](../../../docs/C4_Architecture/simulation/C3-simulation.svg)

## C4 代码

![C4 仿真交易](../../../docs/C4_Architecture/simulation/C4-simulation.svg)

## 运行

回测由 Quant Developer 手动运行，策略上线前必须看过回测报告：

```bash
python -m oxs.simulation backtest strategy_example
```

从 config.yaml 的 `backtest_start`（没有就取最近 `lookback_sessions` 个交易日）回测到最近一个已收盘的交易日。只读公有 gold，不连 IBKR、不下载；gold 没覆盖这段时间会打印 `WARNING`，先更新数据再重跑。

结果写到策略的 `records/`：

| 文件 | 内容 |
| --- | --- |
| `最后交易日-backtest_IS-起止_OOS-起止.pdf`（没有 split 时是 `_FULL-起止`） | 回测报告。换一种样本划分重跑会另存一份 |
| `backtest-returns.csv` | 策略、基准的日收益和换手，每次覆盖。paper 账户的 `performance` 用它和实盘对比 |

## 规则

### 成交时间

用连续合约的日线。信号日 t 的权重在 t+1（= 实盘的执行日）按 config.yaml 的 `paper.order_type` 成交：

```
收盘 t                    t+1                                         收盘 t+2
  │ 用到 t 为止的数据        │ market：开盘价成交                          │
  │ 算出信号日 t 的权重       │ moc：收盘价成交                             │
  │                         │ limit：最低价 ≤ 限价（买）或最高价 ≥ 限价（卖）  │
  │                         │        才成交，按限价；没成交保持原仓位          │
```

- **成交当天的收益**：旧权重 × (成交价 / t 收盘价 − 1) + 新权重 × (t+1 收盘价 / 成交价 − 1)。没交易或没成交的品种按持有权重 × 收盘到收盘的收益。
- **限价**：取策略 `limit_prices` 在信号日 t 那一行。
- **调仓日**：和实盘用同一个调仓日历，其余日子沿用上次的权重。
- **统计起点**：第一次成交的那天。

### 和实盘的差别

- **数据**：实盘在 t+1 的某个调仓时间点下单，能看到 t+1 到当时为止的日线；回测不模拟日内时间点，也不用 t+1 当天的数据算权重。
- **成本**：回测不计交易成本。
- **权重漂移**：回测在调仓日之间不考虑权重随价格漂移。

### 样本划分

| 段 | 范围 | 用途 |
| --- | --- | --- |
| IS | `backtest_start` 到 `split.is_end` | 选 params |
| Embargo | `is_end` 之后的 `embargo_sessions` 个交易日 | 不参与评价，隔开 IS 和 OOS |
| OOS | Embargo 之后到信号日 | 只做报告，不能拿来改 params |

### 相同的文件

`loader.py` 和 [oxs.live](../live/README.md) 里的同名文件内容相同；`performance_metrics.py`、`report_table.py` 和 [oxs.risk.post_trade](../risk/post_trade/README.md) 里的同名文件内容相同。改一份就要改另一份，`tests/unit_test/test_copies.py` 会检查。

## 计划中

- **每日仿真**（Daily Sim）：每个交易日自动运行，只记当天的仿真盈亏和持仓，用来和实盘做收益归因。设计见 [2026_12_08.md](../../../docs/src_next_update/2026_12_08.md) 第 5 节。
- **和实盘一致的风控**：按上限调整权重、按回撤降低仓位做好后，回测改成按日循环，调用 [oxs.risk](../risk/README.md) 的同一套函数。
- **共用指标**：改用 [oxs.research.eval](../research/eval/README.md) 的指标。
