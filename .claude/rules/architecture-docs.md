# Docs Update Guide

适用于 `src/`、`strategy/`、`infra/`、`tests/` 里代码、配置的新增、修改、改名和删除。代码和 `docs/` 里的文档必须在同一次任务里保持一致。

## 1. 写代码之前

先读这次改动对应的文档，确认代码放在哪个 container、对应哪个步骤、读写哪些数据：

| 改动 | 先读 |
| --- | --- |
| 任何代码 | `docs/1_Functional_requirements/requirements.yaml` 里对应的需求（没有就在回复里写明）；所在模块的 `README.md`；`docs/3_architecture/System_architecture/render/workspace.dsl` 里对应的 container 和步骤 |
| 数据、字段、文件路径、步骤、任务 | `docs/2_Core_Entity/Data_Entity/data_registry.md`（数据）、`docs/2_Core_Entity/Workflow_Entity/workflow_registry.md`（步骤和任务），以及它们指向的图和 schema |
| 测试 | `docs/3_architecture/Test_architecture/README.md` |
| `infra/`、部署、AWS 资源 | `docs/3_architecture/Infra_architecture/README.md` 第 2 节的非功能需求、第 3 节的决策，再按第 1 节的 domain 表找到对应的 domain 文件夹（I1_Network … I7_Cost），读它的 README 和图 |

## 2. 写完代码之后

按下表从上到下依次检查，前面的是后面的来源，所以先改前面的。每一步都要判断，没有变化就跳过；只改函数内部实现、哪一步都不符合时，不用改文档。

| 顺序 | 文件夹 | 什么时候更新 | 更新什么 | 重新生成 |
| --- | --- | --- | --- | --- |
| 1 需求 | `1_Functional_requirements/` | 需求的实现或部署状态、缺口、负责岗位变了；`evidence` 里的代码、测试、文档路径新增、改名或删除 | `requirements.yaml`，按该文件夹 README 第 3 节 | 第 5 步的 `make functional-requirements` |
| 2 核心登记 | `2_Core_Entity/` | 实体、字段、数据集、步骤、任务、岗位、网络连接的名字或编号变了 | 对应的登记表：`data_registry.md`、`data-dictionary.csv`、`workflow_registry.md`、`roles.csv`、`role-data.csv`（岗位要看的数据）、`links.iuml` | `make data-map`；改了 `role-data.csv` 或它用到的实体、字段时第 5 步的 `make role-diagram` |
| 3 架构 | `3_architecture/` | 见第 2.1 节的表 | System → API → Data → Infra → Test | 见第 2.1 节的表 |
| 4 运行结果 | `4_Deployed_Schedule/` | 定时、运行环节或已部署的策略、agent 变了 | 该文件夹的 README | 部署后 `make strategy-diagrams`（要 AWS 登录） |
| 5 CI/CD | `5_CICD/` | 岗位、负责的文件、发布流程或各岗位看的 report 变了 | 该文件夹的 README；发布流程和 report 改 `render/ci-cd.py`；人员变了改 `docs/2_Core_Entity/Role_Entity/roles.csv`；批准 PR 的人变了改 `.github/CODEOWNERS` | 第 1–3 步改过来源时 `make functional-requirements`（包含 `make role-diagram`），否则只运行 `make role-diagram` |
| 6 基金记录 | `6_fund_record/` | 基金的投资人、费率或策略变了；策略新增、上线、下线或理念、品种变了；部署的 stack、定时变了；回测报告、每日仿真、实盘报告、基金报告、dashboard 的格式或 `strategy_example` 变了 | `README.md`、对应基金的概要 `fund/{基金}/README.md` 和里面带编号的策略文件夹（`S01_…`，编号不重复使用）、`infra/` 的 README；样例重新生成；dashboard 变了还要改 `docs/render/dashboard_example/` 的 `build.py`、`reading-guide.md` | `make task-report-examples`、`make fund-scorecard-example`（本机重放，不用登录，按这个顺序）；`make dashboard-examples`（要 AWS 登录） |
| 7 项目管理 | `8_Project_Management/` | 有人提出想法；写了或改了草案；开始写代码、做完、部署或发现新问题 | 按 [Project_Management.md](Project_Management.md)：先判断在哪个阶段、归谁，再改那个人的文件 | `make role-diagram`（第 5 步已运行过、之后没再改就不用重复） |

- **演示 `7_presentation/`**：默认不更新，来源变了也不更新，不运行 `make presentation`。只有用户明确要求更新演示时才更新：先核对 `docs/render/presentation/` 里手写的文字，再运行 `make presentation`（四份按主题的）或 `make audience-decks`（按听众的：`getting-started`，和不进 git 的 `founder-decisions`），内容变了的演示的旧版自动移进 `7_presentation/archive/`。`archive/` 里的文件不改、不删。
- **编码规则变了**：改 `.claude/rules/code_style/` 里对应的文件：共用的改 `common.md`，只和一个文件夹有关的改 `src.md`、`strategy.md`、`infra.md` 或 `test.md`。
- **文档格式变了**：改 `.claude/rules/doc_style/` 里对应的文件。
- **生成顺序**：全部来源改完以后再按上表从上到下运行命令，同一个命令只运行一次。
- **`docs/copy/`**：是 `docs/` 的副本，不手改。

### 2.1 架构文档对照表

第 3 步逐条对照下表，符合哪条就更新哪条。

