# F4 功能需求与产品路线图

本文说明 F4 功能需求的文件、登记表字段和更新方法，给要改需求、看路线图的管理层、研究员、开发者和新员工用。本文按文件、登记表、更新和校验分为 4 部分：

1. 文件
2. 登记表字段
3. 更新和重新生成
4. 校验规则

## 1. 文件

文件指本文件夹和 `docs/6_presentation/` 里由同一份登记表生成的图和演示。`requirements.yaml` 是唯一的来源，其他文件都由 `render/build.py` 从它生成，不手改：

| 文件 | 内容 | 来源 |
| --- | --- | --- |
| `requirements.yaml` | 需求登记表：能力、需求、工作包、依赖图、案例、不一致、假设、问题 | 手写 |
| `F1-capability-map.svg` | 业务能力地图：12 个能力，每条需求一个色块 | 生成 |
| `F1-capability-heatmap.svg` | 能力 × 实现状态、能力 × 部署状态的条数 | 生成 |
| `F2-functional-requirements.svg` | 全部需求按能力排开，颜色是实现状态 | 生成 |
| `F3-gap-ownership-matrix.svg` | 每条需求的 RACI、实现状态、时段、还缺什么 | 生成 |
| `F4-product-roadmap.svg` | Now / Next / Later 三列工作包 | 生成 |
| `F4-dependencies.svg` | 四张需求依赖图 | 生成 |
| `docs/6_presentation/Functional requirement.pdf` | 16:9 演示，7 部分加附录 | 生成 |
| `render/build.py` | 校验登记表并生成上面的图和演示 | 手写 |

演示的状态以登记表 `meta.assessed_commit` 写的 commit 为准。部署状态没有登录 AWS 核实，取自 Infra 文档、CDK 代码和计划里的部署记录。

## 2. 登记表字段

登记表字段指 `requirements.yaml` 里每条需求的键。每条需求占 `requirements` 下的一项：

| 信息 | 字段 |
| --- | --- |
| 编号，`FR-<能力>-<序号>`，给出后不再改 | `id` |
| 所属能力，取 `capabilities` 的 `id` | `cap` |
| 中文名、英文名 | `name`、`en` |
| 主要使用者，取 `roles` 的 `id` | `user` |
| 目标 | `objective` |
| 预期行为，以「系统应」开头 | `behaviour` |
| 实现状态，取 `statuses` 的键 | `status` |
| 部署状态，取 `deploy` 的键 | `deploy` |
| 现有限制、还缺什么、为什么重要 | `limits`、`gap`、`why` |
| 负责结果的岗位，只能有一个 | `A` |
| 做的人、征求意见的人、知会的人 | `R`、`C`、`I` |
| 业务验收岗位 | `acceptor` |
| 单条需求的最低人员（管理建议，不能相加） | `staffing` |
| 需要的专业 | `expertise` |
| 下一步、交付物、验收标准 | `actions`、`deliverables`、`acceptance` |
| 依赖的需求编号 | `depends` |
| 时段，`Now`、`Next` 或 `Later` | `horizon` |
| 工作类别，取 `categories` 的键 | `category` |
| 排在这个时段的理由 | `reason` |
| 证据：文档、代码、测试的路径，C4 component，数据架构编号 | `evidence` |

各状态的含义如下：

- **implemented 已实现**：代码、测试都在，按文档的方式工作。
- **partial 部分实现**：核心有了，文档或计划里写的部分还缺。
- **planned 计划**：计划文件里已排好 PR，还没写代码。
- **proposed 提议**：本文新提议，仓库里没有计划。
- **confirm 待确认**：需要管理层先决定，或证据不足。

需求以外的键如下：

- **roles**：10 个岗位的编号、对应的仓库验收岗位、技能、评价方式、人员建议和招聘优先级。Data Engineer、DevOps、AI / ML Engineer 在 `docs/2_Core_Entity/roles.csv` 里没有，现在由 Quant Developer 兼任。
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
make functional-requirements            # 校验，再写 SVG 和 PDF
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
- `evidence` 里的文档、代码、测试路径都在仓库里。
- 每条需求至少在一个工作包里；工作包、依赖图、用例图和候选能力引用的需求都存在。
