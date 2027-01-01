# 功能需求

本文说明功能需求的文件、登记表字段和更新方法，给要改需求、看实现情况的管理层、研究员、开发者和新员工用。本文按文件、登记表、更新和校验分为 4 部分：

1. 文件
2. 登记表字段
3. 更新和重新生成
4. 校验规则

## 1. 文件

文件指由同一份登记表 `requirements.yaml` 生成的图和演示。需求按业务能力分成 11 个 pillar，编号写成 `1-DATA`、`2-RES` 这样，顺序和登记表的 `capabilities` 一致：

| 文件 | 回答的问题 |
| --- | --- |
| [F1-Requirements/F1-overview.svg](F1-Requirements/F1-overview.svg) | 有哪些 pillar，各有几条需求，做到哪一步 |
| [F2-Pillars/](F2-Pillars/) | 每个 pillar 一张图 `F2-<编号>-<能力>.svg`：每条需求要做什么、实现和部署状态、限制和缺口、下一步、谁负责、谁动手做、对应代码。需求按工作阶段排，例如 `1-DATA` 按 ETL 阶段；`DATA`、`RES`、`AI`、`SIM`、`PERF` 先按对象分成几部分，例如市场数据和另类数据 |
| [5_CICD/](../5_CICD/README.md) 的 `code.svg` | 按岗位看代码：能改哪些文件，改了找谁。来源是 `workspace.dsl`，不是本登记表 |

其他文件如下：

- **编号**：图上把 `FR-DATA-001` 简写成 `DATA-001`，登记表和其他文档写全称。2026-12-30 按图上从上到下的顺序重排过一次，更早的 commit 里是旧编号。
- **requirements.yaml**：需求登记表，唯一手写的来源。图和演示都从它生成，不手改。
- **render/build.py**：校验登记表，生成 F1、F2 的图；加 `--decks` 时也生成两份演示。按岗位看的图由 `docs/5_CICD/render/` 的脚本生成。
- **演示**：两份都在 [docs/7_presentation/archive/](../7_presentation/archive/) 里（2026-12-30 的版本），`functional-requirements` 是 16:9 的完整材料，`roadmap` 是路线图和四张依赖图。只在有人要求时用 `make presentation` 更新，新版放在 [docs/7_presentation/](../7_presentation/)，所以内容可能比登记表旧，以文件名里的日期为准。

状态以登记表 `meta.assessed_commit` 写的 commit 为准。部署状态没有登录 AWS 核实，取自 Infra 文档、CDK 代码和计划里的部署记录。

## 2. 登记表字段

登记表字段指 `requirements.yaml` 里每条需求的键，按五类信息的顺序排列。每条需求占 `requirements` 下的一项：

| 类别 | 信息 | 字段 |
| --- | --- | --- |
| 1 需求 | 编号，`FR-<能力>-<序号>`，给出后不再改；新需求接在所属能力的最后一个编号后面 | `id` |
| 1 需求 | 所属能力，取 `capabilities` 的 `id` | `cap` |
| 1 需求 | 在 pillar 里属于哪个阶段，取所属能力的 `stages` | `stage` |
| 1 需求 | 在 pillar 里属于哪一部分，取所属能力的 `parts`；能力没有 `parts` 时不填 | `part` |
| 1 需求 | 中文名、英文名 | `name`、`en` |
| 1 需求 | 主要使用者，取 `roles` 的 `id` | `user` |
| 1 需求 | 目标、为什么重要 | `objective`、`why` |
| 2 功能 | 预期行为，以「系统应」开头 | `behaviour` |
| 3 实现情况 | 实现状态，取 `statuses` 的键 | `status` |
| 3 实现情况 | 部署状态，取 `deploy` 的键 | `deploy` |
| 3 实现情况 | 现有限制、还缺什么 | `limits`、`gap` |
| 3 实现情况 | 时段，`Now`、`Next` 或 `Later` | `horizon` |
| 3 实现情况 | 工作类别，取 `categories` 的键 | `category` |
| 3 实现情况 | 排在这个时段的理由 | `reason` |
| 3 实现情况 | 大小，`S`、`M` 或 `L`，用来算贡献（[项目管理](../8_Project_Management/README.md) 第 4 节）；三个人还没定时不填 | `size` |
| 3 实现情况 | 依赖的需求编号 | `depends` |
| 3 实现情况 | 下一步、交付物、验收标准 | `actions`、`deliverables`、`acceptance` |
| 4 谁负责 | 负责结果的岗位，只能有一个 | `A` |
| 4 谁负责 | 做的人、业务验收岗位 | `R`、`acceptor` |
| 4 谁负责 | 征求意见的人、知会的人 | `C`、`I` |
| 4 谁负责 | 单条需求的最低人员（管理建议，不能相加）、需要的专业 | `staffing`、`expertise` |
| 5 对应代码 | 代码、测试的路径 | `evidence` 的 `code`、`tests` |
| 5 对应代码 | 文档的路径、C4 component、数据架构编号 | `evidence` 的 `docs`、`c4`、`data` |

