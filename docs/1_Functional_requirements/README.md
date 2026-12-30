# 功能需求

本文说明功能需求的文件、登记表字段和更新方法，给要改需求、看实现情况的管理层、研究员、开发者和新员工用。本文按文件、登记表、更新和校验分为 4 部分：

1. 文件
2. 登记表字段
3. 更新和重新生成
4. 校验规则

## 1. 文件

文件指由同一份登记表 `requirements.yaml` 生成的图和演示。每条需求按五条线看，每条线回答一个问题：

| 线 | 回答的问题 | 文件 |
| --- | --- | --- |
| 总表 | 一条需求的五条线放在一行 | [F0-overview.svg](F0-overview.svg) |
| 1 需求 | 要达到什么目标，为什么重要 | [F1_Requirement/](F1_Requirement/)：F1-1 能力地图，F1-2-1 到 F1-2-4 按能力分组写每条需求的目标和理由 |
| 2 功能 | 系统应该做什么 | [F2_Function/](F2_Function/)：F2-1 功能地图，F2-2 每个功能的行为 |
| 3 实现情况 | 做到哪一步，还缺什么 | [F3_Status/](F3_Status/)：F3-1 状态条数，F3-2 每条需求的限制、缺口、下一步 |
| 4 谁负责 | 谁负责、谁动手做、谁验收 | [role-owner.svg](../2_Core_Entity/Role_Entity/role-owner.svg) |
| 5 对应代码 | 在哪些代码模块里 | [role-code.svg](../2_Core_Entity/Role_Entity/role-code.svg) |

其他文件如下：

- **编号**：图上把 `FR-DATA-001` 简写成 `DATA-001`，登记表和其他文档写全称。
- **requirements.yaml**：需求登记表，唯一手写的来源。图和演示都从它生成，不手改。
- **render/build.py**：校验登记表，生成 F0–F3 的图和两份演示。第 4、5 条线的图由 `docs/2_Core_Entity/Role_Entity/render/role-map.py` 生成。
- **演示**：在 [docs/6_presentation/](../6_presentation/) 里，`functional-requirements` 是 16:9 的完整材料，`roadmap` 是路线图和四张依赖图。文件名带内容最后一次改变的日期。

状态以登记表 `meta.assessed_commit` 写的 commit 为准。部署状态没有登录 AWS 核实，取自 Infra 文档、CDK 代码和计划里的部署记录。

## 2. 登记表字段

登记表字段指 `requirements.yaml` 里每条需求的键，按五条线的顺序排列。每条需求占 `requirements` 下的一项：

| 线 | 信息 | 字段 |
| --- | --- | --- |
| 1 需求 | 编号，`FR-<能力>-<序号>`，给出后不再改 | `id` |
| 1 需求 | 所属能力，取 `capabilities` 的 `id` | `cap` |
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

- **roles**：10 个岗位的编号、对应的仓库验收岗位、技能、评价方式、人员建议和招聘优先级。Data Engineer、DevOps、AI / ML Engineer 在 `docs/2_Core_Entity/Role_Entity/roles.csv` 里没有，现在由 Quant Developer 兼任。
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
make functional-requirements            # 校验，再写 F0–F3 的图、两份演示和两张岗位图
make functional-requirements PREVIEW=1  # 同时把每页 PNG 写进 render/.preview/，用来检查排版
```

- 新增需求时在对应能力的最后一个序号后面加一，编号不重用。
- 需求做完以后把 `status`、`deploy` 改成新的状态，并把 `meta.assessed_commit`、`meta.assessed_date` 改成核对时的 commit 和日期。
- 状态变了以后检查 `exec_summary` 和 `roles` 里的文字，它们是手写的，不会自动更新。

## 4. 校验规则

校验规则指 `render/build.py` 在生成之前对登记表做的检查，有一条不通过就停下并列出全部问题，不写任何文件：

- 编号唯一，编号里的能力和 `cap` 一致。
- `A` 是一个已登记的岗位；`A` 可以同时在 `R` 里，不能同时在 `C`、`I` 里。
- `R`、`C`、`I`、`user`、`acceptor` 都是已登记的岗位。
- `status`、`deploy`、`horizon`、`category` 都是已定义的键。
- `behaviour` 以「系统应」开头；每条需求都有下一步；计划、提议和待确认的需求都有验收标准。
- `depends` 里的需求都存在，而且没有环。
- `evidence` 里的文档、代码、测试路径都在仓库里；代码和测试路径都属于一个代码模块（`build.py` 的 `MODULES`）。
- 每条需求至少在一个工作包里；工作包、依赖图、用例图和候选能力引用的需求都存在。
