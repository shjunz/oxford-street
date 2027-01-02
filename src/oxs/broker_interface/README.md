# 券商接口定义（oxs.broker_interface）

实盘交易、订单生成与提交、风控和策略加载共用的库：券商接口（Broker）和它交换的数据结构（账户、订单、成交），以及订单号规则、交易日历和时钟。这些定义原来在 `oxs.live.brokers.base`，其他库要读一个数据结构就得 import 实盘交易；2026-12-28 移到这里，连接券商的实现（IBKR）仍在 `oxs.live.brokers`。

本文按从业务到技术的顺序分为 5 部分，技术索引附在文末：01. Business Overview、02. Business Workflow、03. Available Resources、04. Daily Operations、05. Current Status & Roadmap。

## 01. Business Overview

Business Overview 指这个模块替谁做什么、在整个系统的哪一步。

| 项目 | 内容 |
| --- | --- |
| 业务目标 | 所有库按同一套订单号规则认出本策略的订单，按同一个交易日历判断交易日和收盘；换券商时只换实现，不改其他库 |
| 适用岗位 | Risk & Trader（主）、Ops |
| 职责 | 定义券商接口和数据结构；订单号的格式和解析；交易日历、交易时段和时钟 |
| 不做的事 | 不连券商、不下单、不读写文件；不 import `oxs.live` |
| 什么时候运行 | 自己不运行，由 `oxs.live`、`oxs.execution`、`oxs.risk`、`oxs.strategy_loader` import |

### 谁负责哪个 component

下表列出本模块 C3 图上每个 component 由哪个岗位负责：负责的岗位可以直接改，别人要改先找它。改了计算规则、输出字段或函数接口，还要联系“改了找谁”里的岗位；只改内部写法不用。由 `make diagrams` 生成。

<!-- component-owners:start（make diagrams 从 workspace.dsl 生成，不要手改） -->
| C3 分组 | 状态 | 负责岗位 | 改了找谁 | component |
| --- | --- | --- | --- | --- |
| 券商接口定义 | 已实现 | Risk & Trader | Ops | `base.py` |
<!-- component-owners:end -->

## 02. Business Workflow

Business Workflow 指哪些库用这里的哪些定义。

![C3 券商接口定义](../../../docs/3_architecture/System_architecture/C3_Component/broker-interface/C3-broker-interface.svg)

**接口**：代码文件之间、和别的 container 之间调用哪些函数，见 [API-broker-interface](../../../docs/3_architecture/System_architecture/C3_Component/broker-interface/API-broker-interface.svg)；每个函数的输入、输出和出错见 [接口目录](../../../docs/3_architecture/System_architecture/render/api/interface-catalogue.md)。

```mermaid
flowchart LR
    B[base.py：券商接口、数据结构、订单号规则、交易日历] --> L[实盘交易：IBKR 实现、运行流程]
    B --> E[订单生成与提交：订单数据结构、订单状态]
    B --> P[Pre-trade 风控：认出上一轮订单]
    B --> T[Post-trade 风控：按订单号归到每一轮]
    B --> S[策略加载：支持的券商、订单类型]
```

## 03. Available Resources

Available Resources 指你能查的文件。

| 资源 | 内容 | 位置 |
| --- | --- | --- |
| 接口和数据结构 | `Broker` 的方法，`OrderIntent`、`OrderRecord`、`AccountState` 等的字段 | [base.py](base.py) |
| IBKR 实现 | 按这个接口连接 IBKR | [oxs.live.brokers](../live/brokers/ibkr.py) |
| 单元测试 | 订单号解析、调仓轮次排序、交易日历 | `tests/3_unit_test/broker_interface/test_base.py` |

## 04. Daily Operations

Daily Operations 指这个库出问题时怎么查。

| 现象 | 先查什么 |
| --- | --- |
| 上一轮订单没被认出来 | 订单的 `client_order_id` 是不是 [base.py](base.py) 的 `ORDER_ID` 格式，即 `{前缀}-{交易日}[T{时间点}]-{…}-{原因}`，原因是 open、close、adjust、roll 之一 |
| 交易日或收盘时间不对 | 策略配置的 `calendar`，和 `exchange_calendars` 里这个日历的交易时段 |

## 05. Current Status & Roadmap

Current Status & Roadmap 指已经能用的功能、现在的限制和计划。

| 类别 | 内容 |
| --- | --- |
| 已实现 | 券商接口和数据结构；订单号规则；交易日历、交易时段和时钟；各库不再为这些定义 import `oxs.live` |
| 现有限制 | `oxs.etl` 和策略包的 `data.py` 下载数据时仍 import `oxs.live.brokers.ibkr` 的 `connect`、`settings`：那是连接 IBKR 的实现，不是定义 |
| 计划 | 订单类型扩展（Stop、Trailing 等）先在这里加接口定义，见 [oxs.live](../live/README.md) 第 05 部分 |

## 技术索引

### C4 代码图

![C4 券商接口定义](../../../docs/3_architecture/System_architecture/C4_Code/C4-broker-interface.svg)

### 运行

没有自己的命令。调用方式是 `from oxs.broker_interface import OrderIntent, OrderRecord`，规则函数从 `oxs.broker_interface.base` import，例如 `from oxs.broker_interface.base import order_id_parts`。

### 规则

- **不 import 实盘交易**：这个包只用标准库和 `exchange_calendars`，不 import `oxs.live`、`oxs.execution`、`oxs.risk`。
- **新增券商**：在 `oxs.live.brokers` 加一个实现 `Broker` 的文件，再在 `make_broker` 和这里的 `BROKERS` 里登记。
- **兼容旧的 import**：`oxs.live.brokers` 仍然 re-export 这里的数据结构，`from oxs.live.brokers import OrderIntent` 照样能用；新代码直接从 `oxs.broker_interface` import。
