# 架构文档目录、oxs_hypothesis agent、基金 Scorecard：PR 安排

本文写明三个目标要分几个 PR 做、按什么顺序做、已经做出哪些决定：先把架构文档移到 `docs/architecture/`，再接入读新闻、提出经济假设的 oxs_hypothesis agent，最后新增记录整个基金表现的 Scorecard 实体。本文从 2026-12-26 开始记，做完一个 PR 就改它的状态，全部做完后删掉本文，做完的记录在 git 历史里。

本文按从上到下的顺序分为 6 部分：

1. 已经决定的事
2. 成本估算
3. PR 安排
4. 进度
5. 需要确认的事
6. 每个 PR 都要做的事

## 1. 已经决定的事

已经决定的事指 2026-12-26 由你定下来的范围和做法。

| 问题 | 决定 |
| --- | --- |
| 执行顺序 | 先迁移架构文档目录，再统一累计收益算法、拆开费用停用，然后接入 oxs_hypothesis agent，最后新增基金 Scorecard 实体；具体顺序见第 3 部分 |
| 架构文档目录 | 新建 `docs/architecture/`，四个架构文件夹移进去并改名，对照见下表 |
| 策略运行时间图 | `docs/strategy/` 画的是已部署策略在 AWS 上的触发时间和各环节耗时，属于基础设施的运行视图，移进 Infra_architecture 并改名为 `Strategy_runtime` |
| 架构演示 | 新建 `docs/presentation/`，暂时只放一份给创始人团队讲当前架构的演示 PDF，文件名 `oxs-architecture.pdf`，约 12–15 页、20–30 分钟；不用 PPT |
| 演示的生成 | PDF 由 `docs/render/presentation/build.py`（matplotlib）生成，`make presentation` 重新生成，不手改 PDF |
| 报告样例的位置 | `docs/report_example/` 留在 `docs/` 根目录，不移进 `docs/architecture/` |
| 报告样例的分类 | 分三个文件夹：`1_Fund_scorecard/` 放基金 Scorecard 的投资人报告样例；`2_cloudwatch_dashboard/` 放 `OXS-Infra`、`OXS-Strategy` 两个 dashboard 的样例；`3_Task_report/` 放回测报告、每日仿真、实盘报告的样例（现在的 `backtest/`、`daily_sim/`、`live/` 移进去） |
| dashboard 样例的格式 | 按 dashboard 的 section 顺序生成一份样例 PDF，不必和 CloudWatch 上一模一样，但每个 metric 都要出现 |
| 投资人报告的结构 | 每个策略一页，最后一页是整个基金的表现 |
| 基金表现的算法 | 按各策略的资金配比汇总，每个策略的资金不同 |
| 资金配比的来源 | 每个 deployment 在 `strategy/deployments.yaml` 里登记的资金（AD-59） |
| 资金配比的历史 | 新增一个资金配比实体，记下每次配比变化，存进 S3，过去任何一天的基金表现都能重算 |
| 没分配的现金 | 放在 IBKR 账户里，算进基金总资金 |
| 现金利息 | 只算 IBKR 账户里现金的每日利息，从 IBKR 读，算进基金收益；不考虑银行存款 |
| 投资人报告的页面顺序 | 基金页在最前面，后面每个策略一页，最后一页是说明页 |
| 投资人报告的内容 | 按下面的清单 |
| 资金进出 | 入金、出金手动录入，每条记日期和金额 |
| 管理费和业绩报酬 | 管理费每年 1%，业绩报酬 5%；只能人工修改；每个费率记有效期（从哪天到哪天） |
| 基准 | 用一个可配置的基准模板，以后随时调整；模板见下面 |
| 累计收益的算法 | dashboard `OXS-Strategy`、实盘报告 PDF 和回撤降仓统一用时间加权日收益（当天盈亏 ÷ 当天之前的策略权益）的连乘；按固定资金交易时连乘的结果等于 1 + 累计盈亏 ÷ 资金，回撤降仓触发的时点不变 |
| 盈利再投资 | `config.yaml` 的 `paper.reinvest`：false（默认）每轮按 `paper.capital` 下单；true 每轮按到信号日为止的策略权益下单；daily_sim 按同一个资金仿真 |
| 跨账户汇总 | 一个账户同一时间只跑一个 deployment（AD-59），基金表现跨所有账户汇总 |
| 报告样例的数据 | 全部用 strategy_example 的数据生成 |
| 报告样例的存放 | 只放在 git 仓库里，不上传 S3 |
| 报告样例的更新 | 报告、dashboard 的格式改了，同一个 PR 里重新生成对应的样例 |
| agent 的名字 | oxs_hypothesis agent |
| agent 的职责 | 每天读新闻，写新闻摘要，提出经济假设，交给 Quant Researcher；不写数学公式、不写因子定义、不做统计检验；不写策略包、不进 rebalance、不下单 |
| Quant Researcher 的职责 | 挑选经济假设，写成数学公式和因子，用 `research/eval` 检验；检验通过的再进入 ⑤ |
| 经济假设的内容 | 经济逻辑、传导机制、涉及品种、预期方向、预期时间范围、引用的新闻 ID |
| 调用 LLM 的方式 | 经 Amazon Bedrock 调用 Claude，费用进 AWS 账单；task role 授权，不放 API key |
| 用的模型 | 一律用 Bedrock 上最便宜的 Claude 模型 |
| 新闻下载限额 | 每天最多下载 1 MB，超出就停止当天的下载 |
| 先 workflow 后 agent | 第一版是 workflow：过滤、摘要、提出假设，步骤由代码固定；质量稳定后，再把提出假设这一步升级成 agent，单独一个 PR |
| agent 阶段的工具 | 全部只读：查新闻、查以前提出过的假设、读公有 gold 日线看行情背景；没有写策略包、下单的工具 |
| agent 阶段的上限 | 每天有轮数和 token 上限，到了就停 |
| 基金 Scorecard | 新增一个实体，记录 Oxford Street 整个基金的表现，以后用来向投资人展示、融资 |