| 代码的变化 | 要更新的文档 | 重新生成 |
| --- | --- | --- |
| 新增、改名、删除代码文件 | `docs/3_architecture/Test_architecture/render/test-diagrams.py` 里测试文件的说明（`FILES` 等，见该文件夹 README 第 6 节）；`workspace.dsl` 的 C3 组件只在两种情况下改：这个文件实现了 C4 步骤（有 RB5 这类步骤编号）或是 container 的入口，或者改名、删除的文件已经列在 C3 里。其他文件不用进 C3，C4 代码图自动把它们放进"其他文件（C3 未列出）"组；C3 新增 component 时在 `workspace.dsl` 末尾的 C3 business owners 块给它加一个 `Owner-<岗位>`（负责这个文件，CI 按它检查职责范围）和需要的 `Collab-<岗位>`（用到它的结果，改了要联系；import 它的岗位自动算出，不用写）（岗位见 `docs/2_Core_Entity/Role_Entity/roles.csv`，没定下来写 `Owner-TBD`），模块 README 的"谁负责哪个 component"表由 `make diagrams` 生成 | `make diagrams`、`make test-diagrams` |
| 公开函数、类的参数、返回值或文件间的导入变了 | 不用手改，C4 图、C3 的 API-xx 图、`System_architecture/render/api/internal-functions.md` 和 `interface-catalogue.md` 从代码生成；改名或删除的函数画在 API 图上时，改 `System_architecture/render/api/diagrams/` 里的 `.puml` 和 `interfaces.csv` | `make diagrams`、`make api-diagrams` |
| 外部接口（IBKR、S3、Fed、Bedrock…）的请求、超时、重试变了；命令或 exit code 变了；workflow 里的调用、返回或出错处理变了 | `docs/3_architecture/System_architecture/render/api/README.md` 第 4、5 节；`diagrams/` 里这个 workflow 的 `API_xx.puml`（container 的 `API-xx` 从代码生成；通过对象的新调用或启动命令变了，改 `components.py` 的 `OBJECTS`、`STARTS`）；`interfaces.csv` 的出错处理；新增 container 或外部系统还要改 `C2_Container_API.puml` | `make api-diagrams` |
| 新增 container、外部系统，或 container 之间的数据流变了 | `workspace.dsl`；`docs/3_architecture/System_architecture/README.md` | `make diagrams` |
| 步骤的含义、顺序、编号，或 workflow 的任务、触发、时间变了 | `workspace.dsl`；`workflow_registry.md` R4（触发和时间是 R5）；`System_architecture/render/workflow-overview.puml`；`docs/3_architecture/System_architecture/C2_Container/README.md`；用到这个编号的 D4 图和代码注释 | `make diagrams`、`make data-diagrams`、`make infra-diagrams`、`make test-diagrams` |
| 实体、数据集、存储路径、任务变了 | 先改 `data_registry.md`（任务改 `workflow_registry.md` R5），再按 `docs/3_architecture/Data_architecture/README.md` 第 8 节同步 D1–D4 图 | `make data-diagrams` |
| 记录或数据表的字段变了 | `docs/3_architecture/Data_architecture/D3_physical/schemas/`；`docs/2_Core_Entity/Data_Entity/data-dictionary.csv` | 图有变化时 `make data-diagrams` |
| 新增、删除、改名测试 | `test-diagrams.py` 里这个测试文件的说明 | `make test-diagrams` |
| `infra/` 的资源、环境、网络、权限、密钥、存储配置、alarm 或发布流程变了 | `docs/3_architecture/Infra_architecture/README.md` 第 3 节的决策，再改对应 domain 文件夹的 README 和 I 图（运维在 I6_Monitoring，环境与 stack、发布流程在 I2_Compute）；domain 之间的连线变了还要改 I0 总览；新增 AWS 资源类型先在 `render/resources.py` 的 `DOMAINS` 里归到一个 domain；和第 2 节的非功能需求冲突时先停下问用户；新增连接先改 `docs/2_Core_Entity/links.iuml` | `make infra-diagrams`（先运行 `make infra-resources`，从 `cdk synth` 重写各 domain README 的资源表） |
| 命令、配置项、规则变了 | 所在模块的 `README.md`；策略配置还要改 `strategy_template` | — |

- 不手改生成的文件：所有 `.svg`，`docs/7_presentation/` 里的 PDF，`docs/3_architecture/Test_architecture/` 里的 `.puml`，模块 README 里 `component-owners` 标记之间的表，`docs/3_architecture/System_architecture/render/api/internal-functions.md` 和 `interface-catalogue.md`，以及 Infra domain README 里 `resources` 标记之间的资源表。
- 生成命令报错时，修正文档或代码，不绕过检查。缺少画图工具时先运行 `make diagram-tools`；仍然无法生成，就在回复里写明哪些图还没更新。

## 3. 代码和架构不一致时

- **新代码扩展了架构**（例如新增文件、字段、步骤）：直接更新文档，并在回复里说明。
- **新代码违反已有设计**（例如实盘交易调用仿真交易、策略包自己保存数据、绕过风控下单）：先停下，说明冲突在哪里，让用户决定改代码还是改设计。不要为了让代码通过而直接改设计。
- **发现以前就有的不一致**：在回复里指出，不顺手修改。

## 4. 回复里必须告知

只要改了 `src/`、`strategy/`、`infra/`、`tests/` 里的文件，回复结尾就写“文档更新”一段，按第 2 节的 7 步顺序写，内容是以下几项，没有的不写：

- **已更新**：每个文件夹改了哪些文档、为什么改、重新生成了哪些图。
- **无需更新**：哪几步没有变化，用一句话写明原因。
- **待处理**：没更新的文档或没生成的图，以及原因，例如要先部署或登录 AWS。
