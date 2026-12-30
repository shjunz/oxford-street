# 架构图更新计划

本文收齐 2026-12-28 架构评审之后还没做完的架构图和架构文档改动。代码的待办记在 [src_update](../src_update/2026_12_28_plan.md)。做完的条目直接删掉；日期变了以后，还没做完的事整体移到新日期的文件。

本文按从上到下的顺序分为 4 部分：

1. 评审里剩下的改动
2. Infra_architecture 按 domain 重组
3. 需要你做的事
4. 每次改动都要做的事

## 1. 评审里剩下的改动

评审里剩下的改动指 2026-12-28 评审列出的、还没做的问题。优先级：P1 是应该改的大问题，P2 是建议改，P3 是可选。

| 优先级 | 改动 | 要改的地方 |
| --- | --- | --- |
| P3 | I1 的 Ⓔ Ⓣ 线：IGW 到 Internet 的线贴着 ECS cluster 的右边往下走；试过两种排法都更乱，暂时不改 | `docs/3_architecture/Infra_architecture/I1-network.puml` |

## 2. Infra_architecture 按 domain 重组

Infra_architecture 按 domain 重组指照 System_architecture 的结构，把 Infra 文档分成三级：第 1 级一张 AWS 总览图，第 2 级每个 domain 一个文件夹，第 3 级是 domain 里的细节图和资源表。2026-12-28 确认：Compute 单独一个 domain；Identity 和 Security 分成两个 domain；资源表从 `cdk synth` 生成。每一步做完先给你看，确认后再做下一步。

| 步骤 | 内容 | 状态 |
| --- | --- | --- |
| 1 | 第 1 级：新图 `I0-aws-overview.puml`，只画 AWS 账号和 Region、7 个 domain、外部系统，箭头只写编号、编号在起点、表在右边；`make infra-diagrams` 跑 `side-by-side.py`、`svg-numbers.py` | 已完成 |
| 2 | 建 7 个文件夹 `I1_Network/`–`I7_Cost/`，把现在的 I1–I6 移进去：I3-identity-secrets 拆成 I4 身份、I5 安全两张，I3-ibkr-usernames 移到 I4，I4 存储 → I3，I5 告警 → I6，I6 费用 → I7；旧的 I0 部署视图（哪个代码跑在哪个 task）改名后移到 `I2_Compute/`（改 `place.py`）；Makefile 的 `infra-diagrams` 改成按文件夹找图 | 已完成，等你看 |
| 3 | README 拆分：主 README 只留总览、非功能需求、关键决策、故障模式、写法约定；第 5.1–5.5 节和第 6 节移到对应 domain 的 README，运维（5.6）移到 I6、环境与 stack（5.7）和发布流程（5.8）移到 I2；删掉主 README 里搬走的文字前单独问你 | 已完成，等你看 |
| 4 | 资源表：新脚本读 `infra/cdk.out/*.template.json`，按资源类型分到 7 个 domain，每个资源一行（名字、AWS service、主要设置、定义它的 CDK 文件），写进各 domain README 的标记之间；`make infra-diagrams` 先 `cdk synth`；取代主 README 第 1 节手写的资源表 | 已完成，等你看 |
| 5 | 第 3 级细节图：例如 I1 网络拆成 subnet、security group、endpoint 和 DNS 三张；每张都按 C 图的规则：只写编号、编号在起点、表在右边（现在 I1–I6 的圈字母写在线中间、表在上面） | 已完成，等你看 |
| 6 | 同步 `.claude/rules/architecture-docs.md` 第 1、2 节里指向 Infra README 第 2、3、5 节的说明 | 已完成，等你看 |

## 3. 需要你做的事

