# oxs.risk.pre_trade：下单前风控

下单前检查数据、权重、账户和订单，决定这次调仓能不能下单。

## C3 Component

![C3 Pre-trade 风控](../../../../docs/C4_System_architecture/risk-pre-trade/C3-risk-pre-trade.svg)

## C4 Code

![C4 Pre-trade 风控](../../../../docs/C4_System_architecture/risk-pre-trade/C4-risk-pre-trade.svg)

## 运行

共享库，自己不运行。[oxs.live](../../live/README.md) 的 `rebalance` 调用全部检查，`performance` 只调用上一轮订单核对。

## 规则

每个检查返回失败原因列表。只要有一条失败，**整次不下单**，原因写进运行记录 JSON 的 `failures`。

以下情况会停，上限都来自 config.yaml 的 `paper` 块：

| 检查 | 停的条件 | 配置项 |
| --- | --- | --- |
| 数据 | 数据为空，或最后一行不是信号日或执行日 | — |
| 权重 | 有无穷大的值 | — |
| 权重 | 权重绝对值之和超限 | `limits.max_gross` |
| 权重 | 权重之和的绝对值超限 | `limits.max_net` |
| 权重 | 单个品种的权重绝对值超限 | `limits.max_weight` |
| 权重 | 不允许做空却有负权重 | `limits.allow_shorts` |
| 上一轮订单 | 撤单后仍有挂单 | — |
| 账户 | 账户不正常、被冻结，或策略资金大于账户净值 | `capital` |
| 订单 | 订单数超限 | `limits.max_orders` |
| 订单 | 合约没有价格，算不出名义金额 | — |
| 订单 | 单笔名义金额超限 | `limits.max_order_notional` |
| 订单 | 单边换手超限 | `limits.max_turnover` |
| 保证金 | 有订单被 IBKR what-if 拒绝 | — |
| 保证金 | 下单后的初始保证金 > 上限 × 策略资金 | `limits.max_margin`、`capital` |
| 保证金 | 下单后的初始保证金 > 账户含贷款净值 | — |

- **日内调仓**：执行日当天到目前为止的日线也算新数据。
- **上一轮订单**：按实际时间先后找上一轮。CME 交易日从前一天 17:00 开始，所以同一执行日里 18:00 的时间点排在 09:00 前面。干跑只报告挂单，不撤单，也不算失败。未成交比例只写进记录，不会拦下调仓。

## 计划中

- **按上限调整权重**（`weight_limits.py` 的 `risk_adjust_weights`）：策略开启后，`max_weight` 超限就把该品种裁到上限，多出的留作现金；`max_gross` 超限就按比例缩小全部权重。其他上限仍然整次拦下。
