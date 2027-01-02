# Post-trade 风控（oxs.risk.post_trade）

每个交易日收盘后核对成交质量，计算策略的实盘盈亏，把实盘和仿真的收益差拆成原因，写表现评估报告。

本文按从业务到技术的顺序分为 5 部分，技术索引附在文末：01. Business Overview、02. Business Workflow、03. Available Resources、04. Daily Operations、05. Current Status & Roadmap。

## 01. Business Overview

Business Overview 指这个模块替谁做什么、在整个系统的哪一步。

| 项目 | 内容 |
| --- | --- |
| 业务目标 | 回答三个问题：成交得怎么样（滑点、成交率）、策略赚了多少（每日盈亏、回撤）、实盘为什么和仿真不一样（收益归因） |
| 适用岗位 | Risk & Trader（主）、Researcher & PM（表现评估报告） |
| 职责 | PF6 按订单和成交算策略每日盈亏；PF8 成交质量和收益归因；PF9 写表现评估报告 PDF；RB6 回撤降仓给 rebalance 用 |
| 不做的事 | 不下单、不撤单（撤单是 Pre-trade 的 PF2）；不跑回测和仿真，只读已保存的仿真结果 |
| 什么时候运行 | performance 每个交易日 16:15（芝加哥时间）收盘后；回撤降仓在每次 rebalance 的风控检查之前 |

performance 收盘后的流程：

```mermaid
flowchart TD
    A["PF1–PF3 核对上一轮订单<br/>撤掉没成交的、写订单账本和成交账本"] --> B["PF4 取账户净值和收盘价<br/>写净值账本、持仓快照"]
    B --> C["PF5 读调仓请求记录<br/>找上线第一天"]
    C --> D["PF6 订单 + 成交 + 收盘价<br/>→ 策略每日盈亏 strategy-pnl.csv"]
    D --> E{"PF7 当天有<br/>每日仿真结果？"}
    E -- 有 --> F["PF8 收益归因<br/>实盘 − 仿真 拆成 6 项"]
    E -- 没有 --> G["当天不归因<br/>下一个交易日补上"]
    F --> H["PF9 表现评估报告 PDF"]
    G --> H
    D --> R["IBKR 对账表<br/>OXS 盈亏 vs IBKR 净值变化"]
```

### 谁负责哪个 component

下表列出本模块 C3 图上每个 component 由哪个岗位负责：负责的岗位可以直接改，别人要改先找它。改了计算规则、输出字段或函数接口，还要联系“改了找谁”里的岗位；只改内部写法不用。由 `make diagrams` 生成。

<!-- component-owners:start（make diagrams 从 workspace.dsl 生成，不要手改） -->
| C3 分组 | 状态 | 负责岗位 | 改了找谁 | component |
| --- | --- | --- | --- | --- |
| 成交核对 | 已实现 | Risk & Trader | Researcher & PM | `fills.py` |
| 成交核对 | 已实现 | Risk & Trader | Researcher & PM | `strategy_pnl.py` |
| 成交核对 | 计划 | Risk & Trader | Ops | IBKR Flex 结单对账 |
| 收益归因 | 待确认 | Risk & Trader | Researcher & PM | `attribution.py` |
| 表现评估报告 | 已实现 | Researcher & PM | Risk & Trader | `live_report.py` |
| 表现评估报告 | 已实现 | Risk & Trader | Researcher & PM | `performance_metrics.py` |
| 表现评估报告 | 已实现 | Risk & Trader | Researcher & PM | `report_table.py` |
| 回撤降仓（rebalance 调用） | 已实现 | Risk & Trader | Researcher & PM | `drawdown.py` |
<!-- component-owners:end -->

## 02. Business Workflow

Business Workflow 指盈亏、滑点、收益归因和回撤降仓的计算规则。

**场景和步骤**：本 container 的代码执行 [Workflow_RB](../../../../docs/3_architecture/System_architecture/C2_Container/9_Workflows/3_AWS/RB_Rebalance/Workflow_RB.svg) 的 RB6，[Workflow_PF](../../../../docs/3_architecture/System_architecture/C2_Container/9_Workflows/3_AWS/PF_Performance/Workflow_PF.svg) 的 PF6、PF8–PF9；编号和每一步的转移数据见 [workflow_registry.md](../../../../docs/2_Core_Entity/Workflow_Entity/workflow_registry.md)。

