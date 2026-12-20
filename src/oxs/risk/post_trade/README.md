# oxs.risk.post_trade：成交后风控

收盘后核对成交，计算策略的实盘盈亏，写表现评估报告 PDF。

## C3 组件

![C3 Post-trade 风控](../../../../docs/C4_Architecture/risk-post-trade/C3-risk-post-trade.svg)

## C4 代码

![C4 Post-trade 风控](../../../../docs/C4_Architecture/risk-post-trade/C4-risk-post-trade.svg)

## 运行

共享库，自己不运行。由 [oxs.live](../../live/README.md) 的 `performance` 在收盘后调用。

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
- **相同的文件**：`performance_metrics.py`、`report_table.py` 和 [oxs.simulation](../../simulation/README.md) 里的同名文件内容相同，要一起改，`tests/unit_test/test_copies.py` 会检查。

## 计划中

- **按回撤降低仓位**（`drawdown.py` 的 `risk_drawdown_scale`）：回撤达到 `threshold` 时全部权重乘以 `scale`，回到 `resume` 以下才恢复，只在调仓日生效。
- **收益差拆分**：把同一天实盘和仿真的收益差拆成各个原因，要等每日仿真做好。
