# 账户字段、realizedPNL 和订单事件（期货 PR 5）

- **需求编号**：FR-OPS-006

## 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：现在没有记下账户的保证金和流动性、券商的已实现盈亏和订单状态变化

## 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：`src/oxs/live`、`src/oxs/broker_interface`；registry、D2、schema 只加批准采集的字段；总账户和各 additional account 的 IBKR 应计利息一起采集，给 Account Owner 的基金 Scorecard 用
- **待决定**：无
- **验收标准**：账户快照有保证金、流动性、应计利息和 realizedPNL；订单状态变化有记录

## 代码

- **谁做**：llx
- **状态**：没开始
- **步骤**：一个 PR，在期货 PR 6 之前做

## 部署

- **谁做**：llx
- **状态**：没开始；合并后部署 `oxs-live`
