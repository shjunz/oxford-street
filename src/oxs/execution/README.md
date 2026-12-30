# 订单生成与提交（oxs.execution）

把通过风控的目标权重变成期货订单并提交给 IBKR。它不改目标权重，只决定下哪个合约、下几手、什么时候下。

本文按从业务到技术的顺序分为 5 部分，技术索引附在文末：01. Business Overview、02. Business Workflow、03. Available Resources、04. Daily Operations、05. Current Status & Roadmap。

## 01. Business Overview

Business Overview 指这个模块替谁做什么、在整个系统的哪一步。

| 项目 | 内容 |
| --- | --- |
| 业务目标 | 把"持有多少比例"变成"买卖哪个合约多少手"，按规则换月，不重复下单 |
| 适用岗位 | Execution / Trader（主）、Risk Analyst、Strategy / Portfolio Manager（调仓日）、Operations / Quant Developer（调仓时间点） |
| 职责 | 判断今天、现在是不是调仓时间；选当前交易的到期月合约，到期前换月；RB10 目标权重 → 整数手订单；估算成本；RB13 去重；RB14 逐笔提交 |
| 不做的事 | 不改目标权重；风控检查在 Pre-trade（RB9、RB11）；撤上一轮的单在 Pre-trade（RB7） |
| 什么时候运行 | 每次 rebalance 调仓的最后一段；调仓日历也给回测用，保证回测和实盘在同一天调仓 |

### 谁验收哪个 component

下表列出本模块 C3 图上每个 component 的验收岗位（审查它的业务规则、确认结果对不对）和协作岗位（用到它的结果），C3 图上每个框也标着验收岗位。各岗位的职责范围见 [根目录 README](../../../README.md) 第 3 部分。

<!-- component-owners:start（make diagrams 从 workspace.dsl 生成，不要手改） -->
| C3 分组 | 状态 | 验收岗位 | 协作岗位 | component |
| --- | --- | --- | --- | --- |
| 调仓日历 | 已实现 | Strategy / Portfolio Manager | Execution / Trader | `rebalance_sessions.py` |
| 调仓日历 | 已实现 | Operations / Quant Developer | Execution / Trader | `rebalance_schedule.py` |
| 订单生成 | 已实现 | Execution / Trader | ETL / Researcher | `futures_contracts.py` |
| 订单生成 | 已实现 | Execution / Trader | Risk Analyst | `tradable_assets.py` |
| 订单生成 | 已实现 | Execution / Trader | Risk Analyst | `order_plan.py` |
| 订单生成 | 待确认 | Execution / Trader | Risk Analyst | 跨轮保护性订单管理 |
| 订单生成 | 待确认 | Execution / Trader | Risk Analyst | Combo 换月 |
| 成本估算 | 已实现 | Execution / Trader | Simulation / Performance | `cost_estimate.py` |
| 订单提交 | 已实现 | Execution / Trader | Operations / Quant Developer | `order_submit.py` |
<!-- component-owners:end -->

## 02. Business Workflow

Business Workflow 指调仓时间、选合约和换月、从权重到订单、订单类型和提交的规则。

**场景和步骤**：本 container 的代码执行 [Workflow_RB](../../../docs/3_architecture/System_architecture/C2_Container/RB_Rebalance/Workflow_RB.svg) 的 RB10、RB12–RB14；编号和每一步的转移数据见 [workflow_registry.md](../../../docs/2_Core_Entity/Workflow_Entity/workflow_registry.md)。

![C3 订单生成与提交](../../../docs/3_architecture/System_architecture/C3_Component/C3-execution.svg)

### 调仓时间

由 `config.yaml` 的 `rebalance` 块决定：

- **哪些天**：`days` 作用在执行日的前一个交易日。D 是每个交易日，W 是每周最后一个交易日，M 是每月最后一个交易日，遇到节假日自动往前挪。
- **当天几点**：`times`，或 `every_minutes` + `start` / `end`，一天可以多次。每个时间点是一次调仓（slot）。strategy_example 每个交易日芝加哥时间 08:30–15:00 每 30 分钟一次，一天 14 次。
- **启动窗口**：定时运行只认时间点之后 `window_minutes` 分钟内启动的，晚了就不下单；干跑和 `--force` 取最近一个已经过去的时间点。

### 合约和换月

