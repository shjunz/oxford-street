# CI/CD：岗位和 PR 检查

本文件夹说明每个岗位能改哪些代码、改了要找谁、PR 检查什么，给所有要改这个项目的人用。本文分为 3 部分：

1. 岗位和文件夹
2. 改代码找谁
3. PR 检查什么

## 1. 岗位和文件夹

岗位指负责一类业务和代码的角色，登记在 [roles.csv](../2_Core_Entity/Role_Entity/roles.csv)，每个岗位一个文件夹：

| 文件夹 | 岗位 | 现在是谁 | 管什么 |
| --- | --- | --- | --- |
| [0_Account_Owner](0_Account_Owner/) | Account Owner | zsj | IBKR 账户、出入金、真实资金的最终决定 |
| [1_Researcher_PM](1_Researcher_PM/) | Researcher & PM | zsj | 数据、因子和策略研究、回测；策略设定、上线和修订、资金配比 |
| [2_Risk_Trader](2_Risk_Trader/) | Risk & Trader | gzh | 下单前检查、回撤、对账、收益归因；订单、换月、成交质量、人工干预 |
| [3_Ops](3_Ops/) | Ops | llx | 需求优先级、模块边界和接口、平台代码、CI、部署和监控 |

每个文件夹里的内容相同：

- **data.svg**：该看哪些数据，什么时候看，文件在哪。第一次来先看这张。
- **code.svg**：能改哪些代码，改了找谁。

谁提出了什么、谁在做什么、每个人的贡献，2027-01-01 起按人放在 [8_Project_Management](../8_Project_Management/README.md)。

另外有一张跨岗位的图：[ci-cd-overview.svg](ci-cd-overview.svg) 是一次功能更新从提需求到上线后确认的 8 步。

## 2. 改代码找谁

每个代码文件只有一个负责岗位：规则由它定，结果错了找它。改之前打开自己文件夹的 `code.svg`，按下表做：

| 你要改的 | 怎么做 |
| --- | --- |
| 自己负责的文件，只改内部写法 | 直接改 |
| 自己负责的文件，改了计算规则、输出字段或函数接口 | 先告诉 `code.svg` 右边一列的岗位，他们在用这个文件的结果 |
| 别人负责的文件 | 先找负责人，由他改，或者你改、他批准 |
| 没有登记负责岗位的代码、`infra/`、`.github/`、`.claude/`、`Makefile` | 归 Ops |
| `8_Project_Management/` 里别人的文件夹 | 先问那个人 |
| README、其他文档 | 谁都可以改 |

`tests/3_unit_test/` 里的测试和它测的代码归同一个岗位。不管改什么，每个 PR 都由 llx 批准后合并。

谁写了代码不影响归谁负责，只记在 [8_Project_Management](../8_Project_Management/README.md) 的贡献表里。

## 3. PR 检查什么

### 3.1 自己要做的

- **改代码前**：读对应的架构文档，用 GitNexus `impact` 查影响范围，在 PR 描述里写明风险等级；HIGH、CRITICAL 先停下说明。`UNKNOWN` 或调用方为空时用文本搜索确认。
- **提交前**：`uv run pytest` 全部通过；用 GitNexus `detect_changes`（scope all）核对改到的符号和流程，结果带 `partial` 或 `truncated` 时重跑。交易相关的验证只在 dev 的 paper 账户做。
- **待办和贡献**：按 [Project_Management.md](../../.claude/rules/Project_Management.md) 更新想法、草案、`next_update.md` 和 `contribution.md`。
- **文档和图**：按 [architecture-docs.md](../../.claude/rules/architecture-docs.md) 第 2 节依次更新，不手改生成的文件。C1、C2 只在 llx 明确同意时才改。
- **Schema**：运行记录的格式变了，就同步改 `docs/3_architecture/Data_architecture/D3_physical/schemas/`，并让 `tests/2_integration_test/test_record_schemas.py` 通过。
- **成本**：改到数据量、模型、调用次数或 AWS 资源时，同步更新 Infra README 第 6 节的费用。
- **合并后**：运行 `make gitnexus` 重建索引。

### 3.2 CI 自动检查的

CI 指 GitHub 在每个 PR 上自动运行的检查，写在 `.github/workflows/`。合并进 `main`，并在 GitHub 的 `main` 分支设置里设成必须通过以后，才会拦下 PR。

| 检查 | 做什么 | 现在 |
| --- | --- | --- |
| 测试（`ci.yml`） | 分 3 组跑 `pytest`，再跑一次 `cdk synth`；不登录 AWS，不用密钥 | 已写好，等合并进 `main` |
| PR 批准（[CODEOWNERS](../../.github/CODEOWNERS)） | 每个 PR 都要 llx（`Liangxiao-LI`）批准。GitHub 不让作者批准自己的 PR，所以 llx 的 PR 由仓库所有者 zsj 看过后用 ruleset 的 bypass 合并 | 已写好，等合并并在 `main` 的设置里打开"Require review from Code Owners" |
| 负责岗位批准（`role-scope.yml`） | PR 改到别人负责的文件时不通过，负责人批准后自动变成通过；又推了新 commit 要重新批准。归属规则同第 2 节 | 停用；gzh 的 GitHub 用户名填进 roles.csv 后，把仓库变量 `ROLE_SCOPE_ENABLED` 设成 `true` |

负责岗位批准用来防误改，防不住故意绕过：能推 branch 的人也能改 workflow，但改动会显示在 PR 里。只确认结果的岗位（例如基金报告的 Account Owner）不自动检查，靠自己先联系。

本文件夹的图都由 `make role-diagram` 生成，不手改；每张图读哪些来源写在 `render/` 里对应脚本的开头。它也检查 `8_Project_Management/` 的格式，不对就报错停下。