![C3 Post-trade 风控](../../../../docs/3_architecture/System_architecture/C3_Component/risk-post-trade/C3-risk-post-trade.svg)

**接口**：代码文件之间、和别的 container 之间调用哪些函数，见 [API-risk-post-trade](../../../../docs/3_architecture/System_architecture/C3_Component/risk-post-trade/API-risk-post-trade.svg)；每个函数的输入、输出和出错见 [接口目录](../../../../docs/3_architecture/System_architecture/render/api/interface-catalogue.md)。

### 策略每日盈亏

只用本策略的成交算，不用账户净值，因为账户净值还会随汇率、出入金和同账户的其他策略变化。单位是美元，从第一次成交的当天算起。

```
每日盈亏 = 昨日持仓手数 × (今日收盘价 − 昨日收盘价) × 合约乘数      （position_pnl）
         + 当日成交手数 × (今日收盘价 − 成交价) × 合约乘数          （trade_pnl）
         − 手续费                                               （commission）
每日收益 = 每日盈亏 ÷ 当天之前的策略权益（paper.capital + 之前的盈亏之和）
```

**数值示例**（示例数字）：昨天持有 MES 3 手，收盘 6,000；今天又买 1 手，成交价 6,010，今天收盘 6,020，手续费 0.62 美元：

| 项目 | 计算 | 美元 |
| --- | --- | --- |
| position_pnl | 3 × (6,020 − 6,000) × 5 | 300.00 |
| trade_pnl | 1 × (6,020 − 6,010) × 5 | 50.00 |
| commission | — | 0.62 |
| 每日盈亏 | 300 + 50 − 0.62 | 349.38 |
| 每日收益 | 349.38 ÷ 300,000 | 0.116% |

**盈亏可能不准**：缺手续费、缺收盘价，或由成交推出的持仓和账户不一致（例如运行过 `flatten`、在 TWS 手动交易过）时，终端和 PDF 里写 `WARNING`。

### 成交质量

- **滑点**：成交价和当天收盘价比，正数 = 比收盘价差。
- **汇总**：滑点按金额加权，成交率按手数算。

### 收益归因

收益归因指同一天的实盘收益减仿真收益，拆成下面几项，单位是占当天之前的实盘策略权益（`paper.capital` + 之前的实盘盈亏之和）的比例，正数 = 让实盘更好。只有每日仿真跑过的交易日才有。

| 列 | 含义 | 算法 |
| --- | --- | --- |
| `fill_price` | 成交价差 | −成交手数 × (成交价 − 下单前价格) × 乘数 + 仿真假设的滑点；下单前价格取持仓快照 |
| `commission` | 手续费差 | −(实盘手续费 − 仿真手续费) |
| `unfilled` | 没成交的代价 | −没成交的手数 × 价格变动 × 乘数，算到下一个调仓时间点为止；晚间时间点（如 18:00）排在同一执行日的白天时间点前面 |
| `rounding` | 整数手取整和降仓 | (实盘想要的手数 − 仿真手数) × 连续合约的隔夜涨跌 × 乘数；想要的手数 = 持仓 + 没成交的；回撤降仓的差额也在这里，因为仿真不跟着降仓 |
| `roll_basis` | 换月基差 | 隔夜持仓手数 × (到期月合约涨跌 − 连续合约涨跌) × 乘数 |
| `residual` | 剩余项 | 剩下的，主要是成交当天实盘和仿真的成交时刻不同，以及实盘和仿真各按自己的权益算收益带来的差 |

```mermaid
flowchart LR
    D["diff = 实盘收益 − 仿真收益"] --> A["fill_price"]
    D --> B["commission"]
    D --> C["unfilled"]
    D --> E["rounding"]
    D --> F["roll_basis"]
    D --> G["residual = diff − 前五项"]
```

