# 期货数据与交易扩展、业务 Onboarding：PR 安排

本文写明期货数据与交易能力的扩展、C3 图的业务化和面向业务人员的 README 要分几个 PR 做、按什么顺序做、已经做出哪些决定。本文从 2026-12-25 开始记，做完一个 PR 就改它的状态，全部做完后删掉本文，做完的记录在 git 历史里。

本文按从上到下的顺序分为 5 部分：

1. 已经决定的事
2. PR 安排
3. 进度
4. 需要确认的事
5. 每个 PR 都要做的事

## 1. 已经决定的事

已经决定的事指 2026-12-25 由你定下来的范围和做法。

| 问题 | 决定 |
| --- | --- |
| 采集原则 | 策略不需要的数据不提取；IBKR 能给的数据都写进期货数据能力目录，并写明用途，供 Quant Researcher 研究时参考 |
| Schema 的范围 | registry、D2、数据字典、schema 只加批准采集的实体和字段；其余写进期货数据能力目录，按"Schema 支持 / IBKR 可提供 / 实际采集 / 生产启用"四级标出 |
| 采集范围 | 采集：ContractDetails 补充字段、交易日历、换月日历、账户保证金和流动性字段、IBKR realizedPNL、订单状态变化事件；先在 paper 上验证再决定：持仓量、结算价；不采集，只写进目录：Bid/Ask K 线、Tick、Market Depth |
| Flex 对账 | 要做：IBKR Flex Web Service 的结单和本系统的账本对账；Flex token 放 Secrets Manager（每月约 $0.40），同步 I3 和费用一节 |
| 新订单类型 | 先扩展订单 schema、券商接口和测试，不改现有策略的行为；保留"撤掉上一轮未成交订单"（⑯.2、㉕.2）和"旧合约平仓、新合约开仓"的换月规则；跨轮保护性订单管理和 Combo 换月作为可配置的新能力，先交设计草案，确认后再决定是否启用 |
| C3 图的状态标记 | 底色表示代码状态：已实现 = 现有蓝色，部分实现 = 黄色，计划 = 灰色虚线框（`Planned`），待确认 = 橙色点线框；框内角标表示部署状态：`[prod·paper]`、`[未部署]`、`[只在本机]` |
| 文档评审 | 按 PR 评审，不再一节一节确认；改 README 时原有的技术内容移到文末的技术索引，不删 |
| 以前就有的不一致 | 在 PR 1 里一起修正：registry R5、R8 的 data_update 部署状态；`strategy/README.md` 回测"仅 paper 账户阶段"；日内设计草案里已合并的 PR 1 |

## 2. PR 安排

PR 安排指每个 PR 的内容，按顺序合并。

| PR | 内容 | 改代码 |
| --- | --- | --- |
| 1 | C3 图：状态底色和部署角标、按业务顺序编号的分组、图例；修正第 1 部分的三处不一致 | 只改 `docs/architecture/System_architecture/render/` |
| 2 | 每个 container 和独立业务模块的 Onboarding README（01–05 五节），按岗位的阅读导航放在根目录 `README.md`（原来的架构说明移到 `docs/architecture/System_architecture/README.md`）；C3 之外的业务流程图（performance 收盘后的流程、⑱–㉑ 风控判断）用 Mermaid 画在 README 的 02 节，不另加渲染步骤 | 否 |
| 3 | 期货数据能力目录（四级）；registry、D2、数据字典、schema 只加第 1 部分批准采集的实体 | 否 |
| 4 | Reference Data：ContractDetails 补充字段、交易日历、换月日历；新列向后兼容，用已有 bronze 重放迁移 | 是 |
| 5 | Execution & Account：账户保证金和流动性字段、realizedPNL、订单状态变化事件 | 是 |
| 6 | Flex 对账：Flex token、下载结单、和订单账本、成交账本、净值账本对账 | 是，含 `infra/` |
| 7 | 持仓量、结算价：先在 paper 上验证能否免费取到，能取到才采集 | 是 |
| 8 | 订单 schema 和券商接口：Stop、Stop Limit、Trailing、MIT、LIT、TIF、改单；Bracket、OCA、Combo 只到接口和测试；现有策略的行为不变 | 是 |
| 9 | 设计草案：跨轮保护性订单管理、Combo 换月，确认后再定是否实现 | 否 |

## 3. 进度

| PR | 状态 |
| --- | --- |
| 1 | 已提交（8d633f5） |
| 2 | 已提交（97dac81） |
| 3 | 已完成，等评审（未提交） |
| 4 | 下一个 |
| 5–9 | 未开始 |

## 4. 需要确认的事

需要确认的事指做 PR 时遇到、还没有决定的问题，确认后移到第 1 部分。

- **strategy_example 策略卡片的 enabled**：`strategy/strategy_example/README.md` 的 Paper trading 一行写 `enabled: false`，`config.yaml` 是 `paper.enabled: true`（已上线）。改卡片还是保留"卡片只写策略设定"的写法，等你决定。
- **合约信息补充字段选哪些**：PR 3 给 REF-1 加了 6 个字段：时区 `time_zone`、实际到期日 `real_expiration_date`、最后交易时刻 `last_trade_time`、标的 `under_con_id`、价格放大倍数 `price_magnifier`、市场名 `market_name`。要增减的话，在 PR 4 动代码之前定下来。
- **根目录 README 的基础设施一段**：写着"运维、环境与 stack、发布流程还没部署"，5 个 stack 已经部署。要不要改成"没有单独的图，写在 I 文档第 5.6–5.8 节"，等你决定。

## 5. 每个 PR 都要做的事

- **图谱**：改代码前用 GitNexus `impact` 查影响范围，提交前用 `detect_changes` 核对。
- **文档**：按 `.claude/rules/architecture-docs.md` 第 2 节同步文档、重新生成图。
- **测试**：补测试，`uv run pytest` 全部通过；交易相关的验证只在 dev 的 paper 账户做。
- **本文**：PR 做完后改第 3 部分的状态，新遇到的问题加进第 4 部分。
