# 架构图更新计划

本文收齐 2026-12-28 架构评审之后还没做完的架构图和架构文档改动。代码的待办记在 [src_update](../src_update/2026_12_28_plan.md)。做完的条目直接删掉；日期变了以后，还没做完的事整体移到新日期的文件。

本文按从上到下的顺序分为 3 部分：

1. 评审里剩下的改动
2. 需要你做的事
3. 每次改动都要做的事

## 1. 评审里剩下的改动

评审里剩下的改动指 2026-12-28 评审列出的、还没做的问题。优先级：P1 是应该改的大问题，P2 是建议改，P3 是可选。

| 优先级 | 改动 | 要改的地方 |
| --- | --- | --- |
| P3 | I1 的 Ⓔ Ⓣ 线：IGW 到 Internet 的线贴着 ECS cluster 的右边往下走；试过两种排法都更乱，暂时不改 | `docs/architecture/Infra_architecture/I1-network.puml` |

## 2. 需要你做的事

1. **检查收窄后的 task role（2026-12-29）**：task role 已在 2026-12-28 部署。第二天在 CloudWatch Logs 里看 `/oxs/oxs-data-update-*` 和 `oxs-live` 的日志，搜 `AccessDenied`：没有就算完成；有的话把报错的 S3 key 发给我，我补进 `infra/identity_stack.py` 的前缀清单。
2. **检查经济假设的新命令（2026-12-28 17:15 之后）**：新命令 `python -m oxs.agent_hypothesis run` 已部署。17:15（芝加哥时间）之后运行 `aws logs tail /ecs/oxs-research --since 1h --region eu-west-2`，有 `exit 0` 就算完成；报 `ModuleNotFoundError` 或找不到 schema 就把日志发给我。
3. 打开重新生成的 C1-context、C2-containers、I0、`C3_Component/C3-broker-interface.svg` 和 `Infra_architecture/I3-ibkr-usernames.svg`，看这些地方清不清楚：新配色（命令红底白字，AWS service 黑字），C2 的调用线和定义线，部署图的 VPC 框和 subnet 框，新的 container "券商接口定义"。
4. **看新编号的图（重新编号之后）**：步骤已改成场景编号（LC、TK、RB、PF、MD、FN、HY、BT、DS），全表在 `docs/architecture/System_architecture/render/step-mapping.csv`。打开 `System_architecture/C2_Container/` 各任务文件夹 里的 8 张任务流程图、`C3_Component/C3-live-rebalance.svg`、`C2_Container/C2-containers.svg`、`Infra_architecture/I0-deployment-ibkr.svg` 和 `Data_architecture/D4_lineage/` 的 3 张图，看照着一张图的编号能不能读懂一个场景；C2 有 49 根箭头，偏密，觉得太乱就告诉我哪些可以合并。
5. **决定什么时候重新部署 image**：日志里每个环节的名字已改成新编号（例如 `⑨–⑬ data and weights` 改成 `RB3–RB4 data`），要重新 build、push image 并部署 `oxs-compute` 才生效。dashboard 按 component 分组，名字不变，不受影响；部署前 10 天的运行审计里仍是旧名字，`make strategy-diagrams` 画出的耗时图会把旧名字原样显示，10 天后自然换掉。

## 3. 每次改动都要做的事

- 改函数或类之前，先跑 GitNexus `impact`；风险是 HIGH 或 CRITICAL 时先告诉你。
- 改 `src/`、`strategy/`、`infra/`、`tests/` 之前，先读对应的架构文档（`.claude/rules/architecture-docs.md` 第 1 节）。
- 改完后按改了什么运行 `make diagrams`、`make data-diagrams`、`make test-diagrams`、`make infra-diagrams`，生成出错时修文档或代码，不绕过检查。
- 不手改生成的文件：`.svg`、`Test_architecture/` 里的 `.puml`、模块 README 里 `component-owners` 标记之间的表。
- 提交前跑 GitNexus `detect_changes`，结果里有 `partial` 或 `truncated` 就重跑。
- 做完一条就从本文删掉；日期变了以后，还没做完的事整体移到新日期的文件。
