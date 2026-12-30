# CI/CD：岗位、待办和贡献

本文件夹说明每个岗位负责什么、还有什么没做完、谁做完了什么，给所有要改这个项目的人用。本文按岗位、修改权限、规范、执行顺序和检查分为 6 部分：

1. 岗位和文件
2. 谁可以改哪一份 next_update
3. next_update 的规范
4. 跨岗位的执行顺序
5. 每个 PR 都要做的事
6. 生成和检查

## 1. 岗位和文件

岗位指负责一类业务或技术结果的角色，登记在 [roles.csv](../2_Core_Entity/Role_Entity/roles.csv)。谁担任哪个岗位写在 [people.csv](people.csv)，一个人可以兼几个岗位。

| 文件夹 | 岗位 | 现在是谁 | 管什么 |
| --- | --- | --- | --- |
| [0_Account_Owner](0_Account_Owner/) | Account Owner | zsj | IBKR 账户、出入金、真实资金的最终决定 |
| [1_Researcher](1_Researcher/) | Researcher | zsj | 数据需求、因子和策略研究、回测和成本假设的方法 |
| [2_PM](2_PM/) | Portfolio Manager | zsj | 策略设定、上线和修订、资金配比 |
| [3_Risk](3_Risk/) | Risk | gsh | 下单前检查、回撤、对账；独立核对每日仿真、盈亏和归因 |
| [4_Trader](4_Trader/) | Trader | gsh | 订单、换月、成交质量、人工干预 |
| [5_Ops](5_Ops/) | Product Manager | llx | 需求登记表：优先级、时段、实现情况 |
| [5_Ops](5_Ops/) | Architect | llx | 模块边界、接口和字段，验收 Developer 负责的需求 |
| [5_Ops](5_Ops/) | Developer | llx | 写代码和测试、CI、部署、监控，包括 Data Engineer、DevOps、AI / ML Engineer |

`PM` 只指 Portfolio Manager，Product Manager 写全称。每个文件夹里的文件相同：

