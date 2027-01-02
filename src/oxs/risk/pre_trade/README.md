# Pre-trade 风控（oxs.risk.pre_trade）

下单前检查数据、目标权重、账户和订单，任何一项不通过，这次调仓就整次不下单。

本文按从业务到技术的顺序分为 5 部分，技术索引附在文末：01. Business Overview、02. Business Workflow、03. Available Resources、04. Daily Operations、05. Current Status & Roadmap。

## 01. Business Overview

Business Overview 指这个模块替谁做什么、在整个系统的哪一步。

| 项目 | 内容 |
| --- | --- |
| 业务目标 | 不让有问题的调仓下单：数据过期、权重超限、账户异常、订单过大、保证金不够时一律拦下 |
| 适用岗位 | Risk & Trader（主）、Ops |
| 职责 | RB7 核对上一轮订单并撤掉没成交的本策略订单；RB9 检查数据、权重、账户；RB11 检查整数手订单和保证金 |
| 不做的事 | 不改目标权重、不提交订单；超限一律整次拦下，不自动缩减 |
| 什么时候运行 | 每次 rebalance 调仓，在算出目标权重之后、下单之前；收盘后的 performance 也调用同一个上一轮订单核对（PF1–PF3） |

在一次调仓里的位置：

```mermaid
flowchart LR
    W["RB5 策略算出<br/>目标权重"] --> DD["RB6 回撤降仓<br/>（填了 drawdown 才有）"]
    DD --> P16["RB7 上一轮订单核对<br/>撤掉没成交的本策略订单"]
    P16 --> P17["RB8 取撤单后的<br/>账户、持仓、最新价"]
    P17 --> P18{"RB9 数据、权重、<br/>账户检查"}
    P18 -- 通过 --> P19["RB10 算整数手订单<br/>（订单生成）"]
    P19 --> P20{"RB11 订单数、金额、<br/>换手、保证金检查"}
    P20 -- 通过 --> P21["RB12 能否提交<br/>→ RB13 去重 → RB14 下单"]
    P18 -- 不通过 --> X["整次不下单<br/>原因写进 failures"]
    P20 -- 不通过 --> X
```

### 谁负责哪个 component

下表列出本模块 C3 图上每个 component 由哪个岗位负责：负责的岗位可以直接改，别人要改先找它。改了计算规则、输出字段或函数接口，还要联系“改了找谁”里的岗位；只改内部写法不用。由 `make diagrams` 生成。

<!-- component-owners:start（make diagrams 从 workspace.dsl 生成，不要手改） -->
| C3 分组 | 状态 | 负责岗位 | 改了找谁 | component |
| --- | --- | --- | --- | --- |
| 上一轮订单核对 | 已实现 | Risk & Trader | — | `previous_round.py` |
| 调仓权重检查 | 已实现 | Risk & Trader | Researcher & PM | `data_freshness.py` |
| 调仓权重检查 | 已实现 | Risk & Trader | Researcher & PM | `weight_limits.py` |
| 调仓权重检查 | 已实现 | Risk & Trader | — | `account_status.py` |
| 整数手订单检查 | 已实现 | Risk & Trader | — | `order_limits.py` |
| 整数手订单检查 | 已实现 | Risk & Trader | — | `order_approval.py` |
| 整数手订单检查 | 已实现 | Risk & Trader | — | `margin_limits.py` |
<!-- component-owners:end -->

## 02. Business Workflow

Business Workflow 指每一项检查的规则、判断条件和计算方法。

**场景和步骤**：本 container 的代码执行 [Workflow_RB](../../../../docs/3_architecture/System_architecture/C2_Container/9_Workflows/3_AWS/RB_Rebalance/Workflow_RB.svg) 的 RB7.1、RB7.2、RB9、RB11，[Workflow_PF](../../../../docs/3_architecture/System_architecture/C2_Container/9_Workflows/3_AWS/PF_Performance/Workflow_PF.svg) 的 PF1–PF2；编号和每一步的转移数据见 [workflow_registry.md](../../../../docs/2_Core_Entity/Workflow_Entity/workflow_registry.md)。

![C3 Pre-trade 风控](../../../../docs/3_architecture/System_architecture/C3_Component/risk-pre-trade/C3-risk-pre-trade.svg)

**接口**：代码文件之间、和别的 container 之间调用哪些函数，见 [API-risk-pre-trade](../../../../docs/3_architecture/System_architecture/C3_Component/risk-pre-trade/API-risk-pre-trade.svg)；每个函数的输入、输出和出错见 [接口目录](../../../../docs/3_architecture/System_architecture/render/api/interface-catalogue.md)。

