# Ops（Product Manager、Architect、Developer）：next_update

本文放 Ops 还没做完的事，做完一件就移进 [history/](history/)。格式和规则见 [5_CICD](../../README.md) 第 3 节。

- **负责人**：llx
- **最后更新**：2026-12-30

## 1. 想法

想法指还没决定做不做的事，一行一条，随时可以加。

| 日期 | 想法 | 谁提的 | 需求编号 |
| --- | --- | --- | --- |
| 2026-12-30 | PR 自动请负责岗位 review（`role-scope` 现在只拦下，不通知） | llx | FR-INFRA-001 |
| 2026-12-30 | CD：有人批准后自动部署，只在收盘后或周末 | llx | FR-INFRA-001 |
| 2026-12-30 | I1 的 Ⓔ Ⓣ 线：IGW 到 Internet 的线贴着 ECS cluster 的右边往下走。试过两种排法都更乱，暂时不改（`Infra_architecture/I1-network.puml`） | llx | 无 |

## 2. 已确认，等着做

已确认指已经决定要做、还没开始的改动；"待决定"里的问题要在开工前定下来。

### 接入 Linear

- **需求编号**：无
- **谁做**：Developer；每个人自己登录
- **为什么改**：让三个人能在看板上看到谁在做什么。计划内容、决定和贡献以本文件夹为准，Linear 只从这里同步，不反向改
- **范围和接口**：不改 `src/`
- **待决定**：Linear 的 issue 前缀：git 历史里 OXQ 已经用到 OXQ-67，要先确认会不会重复
- **步骤**：
  1. 接入 Linear 官方 MCP，由 Developer 登录，先同步一个岗位试用；“想法”不同步，“已确认”以后才建 issue
  2. 给每条已确认的改动加上“Linear 编号”
  3. 接 GitHub 集成，branch 名或 PR 标题带 issue 编号，按 PR 状态更新 issue
- **验收标准**：一个岗位的已确认改动在 Linear 上都有对应的 issue，内容一致
- **大小**：待商定

### rebalance 运行中写公有 gold（架构评审 7.2）

- **需求编号**：FR-DATA-006
- **谁做**：Developer 写代码；Architect 验收
- **为什么改**：图上（Workflow_RB 的 RB3）RB3 里策略的 `data.py` 调用数据ETL，补齐本策略缺的数据，并写进公有 gold。问题是实盘路径依赖 IBKR 历史数据下载成功；公有 gold 有 data_update 和每个策略的 rebalance 两类写入方，只靠写锁避免冲突；策略包的取数代码带了副作用。
- **范围和接口**：rebalance 只读公有 gold，数据没到信号日时由 `data_freshness.py`（RB9）拦下，补数据只在 data_update 里做。影响下单安全，建议排在日内 PR 之前
- **待决定**：无
- **步骤**：动手前先对照代码确认评审的说法
- **验收标准**：C2、C3 的箭头和代码一致，测试全部通过
- **大小**：待商定

### `brokers/ibkr.py` 同时是券商 adapter 和账本（架构评审 7.3）

- **需求编号**：FR-OPS-005
- **谁做**：Developer 写代码；Architect 验收
- **为什么改**：图上（C3-live）`brokers/ibkr.py` 连接 IBKR，同时读写 IBKR 订单账本、成交账本、净值账本和持仓快照。问题是接第二家券商时要连账本逻辑一起重写，`Broker` Protocol 隔开的只是一半。
- **范围和接口**：账本读写拆成单独的文件，`brokers/ibkr.py` 只和 IBKR 通信。
- **待决定**：无
- **步骤**：动手前先对照代码确认评审的说法
- **验收标准**：C2、C3 的箭头和代码一致，测试全部通过
- **大小**：待商定

### 检查库里有撤单动作（架构评审 7.4）

