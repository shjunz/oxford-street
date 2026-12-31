# 架构文档目录、oxs_hypothesis agent、基金 Scorecard：PR 安排

本文记下架构文档目录迁移、oxs_hypothesis agent 已经做完的 PR 1–11 和当时的决定。本文 2026-12-27 关闭，只留做完的记录；还没做的基金 Scorecard（PR 12–14）、部署后要检查的事、需要你做的事和每个 PR 都要做的事现在分在各岗位的 next_update.md 里。

本文按从上到下的顺序分为 4 部分：

1. 已经决定的事
2. 成本估算
3. PR 安排
4. 进度

## 1. 已经决定的事

已经决定的事指 2026-12-26 由你定下来的范围和做法，包括做 PR 时遇到、后来确认的问题。

| 问题 | 决定 |
| --- | --- |
| 执行顺序 | 先迁移架构文档目录，再统一累计收益算法、拆开费用停用，然后接入 oxs_hypothesis agent，最后新增基金 Scorecard 实体（2026-12-27 移到 `2026_12_28_plan.md`）；具体顺序见第 3 部分 |
| 架构文档目录 | 新建 `docs/3_architecture/`，四个架构文件夹移进去并改名，对照见下表 |
| 策略运行时间图 | `docs/strategy/` 画的是已部署策略在 AWS 上的触发时间和各环节耗时，属于基础设施的运行视图，移进 Infra_architecture 并改名为 `Strategy_runtime` |
| 架构演示 | 新建 `docs/6_presentation/`，暂时只放一份给创始人团队讲当前架构的演示 PDF，文件名 `oxs-architecture.pdf`，约 12–15 页、20–30 分钟；不用 PPT |
| 演示的生成 | PDF 由 `docs/render/presentation/build.py`（matplotlib）生成，`make presentation` 重新生成，不手改 PDF |
| 演示的更新 | 只在你说要更新时才更新，架构变化时不自动同步 |
| 其余 docs 文件夹 | `docs/render/`、`docs/copy/`、`docs/src_next_update/` 留在 `docs/` 根目录 |
| 文件夹内的名字 | `D1_domain`、`T1_coverage`、`C1-context.svg` 这类子文件夹和图的文件名保留，C1–C4、D1–D4、I1–I6、T1–T2 仍是图的编号 |
| 报告样例的位置 | `docs/report_example/` 留在 `docs/` 根目录，不移进 `docs/3_architecture/` |
| 报告样例的分类 | 分三个文件夹：`1_Fund_scorecard/` 放基金 Scorecard 的投资人报告样例；`2_cloudwatch_dashboard/` 放 `OXS-Infra`、`OXS-Strategy` 两个 dashboard 的样例；`3_Task_report/` 放回测报告、每日仿真、实盘报告的样例（现在的 `backtest/`、`daily_sim/`、`live/` 移进去） |
| dashboard 样例的格式 | 按 dashboard 的 section 顺序生成一份样例 PDF，不必和 CloudWatch 上一模一样，但每个 metric 都要出现 |
| `OXS-Infra` 样例的数据 | task 次数、Gateway 的 CPU 和内存、费用、错误日志用 prod 上 strategy_example 运行时的真实数字；没有的项目用示例数字，并在页面上标出 |
| 累计收益的算法 | dashboard `OXS-Strategy`、实盘报告 PDF 和回撤降仓统一用时间加权日收益（当天盈亏 ÷ 当天之前的策略权益）的连乘；按固定资金交易时连乘的结果等于 1 + 累计盈亏 ÷ 资金，回撤降仓触发的时点不变 |
| 盈利再投资 | `config.yaml` 的 `paper.reinvest`：false（默认）每轮按 `paper.capital` 下单；true 每轮按到信号日为止的策略权益下单；daily_sim 按同一个资金仿真 |
| 报告样例的数据 | 全部用 strategy_example 的数据生成 |
| 报告样例的存放 | 只放在 git 仓库里，不上传 S3 |
| 报告样例的更新 | 报告、dashboard 的格式改了，同一个 PR 里重新生成对应的样例 |
| agent 的名字 | oxs_hypothesis agent |
| agent 的职责 | 每天读新闻，写新闻摘要，提出经济假设，交给 Quant Researcher；不写数学公式、不写因子定义、不做统计检验；不写策略包、不进 rebalance、不下单 |
| Quant Researcher 的职责 | 挑选经济假设，写成数学公式和因子，用 `research/eval` 检验；检验通过的再进入 ⑤ |
| 经济假设的内容 | 经济逻辑、传导机制、涉及品种、预期方向、预期时间范围、引用的新闻 ID |
| 调用 LLM 的方式 | 经 Amazon Bedrock 调用，不用 Claude Console（2026-12-27 改回）：AWS 账户的地区改了以后，Bedrock 可以调用 Amazon Nova Micro（2026-12-27 在 eu-west-2 调用成功）；Claude Haiku 5.5 在 Bedrock 上仍然对这个账户拒绝；费用进 AWS 账单，由 AWS Budgets 管；不需要 API key，`oxs-research` 的 task role 有 `bedrock:InvokeModel` 权限就能调用 |
| 用的模型 | Amazon Nova Micro（`amazon.nova-micro-v1:0`，eu-west-2 直接调用，不经 cross-region inference profile；每百万 token 输入 $0.049、输出 $0.196，按 AWS Pricing API）；上下文 128K token；模型 ID 写在配置里，换模型不改代码 |
| Bedrock 的调用方式 | Python 用 `boto3` 的 `bedrock-runtime` client 的 Converse API（`converse`），Region eu-west-2；凭证来自 ECS task role，本机来自 `aws login`；不存 API key，不用 Anthropic SDK |
| 单次调用的 token 上限 | 每次调用的输入不超过 10 万 token（Nova Micro 的上下文是 128K，留出输出和系统提示的余量）；过滤每天约 25 万 token 的正文要分批调用 |
| 代码文件夹和任务名 | 代码放 `src/oxs/research/hypothesis/`，ECS task 叫 `oxs-research`；`oxs` image 不装 research extra（scipy、statsmodels、numba），`hypothesis` 不能 import 用到这些包的模块 |
| LLM 的月预算 | $3（2026-12-27 从 $2 提高）；写摘要和 agent 提出假设都算在这 $3 里，到 $3 就停用 research；由 AWS Budgets 的 `oxs-research-budget` 管；代码里另有每天的上限（按 $3 ÷ 22 个交易日倒推），因为 Budgets 一天只更新几次，有几个小时的延迟 |
| LLM 和交易分开停用 | 新增 budget `oxs-research-budget`，只算 Amazon Bedrock 的用量：实际超过 $3 时由 Lambda `oxs-research-stop` 停用 `oxs-research-sg` 的 schedule，不停 rebalance、performance 和 ib-gateway；当天的 token 到上限时 `oxs-research` 在运行审计里标出触顶、正常结束（返回 0），推一个 CloudWatch metric |
| schedule group | 现在的 `oxs` 改名成 `oxs-live-sg`，放 `oxs-rebalance-{deployment}-{HHMM}`、`oxs-performance-{deployment}`、`oxs-data-update-{provider}`（含新闻）、`oxs-gateway-start-{HHMM}`、`oxs-gateway-stop-{HHMM}`；新增 `oxs-research-sg`，放 `oxs-research`，每天在新闻下载之后运行一次 |
| budget | 现在的 `oxs-monthly` 改名成 `oxs-live-budget`（PR 5），PR 6 起不算 Amazon Bedrock 的费用（Budgets 的 FilterExpression 用 Not）：预测超过 $10、实际超过 $7 发邮件，到 $10 由 `oxs-cost-stop` 停用 `oxs-live-sg` 和 `oxs-research-sg`，ib-gateway 改成 0；新增 `oxs-research-budget` 只算 Amazon Bedrock，实际超过 $2 发邮件，到 $3 停用 `oxs-research-sg`（2026-12-27 从 $1 / $2 / $3 和 $1 / $2 提高）；两个 budget 都在 Budgets 的免费额度内（前 2 个免费） |
| NFR-14 的费用线 | 交易部分（AWS 账户里除 Bedrock 以外的用量）测试阶段是预测 $10、实际 $7 通知，$10 停用（2026-12-27 从 $1 / $2 / $3 提高）；LLM（Bedrock）另有 $3；两个加起来每月最多约 $13，都在 AWS 账单里 |
| budget 按用量算 | 两个 budget 按不扣 credit 的用量算（2026-12-27，AD-66）：FilterExpression 加 Not RECORD_TYPE = `Credit`、`Refund`，`Metrics` 写 `UnblendedCost`；以前按扣 credit 以后的费用算，12 月 1–27 日的用量 $6.09 被 credit 全部抵掉，`oxs-live-budget` 显示 $0，停用线不会触发 |
| 新闻下载限额 | 每天最多下载 1 MB，超出就停止当天的下载 |
| Fed 的 RSS 地址 | `https://www.federalreserve.gov/feeds/press_all.xml`（全部新闻稿，含 FOMC 声明）和 `speeches.xml`（讲话）；RSS 只有标题、链接、分类、发布时间，正文从 link 指向的 HTML 页面的 `id="article"` 一块取；不用登录、不用 API key；Fed 网站声明内容是公有领域，要注明来源是 Board |
| 新闻供应商 | 不用 IBKR 的 API 新闻（第三方新闻商的条款不允许建成数据库）；用免费、可以长期存全文的美国政府机构公开发布，第一个 provider 是 Fed 的 RSS（新闻稿、FOMC 声明、讲话），EIA、BLS、BEA、CFTC 以后逐个加；美国联邦政府的作品是公有领域；架构上每个供应商一个 provider，以后加新的供应商不用改 workflow |
| 新闻的保存期限 | 全文放 S3 Standard，15 天后由 S3 lifecycle 删掉（换成公有领域的 Fed 发布后仍按 15 天删）；标题、链接、发布时间和摘要另存一个小文件，长期放在 S3 Glacier Instant Retrieval（毫秒级读取，agent 能直接查） |
| 限额内先下哪些新闻 | 现在只有一个供应商，按它返回的顺序下载到 1 MB；以后加供应商时再定各供应商之间的顺序 |
| 1 MB 怎么计 | 按当天写进 bronze 的正文 UTF-8 字节数计，以芝加哥时间的交易日为一天；会超过限额的那篇文章整篇不存，不截断 |
| 触顶以后 | 任务正常结束（返回 0），在下载记录和运行审计里标出触顶，推一个 CloudWatch metric；连续几天触顶时再调整限额 |
| 步骤编号 | 新步骤编成 ② 的子步骤（②.1、②.2 …） |
| 摘要由代码固定做，假设由 agent 提出 | PR 11 不再并行跑两套（2026-12-27 改，取代"先 workflow 后 agent"和"workflow 和 agent 并行"）：过滤和写摘要仍由代码固定分批做（每批 10 篇，每篇都问到），只有提出假设这一步改成 agent；本机用真实新闻试过让 agent 自己读新闻、写摘要，Nova Micro 在 10 轮内常常漏读讲话和纪要、只给标题就判成无关，假设也更少，所以摘要不交给 agent；经济假设的文件格式和路径、`review`、`list` 命令、`run` 命令和 17:15 的 schedule、每天 $3 ÷ 22 的上限不变 |
| agent 的输入 | 当天在上次提出假设之后写的有关摘要：第一条消息列出每篇的编号（N1、N2 …）、标题、发布时间和摘要，agent 自己决定还要读哪些正文、查哪些背景 |
| agent 的工具 | 只读：`read_articles`（这些新闻的正文，每次最多 8 篇，每篇最多 2 万字符）、`search_news`（以前几天的有关摘要）、`past_hypotheses`（最近 `lookback_days` 天的假设和最新评审）、`price_history`（公有 gold 里连续合约的日线收盘价）；记录：`record_hypotheses`（提出假设，调用后结束）；没有写策略包、下单的工具 |
| agent 的轮数 | 每次运行最多 10 轮（每轮 = 调用一次模型），最后一轮指定只能调用 `record_hypotheses`；运行文件记下用了几轮（`rounds`）；费用仍受每天 $3 ÷ 22 的上限 |
| `oxs-research` 读 gold | task role `oxs-research` 加 `gold/*` 的只读权限（`price_history` 用），改 `oxs-identity` |
| OpenTelemetry | 不接；按一次运行的 run_id 在 Logs Insights 里查时间线 |
| agent 的监控 | 每次 LLM 调用（摘要的每一批、agent 的每一轮）和每次工具调用全程记录，可以事后按一次运行查到全过程：`oxs-research` 自己把每次调用的输入、输出、token 数、费用写进 S3 的运行审计，再写一行 JSON 日志（AD-60 的 `oxs_step`、`oxs_run`、`oxs_event`）；不开 Bedrock 的 model invocation logging；用 Cost Explorer 按 Amazon Bedrock 这个 service 按月核对费用 |
| Quant Researcher 的反馈 | 经济假设的状态（待看、采纳、否决）和否决原因由 Quant Researcher 用一个命令（例如 `python -m oxs.research.hypothesis review ID --status rejected --reason …`）追加写进 S3，以前的记录不改；不放进 git，因为仓库是公开的，假设本身就是研究思路 |
| 第一次部署的顺序 | 按实际做法写进 Infra README 第 5.7 节（2026-12-27）：`oxs-ops` 在 `oxs-compute`（Gateway 数量 0）之后、Gateway 启动之前部署；不能更早，因为它的 metric filter 挂在 `oxs-compute` 建的 log group 上 |
| LLM 调用的记录 | 写进运行审计（2026-12-27）：`run_task` 新增研究任务这一类，运行审计写到 `research/_meta/audit/{run_id}.json`；audit-log schema 加 `llm_calls`，每次调用一条，记输入、输出、token 数、费用、耗时 |
| 让模型按 JSON 回答 | 用 Converse API 的 `toolConfig`（2026-12-27）：每一步给模型一个工具，工具的 input schema 就是要的 JSON，`toolChoice` 指定这个工具；不从文本里解析 JSON |
| 每天的上限 | 按费用计（2026-12-27）：每次调用按 token 数 × 单价算费用，同一个交易日的所有运行（含重跑）累计到 月预算 ÷ 22 个交易日（$3 ÷ 22 ≈ $0.136）就停；单价、月预算写在配置里 |
| 配置和校验 | 模型 ID、单价、月预算、提示词版本写在 `src/oxs/research/hypothesis/config.yaml`（2026-12-27）；`jsonschema` 加进 `dependencies`（进 `oxs` image），模型的回答和写出的文件都用 D3 schema 原样校验 |
| `oxs-ops` 的部署顺序 | `infra/app.py` 里 `oxs-ops` 依赖 `oxs-compute`（2026-12-27）：`oxs-ops` 的 metric filter 挂在 `oxs-compute` 建的 log group 上，PR 9 一条命令部署时 `oxs-ops` 先部署、找不到 `/ecs/oxs-research` 而回滚；加了依赖后 CDK 先部署 `oxs-compute`，只部署 `oxs-ops` 时要加 `--exclusively` |
| CDK 的 cross-stack reference | `infra/cdk.json` 显式写 `"@aws-cdk/core:defaultCrossStackReferences": "strong"`（2026-12-27），和 CDK 现在的默认一样，`cdk diff` 没有变化，`cdk synth` 不再警告；以后 CDK 改默认时引用方式不会跟着变 |
| 名字固定的资源要重建时 | 先存旧配置、删掉旧资源，马上部署（2026-12-27，以后同类部署都这样做）：CloudFormation 重建资源时先建新的、再删旧的，名字写死的资源（budget 的 `budget_name`、schedule 的名字）新旧同名，会报 "same name but a different internalId already exists" 之类的错、回滚；AWS::Budgets::Budget 改通知线（`NotificationsWithSubscribers`）就要重建，只改 FilterExpression 不用（PR 6）；以前 PR 5 的 schedule 换 group 也是同一个原因（AD-64）。部署前先看 `cdk diff`，名字固定的资源出现 "may be replaced" 或 "requires replacement" 就按这个做法；中间几分钟没有这个资源，budget 以前每个月的记录会丢，账单不受影响；不改名字绕过去 |
| 2026-12-24 的 rebalance 失败 | 不单独查（2026-12-27）：14:30–17:01 UTC 的 7 次退出码 1 用的是更早的 `oxs-live:5`、`:6`，之后的 image 都是 0；以后再失败时一起查 |