1. **检查收窄后的 task role（2026-12-29）**：task role 已在 2026-12-28 部署。第二天在 CloudWatch Logs 里看 `/oxs/oxs-data-update-*` 和 `oxs-live` 的日志，搜 `AccessDenied`：没有就算完成；有的话把报错的 S3 key 发给我，我补进 `infra/identity_stack.py` 的前缀清单。
2. **检查经济假设的新命令（2026-12-28 17:15 之后）**：新命令 `python -m oxs.agent_hypothesis run` 已部署。17:15（芝加哥时间）之后运行 `aws logs tail /ecs/oxs-research --since 1h --region eu-west-2`，有 `exit 0` 就算完成；报 `ModuleNotFoundError` 或找不到 schema 就把日志发给我。
3. 打开重新生成的 C1-context、C2-containers、I0、`C3_Component/C3-broker-interface.svg` 和 `Infra_architecture/I4_Identity/I4-1-ibkr-usernames.svg`，看这些地方清不清楚：新配色（命令红底白字，AWS service 黑字），C2 的调用线和定义线，部署图的 VPC 框和 subnet 框，新的 container "券商接口定义"。
4. **看新编号的图（重新编号之后）**：步骤已改成场景编号（LC、TK、RB、PF、MD、FN、HY、BT、DS），全表在 `docs/2_Core_Entity/Workflow_Entity/workflow_registry.md`。打开 `System_architecture/C2_Container/` 各任务文件夹 里的 8 张任务流程图、`C3_Component/C3-live-rebalance.svg`、`C2_Container/C2-containers.svg`、`Infra_architecture/I2_Compute/I2-compute.svg`（I2-1 已删，TK 步骤并进了 I2）和 `Data_architecture/D4_lineage/` 的 3 张图，看照着一张图的编号能不能读懂一个场景；C2 有 49 根箭头，偏密，觉得太乱就告诉我哪些可以合并。
5. **决定什么时候重新部署 image**：日志里每个环节的名字已改成新编号（例如 `⑨–⑬ data and weights` 改成 `RB3–RB4 data`），要重新 build、push image 并部署 `oxs-compute` 才生效。dashboard 按 component 分组，名字不变，不受影响；部署前 10 天的运行审计里仍是旧名字，`make strategy-diagrams` 画出的耗时图会把旧名字原样显示，10 天后自然换掉。

6. **看重组后的 Infra 文档**：打开 `docs/3_architecture/Infra_architecture/README.md`（从 577 行缩到 213 行）和 7 个 domain 文件夹的 README，看搬过去的文字放得对不对、资源表（`make infra-resources` 从 `cdk synth` 生成）的列够不够用；再看新的细节图 `I1_Network/I1-1-subnets.svg`、`I1-2-security-groups.svg`、`I1-3-endpoints-dns.svg`、`I5_Security/I5-security.svg`。
7. **决定两处名字不一致怎么处理**：route table 实际的 Name tag 是 `subnet-public-a`、`subnet-public-b`，文档和 AD-27 写的是 `rt-public-a`、`rt-public-b`；Internet Gateway 实际的 Name tag 是 `oxs`，文档和图写的是 `igw-oxs`。改代码（要重建资源）还是改文档，告诉我。
8. **看 I2 新图、Core_Entity 和新的一页 slide（2026-12-28）**：I2-1 部署视图和只给它用的画图代码已删，TK1–TK6 的线和 HY2.4（`oxs-research` → Amazon Bedrock）并进了 `Infra_architecture/I2_Compute/I2-compute.svg`，图上方的步骤表一个任务一行。`docs/2_Core_Entity/` 现在放 `data_registry.md`、`workflow_registry.md`、`data-dictionary.csv`、`roles.csv`（原 `owners.py` 的 `ROLES`）和 `links.iuml`，README 写两条层级；`docs/6_presentation/oxs-architecture.pdf` 第 9 页是这两条层级；`docs/6_presentation/core-entity.pdf` 用 10 页讲 Core_Entity 里有什么（`make presentation` 一起生成）。看完觉得哪里不清楚就告诉我。

## 4. 每次改动都要做的事

- 改函数或类之前，先跑 GitNexus `impact`；风险是 HIGH 或 CRITICAL 时先告诉你。
- 改 `src/`、`strategy/`、`infra/`、`tests/` 之前，先读对应的架构文档（`.claude/rules/architecture-docs.md` 第 1 节）。
- 改完后按改了什么运行 `make diagrams`、`make data-diagrams`、`make test-diagrams`、`make infra-diagrams`，生成出错时修文档或代码，不绕过检查。
- 不手改生成的文件：`.svg`、`Test_architecture/` 里的 `.puml`、模块 README 里 `component-owners` 标记之间的表。
- 提交前跑 GitNexus `detect_changes`，结果里有 `partial` 或 `truncated` 就重跑。
- 做完一条就从本文删掉；日期变了以后，还没做完的事整体移到新日期的文件。