架构文档目录的对照如下：

| 现在 | 迁移后 |
| --- | --- |
| `docs/C4_System_architecture/` | `docs/architecture/System_architecture/` |
| `docs/D4_Data_architecture/` | `docs/architecture/Data_architecture/` |
| `docs/I_Infra_architecture/` | `docs/architecture/Infra_architecture/` |
| `docs/T2_Test_architecture/` | `docs/architecture/Test_architecture/` |
| `docs/strategy/` | `docs/architecture/Infra_architecture/Strategy_runtime/` |

投资人报告各页的内容如下：

- **基金页的概要**：成立日、当前净值和资金规模、各策略和现金的配比。
- **基金页的收益指标**：累计收益、年化收益、MTD、YTD、近一年、最好和最差的一个月。
- **基金页的风险指标**：年化波动率、Sharpe、Sortino、最大回撤、当前回撤、Calmar。
- **基金页的图**：净值曲线和基准对比、回撤曲线、按月收益表（年 × 月）、配比随时间变化的堆叠面积图。
- **基金页的贡献**：每个策略和现金利息对基金收益的贡献（配比 × 收益），按月和 YTD。
- **基金页的分散**：各策略日收益之间的相关性矩阵。
- **策略页的概要**：一句话策略说明、交易的品种、上线日、当前资金和占基金的配比。
- **策略页的收益和风险指标**：和基金页相同的一组，方便对比。
- **策略页的图**：累计收益曲线、回撤曲线、按月收益表。
- **策略页的交易**：平均总敞口、保证金占用、换手率、交易成本（手续费加滑点，bps）。
- **说明页**：数据区间；只含真钱账户；扣费前还是扣费后；累计收益用复利；基准的定义；回测或仿真结果如果出现，要和真钱业绩分开并写明是模拟的。