- **需求编号**：FR-RISK-001
- **谁做**：Developer 写代码；Risk、Trader 验收
- **为什么改**：图上（C3-risk-pre-trade 的 `previous_round.py`）上一轮订单核对放在 Pre-trade 风控里，撤掉上一轮仍未成交的订单，rebalance 和 performance 都调用。问题是Pre-trade 风控的其他文件只做检查，这个文件会改变账户状态；收盘后的 performance 因此也有撤单能力。
- **范围和接口**：撤单部分搬到订单生成与提交，或单独成一个文件，Pre-trade 风控只留核对。
- **待决定**：无
- **步骤**：动手前先对照代码确认评审的说法
- **验收标准**：C2、C3 的箭头和代码一致，测试全部通过
- **大小**：待商定

### rebalance 里会先跑 performance（架构评审 7.5）

- **需求编号**：FR-PERF-001
- **谁做**：Developer 写代码；Architect 验收
- **为什么改**：图上（C3-live）Workflow_RB 的 RB6.1 里，`workflow/workflow_rb.py` 在 `strategy-pnl.csv` 没更新到信号日时，`--submit` 先调用 `workflow/workflow_pf.py` 的 `performance` 再读。问题是performance 出错时 rebalance 也停下，两个任务的失败连在一起。
- **范围和接口**：rebalance 不再调用 performance，只读已有的 `strategy-pnl.csv`；文件没更新到信号日时怎么处理还没定。
- **待决定**：`strategy-pnl.csv` 没更新到信号日时怎么处理，Risk 定
- **步骤**：动手前先对照代码确认评审的说法
- **验收标准**：C2、C3 的箭头和代码一致，测试全部通过
- **大小**：待商定

### 回测和实盘各留一份的文件（架构评审 7.6）

- **需求编号**：FR-SIM-002、FR-PERF-004
- **谁做**：Developer 写代码；Architect 验收
- **为什么改**：图上（C3-simulation、C3-risk-post-trade、C3-live）`performance_metrics.py`、`report_table.py` 在仿真交易和 Post-trade 风控里各有一份；`backtest_returns.py` 在仿真交易里写 `backtest-returns.csv`，在实盘交易里读，文件名常量两边各写一次。各留一份是因为实盘交易和仿真交易互不调用；`tests/unit_test/test_copies.py` 检查两份 `performance_metrics.py`、`report_table.py` 逐字相同，并检查实盘读回的正是回测写的 `backtest-returns.csv`，所以两边不会悄悄不一致，代价是每次要手动复制改动。已经定了每日仿真部署后删掉 `live/backtest_returns.py`，也定了回测指标改成调用 `src/oxs/research/eval/`。
- **范围和接口**：决定放在哪里以后，把这两个文件移到一个两边都能 import、又不属于实盘交易和仿真交易的共享库，删掉副本和 `test_copies.py` 的逐字比较；`backtest_returns.py` 在每日仿真部署后删掉（见 Risk 的 next_update），不另外合并。
- **待决定**：共享文件放在哪里，Architect 定：新建共享库（例如 `src/oxs/reporting/`，C2 多一个 container 和两根 Definition 箭头，策略研究保持“实盘不调用”）；放进策略研究（和 Researcher 的“回测复用研究的评价指标”合并，但 Post-trade 风控会 import 策略研究，要改 C2 上“研究阶段用的函数，实盘不调用”的说法）；或保持现状，`test_copies.py` 已经防止两份不一致，只接受手动复制的成本
- **步骤**：动手前先对照代码确认评审的说法
- **验收标准**：C2、C3 的箭头和代码一致，测试全部通过
- **大小**：待商定

### Agent PR 3：搬到 AgentCore Runtime

- **需求编号**：FR-AI-003
- **谁做**：Developer
- **为什么改**：把 graph 搬到 AgentCore Runtime 运行，`oxs-research` 只负责定时启动、读写数据和调用 Runtime。eu-west-2 支持 Runtime。目的是学习和展示 Amazon Bedrock AgentCore
- **范围和接口**：`src/oxs/agent_hypothesis`、`infra/`；C2 新增 AgentCore Runtime
- **待决定**：什么时候开始（可以和期货 PR 并行，也可以排在它们之后）；开工前同意 C2 的改动。都由 Architect 定
- **步骤**：先查清 Runtime 在账单里的 service 名，再写代码和部署
- **验收标准**：一次定时运行经 Runtime 完成，结果格式和 ECS 上一致；停用 `oxs-research-sg` 后不会再有 Runtime 调用
- **大小**：待商定