架构文档目录的对照如下：

| 现在 | 迁移后 |
| --- | --- |
| `docs/C4_System_architecture/` | `docs/3_architecture/System_architecture/` |
| `docs/D4_Data_architecture/` | `docs/3_architecture/Data_architecture/` |
| `docs/I_Infra_architecture/` | `docs/3_architecture/Infra_architecture/` |
| `docs/T2_Test_architecture/` | `docs/3_architecture/Test_architecture/` |
| `docs/strategy/` | `docs/3_architecture/Infra_architecture/Strategy_runtime/` |

## 2. 成本估算

成本估算指新增的东西每月要多花多少钱，按一个月 22 个交易日估算，都在 AWS 账单上。LLM 的价格按 Amazon Nova Micro 在 eu-west-2 的价格（每百万 token 输入 $0.049、输出 $0.196）估算。

| 项目 | 估算依据 | 每月 |
| --- | --- | --- |
| 新闻存储 S3 | 每天最多 1 MB 全文，最多存 15 天；长期只存标题、链接、发布时间和摘要 | < $0.01 |
| 新闻下载、`oxs-research` 的 Fargate task | 0.5 vCPU / 2 GB ARM64（同 AD-49），每天两个 task 各约 5 分钟 | 约 $0.1 |
| 摘要和 agent（Bedrock，Nova Micro） | 1 MB 正文约 25 万 token；摘要每天约 25 万输入、1 万输出；agent 每天约 4–10 轮，合计约 2–5 万输入、0.5 万输出；每月约 594 万输入、33 万输出；5.94 × $0.049 + 0.33 × $0.196；按每天 $3 ÷ 22 封顶；2026-12-27 的 35 篇新闻本机试跑一次 $0.004（摘要 4 批、agent 4 轮） | 约 $0.36 |
| CloudWatch | 新增 4 个 custom metric（PR 7 的 `NewsBytes`、`NewsCapped`，PR 9 的 `LlmCost`、`LlmCapped`），没有新增 alarm；现有 6 个 metric、3 个 alarm，加上后是 10 个 metric、3 个 alarm，正好在免费额度（各 10 个）内 | $0；超出免费额度后每个 metric 每月 $0.30 |
| **合计** | — | **约 $0.46**（Bedrock 约 $0.36，其余约 $0.1） |