基准模板如下。每个基准有有效期，换基准时结束旧的一条、加一条新的，过去的报告仍按当时的基准重算；成分的权重加起来是 1：

```yaml
benchmarks:
  - id: main
    name: 管理期货行业指数
    valid_from: 2027-01-01
    valid_to: null              # null = 一直有效
    components:
      - name: SG CTA Index
        weight: 1.0
        source: manual           # 每月手动录入
  - id: equity
    name: 美股
    valid_from: 2027-01-01
    valid_to: null
    components:
      - name: S&P 500（用 MES 连续合约近似）
        weight: 1.0
        source: gold:CONTFUT:MES:CME
risk_free:                       # 算 Sharpe、Sortino 和超额收益
  name: 美国 3 个月国债收益率
  valid_from: 2027-01-01
  source: manual
```

## 2. 成本估算

成本估算指新增的东西每月要多花多少钱，按一个月 22 个交易日估算，都是 AWS 账单上的费用。Bedrock 的价格暂时按 Anthropic 直接调用的 Claude Haiku 5.5 价格（每百万 token 输入 $0.10、输出 $0.50）估算，Bedrock 的实际价格待确认。

| 项目 | 估算依据 | 每月 |
| --- | --- | --- |
| 新闻存储 S3 | 每天最多 1 MB，一年最多约 0.3 GB；按天合并成一个文件写入 | < $0.01 |
| 新闻下载、oxs_hypothesis 的 Fargate task | 0.5 vCPU / 2 GB ARM64（同 AD-49），每天两个 task 各约 5 分钟 | 约 $0.1 |
| workflow 阶段（Bedrock） | 1 MB 正文约 25 万 token；过滤每天约 25 万输入、1 万输出，摘要和假设约 2 万输入、1 万输出 | 约 $1 |
| agent 阶段（Bedrock） | 每天最多约 10 轮，合计约 30 万输入、3 万输出；按每天 token 上限封顶 | 约 $1 |
| CloudWatch | 新增约 3 个 custom metric（新闻字节数、是否触顶、LLM 费用）和 2 个 alarm；现有 6 个 metric、3 个 alarm，加上后是 9 个 metric、5 个 alarm，仍在免费额度（各 10 个）内 | $0；超出免费额度后每个 metric 每月 $0.30 |
| 基金 Scorecard | 在已有任务里汇总，多跑几秒；结果文件很小 | < $0.01 |
| **合计** | — | **约 $2–2.5** |

- **最大的一项是 Bedrock**：存储和计算加起来不到 $0.2，CloudWatch 暂时在免费额度内；上线第二个 deployment 后 metric 会超出免费额度，每个 deployment 每月多约 $1.20。
- **现有费用已经超过费用线**：按 Infra_architecture README 第 6 节，schedule 启用后 paper 阶段每月约 $10.1（其中 ib-gateway 约 $7.9），已经高于 NFR-14 的 $3，每月 9–10 号前后会被 AD-47 自动停用；schedule 没启用时只有固定月费约 $1.0。加上新增的约 $2–2.5，合计约 $12–12.6。按 AD-47，到 $3 会停用整个 schedule group `oxs`，包括 rebalance 和 performance。所以 PR 5 先定下 LLM 的月预算，拆开停用范围，LLM 超限时只停 oxs_hypothesis、不停交易，之后才有 Bedrock 费用；$3 这条线本身要不要提高，需要先由你决定（NFR-14），见第 5 部分。
- **估算要用实际数据校准**：PR 8 和 PR 10 每次运行把 token 用量和费用写进运行审计，第一个月结束后用 AWS 账单核对，再更新本节。

## 3. PR 安排

PR 安排指每个 PR 的内容，按顺序合并。顺序按四条原则排：先定算法再生成样例，样例只生成一次；先拆开费用停用再产生 Bedrock 费用；外部未知数在设计阶段先验证；补不回来的原始数据尽早开始记录。