- **缺数据**：缺价格、缺前一天的仿真时不猜，留在 `residual` 里并写 `WARNING`。
- **配置**：`config.yaml` 的 `attribution` 决定拆哪几项（`parts`，没选的归入 `residual`，那一列留空）、`rolling_diff` 加总几个交易日（`rolling_sessions`）和 `within_threshold` 的阈值（`threshold`，超出时打印 `WARNING`）；不填就是五项都拆，后两列留空。strategy_example 五项都拆，加总 20 个交易日，阈值 1%。

### 回撤降仓

回撤降仓指实盘回撤达到阈值后，下一次调仓的全部目标权重按比例缩小。`config.yaml` 的 `drawdown` 填了才启用。

```
日收益 = 当天盈亏 ÷ 当天之前的策略权益     （策略权益 = capital + 之前的盈亏之和，即时间加权收益）
净值 = Π(1 + 到信号日为止的每日日收益)     （连乘的结果等于 1 + 盈亏之和 ÷ capital，paper.reinvest 是 true 还是 false 都一样）
回撤 = 1 − 净值 ÷ 净值的最高点             （上线时的本金也算最高点）
回撤 ≥ threshold → 全部目标权重 × scale；回撤 < resume 才恢复
```

- **strategy_example**：`threshold` 10%、`scale` 0.5、`resume` 5%：跌 10% 后权重减半，回撤回到 5% 以内才恢复。
- **只在真正下单时改变**：降仓状态只在真正下过单的调仓时改变；之后才做风控检查和下单。
- **数据没更新**：`strategy-pnl.csv` 没更新到信号日时，`--submit` 的 rebalance 先跑一次 performance；仍没更新到就不下单。

### IBKR 对账

每个交易日的 OXS 盈亏和 IBKR 账户净值的变化并排写进 IBKR 对账表，差额包括账户里 OXS 以外的资金进出、利息和费用；IBKR 没有净值的交易日写 N/A，两边都不覆盖对方。

## 03. Available Resources

Available Resources 指你分析表现、调查差异时能用的数据、报告和工具。文件都在 S3 `strategy/{策略}/deployments/{id}/records/`，找 Ops 取；样例见 [报告样例](../../../../docs/6_fund_record/README.md)。

| 资源 | 内容 | 文件或位置 |
| --- | --- | --- |
| 表现评估报告 PDF | 第 1 页实盘收益和回撤，第 2 页持仓和成本，第 3 页成交和滑点，第 4 页实盘减仿真的归因 | `{最后交易日}-live-trading.pdf` |
| 策略每日盈亏 | 每个交易日一行：`position_pnl`、`trade_pnl`、`commission`、`pnl`、`return` | `strategy-pnl.csv` |
| 收益归因 | 每个交易日一行：实盘收益、仿真收益、差额、6 项、滚动差额 | `performance-attribution.csv` |
| IBKR 对账表 | OXS 盈亏和 IBKR 净值变化并排 | `ibkr-reconciliation.csv` |
| 订单账本、成交账本 | 每笔订单的状态、成交价、手续费 | `ibkr-orders.json`、`ibkr-fills.json` |
| 持仓快照、收盘价 | 下单前和收盘后的持仓；交易过的合约每天的收盘价 | `ibkr-positions.csv`、`ibkr-closes.csv` |
| 策略全部历史 | 每个 deployment 在自己时间段内的盈亏连起来 | `records/lifetime-pnl.csv`（`history` 命令） |
| dashboard `OXS-Strategy` | 第 01 节累计收益、回撤；第 05 节账户和每日仿真对比、tracking error；第 09 节收益、波动、Sharpe、归因；第 10 节 IBKR 对账 | AWS console → CloudWatch → Dashboards |
| 回撤告警邮件 | `Drawdown` ≥ 阈值时 performance 运行后发出 | 邮件 |
| 字段含义 | 每一列的定义 | [数据字典](../../../../docs/2_Core_Entity/Data_Entity/data-dictionary.csv) |

- **持仓和成本页**：报告第 2 页列出策略收盘后持有的每个合约：手数、平均开仓价、收盘价、名义金额、占策略权益的比例、浮动盈亏和累计手续费，下面是最近每天的盈亏和手续费。持仓按策略自己的成交算，不含账户里其他策略或人工交易的仓位，所以不用登录 IBKR 就能看到策略现在的仓位。
- **手续费**：第 3 页每笔订单后面写它所有成交的手续费合计；成交账本里还没有手续费的订单写 0，等 IBKR 回报后下一次 performance 补上。