- **最大的一项是 LLM**：Nova Micro 每百万 token 的价格约是 Claude Haiku 5.5 的一半；存储和计算加起来不到 $0.2，CloudWatch 暂时在免费额度内；上线第二个 deployment 后 metric 会超出免费额度，每个 deployment 每月多约 $1.20。
- **LLM 的月预算是 $3**：摘要和 agent 每月约 $0.36，离预算线还有余量；每天的上限按 $3 ÷ 22 个交易日（约 $0.136）倒推；到 $3 时 `oxs-research-budget` 停用 `oxs-research-sg`。
- **交易部分接近 $10 的停用线**：按 Infra_architecture README 第 6 节，schedule 启用后 paper 阶段每月约 $9.7（其中 ib-gateway 约 $7.9），略低于 $10；12 月 1–27 日的实际用量是 $6.09（VPC $2.83、EC2-Other $1.35、Route 53 $1.00、ECS $0.81），Gateway 运行得比估算久的月份会在月底前到线。`oxs-live-budget` 不算 Bedrock 的费用，LLM 不会让交易停下来。
- **到 $10 时新闻和假设也停**：`oxs-live-budget` 到 $10 会停用 `oxs-live-sg` 和 `oxs-research-sg`，到线后当月不再下载新闻、不再提出假设。
- **估算要用实际数据校准**：PR 8 和 PR 11 每次运行把 token 用量和费用写进运行审计，第一个月结束后用 AWS 账单核对，再更新本节。