| PR | 阶段 | 内容 | 改代码 |
| --- | --- | --- | --- |
| 1 | 准备 | 用 `git mv` 迁移四个架构文件夹和 `docs/strategy/`；同步所有引用旧路径的地方（四个架构文件夹目前 56 个文件，另加 `docs/strategy/` 的引用，含 `Makefile` 的 `strategy-diagrams`、各 `render/` 脚本、`tests/schema_check.py`、`infra/`、`pyproject.toml`、`.claude/rules/architecture-docs.md`、PR 模板、所有 README）；`docs/report_example/` 分成 `2_cloudwatch_dashboard/` 和 `3_Task_report/`，同步引用它的 README（根目录、`strategy/`、`src/oxs/simulation/`、`src/oxs/risk/post_trade/`）；`docs/render/copy-sources.py` 的 `SKIP_SUFFIXES` 加 `.pptx`；重新生成所有图和 `docs/copy/`；路径是字符串，GitNexus 图谱查不到，改完再用文本搜索确认旧路径一处不剩 | 只改路径和跳过列表 |
| 2 | 准备 | 给创始人团队讲当前架构的演示 PDF：新建 `docs/presentation/`，暂时只放这一个 .pdf，生成脚本放在 `docs/render/presentation/`；内容按 PR 1 之后的目录和现有架构文档写，讲系统做什么、每天的任务、模块、数据、AWS、测试、现状和接下来的计划；可以和后面任何 PR 并行 | 否 |
| 3 | 策略指标 | 累计收益统一用时间加权日收益的连乘：`oxs.risk` 新增 `risk_strategy_returns`；`src/oxs/live/runner.py` 推给 dashboard 的 `CumulativeReturn`、`Drawdown`、`strategy-pnl.csv` 的 `return`、`lifetime-pnl.csv` 和回撤降仓都用它；新增 `paper.reinvest`，rebalance 和 daily_sim 按它决定下单资金，运行记录新增 `capital`；同步 AD-54、D2 数据字典、D3 运行记录 schema、模块 README、`strategy_template` | 是 |
| 4 | 策略指标 | dashboard 样例：用 strategy_example 的数据，按 `OXS-Infra`、`OXS-Strategy` 的 section 顺序生成两份样例 PDF，放进 `docs/report_example/2_cloudwatch_dashboard/`；版式不必和 CloudWatch 一样，但两个 dashboard 的每个 metric、每个表格的每一列都要出现；生成脚本和 `infra/dashboards.py` 的 section 定义对照，dashboard 加减 metric 时脚本报错 | 是，只加生成样例的脚本 |
| 5 | 安全前提 | 拆分费用停用：给 LLM 单独设一个按服务过滤的 budget，超限只停 oxs_hypothesis 的 schedule，不停 rebalance、performance；更新 NFR-14、AD-22、AD-47 和 I5、I6 图 | 是，含 `infra/` |
| 6 | 假设 agent | oxs_hypothesis 设计：先验证 eu-west-2 能否经 Bedrock 调用最便宜的 Claude 模型和它的价格，确认新闻源的许可，结论写进设计；C1 加新闻供应商和 Amazon Bedrock，C2 加 oxs_hypothesis container 和新步骤；registry 加新闻、新闻摘要、经济假设的实体、数据集、步骤、任务；经济假设的 schema 一次定全，含 Quant Researcher 写回的状态和否决原因；I 文档加 NFR、AD 和 I2、I3 图 | 否 |
| 7 | 假设 agent | 新闻 ETL：`etl/provider/` 下新增新闻供应商，沿用 data_update 每个供应商一个任务的做法；bronze 只存正文，每天按 1 MB 限额停止下载，下载记录写明是否触顶 | 是 |
| 8 | 假设 agent | oxs_hypothesis workflow：读当天新闻，经 Bedrock 过滤、写摘要、提出经济假设；输出按 JSON schema 校验，摘要和假设引用的新闻 ID 必须在当天输入里；每次运行把 token 用量和费用写进运行审计；先在本机运行 | 是 |
| 9 | 假设 agent | 部署新闻下载和 oxs_hypothesis：新闻供应商的 data_update schedule、oxs_hypothesis 的 ECS task definition 和 data_update 之后的 schedule、task role 的 Bedrock 调用权限，一次部署 | 是，含 `infra/` |
| 10 | 假设 agent | agent 阶段：workflow 跑满约 4 周、Quant Researcher 认为假设的质量够了才做；提出假设这一步改用 Claude 的 tool use，由模型决定查哪些新闻、看哪些行情、做几轮；工具全部只读；每天的轮数和 token 上限；用写回的状态和以前提出过的假设去重 | 是 |
| 11 | Scorecard | 基金 Scorecard 设计：资金配比、基金每日表现、资金进出、费率的实体，基准模板，registry R1–R3、R6，D1、D2 图，数据字典，D3 schema | 否 |
| 12 | Scorecard | 数据采集：`python -m oxs.live deployment …` 修改资金、上线或下线时追加资金配比记录到 S3；资金进出的录入命令；`fees.yaml` 和基准模板；IBKR 应计利息并进期货计划 PR 5 的账户快照一起采集 | 是 |
| 13 | Scorecard | 计算和报告：按资金配比跨账户汇总各 deployment 的账本和现金利息，扣管理费和业绩报酬，剔除资金进出，算出基金表现和基准对比，写进运行记录；生成投资人报告（基金页、每个策略一页、说明页），用 strategy_example 的数据在 `docs/report_example/1_Fund_scorecard/` 放一份样例 | 是 |