- **下单的合约**：品种池写连续合约（例如 `CONTFUT:MES:CME`），下单用离换月日还有超过 `paper.roll_days` 个交易日的最近一个到期月合约。
- **换月日**：最后交易日。实物交割的品种（COMEX 和 NYMEX 的金属、CBOT 的国债和谷物）用第一通知日，即合约月份前一个月的最后一个交易日，因为 IBKR 会在第一通知日前强制平仓。
- **不能交易的品种**：实物交割、但第一通知日规则还没写的品种（如活牛 LE、咖啡 KC），放进品种池就整次停下。
- **换月**：旧合约平仓，新合约开仓，两笔订单。只在调仓日检查，所以 `paper.roll_days` 不能小于两次调仓之间的交易日数（D 1 / W 5 / M 23），否则加载策略时报错。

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

**数值示例**（示例数字）：capital 300,000 美元，MES 目标权重 0.30，最新价 6,000，乘数 5，现有 2 手：

```
目标手数 = 0.30 × 300,000 ÷ (6,000 × 5) = 3 手
订单     = 买 1 手，原因 adjust，client_order_id = strategy_example-2026-12-14T0930-MESH7-adjust
换手     = 1 × 6,000 × 5 ÷ 300,000 ÷ 2 = 0.5%
```

单边换手 = 成交名义金额（手数 × 价格 × 乘数）÷ `paper.capital` ÷ 2。

### 订单类型

由 `config.yaml` 的 `paper.order_type` 决定：

| 订单类型 | 发给 IBKR | 成交价 | 用法 |
| --- | --- | --- | --- |
| `market`（默认） | MKT | 提交时的市场价 | strategy_example 在用 |
| `moc` | MOC | 收盘价 | CME 期货不接受（IBKR 错误 387），下单前的 what-if 检查会整次停下 |
| `limit` | LMT | 不差于限价 | 限价由策略 `weights.py` 的 `limit_prices` 按连续合约给出，按同一比例换到实际下单的合约，再按 `min_tick` 取整（买单向下、卖单向上）；缺限价就整次停下；没成交的单在下一个调仓时间点开始时撤掉 |

### 提交

- **不能提交的情况**：`paper.enabled` 是 false，或市场没开；`moc` 单还要离收盘超过 `moc_cutoff_minutes`。
- **不重复下单**：同一个 `client_order_id` 已经发过就跳过；同一时间点、同一合约还有挂单时，新订单也跳过，提交结果写 `already_present: 挂单的 client_order_id`。
- **先记再发**：每笔订单发出前先写进订单账本，因为 IBKR 不保证 `orderRef` 唯一，几天后也查不到已完成的订单。
- **重新发送**：被拒、被撤销（包括手动撤单）或过期，而且一手都没成交的订单，同一时间点再跑时用同一个 `client_order_id` 重新发送。
- **失败处理**：一笔被拒不影响其他订单。连接断开或超时最多重试 `paper.submit_retries` 次，重试前先查券商有没有收到，以前失败的同 id 订单不算收到。

### 成本估算

`config.yaml` 的 `costs` 填了才估算，只记录、不拦单：

```
手续费 = 手数 × commission_per_contract
滑点   = 手数 × slippage_ticks × min_tick × 乘数     （限价单为 0）
```

strategy_example：每手 0.62 美元，滑 1 个最小价格变动。结果写进调仓请求记录的 `cost_estimate`。

## 03. Available Resources

Available Resources 指你查看订单、成交和手动操作时能用的数据和工具。

| 资源 | 内容 | 怎么拿到 |
| --- | --- | --- |
| 调仓请求记录 JSON | 计划订单（合约、方向、手数、原因、限价）、`submitted`（每笔的提交结果）、`turnover`、`cost_estimate`、`notes` | S3 `strategy/{策略}/deployments/{id}/records/{执行日}T{时间点}-rebalance.json` |
| 订单账本 | 每笔订单的最新状态：`status`、`filled_qty`、`filled_avg_price`、`reason` | `ibkr-orders.json`，同一文件夹 |
| 成交账本 | 每笔成交的价格、手数、手续费 | `ibkr-fills.json` |
| dashboard `OXS-Strategy` 第 08 节 Execution | 订单数、发出、被拒、换手率、估算成本、滑点、没成交 | AWS console → CloudWatch → Dashboards |
| dashboard `OXS-Infra` 第 10 节 Execution | RB10–RB15 的耗时、发出和被拒的订单 | 同上 |
| IBKR TWS | 实时订单、成交；手动交易用户名可以手动调仓、撤单 | TWS |
| `status`、`halt`、`flatten` | 看账户和最近订单；撤掉全部挂单；撤单并平掉全部持仓 | Quant Developer 运行，见 [实盘交易](../live/README.md) |
| 合约信息 | 乘数、最小价格变动、最后交易日 | 公有 gold `gold/instrument/`，见 [数据ETL](../etl/README.md) |