#### 设计

- **分工**：`oxs-research` 做 HY1、写摘要，再把当天有关新闻的 ID、`run_id` 和当天已花的费用发给 Runtime；Runtime 跑 graph，返回假设、批评和每次模型调用的记录；`oxs-research` 校验后写出（HY3）。
- **权限**：Runtime 用单独的 role，只能读工具用到的 S3 前缀、调用配置里的模型、写自己的日志，没有 S3 写权限；`oxs-research` 只加调用这一个 Runtime 的权限。
- **入口**：`oxs-agent` image 加 Runtime 的 HTTP 入口，和 ECS 用同一份 graph 代码。
- **审计**：费用上限和 `record_llm_call` 现在依赖同一个进程，搬过去以后由返回结果带回。Runtime 中途失败时，从它的日志补算当天已花的费用。
- **退路**：`config.yaml` 新增 `runtime: ecs | agentcore`，Runtime 出问题时改回 `ecs`。
- **架构**：新增 Runtime 会改 C2 和 Infra 图，C2 只在 Architect 明确同意后才改。

### 岗位改名的后续

- **需求编号**：无
- **谁做**：Developer
- **为什么改**：2026-12-30 `docs/` 换成新的岗位分法以后，`docs/` 之外还写着旧岗位名。新的岗位在 [roles.csv](../../../2_Core_Entity/Role_Entity/roles.csv)，每个岗位管什么见 [5_CICD](../../README.md) 第 1 节
- **范围和接口**：README、dashboard 文字、注释；不影响运行
- **待决定**：dashboard 文字单独部署一次 `oxs-ops`，还是和下一次 `oxs-ops` 的部署一起做；建议一起做
- **步骤**：见下面的清单
- **验收标准**：在 README 里搜索旧名字没有结果；CloudWatch 上第 04 节显示新名字
- **大小**：待商定

#### 设计

旧名字按下表换成新名字：

| 旧名字 | 新名字 |
| --- | --- |
| ETL / Researcher、ETL / Quant Researcher、Quant Researcher | Researcher |
| Strategy / Portfolio Manager | Portfolio Manager |
| Risk Analyst | Risk |
| Execution / Trader | Trader |
| Operations / Quant Developer、Quant Developer | Developer；讲模块边界、接口、`runtime`、`strategy_loader` 的验收时写 Architect |
| Simulation / Performance | 回测、成本假设写 Researcher；每日仿真、每日盈亏、实盘和仿真的归因写 Risk |

要改的地方如下：

- **各模块 README 的验收表**
  - **现在**：12 个 README 里 `component-owners` 标记之间的表还是旧岗位名：`strategy/`，`src/oxs/` 下的 `agent_hypothesis`、`broker_interface`、`etl`、`execution`、`live`、`research`、`risk/post_trade`、`risk/pre_trade`、`runtime`、`simulation`、`strategy_loader`。`workspace.dsl` 的岗位 tag 和 C3 图 2026-12-30 已经是新的，当时只改 `docs/`，所以跳过了写 README 的 `owners.py`。
  - **要改什么**：运行 `make diagrams`，表会自动重写，不手改。
- **README 的正文**
  - **根目录 `README.md`**：第 3 节的岗位表从 6 行改成 8 行，加上 Account Owner、Product Manager、Architect，去掉 Simulation / Performance，把它的内容分给 Researcher 和 Risk；“协作岗位”一列跟着改；表上面那句 C1 图上的人名改成 Researcher、Developer、Account Owner、Trader；时间表的“研究、回测”一行、第 4 节第 5 条的 Quant Developer 也要换。
  - **`infra/README.md`**：“适用岗位”一行，和“策略上线、下线、切换”一段。
  - **12 个模块 README**：第 01 部分的“适用岗位”一行都要换；正文里还有旧名字的是 `agent_hypothesis`、`execution`、`live`、`risk/post_trade`、`risk/pre_trade`、`simulation`、`strategy`。
  - **`src/oxs/risk/README.md`**：没有验收表，只换说明阅读顺序的那一段；收益归因现在归 Risk，不再写 Simulation / Performance。
  - **做完后检查**：在这些 README 里搜索上表的旧名字，应该没有结果。