和期货扩展计划（`2026_12_25_futures_onboarding_plan.md`）的交错顺序如下：

1. **先做本计划的 PR 1**：它改的文件最多，最怕和其他分支冲突；做完之前，其他 PR 不改架构文档。
2. **再做期货计划的 PR 4、5**：期货 PR 5 改账户快照时，顺手加上 IBKR 应计利息，本计划 PR 12 就不用再改账户代码。
3. **然后按本计划的 PR 2–10 往下做**：期货计划剩下的 PR 6–9 插在本计划的 PR 10 和 PR 11 之间；期货 PR 6 的 Flex 对账也用来核对每月入账的利息。

## 4. 进度

| PR | 状态 |
| --- | --- |
| 1 | 已提交（323ba66） |
| 2 | 已完成，等评审（未提交）：`docs/presentation/oxs-architecture.pdf`，15 页 |
| 3 | 已完成，等评审（未提交） |
| 4 | 下一个 |
| 5–13 | 未开始 |

## 5. 需要确认的事

需要确认的事指做 PR 时遇到、还没有决定的问题，确认后移到第 1 部分。

### 5.1 架构文档目录

- **`OXS-Infra` 样例的数据**：`OXS-Infra` 的内容是 task 次数、Gateway 的 CPU 和内存、费用、错误日志，strategy_example 的 records 里没有这些。建议用 prod 上 strategy_example 运行时的真实数字，没有的项目用示例数字并在页面上标出。
- **NFR-14 的 $3 费用线**：paper 阶段 schedule 启用后每月约 $10.1，高于 $3，每月 9–10 号前后会自动停用整个 schedule group。建议在 PR 5 之前定下新的费用线。
- **演示要不要随架构更新**：建议架构有大的变化（新 container、新任务、新 AWS 资源）时同步更新 `build.py` 并重新生成 PDF，写进第 6 部分；或者只在需要讲的时候再更新。
- **其余 docs 文件夹放哪**：`docs/render/`、`docs/copy/`、`docs/src_next_update/` 是否留在 `docs/` 根目录。建议不动。
- **文件夹内的名字**：`D1_domain`、`T1_coverage`、`C1-context.svg` 这类子文件夹和图的文件名是否保留。建议保留，C1–C4、D1–D4、I1–I6、T1–T2 仍是图的编号。
- **`docs/copy/` 的文件名前缀**：迁移后平铺副本的文件名会多一段 `architecture__`。建议接受。

