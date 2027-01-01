# 策略卡片的 enabled 和配置不一致

- **需求编号**：FR-STR-001

## 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：`strategy/strategy_example/README.md` 的 Paper trading 一行写 `enabled: false`，`config.yaml` 是 `paper.enabled: true`（已上线）

## 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：`strategy/strategy_example/README.md`
- **待决定**：改卡片，还是保留“卡片只写策略设定”的写法，Researcher & PM 定
- **验收标准**：卡片和配置不再矛盾

## 代码

- **谁做**：llx
- **状态**：没开始；只改文字
- **步骤**：决定后改一处文字

## 部署

- **状态**：不需要