- **CloudWatch dashboard 的文字**
  - **现在**：`OXS-Infra` 第 04 节 Research 的说明写“Research 的其他步骤在 Quant Researcher、Quant Developer 本机运行，没有 AWS 耗时和成本日志”，来自 `infra/dashboards.py` 第 274 行。`OXS-Strategy` 没有旧岗位名。
  - **要改什么**：把这句的岗位改成 Researcher、Developer；只改显示的文字，不改 metric、日志查询和告警。
  - **部署**：先跑 `tests/unit_test/infra/`，在 `infra/` 下运行 `npx aws-cdk diff oxs-ops -c env=prod --exclusively`，确认只有 dashboard `OXS-Infra` 有变化，再运行 `npx aws-cdk deploy oxs-ops -c env=prod --exclusively`，不动 `oxs-compute`。这处不急，可以和下一次本来就要部署 `oxs-ops` 的改动一起做。
  - **部署后**：在 CloudWatch 上看第 04 节的文字，再运行 `make dashboard-examples` 更新 `docs/4_Deployed_Schedule/report_example/2_cloudwatch_dashboard/` 里的样例。
- **注释和 schema 说明**
  - **现在**：`Dockerfile`、`agent_hypothesis` 的 4 个 Python 文件（`__init__.py`、`compare.py`、`review.py`、`engines/graph.py`）、`simulation/workflow/workflow_bt.py`、`test_graph.py`，以及 D3 的 `economic-hypothesis.schema.json`、`hypothesis-review.schema.json` 的说明文字里有旧名字，都不影响运行。
  - **要改什么**：以后改到这些文件时顺手换掉，不单独做。改 `workflow_bt.py` 开头的 docstring 时，`docs/code-style.md` 里引用它的例子一起改；改 schema 前先确认说明文字会不会发给模型。

### 根目录 README 的基础设施一段

- **需求编号**：无
- **谁做**：Developer
- **为什么改**：写着“运维、环境与 stack、发布流程还没部署”，5 个 stack 已经部署
- **范围和接口**：根目录 `README.md`
- **待决定**：要不要改成指向 I2、I6 的 README，Architect 定
- **步骤**：决定后改一处文字
- **验收标准**：文字和部署现状一致
- **大小**：待商定

### Infra 文档的两处名字不一致

- **需求编号**：FR-INFRA-003
- **谁做**：Developer
- **为什么改**：route table 实际的 Name tag 是 `subnet-public-a`、`subnet-public-b`，文档和 AD-27 写的是 `rt-public-a`、`rt-public-b`；Internet Gateway 实际的 Name tag 是 `oxs`，文档和图写的是 `igw-oxs`
- **范围和接口**：改代码要重建资源，改文档不用
- **待决定**：改代码还是改文档，Architect 定
- **步骤**：决定后改一边
- **验收标准**：名字一致
- **大小**：待商定

### 删掉旧的环境变量

- **需求编号**：无
- **谁做**：每个人在自己的电脑上做
- **为什么改**：已经不用 Nasdaq Data Link
- **范围和接口**：只有本机环境文件，不改仓库
- **待决定**：无
- **步骤**：本机环境文件里如果还有 `NASDAQ_DATA_LINK_API_KEY`，手动删掉
- **验收标准**：本机没有这个变量
- **大小**：待商定

## 3. 进行中

进行中指已经开始写，或已经部署、还在等检查结果的改动。

### CI：自动测试和岗位职责范围检查

