# oxs.execution：订单生成与提交

把通过风控的目标权重变成期货订单并提交。它不改目标权重，只决定下哪个合约、下几手、什么时候下。

## C3 Component

![C3 订单生成与提交](../../../docs/C4_System_architecture/execution/C3-execution.svg)

## C4 Code

![C4 订单生成与提交](../../../docs/C4_System_architecture/execution/C4-execution.svg)

## 运行

共享库，自己不运行。由 [oxs.live](../live/README.md) 调用；[oxs.simulation](../simulation/README.md) 也用其中的调仓日历，保证回测和实盘在同一天调仓。

## 规则

### 调仓时间

由 config.yaml 的 `rebalance` 块决定：

- **哪些天**：`days` 作用在执行日的前一个交易日。D 是每个交易日，W 是每周最后一个交易日，M 是每月最后一个交易日，遇到节假日自动往前挪。
- **当天几点**：`times`，或 `every_minutes` + `start` / `end`，一天可以多次。每个时间点是一次调仓（slot）。
- **启动窗口**：定时运行只认时间点之后 `window_minutes` 分钟内启动的；干跑和 `--force` 取最近一个已经过去的时间点。

### 合约和换月

- **下单的合约**：品种池写连续合约，下单用离换月日还有超过 `paper.roll_days`（默认 5）个交易日的最近一个到期月合约。
- **换月日**：最后交易日。实物交割的品种（`FIRST_NOTICE_PRODUCTS`：COMEX 和 NYMEX 的金属、CBOT 的国债和谷物）用第一通知日，即合约月份前一个月的最后一个交易日，因为 IBKR 会在第一通知日前强制平仓。
- **不能交易的品种**：实物交割、但第一通知日规则还没写的品种（`NO_ROLL_RULE_PRODUCTS`，如活牛 LE、咖啡 KC），放进品种池就整次停下。
- **换月**：旧合约平仓，新合约开仓。只在调仓日检查，所以 `paper.roll_days` 不能小于两次调仓之间的交易日数（D 1 / W 5 / M 23），否则加载策略时报错。

### 从权重到订单

先去掉空值和绝对值小于 1e-6 的权重；不能交易的合约，以及不允许做空时的空头，目标设为 0。每去掉一个都写进 `notes`。然后逐个合约算订单：

```mermaid
flowchart TD
    A["目标手数 = 权重 × capital ÷（最新价 × 合约乘数），四舍五入成整数手<br/>同品种的旧合约目标为 0"] --> B{"目标 = 现有？"}
    B -- 是 --> X["不下单"]
    B -- 否 --> C{"多空方向翻转？"}
    C -- 是 --> D["拆成两笔：先平仓（close），再开仓（open）"]
    C -- 否 --> E["一笔：换月的旧合约记 roll，其他目标为 0 记 close，<br/>原来没有持仓记 open，否则记 adjust"]
    D & E --> F{"金额 < min_order_notional 且不是平仓？"}
    F -- 是 --> G["跳过，写进 notes"]
    F -- 否 --> H["生成订单，先卖后买<br/>client_order_id = 策略-执行日T时间点-合约代码-原因"]
```

单边换手 = 成交名义金额（手数 × 价格 × 乘数）÷ `paper.capital` ÷ 2。

### 订单类型

由 config.yaml 的 `paper.order_type` 决定：

- **`market`**（默认）：市价单，成交价是提交时的价格。
- **`moc`**：收盘市价单。CME 期货不接受（IBKR 错误 387），下单前的 what-if 检查会整次停下。
- **`limit`**：限价单。限价由策略 `weights.py` 的 `limit_prices` 按连续合约给出，按同一比例换到实际下单的合约，再按 `min_tick` 取整（买单向下、卖单向上）。缺限价就整次停下；没成交的单在下一个调仓时间点开始时撤掉。

### 提交

- **不能提交的情况**：`paper.enabled` 是 false，或市场没开；`moc` 单还要离收盘超过 `moc_cutoff_minutes`。
- **不重复下单**：同一个 `client_order_id` 已经发过就跳过；同一时间点、同一合约还有挂单时，新订单也跳过，提交结果写 `already_present: 挂单的 client_order_id`。
- **重新发送**：被拒、被撤销（包括手动撤单）或过期，而且一手都没成交的订单，同一时间点再跑时用同一个 `client_order_id` 重新发送。
- **失败处理**：一笔被拒不影响其他订单。连接断开或超时最多重试 `paper.submit_retries` 次，重试前先查券商有没有收到，以前失败的同 id 订单不算收到。

### 成本估算

config.yaml 的 `costs` 填了才估算：每笔订单的手续费 = 手数 × `commission_per_contract`，滑点 = 手数 × `slippage_ticks` × `min_tick` × 乘数，限价单滑点为 0。结果写进运行记录的 `cost_estimate`，只记录，不拦单。
