# Infra_architecture 按 domain 重组

本文记下 2026-12-28 做完的 6 步。还没看完的文档和图在 [next_update.md](../next_update.md) 的“收窄后的 task role 和重组后的 Infra 文档”。

## 1. 做了什么

Infra_architecture 按 domain 重组指照 System_architecture 的结构，把 Infra 文档分成三级：第 1 级一张 AWS 总览图，第 2 级每个 domain 一个文件夹，第 3 级是 domain 里的细节图和资源表。2026-12-28 确认：Compute 单独一个 domain；Identity 和 Security 分成两个 domain；资源表从 `cdk synth` 生成。每一步做完先给你看，确认后再做下一步。

| 步骤 | 内容 | 状态 |
| --- | --- | --- |
| 1 | 第 1 级：新图 `I0-aws-overview.puml`，只画 AWS 账号和 Region、7 个 domain、外部系统，箭头只写编号、编号在起点、表在右边；`make infra-diagrams` 跑 `side-by-side.py`、`svg-numbers.py` | 已完成 |
| 2 | 建 7 个文件夹 `I1_Network/`–`I7_Cost/`，把现在的 I1–I6 移进去：I3-identity-secrets 拆成 I4 身份、I5 安全两张，I3-ibkr-usernames 移到 I4，I4 存储 → I3，I5 告警 → I6，I6 费用 → I7；旧的 I0 部署视图（哪个代码跑在哪个 task）改名后移到 `I2_Compute/`（改 `place.py`）；Makefile 的 `infra-diagrams` 改成按文件夹找图 | 已完成 |
| 3 | README 拆分：主 README 只留总览、非功能需求、关键决策、故障模式、写法约定；第 5.1–5.5 节和第 6 节移到对应 domain 的 README，运维（5.6）移到 I6、环境与 stack（5.7）和发布流程（5.8）移到 I2；删掉主 README 里搬走的文字前单独问你 | 已完成 |
| 4 | 资源表：新脚本读 `infra/cdk.out/*.template.json`，按资源类型分到 7 个 domain，每个资源一行（名字、AWS service、主要设置、定义它的 CDK 文件），写进各 domain README 的标记之间；`make infra-diagrams` 先 `cdk synth`；取代主 README 第 1 节手写的资源表 | 已完成 |
| 5 | 第 3 级细节图：例如 I1 网络拆成 subnet、security group、endpoint 和 DNS 三张；每张都按 C 图的规则：只写编号、编号在起点、表在右边（现在 I1–I6 的圈字母写在线中间、表在上面） | 已完成 |
| 6 | 同步 `.claude/rules/architecture-docs.md` 第 1、2 节里指向 Infra README 第 2、3、5 节的说明 | 已完成 |

## 贡献

本文的贡献算在 [2026_12_30_baseline.md](2026_12_30_baseline.md) 里，不重复计算。