- **需求编号**：FR-INFRA-001
- **谁做**：Developer；zsj 改 GitHub 设置
- **为什么改**：原来没有 CI，每个岗位都可能改到别人负责的代码。改完以后，测试没通过的 PR 不能合并；改到别人负责的文件的 PR 先拦下，负责的岗位批准后才能合并
- **范围和接口**：`.github/workflows/ci.yml`、`role-scope.yml`、`.github/scripts/role_scope.py`；读 roles.csv 和 workspace.dsl 的 `Owner-` tag；不改 `src/`，不用部署。规则见 [5_CICD](../../README.md) 第 6 节
- **待决定**：没有登记岗位的代码和 `infra/` 现在默认归 Developer，Architect 确认
- **步骤**：
  1. 已完成（2026-12-30，还没提交）：workflow、检查脚本和测试
  2. 合并进 `main`，先只用 `ci.yml`；`role-scope.yml` 停用（llx，2026-12-30：拿到所有人的 GitHub 用户名之前不启用）
  3. gsh 提供 GitHub 用户名，填进 roles.csv；再把 GitHub 仓库变量 `ROLE_SCOPE_ENABLED` 设成 `true`，启用 `role-scope.yml`
  4. zsj 在 GitHub 的 `main` 分支设置里把 `test (unit)`、`test (integration)`、`test (doctest)`、`synth` 设成必须通过；`role-scope` 启用以后再加，停用时设了会让所有 PR 都合并不了
  5. 开两个测试 PR 核对验收标准
- **验收标准**：测试没通过的 PR 不能合并；改到别人负责的文件的 PR 被拦下，负责的岗位批准后能合并；职责内的 PR 直接通过
- **大小**：待商定

### 让 PR 批准规则和贡献确认生效

- **需求编号**：FR-INFRA-001
- **谁做**：Account Owner（zsj）改 GitHub 设置；gsh 提供 GitHub 用户名；Developer 改文件
- **为什么改**：`.github/CODEOWNERS` 已经写好（llx，2026-12-30：每个 PR 都要 llx 批准），但要在 GitHub 上打开才生效；起点记录还没有别人确认，不能用来结算
- **范围和接口**：`.github/CODEOWNERS`、`docs/2_Core_Entity/Role_Entity/roles.csv`、`history/2026_12_30_baseline.md`
- **待决定**：分成规则（怎么从占比和大小算到钱）由三个人在仓库外书面约定
- **步骤**：
  1. gsh 提供 GitHub 用户名，Developer 填进 roles.csv
  2. 仓库在 `shjunz` 名下，由 zsj 在 GitHub 给 `main` 打开“Require a pull request before merging”（Required approvals 填 1）、“Require review from Code Owners”和“Dismiss stale pull request approvals when new commits are pushed”；bypass list 加 Repository admin，用来合并 llx 自己的 PR
  3. zsj 看 [起点记录](history/2026_12_30_baseline.md)，重点看 FR-RES-001、FR-RES-002 和 FR-DATA-006：`src/oxs/research/factor/operators.py`、`src/oxs/research/eval/cs/metrics.py`、`src/oxs/research/sample/returns.py`、`src/oxs/etl/unify.py`、`src/oxs/etl/paths.py` 现在还有 1376 行在 git 里记在 shjunz 名下；没有异议就把“确认人”写成 zsj，有异议就先改占比
- **验收标准**：别人开的 PR 没有 llx 批准就不能合并；llx 自己的 PR 由 zsj 合并；起点记录有确认人
- **大小**：待商定

### 任务流程文件改名和 ETL 拆分的核对

- **需求编号**：FR-INFRA-002
- **谁做**：Developer
- **为什么改**：2026-12-30 已推 image f74e87d，并 deploy `oxs-compute`（`oxs-data-update:20`、`oxs-research:6`，命令改成 `oxs.etl.workflow.workflow_md`、`workflow_fn`）和 `oxs-ops`（metric filter 改成匹配 `workflow_md`）；Fed 的任务以前在 TK6 因为没有 `metadata/` 而失败
- **范围和接口**：不改代码
- **待决定**：无
- **步骤**：
  1. 2026-12-30 16:45（芝加哥时间）之后用 `aws logs tail /ecs/oxs-data-update --since 1h --region eu-west-2` 看结果
  2. 有了 Fed 的运行审计再运行 `make strategy-diagrams`，`docs/4_Deployed_Schedule/Agent/News/oxs-data-update-fed/` 的图 2 才有耗时；同时换掉策略图里旧的步骤名