## 04. Daily Operations

Daily Operations 指 Trader 每天要看什么、怎么人工干预、权限到哪里。

**每天：**

1. 盘中看 TWS：本策略的订单（`orderRef` 前缀是 deployment id）是否按调仓时间点发出、成交。
2. 收盘后看 `OXS-Strategy` 第 08 节：有没有被拒或没成交的订单。
3. 换月前几天：看计划订单里有没有 `roll`，确认新合约有流动性。

**异常怎么查：**

| 现象 | 先查什么 |
| --- | --- |
| 订单被拒 | 订单账本的 `status`；IBKR 的错误信息（例如 387 = 不支持这种订单类型） |
| 这个时间点没有下单 | 调仓请求记录的 `status`：`blocked` 看 `failures`（Pre-trade），`dry_run` 是干跑；没有记录看是不是不在启动窗口内 |
| 订单比预期大 | 是否换月（`roll` + `open` 两笔）；是否多空翻转（拆成两笔） |
| 同一合约重复下单 | 不应该发生：查订单账本里有没有相同的 `client_order_id` |

**人工干预：**

- **手动调仓、撤单**：Trader 用手动交易用户名在 TWS 操作。系统只撤 `client_order_id` 前缀是本策略的订单，不动人工下的单。
- **紧急撤单、平仓**：Quant Developer 运行 `halt`（撤单）或 `flatten --yes`（撤单并平仓）。
- **注意**：在 TWS 手动交易会让策略的持仓和由成交推出的持仓不一致，盈亏报告会写 `WARNING`；手动操作后告诉 Quant Developer。

## 05. Current Status & Roadmap

Current Status & Roadmap 指已经能用的功能、现在的限制和计划。

| 类别 | 内容 |
| --- | --- |
| 已实现 | 调仓日历、选合约和换月、整数手订单、市价单和限价单、去重和重发、成本估算；已部署在 AWS prod，paper 账户 |
| 现有限制 | 只支持 paper 账户；收盘市价单 CME 期货不接受；换月是旧合约平仓、新合约开仓两笔，有腿间价差风险；还没订阅实时行情，没有报价的合约用历史日线的最近收盘价，只用于 paper 阶段 |
| 计划 | 订单类型扩展：Stop、Stop Limit、Trailing、MIT、LIT、TIF、改单；Bracket、OCA、Combo 只到接口和测试；现有策略的行为不变（[Trader 的 next_update](../../../docs/5_CICD/4_Trader/next_update/next_update.md) 期货 PR 8） |
| 待确认 | 跨轮保护性订单管理（Stop、Bracket 等挂单跨调仓轮保留，和"每轮先撤掉上一轮挂单"的规则怎么并存）；Combo 换月（用日历价差一单换月）。两项先交设计草案（PR 9），确认后再决定是否启用 |

提出改进的方法见 [新员工阅读导航](../../../README.md) 第 4 部分。

## 技术索引

- **C4 代码图**：![C4 订单生成与提交](../../../docs/3_architecture/System_architecture/C4_Code/C4-execution.svg)
- **运行**：共享库，自己不运行。由 [oxs.live](../live/README.md) 调用；[oxs.simulation](../simulation/README.md) 也用其中的调仓日历。
- **文件**：`rebalance_sessions.py`、`rebalance_schedule.py`（调仓日历）、`futures_contracts.py`、`tradable_assets.py`、`order_plan.py`（RB10）、`cost_estimate.py`、`order_submit.py`（RB13、RB14）。
- **常量**：实物交割、用第一通知日换月的品种在 `FIRST_NOTICE_PRODUCTS`；规则还没写的品种在 `NO_ROLL_RULE_PRODUCTS`；都在 `oxs.etl.transform.market.ibkr.calendars`，和换月日历共用。
- **只提交检查过的订单**：`execution_submit` 只接受 `CheckedOrders`，它只由 Pre-trade 风控的 `risk_approve_orders` 在全部检查通过后生成；传别的类型就报 `TypeError`，一笔都不发。
