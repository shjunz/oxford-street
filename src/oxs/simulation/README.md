# oxs.simulation：仿真交易

用历史数据模拟策略的表现，不需要账户。它和 [oxs.live](../live/README.md) 用同一份策略代码，但互不调用。

## C3 Component

![C3 仿真交易](../../../docs/C4_System_architecture/simulation/C3-simulation.svg)

## C4 Code

![C4 仿真交易](../../../docs/C4_System_architecture/simulation/C4-simulation.svg)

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

每日仿真给已经上线的策略用，每个交易日数据更新之后运行一次，和回测一样只读公有 gold：

```bash
python -m oxs.simulation daily-sim strategy_example
python -m oxs.simulation daily-sim strategy_example --session 2026-12-14   # 补跑漏掉的一天
```

每次只往 `records/` 的 `sim-pnl.csv`、`sim-positions.csv` 追加一个交易日。这天已有就不改，所以以后改代码、修正 gold 都不影响历史。还没上线时什么都不写，返回 0；gold 没有这一天时返回 1，先更新数据再跑。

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
- **成本**：config.yaml 的 `costs` 填了才扣，每次成交扣手续费和滑点（限价单没有滑点）；不填就是不计成本。连续合约内部的换月不扣，实盘换月要付。
- **回撤降仓**：实盘按 `drawdown` 降仓时，回测和每日仿真不跟着降。
- **权重漂移**：回测在调仓日之间不考虑权重随价格漂移。

### 每日仿真

- **起点**：第一次真正下单（`submitted` / `partial`）的执行日。之前没有持仓，当天按前一个交易日的权重建仓，不管那天是不是调仓日，和实盘第一次建仓一样；之后按调仓日历调仓。
- **盈亏**：`position_pnl` 是隔夜持仓的收盘到收盘盈亏，`trade_pnl` 是当天成交从成交价到收盘价的盈亏，已扣滑点；两项之和减手续费等于引擎的当日收益 × `paper.capital`。
- **持仓**：连续合约的手数，不取整；没有持仓的品种写 `qty` = 0。
- **成本**：按 config.yaml 的 `costs`，当时用的假设和滑点金额（`slippage`）也写进 `sim-pnl.csv`；没填都写 0。
- **代码版本**：补跑用的是补跑时的代码和 gold，不是当天的；`git_sha`、`data_as_of`、`run_at` 记着是哪一次。

### 样本划分

| 段 | 范围 | 用途 |
| --- | --- | --- |
| IS | `backtest_start` 到 `split.is_end` | 选 params |
| Embargo | `is_end` 之后的 `embargo_sessions` 个交易日 | 不参与评价，隔开 IS 和 OOS |
| OOS | Embargo 之后到信号日 | 只做报告，不能拿来改 params |

### 相同的文件

`loader.py` 和 [oxs.live](../live/README.md) 里的同名文件内容相同；`performance_metrics.py`、`report_table.py` 和 [oxs.risk.post_trade](../risk/post_trade/README.md) 里的同名文件内容相同。改一份就要改另一份，`tests/unit_test/test_copies.py` 会检查。

## 计划中

- **每日仿真自动运行**：触发方式和 ECS task definition还没定，现在手动运行。
- **和实盘一致的风控**：按上限调整权重、按回撤降低仓位做好后，回测改成按日循环，调用 [oxs.risk](../risk/README.md) 的同一套函数。
- **共用指标**：改用 [oxs.research.eval](../research/eval/README.md) 的指标。