### RB7 上一轮订单核对

- **找上一轮**：按实际时间先后找上一个调仓时间点。CME 交易日从前一天 17:00 开始，所以同一执行日里 18:00 的时间点排在 09:00 前面。
- **撤单**：上一轮仍没成交的本策略订单全部撤掉。只撤 `client_order_id` 前缀是本 deployment 的订单，Trader 在 TWS 里手动下的单不动。
- **拦下的条件**：撤单之后仍有本策略的挂单，就不让这次调仓下单。
- **只记录、不拦下**：上一轮的未成交比例只写进运行记录。
- **干跑**：只报告挂单，不撤单，也不算失败。

### RB9、RB11 检查和上限

上限都来自策略 `config.yaml` 的 `paper` 块，任何一条失败就整次不下单。RB11 由 `risk_approve_orders` 跑完订单和保证金检查，前面的检查也都通过时才生成 `CheckedOrders`，订单提交只接受这个类型：

| 检查 | 停的条件 | 配置项 | strategy_example 的值 |
| --- | --- | --- | --- |
| 数据 | 数据为空，或最后一行不是信号日或执行日 | — | — |
| 权重 | 有无穷大的值 | — | — |
| 权重 | 权重绝对值之和超限（总敞口） | `limits.max_gross` | 1.0 |
| 权重 | 权重之和的绝对值超限（净敞口） | `limits.max_net` | 1.0 |
| 权重 | 单个品种的权重绝对值超限 | `limits.max_weight` | 0.35 |
| 权重 | 不允许做空却有负权重 | `limits.allow_shorts` | false |
| 上一轮订单 | 撤单后仍有挂单 | — | — |
| 账户 | 账户不正常、被冻结，或策略资金大于账户净值 | `capital` | 300,000 美元 |
| 订单 | 订单数超限（含换月的平仓和开仓） | `limits.max_orders` | 12 |
| 订单 | 合约没有价格，算不出名义金额 | — | — |
| 订单 | 单笔名义金额超限 | `limits.max_order_notional` | 120,000 美元 |
| 订单 | 单边换手超限 | `limits.max_turnover` | 2.0 |
| 保证金 | 有订单被 IBKR what-if 拒绝 | — | — |
| 保证金 | 下单后的初始保证金 > 上限 × 策略资金 | `limits.max_margin`、`capital` | 0.25 |
| 保证金 | 下单后的初始保证金 > 账户含贷款净值 | — | — |

### 计算方法

```
capital       = paper.capital；paper.reinvest 为 true 时 = 到信号日为止的策略权益 capital × Π(1 + 日收益)
权重          = 名义金额 ÷ capital
总敞口         = Σ |权重|                    （max_gross）
净敞口         = |Σ 权重|                    （max_net）
单笔名义金额    = 手数 × 价格 × 合约乘数          （max_order_notional）
单边换手        = Σ 成交名义金额 ÷ capital ÷ 2   （max_turnover）
下单后初始保证金 = 现在的 InitMarginReq + Σ 每笔 what-if 的 initMarginChange   （≤ max_margin × capital）
```

**数值示例**（示例数字，不是真实行情）：capital = 300,000 美元，MES 的目标权重 0.30，价格 6,000，乘数 5：

| 检查 | 计算 | 结果 |
| --- | --- | --- |
| 单个品种权重 | 0.30 ≤ 0.35 | 通过 |
| 手数 | 0.30 × 300,000 ÷ (6,000 × 5) = 3 手 | — |
| 单笔名义金额 | 3 × 6,000 × 5 = 90,000 ≤ 120,000 | 通过 |
| 保证金 | 假设现有 0、what-if 增加 21,000：21,000 ≤ 0.25 × 300,000 = 75,000 | 通过 |

### 日内调仓

执行日当天到目前为止的日线也算新数据，所以一天调仓多次时，数据检查按执行日或信号日都可以通过。

## 03. Available Resources

Available Resources 指你查看检查结果、调整上限时能用的数据、报告和工具。