- **验收标准**：`data_update_ibkr` 和 `data_update_fed` 都是 `exit_code=0`；S3 上有 `providers/fed/metadata/provider.yaml` 和 `providers/fed/_meta/audit/` 里的运行审计；17:15 的 `oxs-research` 是 `exit_code=0`；alarm `oxs-data-update-missing` 不报警
- **大小**：待商定

### dashboard 的时间列

- **需求编号**：FR-INFRA-004
- **谁做**：Developer
- **为什么改**：`OXS-Infra` 01、08 节的 `last_run` 和 `OXS-Strategy` 01 节的 `first_run`、`last_run`、04 节的 `last_success` 以前显示成毫秒数，已改成用 `fromMillis` 显示，2026-12-29 已 deploy `oxs-ops`
- **范围和接口**：不改代码
- **待决定**：无
- **步骤**：在 CloudWatch 上看这几列
- **验收标准**：都是 `YYYY-MM-DD HH:MM:SS.mmm`
- **大小**：待商定

### 多 agent 经济假设（Agent PR 1、2）

- **需求编号**：FR-AI-003
- **谁做**：Developer；Researcher 做盲评
- **为什么改**：把提出假设的单个 agent 换成 supervisor、hypothesis、critic 三个 agent，目的是学习和展示 LangChain、LangGraph、Amazon Bedrock AgentCore
- **范围和接口**：`src/oxs/agent_hypothesis`、`infra/`
- **待决定**：supervisor 和 critic 用哪个模型，从下面的候选里选，不选就都用 Nova Micro
- **步骤**：
  1. Agent PR 1（LangGraph）2026-12-30 已做完，写在 `src/oxs/agent_hypothesis/README.md`；还剩选模型，和 Researcher 的盲评
  2. Agent PR 2（AgentCore Observability，AD-67）2026-12-30 已推 image dc4839a 并 deploy `oxs-identity`、`oxs-compute`（`oxs-research:7`）、`oxs-ops`；手动跑了一次，`exit_code=0`，trace 写进了 `/aws/bedrock-agentcore/runtimes/oxs-research`，但当时没有当天的新闻，三个 agent 没有被调用
  3. 核对 2026-12-30 17:15（芝加哥时间）起有新闻的一次运行：trace 能看到三个 agent、每次工具调用和 token；`hypothesis` 事件的 `summaries_missing` 是 0；GenAI Observability 页面能不能看到只写进自己 log group 的 trace，看不到时改用 Logs Insights，并更新 I6 README
  4. 等日志里第一次出现 `price_history` 时确认 `ok` 是 true；IAM 模拟显示 task role 能读 `gold/`，但 agent 还没调用过它
- **验收标准**：一次 `oxs-research` 运行的 trace 能看到三个 agent、每次工具调用和 token；把 `engine` 改回 `native` 后仍能正常运行
- **大小**：待商定

#### 设计

```
START → supervisor ─┬→ hypothesis agent → supervisor
                    ├→ critic agent     → supervisor
                    └→ record（代码校验）→ END
```

| 层 | 工具 | 用途 |
| --- | --- | --- |
| 单个 agent | LangChain `create_agent`、`ChatBedrockConverse` | hypothesis agent、critic agent 的 prompt 和工具 |
| 编排 | LangGraph `StateGraph` | supervisor、退回修改的循环、共享状态 |
| 监控 | AgentCore Observability | 每次运行的 trace、耗时、token |
| 托管 | AgentCore Runtime | 运行 graph |