## 04. Daily Operations

Daily Operations 指收盘后每天要看什么、发现差异怎么查、能改什么。

**每天收盘后（performance 16:15 运行之后）：**

1. 看 `OXS-Strategy` 第 01 节：当天盈亏、累计收益、回撤离阈值还有多远。
2. 打开当天的表现评估报告：第 2 页看现在持有什么、仓位占策略权益多少、手续费；第 3 页看滑点、成交率是否正常。
3. 看归因：`rolling_diff` 有没有超过阈值；哪一项贡献最大。
4. 看 IBKR 对账表：差额是不是能解释的出入金、利息和费用。

**差异怎么查：**

| 现象 | 先查什么 |
| --- | --- |
| 报告里有 `WARNING` 盈亏可能不准 | 有没有人运行过 `flatten` 或在 TWS 手动交易；手续费是否还没回报（同一天再跑会补上） |
| `fill_price` 持续为负 | 订单类型和下单时间点；同一时间点的成交价和下单前价格 |
| `unfilled` 大 | 限价单是否限价太紧；上一轮的未成交比例（调仓请求记录） |
| `rounding` 大 | capital 是否太小导致整数手误差大；回撤降仓是否在生效 |
| `residual` 大 | 当天是否缺仿真或缺价格（看 `WARNING`）；仿真的成交时刻和实盘不同 |
| 当天没有归因 | 每日仿真还没跑这一天，下一个交易日补上 |
| 对账差额不明 | 账户里其他策略或人工交易；IBKR 的利息、费用 |

**权限边界：**

- 只读这些报告；归因拆哪几项、回撤阈值写在 `config.yaml`，改它要提交到 git 并由 Ops 部署。
- 回撤告警后的处理：先看报告和 `OXS-Strategy`，需要停策略时由 Ops 按 [实盘交易](../../live/README.md) 的 deployment 切换流程操作。

## 05. Current Status & Roadmap

Current Status & Roadmap 指已经能用的功能、现在的限制和计划。

| 类别 | 内容 |
| --- | --- |
| 已实现 | 策略每日盈亏、成交质量、收益归因（第一版）、回撤降仓、IBKR 对账表、表现评估报告；已部署在 AWS prod，paper 账户 |
| 现有限制 | 每日仿真 2027-01-02 才部署，之前的日子只有手动补跑过仿真的才有归因；paper 账户的报告还和回测收益对比，每日仿真跑稳以后删掉这项对比；盈亏只按每日收盘价算，不按调仓时间点算 |
| 计划 | IBKR Flex 结单对账：下载 IBKR 官方结单，和订单账本、成交账本、净值账本逐项核对（[草案](../../../../docs/8_Project_Management/Draft/llx/flex_reconciliation.md)）；表现评估按调仓时间点算收益（[草案](../../../../docs/8_Project_Management/Draft/llx/rebalance_time_points.md)） |
| 待确认 | 收益归因各部分的算式（registry R8）；报告的读者是谁 |

提出改进的方法见 [新员工阅读导航](../../../../README.md) 第 4 部分。

## 技术索引

- **C4 代码图**：![C4 Post-trade 风控](../../../../docs/3_architecture/System_architecture/C4_Code/C4-risk-post-trade.svg)
- **运行**：共享库，自己不运行。由 [oxs.live](../../live/README.md) 的 `performance` 在收盘后调用；只有 `drawdown.py` 由 `rebalance` 在风控检查之前调用（`risk_live_drawdown`）。
- **文件**：`fills.py`、`strategy_pnl.py`（PF6）、`attribution.py`（PF8）、`live_report.py`、`performance_metrics.py`、`report_table.py`（PF9）、`drawdown.py`。
- **相同的文件**：`performance_metrics.py`、`report_table.py` 和 [oxs.simulation](../../simulation/README.md) 里的同名文件内容相同，要一起改，`tests/3_unit_test/test_copies.py` 会检查。