| 资源 | 内容 | 怎么拿到 |
| --- | --- | --- |
| 调仓请求记录 JSON | 每次调仓一份：`status`（`blocked` = 被拦下）、`failures`（没通过的检查）、`notes`、`margin`、`turnover`、计划订单 | S3 `strategy/{策略}/deployments/{id}/records/{执行日}T{时间点}-rebalance.json`，找 Ops 取 |
| dashboard `OXS-Strategy` 第 07 节 Pre-trade Risk | 回撤、降仓比例、保证金、上一轮未成交比例、被挡住的原因 | AWS console → CloudWatch → Dashboards |
| dashboard `OXS-Infra` 第 09 节 Pre-trade Risk | RB7–RB9 的耗时、被挡住的调仓和原因 | 同上 |
| 策略的风控上限 | 第 02 节表里的配置项 | `strategy/{策略}/config.yaml` 的 `paper.limits`，在 git 里 |
| 当前账户、持仓、最近的订单 | — | Ops 运行 `python -m oxs.live status {策略}` |
| IBKR TWS | 实时账户、持仓、保证金 | 只读用户名登录 TWS |
| IBKR Risk Navigator | TWS 自带的组合风险工具 | OXS 现在没有接入，也没有规定使用流程（待确认） |

## 04. Daily Operations

Daily Operations 指 Risk & Trader 每天要看什么、发现异常怎么查、能改什么。

**每天：**

1. 看 `OXS-Strategy` 第 07 节：当天有没有被挡住的调仓、原因是什么。
2. 被挡住的调仓，打开那一份调仓请求记录，看 `failures`。
3. 看保证金占用离 `max_margin` 还有多远，换手离 `max_turnover` 还有多远。

**常见的拦下原因：**

| `failures` 里写的 | 先查什么 |
| --- | --- |
| 数据最后一行不是信号日 | data_update 有没有跑完（告警邮件、`OXS-Infra` 第 06 节） |
| 撤单后仍有挂单 | TWS 里本策略的挂单；IBKR 是否拒绝了撤单 |
| 单笔名义金额、换手超限 | 计划订单是不是因为换月或大幅调仓而变大；上限是否需要随资金调整 |
| what-if 拒绝、保证金超限 | IBKR 的保证金要求是否上调；账户里是否有其他持仓占用保证金 |
| 合约没有价格 | 是否没有行情订阅；paper 阶段用历史日线的最近收盘价代替 |

**权限边界：**

- 上限写在 `config.yaml`，改它要提交到 git 并由 Ops 部署，不能在运行时手改。
- 紧急撤单、平仓：Ops 运行 `halt` / `flatten`，或 Trader 在 TWS 用手动交易用户名操作。
- 只读用户名不能下单，适合盯盘。

## 05. Current Status & Roadmap

Current Status & Roadmap 指已经能用的检查、现在的限制和计划。

| 类别 | 内容 |
| --- | --- |
| 已实现 | 第 02 节的全部检查；已部署在 AWS prod，paper 账户 |
| 现有限制 | 只支持 paper 账户；IBKR API 没有账户冻结之类的状态字段，连上 paper 账户即视为正常；取不到最新价时用历史日线的最近收盘价，用真实资金前改成取不到就不下单 |
| 计划 | 按上限调整权重（`risk_adjust_weights`）：开启后 `max_weight` 超限只裁到上限，`max_gross` 超限按比例缩小，其他上限仍然整次拦下；回测和 Pre-trade 共用同一套权重调整规则 |
| 待确认 | 一个 IBKR 账户跑多个策略时，账户持仓怎么分到每个策略（registry R8）；IBKR Risk Navigator 怎么用于日常审查 |
| 新订单类型 | Stop、Bracket 等订单的检查规则（按触发价算金额和保证金）随订单类型扩展一起设计，见 [草案](../../../../docs/8_Project_Management/Draft/llx/order_types.md) |

提出改进的方法见 [新员工阅读导航](../../../../README.md) 第 4 部分。

## 技术索引

- **C4 代码图**：![C4 Pre-trade 风控](../../../../docs/3_architecture/System_architecture/C4_Code/C4-risk-pre-trade.svg)
- **运行**：共享库，自己不运行。[oxs.live](../../live/README.md) 的 `rebalance` 调用全部检查，`performance` 只调用上一轮订单核对。
- **失败原因**：每个检查返回失败原因列表，写进运行记录 JSON 的 `failures`。
- **文件**：`previous_round.py`（RB7）、`data_freshness.py`、`weight_limits.py`、`account_status.py`（RB9）、`order_limits.py`、`margin_limits.py`、`order_approval.py`（RB11）。
- **测试**：[测试架构](../../../../docs/3_architecture/Test_architecture/README.md)。