`code` 写直接实现这个功能的文件，不写只是被它调用的公用代码。计划、提议、待确认的需求写以后要改的文件。图上只画到代码模块（`src/` 的 C2 container、`strategy/`、`infra/`、`tests/`），由路径自动归类。

各状态的含义如下：

- **implemented 已实现**：代码、测试都在，按文档的方式工作。
- **partial 部分实现**：核心有了，文档或计划里写的部分还缺。
- **planned 计划**：计划文件里已排好 PR，还没写代码。
- **proposed 提议**：本文新提议，仓库里没有计划。
- **confirm 待确认**：需要管理层先决定，或证据不足。

需求以外的键如下：

- **capabilities**：11 个 pillar 的编号、名称、分组和概述，`stage_name` 是图上第一列的列名，`stages` 是阶段的顺序，`parts` 是各部分的顺序。
- **roles**：11 个岗位的编号、对应的仓库岗位、技能、评价方式、人员建议和招聘优先级。`repo` 是 `docs/2_Core_Entity/Role_Entity/roles.csv` 里的岗位名；仓库只分 4 个岗位，这里分得更细，用来排人员和招聘，例如 Developer、Data Engineer、DevOps、AI / ML Engineer 的 `repo` 都是 Ops。
- **work_packages**：工作包，每个列出需求、负责岗位、人员和交付物；每条需求至少在一个工作包里。
- **dependency_views**：每张依赖图包含的需求，箭头由各需求的 `depends` 画出。
- **use_cases**：UML 用例图的参与者和用例。
- **examples**：案例 A（News Reading Agent）和案例 B（研究数据集选择）。
- **candidates_checked**：任务书列出的候选能力和仓库里已有的东西。
- **discrepancies**、**assumptions**、**questions**：文档和代码的不一致、本文的假设、要管理层回答的问题。
- **exec_summary**、**team_models**：管理层摘要和四种人员算法。

## 3. 更新和重新生成

改需求时只改 `requirements.yaml`，再在仓库根目录运行：

```bash
make functional-requirements            # 校验，再写 F1、F2 的图和岗位图，不写演示
make functional-requirements PREVIEW=1  # 同时把每页 PNG 写进 render/.preview/，用来检查排版
```

- 新增需求时在对应能力的最后一个序号后面加一，编号不重用。
- 新增能力时加在 `capabilities` 最后，会多生成一张 F2 图；插在中间会改变后面的 pillar 编号和文件名。
- 需求做完以后把 `status`、`deploy` 改成新的状态，并把 `meta.assessed_commit`、`meta.assessed_date` 改成核对时的 commit 和日期。
- 状态变了以后检查 `exec_summary` 和 `roles` 里的文字，它们是手写的，不会自动更新。

## 4. 校验规则

校验规则指 `render/build.py` 在生成之前对登记表做的检查，有一条不通过就停下并列出全部问题，不写任何文件：

- 编号唯一，编号里的能力和 `cap` 一致。
- `stage` 取所属能力的 `stages` 里的值；`part` 取 `parts` 里的值，能力没有 `parts` 时不能填。
- `A` 是一个已登记的岗位；`A` 可以同时在 `R` 里，不能同时在 `C`、`I` 里。
- `R`、`C`、`I`、`user`、`acceptor` 都是已登记的岗位。
- `status`、`deploy`、`horizon`、`category` 都是已定义的键。
- `behaviour` 以「系统应」开头；每条需求都有下一步；计划、提议和待确认的需求都有验收标准。
- `depends` 里的需求都存在，而且没有环。
- `evidence` 里的文档、代码、测试路径都在仓库里；代码和测试路径都属于一个代码模块（`build.py` 的 `MODULES`）。
- 每条需求至少在一个工作包里；工作包、依赖图、用例图和候选能力引用的需求都存在。