## 3. PR 安排

PR 安排指已经做完的 PR 1–11 的内容，按顺序合并。顺序按五条原则排：先定算法再生成样例，样例只生成一次；先设好费用上限再产生 LLM 费用（本机运行 workflow 也会产生）；外部未知数在设计阶段先验证；补不回来的原始数据尽早开始记录；一个 PR 只做一类有风险的改动，部署出问题时能直接看出是哪一步。

2026-12-26 按改动最小、成功概率最高重排过两次：dashboard 样例移到新增的 metric 都有了之后；设计提到拆分费用停用之前；schedule group 和 budget 的改名单独一个 PR，不和新增的 group、budget 混在一起；新闻下载和它的部署合成一个 PR，先开始积累新闻，再写 workflow；等 workflow 跑够天数的期间做期货计划的 PR 4–9。

| PR | 阶段 | 内容 | 改代码 |
| --- | --- | --- | --- |
| 1 | 准备 | 用 `git mv` 迁移四个架构文件夹和 `docs/strategy/`，同步所有引用旧路径的地方；`docs/report_example/` 分成 `2_cloudwatch_dashboard/` 和 `3_Task_report/`；重新生成所有图和 `docs/copy/` | 只改路径和跳过列表 |
| 2 | 准备 | 给创始人团队讲当前架构的演示 PDF：`docs/6_presentation/oxs-architecture.pdf`，生成脚本 `docs/render/presentation/build.py` | 否 |
| 3 | 策略指标 | 累计收益统一用时间加权日收益的连乘：`oxs.risk` 新增 `risk_strategy_returns`；dashboard 的 `CumulativeReturn`、`Drawdown`、`strategy-pnl.csv`、`lifetime-pnl.csv`、回撤降仓和收益归因都用它；新增 `paper.reinvest`，运行记录新增 `capital`；doctest 并入 `pytest` | 是 |
| 4 | 假设 agent | oxs_hypothesis 设计：在本机经 Bedrock 调用一次 Amazon Nova Micro，确认能调用和价格（2026-12-27 已调用成功）；确认 Fed RSS 的地址和格式；按第 1 部分的监控方式和反馈方式设计；C1 加 Fed，C2 加 `oxs-research` container、Amazon Bedrock 和 ② 的子步骤；registry 加新闻、新闻摘要、经济假设的实体、数据集、步骤、任务；经济假设的 schema 一次定全，含写回的状态和否决原因；I 文档加 NFR、AD 和 I1–I6 图（I3 加 task role `oxs-research` 的 `bedrock:InvokeModel` 权限）；2026-12-27 先按 Claude Console 写进了文档，再按当时列出的清单改回 Bedrock | 否 |
| 5 | 安全前提 | 只改名，不加功能：schedule group `oxs` 改名成 `oxs-live-sg`，budget `oxs-monthly` 改名成 `oxs-live-budget`；group 改名要重建里面所有的 schedule，在非交易时间部署，部署后核对 ENABLED 的 schedule 和改名前一条不差；`oxs-cost-stop` 改成读新的 group 名；同步所有写到 `oxs` group、`oxs-monthly` 的文档和代码（AD-22、AD-47、AD-55、AD-59、I5、I6 图） | 是，含 `infra/` |
| 6 | 安全前提 | 拆分停用范围：新增空的 `oxs-research-sg`；`oxs-live-budget` 不算 Amazon Bedrock，到 $3 时 `oxs-cost-stop` 停用 `oxs-live-sg` 和 `oxs-research-sg`；新增 `oxs-research-budget`（只算 Amazon Bedrock，实际超过 $1 发邮件，到 $2 由新的 Lambda `oxs-research-stop` 停用 `oxs-research-sg`，不动 ib-gateway）；`cost_stop.py` 改成按环境变量停用一个或多个 group、可选是否停 Gateway，两个 Lambda 共用这份代码；更新 NFR-14、NFR-21、AD-22、AD-47 和 I5、I6 图 | 是，含 `infra/` |
| 7 | 假设 agent | 新闻 ETL 和它的部署：`etl/provider/` 下新增 Fed RSS 供应商，沿用 data_update 每个供应商一个任务的做法；不经 ib-gateway；bronze 存全文，15 天后删（`providers/fed/bronze/news/` 的 lifecycle rule，原定 PR 9，挪到这里），标题、链接、发布时间和摘要另存一个文件放 Glacier Instant Retrieval；每天按 1 MB 限额停止下载，下载记录写明是否触顶，推触顶的 metric；在 `oxs-live-sg` 加 `oxs-data-update-fed` 并部署，从这个 PR 起开始积累新闻 | 是，含 `infra/` |
| 8 | 假设 agent | oxs_hypothesis workflow（`src/oxs/research/hypothesis/`）：读当天新闻，经 LLM 过滤、写摘要、提出经济假设；用 `boto3` 的 Bedrock Converse API 调用 Amazon Nova Micro，测试用假的模型返回值（stub 掉 `bedrock-runtime` client）；每天的 token 上限写在配置里，到上限就停；输出按 JSON schema 校验，摘要和假设引用的新闻 ID 必须在当天输入里；每次 LLM 调用的 token 用量、费用、耗时写进运行审计和 JSON 日志行；Quant Researcher 的 `review` 命令；先在本机用 PR 7 已经积累的新闻运行 | 是 |
| 9 | 假设 agent | 部署 `oxs-research`：ECS task definition（命令 `python -m oxs.research.hypothesis run`）、`oxs-research-sg` 里新闻下载之后的 schedule、task role `oxs-research` 加 `bedrock:InvokeModel`（只限 `amazon.nova-micro-v1:0` 这个 foundation model 的 ARN），不存 API key；`oxs-ops` 加 PR 8 打印的 metric 行 `LlmCost`、`LlmCapped`（dimension `Research`）的 metric filter；task role 按 AD-63 读 `providers/fed/`、读写 `research/`（含 `research/_meta/audit/`）；task role `oxs-research`、security group `sg-oxs-research`、log group `/ecs/oxs-research`（AD-63）；C2-deployment-ibkr 加 `oxs-research`；I1–I6 去掉「还没部署」 | 是，含 `infra/` |
| 10 | 策略指标 | dashboard 样例：按 `OXS-Infra`、`OXS-Strategy` 的 section 顺序生成两份样例 PDF，放进 `docs/report_example/2_cloudwatch_dashboard/`；`OXS-Infra` 用 prod 上的真实数字；两个 dashboard 的每个 metric、每个表格的每一列都要出现，包括 PR 5–9 新增的；生成脚本和 `infra/dashboards.py` 的 section 定义对照，dashboard 加减 metric 时脚本报错 | 是，只加生成样例的脚本 |
| 11 | 假设 agent | agent 阶段：摘要仍由代码分批做，提出假设改用模型的 tool use（Bedrock Converse API 的 `toolConfig`，调用工具的循环自己写，在 `oxs-research` 里跑），由模型决定读哪些正文、查哪些背景和行情、做几轮；查询工具只读，`record_hypotheses` 记下结果；每次运行最多 10 轮，费用受每天 $3 ÷ 22 的上限；task role 加 `gold/*` 只读；每一轮、每次工具调用各写一行 `oxs_event`；用写回的状态和以前提出过的假设去重；dashboard 加了 metric 就重新生成 PR 10 的样例 | 是 |

