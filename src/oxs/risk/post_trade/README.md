# oxs.risk.post_trade：成交后风控

收盘后核对成交，计算策略的实盘盈亏，写表现评估报告 PDF。

## C3 Component

![C3 Post-trade 风控](../../../../docs/C4_System_architecture/risk-post-trade/C3-risk-post-trade.svg)

## C4 Code

![C4 Post-trade 风控](../../../../docs/C4_System_architecture/risk-post-trade/C4-risk-post-trade.svg)

## 运行

共享库，自己不运行。由 [oxs.live](../../live/README.md) 的 `performance` 在收盘后调用；只有 `drawdown.py` 由 `rebalance` 在风控检查之前调用。

## 规则

- **策略盈亏**：只用本策略的成交算，不用账户净值，因为账户净值还会随汇率、出入金和同账户的其他策略变化。单位是美元，从第一次成交的当天算起。

  ```
  每日盈亏 = 昨日持仓手数 × (今日收盘价 − 昨日收盘价) × 合约乘数
           + 当日成交手数 × (今日收盘价 − 成交价) × 合约乘数
           − 手续费
  每日收益 = 每日盈亏 ÷ paper.capital
  ```

- **盈亏可能不准**：缺手续费、缺收盘价，或由成交推出的持仓和账户不一致（例如运行过 `flatten`、在 TWS 手动交易过）时，终端和 PDF 里写 `WARNING`。
- **滑点**：成交价和当天收盘价比，正数 = 比收盘价差。汇总时按金额加权，成交率按手数算。
- **收益归因**：同一天的实盘收益减仿真收益，拆成下面几项，单位是占 `paper.capital` 的比例，正数 = 让实盘更好。只有仿真过的交易日才有。

  | 列 | 算法 |
  | --- | --- |
  | `fill_price` | −成交手数 × (成交价 − 下单前价格) × 乘数 + 仿真假设的滑点；下单前价格取 `ibkr-positions.csv` |
  | `commission` | −(实盘手续费 − 仿真手续费) |
  | `unfilled` | −没成交的手数 × 价格变动 × 乘数，算到下一个调仓时间点为止；晚间时间点（如 18:00）排在同一执行日的白天时间点前面 |
  | `rounding` | (实盘想要的手数 − 仿真手数) × 连续合约的隔夜涨跌 × 乘数；想要的手数 = 持仓 + 没成交的。回撤降仓的差额也在这里，因为仿真不跟着降仓 |
  | `roll_basis` | 隔夜持仓手数 × (到期月合约涨跌 − 连续合约涨跌) × 乘数 |
  | `residual` | 剩下的，主要是成交当天实盘和仿真的成交时刻不同 |

  缺价格、缺前一天的仿真时不猜，留在 `residual` 里并写 `WARNING`。config.yaml 的 `attribution` 决定拆哪几项（`parts`，没选的归入 `residual`，那一列留空）、`rolling_diff` 加总几个交易日（`rolling_sessions`）和 `within_threshold` 的阈值（`threshold`，超出时打印 `WARNING`）；不填就是五项都拆，后两列留空。
- **回撤降仓**（`risk_live_drawdown`）：config.yaml 的 `drawdown` 填了才启用。`rebalance` 读 `strategy-pnl.csv`，净值 = 1 + 到信号日为止的每日收益之和（每次调仓都用同样的 `capital`，所以相加不连乘），回撤从最高点算，上线时的本金也算最高点。回撤达到 `threshold` 时全部目标权重乘以 `scale`，小于 `resume` 才恢复，只在真正下过单的调仓时改变。之后才做风控检查和下单。`strategy-pnl.csv` 没更新到信号日就不下单，先运行 `performance`。
- **相同的文件**：`performance_metrics.py`、`report_table.py` 和 [oxs.simulation](../../simulation/README.md) 里的同名文件内容相同，要一起改，`tests/unit_test/test_copies.py` 会检查。