### 5.2 oxs_hypothesis agent

- **代码文件夹和任务名**：建议代码放 `src/oxs/hypothesis/`（包名已经是 `oxs`，不再重复），ECS task 叫 `oxs-hypothesis`。
- **最便宜的模型是哪个**：候选是 Claude Haiku 5.5。上线前在 Bedrock 价格页确认价格，并确认 eu-west-2 能否调用，不能的话是否接受 cross-region inference。
- **LLM 费用和交易的停用要拆开**：Bedrock 费用会算进 AWS 账单，按 AD-47，月费到 $3 时会停用整个 schedule group `oxs`，包括 rebalance 和 performance。建议给 LLM 单独设一个按服务过滤的 budget，超限只停 oxs_hypothesis 的 schedule。
- **NFR-14 的费用线**：LLM 费用进 AWS 账单后，$1 / $2 / $3 这三条线要不要提高，LLM 的月预算定多少。
- **1 MB 怎么计**：建议按当天写进 bronze 的正文 UTF-8 字节数计，以芝加哥时间的交易日为一天；会超过限额的那篇文章整篇不存，不截断。
- **触顶以后的行为**：建议任务正常结束（返回 0），在下载记录和运行审计里标出触顶，推一个 CloudWatch metric；连续几天触顶时再调整限额。
- **限额内先下哪些新闻**：按供应商顺序、按发布时间，还是按和 6 个期货品种的相关性排序。
- **新闻供应商**：用哪些免费源（RSS、Fed / ECB / EIA 公告、GDELT 等），以及许可是否允许长期存全文；不允许的话只存标题、链接、发布时间和摘要。
- **步骤编号**：新步骤接着编成 ㉛ 起的新任务，还是编成 ② 的子步骤。建议从 ㉛ 起，作为 C2 表格里一类独立的定时任务。
- **agent 阶段的上限定多少**：建议每天最多 10 轮、30 万 token，超出就停。
- **Quant Researcher 怎么反馈**：经济假设的状态（待看、采纳、否决）和否决原因由 Quant Researcher 写回，agent 阶段查以前的假设时能看到，避免重复提出已经否决的假设。写回的方式待定。

### 5.3 基金 Scorecard

