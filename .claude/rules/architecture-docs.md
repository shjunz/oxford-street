# Architecture Docs Guide

适用于 `src/`、`strategy/`、`infra/`、`tests/` 里代码、配置的新增、修改、改名和删除。代码和 `docs/` 里的架构文档必须在同一次任务里保持一致。

## 1. 写代码之前

先读这次改动对应的架构文档，确认代码放在哪个 container、对应哪个步骤、读写哪些数据：

| 改动 | 先读 |
| --- | --- |
| 任何代码 | 所在模块的 `README.md`；`docs/3_architecture/System_architecture/render/workspace.dsl` 里对应的 container 和步骤 |
| 数据、字段、文件路径、步骤、任务 | `docs/2_Core_Entity/Data_Entity/data_registry.md`（数据）、`docs/2_Core_Entity/Workflow_Entity/workflow_registry.md`（步骤和任务），以及它们指向的图和 schema |
| 测试 | `docs/3_architecture/Test_architecture/README.md` |
| `infra/`、部署、AWS 资源 | `docs/3_architecture/Infra_architecture/README.md` 第 2 节的非功能需求、第 3 节的决策，再按第 1 节的 domain 表找到对应的 domain 文件夹（I1_Network … I7_Cost），读它的 README 和图 |

## 2. 写完代码之后

逐条对照下表，符合哪条就更新哪条。只改函数内部实现、不影响下表任何一条时，不用改文档。

| 代码的变化 | 要更新的文档 | 重新生成 |
| --- | --- | --- |
| 新增、改名、删除代码文件 | `docs/3_architecture/Test_architecture/render/test-diagrams.py` 的 `GROUPS`；`workspace.dsl` 的 C3 组件只在两种情况下改：这个文件实现了 C4 步骤（有 RB5 这类步骤编号）或是 container 的入口，或者改名、删除的文件已经列在 C3 里。其他文件不用进 C3，C4 代码图自动把它们放进"其他文件（C3 未列出）"组；C3 新增 component 时在 `workspace.dsl` 末尾的 C3 business owners 块给它加一个 `Owner-<岗位>` 和需要的 `Collab-<岗位>` tag（岗位见 `docs/2_Core_Entity/Role_Entity/roles.csv`，没定下来写 `Owner-TBD`），模块 README 的"谁验收哪个 component"表由 `make diagrams` 生成 | `make diagrams`、`make test-diagrams` |
| 公开函数、类的参数、返回值或文件间的导入变了 | 不用手改，C4 图从代码生成 | `make diagrams` |
| 新增 container、外部系统，或 container 之间的数据流变了 | `workspace.dsl`；`docs/3_architecture/System_architecture/README.md` | `make diagrams` |
| 步骤的含义、顺序、编号变了 | `workspace.dsl`；`workflow_registry.md` R4；`docs/3_architecture/System_architecture/README.md`；用到这个编号的 D4 图和代码注释 | 三个命令都运行 |
| 实体、数据集、存储路径、任务变了 | 先改 `data_registry.md`（任务改 `workflow_registry.md` R5），再按 `docs/3_architecture/Data_architecture/README.md` 第 8 节同步 D1–D4 图 | `make data-diagrams` |
| 记录或数据表的字段变了 | `docs/3_architecture/Data_architecture/D3_physical/schemas/`；`docs/2_Core_Entity/Data_Entity/data-dictionary.csv` | 图有变化时 `make data-diagrams` |
| 新增、删除测试 | `test-diagrams.py` 的 `GROUPS` | `make test-diagrams` |
| `infra/` 的资源、环境、网络、权限、密钥、存储配置、alarm 或发布流程变了 | `docs/3_architecture/Infra_architecture/README.md` 第 3 节的决策，再改对应 domain 文件夹的 README 和 I 图（运维在 I6_Monitoring，环境与 stack、发布流程在 I2_Compute）；domain 之间的连线变了还要改 I0 总览；新增 AWS 资源类型先在 `render/resources.py` 的 `DOMAINS` 里归到一个 domain；和第 2 节的非功能需求冲突时先停下问用户；新增连接先改 `docs/2_Core_Entity/links.iuml` | `make infra-diagrams`（先运行 `make infra-resources`，从 `cdk synth` 重写各 domain README 的资源表） |
| 命令、配置项、规则变了 | 所在模块的 `README.md`；策略配置还要改 `strategy_template` | — |
| `docs/5_CICD/<岗位>/next_update/next_update.md` 里的待办做完了 | 把条目移成同一文件夹 `history/` 里的一个文件，按 `docs/5_CICD/README.md` 第 3.4 节写上贡献 | `make role-diagram` |

- 不手改生成的文件：所有 `.svg`，`docs/3_architecture/Test_architecture/` 里的 `.puml`，模块 README 里 `component-owners` 标记之间的表，以及 Infra domain README 里 `resources` 标记之间的资源表。
- 生成命令报错时，修正文档或代码，不绕过检查。缺少画图工具时先运行 `make diagram-tools`；仍然无法生成，就在回复里写明哪些图还没更新。

## 3. 代码和架构不一致时

- **新代码扩展了架构**（例如新增文件、字段、步骤）：直接更新文档，并在回复里说明。
- **新代码违反已有设计**（例如实盘交易调用仿真交易、策略包自己保存数据、绕过风控下单）：先停下，说明冲突在哪里，让用户决定改代码还是改设计。不要为了让代码通过而直接改设计。
- **发现以前就有的不一致**：在回复里指出，不顺手修改。

## 4. 回复里必须告知

只要改了第 1 节范围内的文件，回复结尾就写“架构文档”一段，内容是以下之一：

- **已更新**：列出改了哪些文档、为什么改、重新生成了哪些图。
- **无需更新**：用一句话写明原因。
- **待处理**：列出没更新的文档或没生成的图，以及原因。
