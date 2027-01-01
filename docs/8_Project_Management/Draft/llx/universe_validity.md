# 品种池有效期（RB4.1）

- **需求编号**：FR-STR-002

## 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：图上（C3-strategy）品种池的每个成员带 `valid_from` / `valid_to`，按日期选出当时的品种池；现在 `config.yaml` 的 `universe` 只是一个列表

## 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：`strategy/*/config.yaml`、`strategy/*/data.py`、`src/oxs/strategy_loader`
- **待决定**：YAML 写法，Researcher & PM 定
- **验收标准**：给定日期能选出当时有效的品种

## 代码

- **谁做**：llx
- **状态**：没开始
- **步骤**：MVP 的品种池固定，所以放在 MVP 之后

## 部署

- **谁做**：llx
- **状态**：没开始；合并后部署 `oxs-live`