- **只算真钱账户**：建议给投资人看的业绩只用 mode 是 live 的 deployment；paper、回测、每日仿真的结果单独标出，不合进业绩记录。
- **资金配比实体的粒度**：建议是基金 × 策略 × 有效期，记资金和来源的 deployment id；没分配的现金也作为一行（策略写 `cash`），这样每天各策略和现金的配比加起来是 100%。
- **配比实体怎么写入**：建议在 `python -m oxs.live deployment …` 修改资金、上线或下线时，同时追加一条配比记录到 S3；以前的记录不改。
- **IBKR 利息怎么读**：IBKR 对闲置现金每天计提利息、每月入账一次。建议每天用账户的已计提利息（TWS API 账户数据里的 accrued cash）的变化作为当天的利息，月度入账时用 Flex 结单核对。paper 账户是否计提利息、计提规则（例如小额余额不计息）先在 paper 上验证。
- **现金放在哪个账户**：没分配的现金放在某个策略的账户里，还是单独一个不跑策略的 IBKR 账户。放在策略账户里时，要把这个账户的现金拆成策略资金和没分配的现金两部分。
- **基金当日收益**：建议 = 各策略当日盈亏之和加当日现金利息，除以前一天的基金净值；等于各策略和现金的当日收益按资金配比加权。基金累计收益再把每天的收益复利起来。
- **实体怎么拆**：建议资金配比、基金每日表现（基金 × 交易日：净值、当日收益、累计收益、回撤）两个实体都存；按月、按年的汇总由每日表现算出，是否单独存一张表待定。策略页直接用已有的 EXE-5 StrategyPnl，不另建实体。
- **资金进出怎么录入**：仓库是公开的（AD-42），投资人和金额不能进 git。建议用一个命令（例如 `python -m oxs.fund flow add`）把每条入金、出金追加写进 S3，记日期、金额、币种、类型（入金或出金）；以前的记录不改，录错了再追加一条更正。
- **资金进出按哪天生效**：建议按当天收盘后生效，当天的收益按入金前的净值算。
- **费率放在哪**：费率不是机密，建议和 deployment 一样放进 git（例如 `fund/fees.yaml`），每个费率一行，有 `valid_from`、`valid_to`；改费率 = 结束旧的一行、加一行新的。
- **管理费怎么计提**：建议每天按前一天净值 × 1% ÷ 365 计提，从基金收益里扣。
- **业绩报酬怎么算**：建议用高水位（只对超过历史最高净值的部分收 5%），每年结算一次，平时每天计提；有没有门槛收益（hurdle）待定。
- **基准的数据从哪里来**：SG CTA Index 和美国国债收益率 IBKR 不提供，模板里写成每月手动录入；美股用公有 gold 里的 MES 连续合约近似，不含分红。是否换成别的数据源待定。
- **回撤降仓要不要一起改成复利**：已定（PR 3），一起改成时间加权日收益的连乘；按固定资金交易时和原来相加的算法结果相同，不用回测对比。
- **复利和固定资金**：已定（PR 3），用 `paper.reinvest` 选择每轮按固定资金还是按策略权益下单，两种都按时间加权日收益算收益率，报告写明这个口径。
- **合规**：NFR-10 写的是"个人或家庭账户，没有合规要求"。向外部投资人展示业绩、融资会带来新的监管要求，需要先找专业人士确认，再定 NFR 和报告的写法。现在查到的 FCA 规则要点（COBS 4.6，非 MiFID；MiFID 业务对应 COBS 4.5A）：过往业绩不能是宣传材料里最显眼的内容；要覆盖最近 5 年（不满 5 年就覆盖全部期间），按完整的 12 个月区间展示，不满 12 个月不能展示；写明区间和数据来源；模拟业绩（例如回测）只能基于相同或底层投资、指数的真实历史，假设要有客观数据支持，并且要醒目地写明是模拟的、过往业绩不代表将来；向非零售投资人推广基金还受 FSMA 第 238 条和 COBS 4.12B 的限制，一般只能面向经认证的高净值或成熟投资人。行业里自愿遵守的业绩展示标准是 CFA Institute 的 GIPS。以上要以 FCA Handbook 当时的原文和专业意见为准。

## 6. 每个 PR 都要做的事

- **改代码前**：对每个要改的函数、类用 GitNexus `impact` 查调用方和所属流程，在 PR 描述里写明风险等级；HIGH、CRITICAL 先停下说明。结果是 `UNKNOWN` 或调用方为空时，用文本搜索确认，不当作没有影响。
- **改完、提交前**：用 GitNexus `detect_changes`（scope all）核对这次改到的符号和流程是否都是预期的，结果带 `partial` 或 `truncated` 时重跑。
- **架构文档**：按 `.claude/rules/architecture-docs.md` 同步，运行对应的 `make diagrams`、`make data-diagrams`、`make infra-diagrams`、`make test-diagrams`。
- **成本**：改到新闻量、模型、调用次数或 AWS 资源时，同步更新第 2 部分的成本估算。
- **报告样例**：改到回测报告、每日仿真、实盘报告或两个 dashboard 的格式时，用 strategy_example 的数据重新生成 `docs/report_example/` 里对应的样例。
- **测试**：`pytest` 全部通过。
- **合并后**：运行 `make gitnexus` 重建索引。
