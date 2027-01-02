# 期货数据与交易扩展、业务 Onboarding：PR 安排

本文记下期货数据与交易能力的扩展、C3 图的业务化和面向业务人员的 README 已经做完的 PR 1–3 和当时的决定。本文 2026-12-27 关闭，只留做完的记录；还没做的 PR 4–9 和需要确认的事现在分在 Researcher、Risk、Trader 的 next_update.md 里。

本文按从上到下的顺序分为 3 部分：

1. 已经决定的事
2. PR 安排
3. 进度

## 1. 已经决定的事

已经决定的事指 2026-12-25 由你定下来的范围和做法。

| 问题 | 决定 |
| --- | --- |
| 采集原则 | 策略不需要的数据不提取；IBKR 能给的数据都写进期货数据能力目录，并写明用途，供 Quant Researcher 研究时参考 |
| Schema 的范围 | registry、D2、数据字典、schema 只加批准采集的实体和字段；其余写进期货数据能力目录，按"Schema 支持 / IBKR 可提供 / 实际采集 / 生产启用"四级标出 |
| 采集范围 | 采集：ContractDetails 补充字段（只有时区 `time_zone`、最后交易时刻 `last_trade_time`，2026-12-27 定）、交易日历、换月日历、账户保证金和流动性字段、IBKR realizedPNL、订单状态变化事件；先在 paper 上验证再决定：持仓量、结算价；不采集，只写进目录：Bid/Ask K 线、Tick、Market Depth |
| Flex 对账 | 要做：IBKR Flex Web Service 的结单和本系统的账本对账；Flex token 放 SSM SecureString `/oxs/ibkr/FLEX_TOKEN`（免费，AD-9），同步 I3 |
| 新订单类型 | 先扩展订单 schema、券商接口和测试，不改现有策略的行为；保留"撤掉上一轮未成交订单"（⑯.2、㉕.2）和"旧合约平仓、新合约开仓"的换月规则；跨轮保护性订单管理和 Combo 换月作为可配置的新能力，先交设计草案，确认后再决定是否启用 |
| C3 图的状态标记 | 底色表示代码状态：已实现 = 现有蓝色，部分实现 = 黄色，计划 = 灰色虚线框（`Planned`），待确认 = 橙色点线框；框内角标表示部署状态：`[prod·paper]`、`[未部署]`、`[只在本机]` |
| 文档评审 | 按 PR 评审，不再一节一节确认；改 README 时原有的技术内容移到文末的技术索引，不删 |
| 以前就有的不一致 | 在 PR 1 里一起修正：registry R5、R8 的 data_update 部署状态；`strategy/README.md` 回测"仅 paper 账户阶段"；日内设计草案里已合并的 PR 1 |

## 2. PR 安排

PR 安排指已经做完的 PR 的内容。

| PR | 内容 | 改代码 |
| --- | --- | --- |
| 1 | C3 图：状态底色和部署角标、按业务顺序编号的分组、图例；修正第 1 部分的三处不一致 | 只改 `docs/3_architecture/System_architecture/render/` |
| 2 | 每个 container 和独立业务模块的 Onboarding README（01–05 五节），按岗位的阅读导航放在根目录 `README.md`（原来的架构说明移到 `docs/3_architecture/System_architecture/README.md`）；C3 之外的业务流程图（performance 收盘后的流程、⑱–㉑ 风控判断）用 Mermaid 画在 README 的 02 节，不另加渲染步骤 | 否 |
| 3 | 期货数据能力目录（四级）；registry、D2、数据字典、schema 只加第 1 部分批准采集的实体 | 否 |

## 3. 进度

| PR | 状态 |
| --- | --- |
| 1 | 已提交（8d633f5） |
| 2 | 已提交（97dac81） |
| 3 | 已提交（7f4f7d0） |

## 贡献

本文的贡献算在 [2026_12_30_baseline.md](2026_12_30_baseline.md) 里，不重复计算。
