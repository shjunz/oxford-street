# Infra 文档的两处名字不一致

- **需求编号**：FR-INFRA-003

## 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：route table 实际的 Name tag 是 `subnet-public-a`、`subnet-public-b`，文档和 AD-27 写的是 `rt-public-a`、`rt-public-b`；Internet Gateway 实际的 Name tag 是 `oxs`，文档和图写的是 `igw-oxs`

## 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：改代码要重建资源，改文档不用
- **待决定**：改代码还是改文档，Ops 定
- **验收标准**：名字一致

## 代码

- **谁做**：llx
- **状态**：没开始
- **步骤**：决定后改一边

## 部署

- **谁做**：llx
- **状态**：没开始；决定改代码才要部署，会重建资源；改文档就不需要
