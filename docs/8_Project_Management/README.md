# 项目管理：想法、草案、代码和贡献

本文件夹记下谁提出了什么、方案写到哪了、谁在写代码、每个人做完了多少，给三个人讨论和分工用。本文分为 4 部分：

1. 一件事怎么往下走
2. 去哪里看
3. 先做哪个
4. 贡献怎么算

## 1. 一件事怎么往下走

一件事依次经过三个文件夹，每个文件夹里按人分成 `llx/`、`zsj/`、`gzh/`：

1. **[idea/](idea/)**：想到就写一行，不用想清楚。归最先提出的人，按 git 历史或讨论记录查。
2. **[Draft/](Draft/)**：决定要做以后写成详细的草案，一个改动一个文件，还没写代码，拿给大家讨论。
3. **[code_next_update/](code_next_update/)**：开始写代码以后，草案移进写代码的人的 `next_update.md`；上线后检查也通过，再移进 `archive/`。

每个人在三个文件夹里各有一个 `archive/`，做完的都放进去：想法做完时移那一行，草案在开始写代码时移整个文件，代码和部署在检查通过时移成一份记录。`archive/` 里的内容不再改。

归谁只看是谁做的，不看属于哪个岗位。岗位管的是谁来批准和验收，见 [5_CICD](../5_CICD/README.md)。完整的规则和格式见 [Project_Management.md](../../.claude/rules/Project_Management.md)。

## 2. 去哪里看

| 要看什么 | llx | zsj | gzh |
| --- | --- | --- | --- |
| 想法 | [idea](idea/llx/idea.md) | [idea](idea/zsj/idea.md) | [idea](idea/gzh/idea.md) |
| 草案 | [Draft](Draft/llx/) | [Draft](Draft/zsj/) | [Draft](Draft/gzh/) |
| 轮到我做什么、正在做什么 | [next_update](code_next_update/llx/next_update.md) | [next_update](code_next_update/zsj/next_update.md) | [next_update](code_next_update/gzh/next_update.md) |
| 已经做完、收起来的 | [想法](idea/llx/archive/)、[草案](Draft/llx/archive/)、[代码](code_next_update/llx/archive/) | [想法](idea/zsj/archive/)、[草案](Draft/zsj/archive/)、[代码](code_next_update/zsj/archive/) | [想法](idea/gzh/archive/)、[草案](Draft/gzh/archive/)、[代码](code_next_update/gzh/archive/) |
| 想法的贡献 | [contribution](idea/llx/contribution.md) | [contribution](idea/zsj/contribution.md) | [contribution](idea/gzh/contribution.md) |
| 草案的贡献 | [contribution](Draft/llx/contribution.md) | [contribution](Draft/zsj/contribution.md) | [contribution](Draft/gzh/contribution.md) |
| 代码和部署的贡献 | [contribution](code_next_update/llx/contribution.md) | [contribution](code_next_update/zsj/contribution.md) | [contribution](code_next_update/gzh/contribution.md) |

[contribution-overview.svg](contribution-overview.svg) 画出每条需求的四个阶段分别是谁做的，和每个人的得分。

## 3. 先做哪个

改动之间按下面的顺序做（2026-12-26 定）。PR 编号沿用原来的计划：期货 PR 来自 12-25 的计划，Scorecard PR 来自 12-26 的计划，日内 PR 来自 12-24 的设计草案。

1. **先查部署结果**：各人"进行中"里的核对。
2. **再做期货 PR 5–9**：PR 5 改账户快照时顺手加上 IBKR 应计利息，基金 Scorecard 就不用再改账户代码；PR 6 的 Flex 对账也用来核对每月入账的利息。
3. **最后做基金 Scorecard PR 14、15**：用到期货 PR 5、6 的结果。PR 12、13 不依赖期货 PR，2026-12-30 决定提前做，已写完、等验收。
4. **还没排进顺序的**：按调仓时间点运行、架构评审 7.2–7.6 和其他草案，开始前再定。7.2 影响下单安全，建议排在按调仓时间点运行之前。
5. **Agent PR 3**：不改交易代码，和上面几项没有先后依赖。

## 4. 贡献怎么算

贡献按每条需求的 4 个阶段算，看每个阶段是谁做的：

**一个人的得分 = 需求大小 × 阶段权重 × 他在这个阶段的占比**

| 阶段 | 权重（建议值，三个人还没定） | 做什么 | 做完的标志 |
| --- | --- | --- | --- |
| 想法 | 10% | 发现问题，说明为什么值得做 | 写进 `idea.md`，并决定要做 |
| 草案 | 25% | 写范围、接口、验收标准和设计 | 范围和验收标准写完，"待决定"都定了 |
| 代码 | 40% | 写代码和测试 | PR 合并，测试通过，需求的 `status` 是 `implemented` |
| 部署 | 25% | 部署、上线后检查 | 检查通过，需求的 `deploy` 是 `prod` 或 `prod_paper` |

- **需求大小**：S = 1 分、M = 3 分、L = 8 分，写在 [requirements.yaml](../1_Functional_requirements/requirements.yaml) 每条需求的 `size`；没定的暂按 1 分算。
- **做完一步算一步**：改动还没全部做完，也可以先记做完的阶段。只做了一部分的代码和部署不计分；需求的 `status` 是 `proposed`、`confirm` 时还没决定要做，想法先记名字、不计分。
- **没有部署这一步的需求**：`deploy` 是 `local`、`manual`、`external` 的，部署的权重按比例分给其他三个阶段。
- **占比**：由一起做的人商定，不按 commit 数或代码行数算。只有起点记录没有商定过，按 git 的行数算。几个改动记了同一条需求的同一个阶段时，取平均。
- **谁来核对**：贡献表和代码在同一个 PR 里，批准 PR 的人一起看；有异议在 PR 里改。
- **运行维护**：看运行结果和告警、修线上问题、重新部署，都算在 FR-INFRA-007 一条需求里。以后上了真实资金、工作变多时，把它的大小调大。
- **仓库管理**：整理文件夹、规则、文档、分工和贡献表，都算在 FR-INFRA-008 一条需求里；自动测试和 PR 检查仍算 FR-INFRA-001。
- **不写金额**：仓库是公开的（AD-42）。这里只写简称、占比和得分，分成比例、金额和真实姓名放在私有的地方。
- **起点**：2026-12-30 以前做完的功能，"改动"一列写"2026-12-30 起点"，说明见 [2026_12_30_baseline.md](code_next_update/llx/archive/2026_12_30_baseline.md)。
- **想法按 git 重新核对过**（2027-01-01）：research_spec 里最早由 zsj 提交的主题，对应的 6 条需求（FR-RES-003、FR-RES-004、FR-RES-005、FR-SIM-003、FR-SIM-005、FR-PORT-001）从 llx 改记为 zsj 的想法，llx 已同意。