## 4. 进度

| PR | 状态 |
| --- | --- |
| 1 | 已提交（323ba66） |
| 2、3 | 已提交（7b558cc，一次提交） |
| 4 | 已提交（8d79a0e 设计，8453701 改回 Bedrock 和精简 `docs/`）；经 Bedrock 调用 Amazon Nova Micro 已成功；Nova Micro 返回的 JSON 包在 ```json 代码块里，PR 8 解析前要去掉，或者改用 `toolConfig` 让模型按 schema 回答；本机用 `aws login` 的凭证时 `boto3` 要装 `botocore[crt]` |
| 5 | 已提交（328f7f0），已部署（2026-12-27）：schedule 同名换 group，CloudFormation 一次部署做不了，所以 `oxs-compute` 分两次部署（AD-64），之后又带 `-c image_tag=e3c6a94cbaf8f2e8d23129c7e74133febbeea509` 补部署了一次，task 仍用现在运行的 image；再部署了 `oxs-ops`、`oxs-identity`；`oxs-live-sg` 里 ENABLED 的 18 条 schedule 和改名前一条不差 |
| 6 | 已提交（ba77f05），已部署（2026-12-27，周日）：`oxs-compute` 带 `-c image_tag=e3c6a94cbaf8f2e8d23129c7e74133febbeea509` 部署，加了空的 `oxs-research-sg`，task 仍用现在运行的 image；`oxs-ops` 加了 budget `oxs-research-budget`（只算 Amazon Bedrock，$1 通知、$2 停用）、SNS topic 和 Lambda `oxs-research-stop`（只停 `oxs-research-sg`，不停 Gateway），`oxs-live-budget` 用 FilterExpression 不算 Bedrock，原地更新、没有重建，`oxs-cost-stop` 改成停用两个 group；新的决定写成 AD-65。部署后核对过：两个 budget 的金额、过滤条件和通知线，两个 Lambda 的 `SCHEDULE_GROUPS`、`STOP_GATEWAY`，两个 stop topic 各有 Lambda 订阅，`oxs-live-sg` 里 ENABLED 的 schedule 仍是 18 条，`oxs-research-sg` 是空的；`oxs-live-budget` 改过滤条件后当月花费显示 $0.0，要等 Budgets 重新计算（一般一天内）；改成按不扣 credit 的用量算以后显示 $6.087（见「费用线」一行） |
| 7 | 已提交（3fa7802），已部署（2026-12-27，周日）：push 了 image `3fa78027818a48e1341f9d1d572059b79db49f0a`，部署了 `oxs-storage`、`oxs-compute`、`oxs-ops`。部署后核对过：`oxs-live-sg` 有 19 条 ENABLED schedule，`oxs-data-update-fed` 是 `cron(45 16 ? * MON-FRI *)` America/Chicago、用 `oxs-data-update:13`；`oxs-live:13`、`oxs-data-update:13` 用新 image；桶上有 `fed-news-full-text` 规则（`providers/fed/bronze/news/`，15 天）。还要检查的事移到 `2026_12_28_plan.md` 第 2 部分：下一个交易日 16:45 之后 `aws logs tail /ecs/oxs-data-update --since 1h` 有 `data_update_fed` 的 `exit_code=0`，`research/news/date=…/index.jsonl` 的 storage class 是 GLACIER_IR，CloudWatch 有 `NewsBytes`、`NewsCapped` |
| 8 | 已提交（2a6a103），还没部署（PR 9 部署）：`src/oxs/research/hypothesis/`（`workflow.py` ②.3–②.5、`llm.py` ②.4、`review.py` ②.7、`__main__.py`、`config.yaml`）；`run_task` 新增 `research` 参数，运行审计写到 `research/_meta/audit/`、带 `llm_calls`；D3 新增 `news-summary.schema.json`，`economic-hypothesis` 加 `cost_usd`、`capped`、`proposed`，`audit-log` 加 `research`、`llm_calls`；`jsonschema` 进 `oxs` image，Dockerfile 拷入 D3 schema；新增 C3-hypothesis、C4-hypothesis。2026-12-27 本机用真的 Bedrock 跑通 2026-12-27 的 35 篇 Fed 新闻：13 篇有关，提出 3 条假设，当天共 $0.00649；模型会改写长的新闻 URL，所以 prompt 里用短编号 N1…、S1…，代码再换回 news_id（prompt_version v2）；Nova Micro 偶尔返回 ModelErrorException，加了 topK 1、最多重试 2 次、每批 10 篇；同一天再运行时，用上次提出假设以后新写的有关摘要再提出假设 |
| 9 | 已提交（7427c8e），已部署（2026-12-27，周日）：push 了 image `7427c8e65fa8fda516be27703dcade352704c160`，部署了 `oxs-network`、`oxs-identity`、`oxs-compute`、`oxs-ops`（`oxs-ops` 第一次和其他 stack 一起部署失败、已回滚，见第 1 部分「`oxs-ops` 的部署顺序」，先部署 `oxs-compute` 后重新部署成功）。部署后核对过：`oxs-research-sg` 里的 `oxs-research` 是 ENABLED、`cron(15 17 ? * MON-FRI *)` America/Chicago、用 `oxs-research:1`、命令 `python -m oxs.research.hypothesis run`、security group `sg-oxs-research`（inbound 无）；`oxs-research:1` 的 task role 是 `oxs-research`；`oxs-live:14`、`oxs-data-update:14` 用新 image；`oxs-live-sg` 仍有 19 条 ENABLED schedule；`/ecs/oxs-research` 上有 `LlmCost`、`LlmCapped` 的 metric filter；rule `oxs-oxs-research-stopped` 是 ENABLED。还要检查的事移到 `2026_12_28_plan.md` 第 2 部分：2026-12-28 周一 17:15 之后 `aws logs tail /ecs/oxs-research --since 1h --region eu-west-2` 有 `exit_code=0`，S3 上有 `research/hypothesis/date=2026-12-28/`，CloudWatch 有 `LlmCost`，`OXS-Infra` 的 04. Research 有数据 |
| 10 | 已完成：已提交（fa00571 样例和 Dockerfile，f879acb `cdk.json`），已部署（2026-12-27，周日）：`docs/render/dashboard_example/build.py`（`make dashboard-examples`）读 prod 上部署的两个 dashboard，逐个运行 widget 的查询、读 metric，写 `docs/report_example/2_cloudwatch_dashboard/{OXS-Infra,OXS-Strategy}.json`（去掉账号 ID、ARN、IBKR 账户号和邮箱）和 `.pdf`；没有数据的 widget 用示例值并标「示例数字」，2026-12-27 生成时 `OXS-Infra` 35 个表格和图里 15 个、`OXS-Strategy` 18 个里 15 个是示例数字（prod 上只有 2026-12-24、12-25 两天的运行，还没有 performance、rebalance 事件和 `oxs-research` 的运行）；示例值按列名和 metric 写，缺的或多的由 `tests/unit_test/infra/test_dashboard_example.py` 报出。生成时发现 `infra/dashboards.py` 有 5 处 `stats` 别名和字段同名（例如 `latest(status) as status`、`sum(seconds) as seconds`），prod 上 3 个表格查询出错、4 个表格缺 `estimated_usd`、`outside_steps_s` 两列，已改名（`last_status`、`total_s` 等），加了测试，2026-12-27 已部署 `oxs-ops`（`--exclusively`，只改两个 dashboard）。同一个提交修好了 `Dockerfile`（performance 写不了 `accounts/`，见 `2026_12_28_plan.md` 第 2 部分），push 了 image `fa00571bc62050bbd6b7584c36075b099c87c57e`、deploy 了 `oxs-compute`：`oxs-live:15`、`oxs-data-update:15`、`oxs-research:2` 用新 image，`oxs-live-sg` 仍有 19 条、`oxs-research-sg` 1 条 ENABLED schedule。还要做的事移到 `2026_12_28_plan.md` 第 2 部分：`oxs-research` 和 performance 有数据后重新运行 `make dashboard-examples` |
| 费用线 | 已提交（25be4e3），已部署（2026-12-27，周日）：`oxs-live-budget` 预测 $10、实际 $7 通知，$10 停用；`oxs-research-budget` 实际 $2 通知，$3 停用；两个 budget 按不扣 credit 的用量算（AD-66）；`config.yaml` 的 `monthly_budget_usd` 改成 3.0，每天上限约 $0.136。直接 deploy `oxs-ops` 两次都因为同名重建失败、已回滚（见第 1 部分「名字固定的资源要重建时」），之后先存下旧配置、删掉两个旧 budget，再 deploy `oxs-ops --exclusively` 成功。部署后核对过：两个 budget 的金额、通知线、FilterExpression（含 Not RECORD_TYPE = Credit、Refund）、`Metrics` 是 `UnblendedCost`；`oxs-live-budget` 当月用量 $6.087、预测 $6.745，不再是 $0；两个 Lambda 的邮件文字是新的；`oxs-ops` 是 UPDATE_COMPLETE。`config.yaml` 的改动随 PR 11 的 image `5d370a1` 生效 |
| 11 | 已提交（5d370a1），已部署（2026-12-27，周日）：新增 `agent.py`（提出假设的 agent 和它的 5 个工具），`workflow.py` 的摘要改用 `llm.turn`、提出假设交给 agent；`llm.py` 的 `call` 换成按对话调用的 `turn`，运行审计只记每次新增的消息；运行文件加 `rounds`；task role `oxs-research` 加 `gold/*` 只读。本机对 2026-12-27 的 35 篇新闻试跑一次：摘要 4 批写了 25 篇（11 篇有关，另 10 篇这批没回答、留给下一次运行），agent 4 轮（past_hypotheses、search_news、read_articles、record_hypotheses）提出 3 条假设，共 $0.004。push 了 image `5d370a1b49d8a5566fae199c0289afb5fae01e41`，部署了 `oxs-identity`（`oxs-research` 加 `gold/*` 只读）、`oxs-compute`（3 个 task definition 换新 image，19 条 schedule 原地改指新版本；ib-gateway、`oxs-ops` 没有变化）。部署后核对过：`oxs-research` 的 schedule 是 ENABLED、`cron(15 17 ? * MON-FRI *)` America/Chicago，指向 `oxs-research:3`，用 image `5d370a1`；task role `oxs-research` 有 `gold/*` 的读权限和 Nova Micro 的 `bedrock:InvokeModel`；`oxs-live-sg` 仍有 19 条 ENABLED schedule。第一次用 agent 的运行在 2026-12-28 周一 17:15，要检查的事移到 `2026_12_28_plan.md` 第 2 部分 |

## 贡献

本文的贡献算在 [2026_12_30_baseline.md](2026_12_30_baseline.md) 里，不重复计算。