- **Supervisor**：LLM 决定下一步是提出、批评、修改还是结束。代码加两条硬限制：没经过 critic 的假设不能进入 record，最多退回修改 2 次。
- **Hypothesis agent**：沿用 `agents/hypothesis.py` 的 prompt 和 4 个只读工具，修改时多收到上一版假设和批评。
- **Critic agent**：用同样的只读工具核对正文和行情，对每条假设给出 `accept`、`revise` 或 `reject` 和理由，检查传导机制是否成立、是否已经反映在价格里、是否和旧假设重复。
- **Record**：沿用 `record_hypotheses` 的代码校验。被 `reject` 的假设也保存，附上批评，最终采纳仍由 Researcher 决定。
- **不变的部分**：HY1 读输入、HY2 过滤和写摘要、HY3 写出、HY4 和 HY5 评审都沿用现有代码，只替换 HY2 里提出假设这一段。
- **不用 `langgraph-supervisor` 包**：LangChain 官方文档写明它已停止积极维护。

2026-12-30 在 eu-west-2 用工具调用试过，能用的模型如下。Claude Haiku 5.5、Sonnet 5.5 被拒绝；Claude Sonnet 4.6 要先交 use case 表格。

| 模型 | 输入（USD / 百万 token） | 输出（USD / 百万 token） |
| --- | --- | --- |
| Nova Micro（现在用的） | 0.049 | 0.196 |
| Nova Lite | 0.084 | 0.336 |
| gpt-oss-20b | 0.11 | 0.47 |
| GLM 4.7 Flash | 0.11 | 0.62 |
| gpt-oss-120b | 0.23 | 0.93 |
| Ministral 14B 3.0 | 0.31 | 0.31 |
| Qwen3 235B | 0.34 | 1.37 |
| DeepSeek v3.2 | 0.961 | 2.8675 |
| Nova Pro | 1.13 | 4.52 |

开工前要先查清、否则会影响费用或交易的事如下：

- **AgentCore 的费用可能停掉交易**：Observability 按 CloudWatch 收费，已经算在 `oxs-live-budget` 里，估计在免费额度内。`oxs-live-budget` 每月估算约 $9.8，离 $10 的停用线很近，所以部署后第一周在 Billing 里看 CloudWatch 有没有增加。Runtime 在账单里可能是另一个 service 名，Agent PR 3 部署前查清，再从 `oxs-live-budget` 移到 `oxs-research-budget`。
- **费用上限只管模型调用**：代码里每天约 $0.136 的上限不包含 Observability 和 Runtime 的费用。Agent PR 3 部署前估算一次每月费用，写进 Infra README。
- **更强的模型不一定能用**：Nova Micro 当 supervisor 和 critic 可能偏弱，但 Claude Haiku 5.5 在 Bedrock 上仍拒绝这个账户（AD-61），只能从上面的候选里选。换模型时同步改 `infra/identity_stack.py`，它现在只允许一个模型。

### 收窄后的 task role 和重组后的 Infra 文档

- **需求编号**：FR-INFRA-003
- **谁做**：Developer 查日志；Architect 看文档
- **为什么改**：task role 在 2026-12-28 部署；Infra 文档按 domain 重组的 6 步都已完成，还没看过
- **范围和接口**：缺权限时补 `infra/identity_stack.py` 的前缀清单
- **待决定**：无
- **步骤**：
  1. 在 CloudWatch Logs 里看 `/oxs/oxs-data-update-*` 和 `oxs-live` 的日志，搜 `AccessDenied`；有的话把报错的 S3 key 补进前缀清单
  2. 看 [Infra README](../../../3_architecture/Infra_architecture/README.md) 和 7 个 domain 的 README：搬过去的文字放得对不对、资源表的列够不够用；再看 I1-1、I1-2、I1-3、I5、I2 和 I4-1 几张图
  3. 看 C1、C2、`C3-broker-interface`、`C3-live-rebalance`、`C2_Container/` 的任务流程图和 D4 的 3 张图：照着一张图的编号能不能读懂一个场景；C2 有 49 根箭头，偏密，觉得太乱时决定哪些可以合并
  4. 看 `6_presentation` 里 `oxs-architecture` 第 9 页和 `core-entity`
- **验收标准**：日志里没有 `AccessDenied`；文档和图没有要改的地方，或要改的已记成新的条目
- **大小**：待商定