- **owner.svg**：这个岗位参与哪些需求，每条由谁负责、谁动手做、谁验收。
- **code.svg**：同一批需求对应哪些代码模块。
- **next_update/next_update.md**：还没做完的事，只有这一份。
- **next_update/history/**：做完的事，一个改动一个文件。

`5_Ops` 的两张图各分 3 个 section：Product Manager 的列出全部需求和没做完的需求，Architect 的 `code.svg` 列出改一个模块的接口会影响哪些模块、要告诉哪些岗位。

本文件夹里还有两张跨岗位的图：

- **[ci-cd-overview.svg](ci-cd-overview.svg)**：一次功能更新从提需求到上线后确认的 8 步，每步由哪个岗位做、现在是手动还是自动。
- **[contribution-overview.svg](contribution-overview.svg)**：每个 pillar 完成了哪些功能目标，是谁完成的。

## 2. 谁可以改哪一份 next_update

每一份由担任这个岗位的人维护，别人要改时提 PR，由这个人批准。规则写在 [.github/CODEOWNERS](../../.github/CODEOWNERS)，在 GitHub 的 `main` 分支设置里打开"Require review from Code Owners"以后才生效。

GitHub 不允许作者批准自己的 PR，所以每个文件夹登记两个人，另一个人负责批准。

## 3. next_update 的规范

规范指 `next_update.md` 和 `history/` 里每个文件的固定格式，6 个岗位相同。

### 3.1 一件事怎么往前走

一件事按下面的顺序移动，始终只出现在一个地方：

1. **想法**：想到就加一行，不用想清楚。
2. **已确认，等着做**：决定要做以后，按第 3.3 节的格式写完整。
3. **进行中**：开始写代码，或者已经部署、还在等检查结果。
4. **history/**：上线后检查也通过，移成一个单独的文件，写上贡献。

放在哪个岗位的文件里，看谁对结果负责；只改技术实现、不改业务规则的放 `5_Ops`。需要别的岗位配合时写在"谁做"里，不重复建。

### 3.2 next_update.md 的结构

```markdown
# <岗位>：next_update

- **负责人**：<people.csv 的简称>
- **最后更新**：YYYY-MM-DD

## 1. 想法

| 日期 | 想法 | 谁提的 | 需求编号 |
| --- | --- | --- | --- |

## 2. 已确认，等着做

## 3. 进行中
```

### 3.3 一个改动的格式

第 2、3 节里的每个改动都写这 8 项，不适用的写"无"。长的设计放在后面的 `#### 设计` 里：

```markdown
### <改动名称>

- **需求编号**：<FR-…；没有对应需求写"无">
- **谁做**：<岗位；几个岗位时写明各做什么>
- **为什么改**：<现在怎样，改完以后怎样>
- **范围和接口**：<改哪些模块；接口或字段变了，会影响哪些岗位；要不要部署>
- **待决定**：<问题，谁来定>
- **步骤**：<每步对应一个能单独合并的 PR>
- **验收标准**：<能判断对错的条件>
- **大小**：<S = 1 分 / M = 3 分 / L = 8 分，开工前由负责人和验收人商定；没定写"待商定">
```

### 3.4 history 里一个文件的格式

文件名是 `YYYY_MM_DD_<英文短名>.md`，日期是做完那天。做完以后不再改内容，只补确认人：

```markdown
# <改动名称>

| 项目 | 内容 |
| --- | --- |
| 负责岗位 | <岗位> |
| 完成日期 | YYYY-MM-DD |
| 上线 | <commit、image、上线后检查的结果；没有部署写"无"> |
| 大小 | <S = 1 分 / M = 3 分 / L = 8 分> |
| 确认人 | <people.csv 的简称，不能是贡献人；还没确认写"待确认"> |

## 1. 做了什么

<从 next_update.md 移过来的内容，加上最后的决定>

## 2. 贡献

| 需求编号 | 谁 | 做了什么 | 占比 | 证据 |
| --- | --- | --- | --- | --- |
| <FR-…> | <简称> | <一句话；研究、设计、开发、验收、运营都算> | 60% | <PR、commit 或报告> |
| <FR-…> | <简称> | <一句话> | 40% | <链接> |
```

- **占比**：同一个文件里，每条需求的占比合计 100%。
- **不写金额**：仓库是公开的（AD-42）。这里只写简称和占比，分成比例、金额和真实姓名放在私有的地方。
- **起点**：2026-12-30 以前做完的功能记在 [2026_12_30_baseline.md](5_Ops/next_update/history/2026_12_30_baseline.md)。

## 4. 跨岗位的执行顺序

执行顺序指几个岗位的改动之间先做哪个，按 2026-12-26 定的交错顺序排。

1. **先查部署结果**：各岗位"进行中"里的核对。
2. **再做期货 PR 5–9**：PR 5、6 在 Risk，PR 7 在 Researcher，PR 8、9 在 Trader。PR 5 改账户快照时顺手加上 IBKR 应计利息，基金 Scorecard 就不用再改账户代码；PR 6 的 Flex 对账也用来核对每月入账的利息。
3. **最后做基金 Scorecard**（Account Owner，PR 12–14）：用到期货 PR 5、6 的结果。
4. **还没排进顺序的**：按调仓时间点运行（Researcher）、架构评审 7.2–7.6（Ops）和其他条目，开始前再定。7.2 影响下单安全，建议排在按调仓时间点运行之前。
5. **Agent PR 3**（Ops）：不改交易代码，和上面几项没有先后依赖。

PR 编号沿用原来的计划：期货 PR 来自 12-25 的计划，Scorecard PR 来自 12-26 的计划，日内 PR 来自 12-24 的设计草案。

## 5. 每个 PR 都要做的事

每个 PR 都要做的事指所有岗位的改动在开始和结束时都要做的检查。

- **改代码前**：读对应的架构文档（`.claude/rules/architecture-docs.md` 第 1 节）。对每个要改的函数、类用 GitNexus `impact` 查调用方和所属流程，在 PR 描述里写明风险等级；HIGH、CRITICAL 先停下说明。结果是 `UNKNOWN` 或调用方为空时，用文本搜索确认，不当作没有影响。
- **提交前**：用 GitNexus `detect_changes`（scope all）核对这次改到的符号和流程是否都是预期的，结果带 `partial` 或 `truncated` 时重跑。
- **next_update**：做完的移进 `history/` 并写上贡献，只做了一部分的改成还剩什么，新遇到的问题加进对应岗位。
- **需求登记表**：实现状态变了，就更新 [requirements.yaml](../1_Functional_requirements/requirements.yaml)。
- **Schema**：运行记录的格式变了，就同步改 `docs/3_architecture/Data_architecture/D3_physical/schemas/`，并让 `tests/integration_test/test_record_schemas.py` 通过。
- **图**：发现图本身画错了，在同一个 PR 里改图；C1、C2 只在 Architect 明确同意时才改。不手改生成的文件，生成出错时修文档或代码，不绕过检查。
- **架构文档**：按 `.claude/rules/architecture-docs.md` 同步，运行对应的 `make diagrams`、`make data-diagrams`、`make infra-diagrams`、`make test-diagrams`。
- **成本**：改到数据量、模型、调用次数或 AWS 资源时，同步更新 Infra README 第 6 节的费用。
- **报告样例**：改到回测报告、每日仿真、实盘报告、投资人报告或两个 dashboard 的格式时，用 strategy_example 的数据重新生成 `docs/4_Deployed_Schedule/report_example/` 里对应的样例。
- **测试**：`uv run pytest` 全部通过；交易相关的验证只在 dev 的 paper 账户做。
- **演示**：`docs/6_presentation/` 里的演示随 PR 更新，来源变了就运行 `make presentation`、`make functional-requirements`；`archive/` 里的不改。
- **合并后**：运行 `make gitnexus` 重建索引。

## 6. 生成和检查

图都由 `make role-diagram` 生成（`make functional-requirements` 也会运行它），不手改：

- **owner.svg、code.svg**：来源是 [requirements.yaml](../1_Functional_requirements/requirements.yaml)。改负责人时改 `A`、`R`、`acceptor`，改对应代码时改 `evidence` 的 `code`、`tests`。每个代码文件由谁验收见各模块 README 的"谁验收哪个 component"表。
- **ci-cd-overview.svg**：条数和验收岗位从 requirements.yaml、workspace.dsl 读取，步骤写在 `render/ci-cd.py` 里，和 [I2 计算](../3_architecture/Infra_architecture/I2_Compute/README.md) 第 4 节的发布流程一起改。
- **contribution-overview.svg**：贡献从各岗位的 `history/` 读取，实现状态从 requirements.yaml 读取。一条需求出现在几个文件里时，取各文件占比的平均。

生成贡献图前会先检查，任何一项不通过就报错停下：

- 6 份 `next_update.md` 都在，都有第 3.2 节的三个章节，每个改动都写了 8 项。
- `history/` 里每条需求的占比合计 100%，写了证据，贡献人在 people.csv 里，确认人不是贡献人。
- requirements.yaml 里每条"已实现"的需求都有贡献记录。
