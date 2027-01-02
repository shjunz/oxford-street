# I6 监控

本文件讲监控 domain：日志、metric、dashboard、alarm、通知邮件和费用到线时的自动停用，以及人平时要做的操作。CDK 代码在 `infra/monitoring.py`、`infra/dashboards.py`、`infra/alert_messages.py`、`infra/cost_stop.py`；费用线本身见 [I7 费用](../I7_Cost/README.md)。

AD、NFR、PD 编号（决策、非功能需求、待定）和故障模式见上一级的 [Infra README](../README.md)；7 个 domain 怎么连在一起见 [I0 AWS 总览](../I0-aws-overview.svg)。

本文件分为 3 节：

1. 告警与自动停用：哪些情况通知人，费用到线怎么停，收到通知后怎么处理
2. 运维：日志看哪里，人平时要做哪些操作
3. 资源：从 cdk synth 生成的资源表

## 1. 告警与自动停用

告警与自动停用指哪些情况会通知 Developer、费用到哪条线时自动停用，以及收到通知后人怎么处理。这部分在 `oxs-ops` stack（`infra/monitoring.py`）。所有通知都发到 SNS topic `oxs-alerts`，再发邮件给 Developer，手机推送用邮件 App 的通知（AD-21、AD-37）；现在的状态和最近的历史看 dashboard `OXS-Infra`、`OXS-Strategy`（AD-60），见下面的「dashboard」。邮件写成几行能直接看懂的文字（AD-48），见下面的「通知邮件」。出错时系统怎么做见 [Infra README](../README.md) 第 4 节。

| 告警 | 状态 | 怎么判断 | 什么时候通知 |
|---|---|---|---|
| task 失败 | 已决定（AD-36） | EventBridge rule 收到 ECS task 停止事件：`oxs-live`、`oxs-data-update`、`oxs-research` 退出码不是 0，或 task 没启动起来 | 马上 |
| Gateway 掉线 | 已决定（AD-46、AD-55） | EventBridge rule 收到 `ib-gateway` task 停止的 ECS 事件，按计划的停止（stop code `ServiceSchedulerInitiated`）除外 | 马上 |
| data_update 没跑完 | 已决定（AD-46） | CloudWatch alarm `oxs-data-update-missing`：`data_update_ibkr` 的成功日志经 metric filter 每小时计数，周六、周日（UTC）不算 | 连续 24 小时没有成功日志时 |
| 调仓没有运行审计 | 已决定（AD-46） | CloudWatch alarm `oxs-rebalance-audit-missing`：rebalance 的成功日志，算法同上 | 连续 24 小时没有成功日志时 |
| 策略回撤 | 已决定（AD-54） | CloudWatch alarm `oxs-drawdown-{strategy}`：performance 打印的 `Drawdown` ≥ `drawdown.threshold`（没有规则时 10%） | performance 收盘后运行时 |
| 费用：预测超过 $10 | 已决定（AD-22） | AWS Budgets `oxs-live-budget`：AWS 预测的当月用量，不算 Amazon Bedrock | 到线时，每月一次 |
| 费用：实际超过 $7 | 已决定（AD-22） | AWS Budgets `oxs-live-budget`：当月实际用量，不算 Amazon Bedrock | 到线时，每月一次 |
| 费用：实际到 $10 | 已决定（AD-22、AD-47） | AWS Budgets `oxs-live-budget`：当月实际用量，发到 `oxs-cost-stop`，自动停用 `oxs-live-sg`、`oxs-research-sg` 和 Gateway；Lambda 停用后发邮件到 `oxs-alerts` | 到线时，每月一次 |
| Amazon Bedrock：实际超过 $2 | 已决定（AD-65） | AWS Budgets `oxs-research-budget`：当月 Bedrock 的实际用量 | 到线时，每月一次 |
| Amazon Bedrock：实际到 $3 | 已决定（NFR-21、AD-65） | AWS Budgets `oxs-research-budget`，发到 `oxs-research-stop`，只停用 `oxs-research-sg`；Lambda 停用后发邮件到 `oxs-alerts` | 到线时，每月一次 |

费用的数字是测试阶段的，正式上线前重新定（AD-22）。两个 budget 都按不扣 credit 的用量算（AD-66），账户还有 credit 时也会到线、停用。两个 budget 每月 1 号重新算，同一个月里每条线只通知一次，所以当月恢复以后再到线不会再停。AWS 账单一天更新几次、有几个小时的延迟，所以收到通知时花费可能已经超过这条线。自动停用后，S3、ECR、CloudWatch Logs 的存储和 Cloud Map 的 private DNS namespace 还在收费。

![I6 监控](I6-monitoring.svg)

通知邮件（AD-48）：

| 来源 | 邮件里有什么 | 文字在哪 |
|---|---|---|
| EventBridge rule（task 失败、Gateway 掉线） | 第一行是 task 名和退出码，接着是停止原因、时间、退出码的含义、先查什么、看日志的命令和 log group 的链接、task ARN | `infra/alert_messages.py` 的 `task_stopped`、`TASKS` |
| CloudWatch alarm（data_update 没跑完、调仓没有运行审计） | alarm 名字和 description：先查什么、看日志的命令、[Infra README](../README.md) 第 4 节对应的故障 | `ALARM_DESCRIPTIONS` |
| CloudWatch alarm（deployment 回撤） | deployment、阈值、先看哪份报告和 dashboard `OXS-Strategy`、怎么切换 | `drawdown_alarm` |
| AWS Budgets（`oxs-live-budget` 的预测 $10、实际 $7，`oxs-research-budget` 的 $2） | AWS 的固定格式：到了哪条线、当月花费 | 改不了 |
| Lambda `oxs-cost-stop`（$10） | 停用了哪些 schedule、Gateway 已停、怎么恢复 | `COST_STOPPED` |
| Lambda `oxs-research-stop`（Amazon Bedrock 的 $3） | 停用了哪些 schedule、交易不受影响、当月不要恢复 | `RESEARCH_STOPPED` |

SNS 邮件的标题固定是 "AWS Notification Message"，所以第一行写摘要。task 停止的邮件最后一行是 dashboard `OXS-Infra` 的链接。测试阶段改文字的步骤：

1. 改 `infra/alert_messages.py`，运行 `make alert-preview` 看效果；有真实事件时存成 JSON，用 `make alert-preview EVENT=event.json` 看。
2. 在 `infra/` 下运行 `npx aws-cdk deploy oxs-ops -c env=prod`，只更新告警，不动其他 stack。
3. 用一次真的失败测试整条链路：`aws ecs run-task` 启动 `oxs-data-update`，用 command override 让它直接 `exit 2`，几分钟内应该收到邮件。换行和事件里缺的字段（例如 task 没启动起来时没有退出码）在邮件里长什么样，以这一步为准。

dashboard（AD-60）：

两个 dashboard 在 console 的 CloudWatch → Dashboards 里，每个 section 是一行标题加它的 widget。最上面有 6 个下拉框，默认都是全部；它们替换 Logs Insights 查询里的 `__oxs_fund__` 这类占位符，metric 图和 alarm 不受影响，标题里写明（前 5 个 2027-01-01 已部署，Mode 2027-01-02 写完、还没部署）：

- **Fund、Strategy 下拉框**：选项是基金名和策略编号，来自 `docs/6_fund_record/fund/{基金}/fund.yaml` 的 `profiles`；查询里换成 `strategy/deployments.yaml` 里对应的 deployment id，所以日志不用加列。行情更新、新闻下载和经济假设的日志没有 deployment，由全部策略共用，选哪个都显示。账户不单独筛：每个策略一个 additional account。没有写进任何基金的策略归"没有登记基金"。新增基金或 deployment 后要部署 `oxs-ops`，选项才会更新。
- **Mode 下拉框**：`Paper 和每日仿真`、`Live 和每日仿真`，按日志的 `trading_mode` 列筛。每日仿真的日志带着它对照的那个 deployment 的 mode，所以选 Paper 时只看到 paper 账户和它自己的仿真。不分 mode 的日志（行情更新、新闻、经济假设，和这个改动上线以前的日志）选哪个都显示。
- **Workflow 下拉框**：RB、PF、DS、MD、FN、HY。日志里没有 workflow 这一列，查询把命令或事件和数据供应商拼起来认。普通文字的日志和 ECS 停止事件只认得出 task，就显示这个 workflow 用到的 task（RB、PF：`oxs-live`、`ib-gateway`；DS：`oxs-live`；MD：`oxs-data-update`、`ib-gateway`；FN：`oxs-data-update`；HY：`oxs-research`），所以没有单独的 Task 下拉框。
- **Container 下拉框**：`oxs.runtime.timing.COMPONENTS` 的 9 个。每一步的耗时按日志的 `component` 列筛；只讲一个 container 的表在 `infra/dashboards.py` 里写明它属于哪个；一行是一次完整运行的表标题写"不按 container 筛"。
- **Role 下拉框**：[roles.csv](../../../2_Core_Entity/Role_Entity/roles.csv) 的 4 个岗位。每张表在 `infra/dashboards.py` 里写明给哪些岗位看。

标题前的 RB、PF、HY 表示这张表只属于这个 workflow。日志里没有的值显示为空，表格的列名或 N/A 文字说明原因，不当成 0。每一步的耗时表都有平均、P95（`pct(seconds, 95)`）和最长秒数。

`OXS-Infra` 默认显示最近 7 天：

| section | 内容 | 数据 |
|---|---|---|
| 01. Overview | alarm 状态、在运行的 deployment、每种 task 的运行结果、每个 workflow 最近一次运行 | alarm；`oxs_event`、`oxs_run` |
| 02. Cost Control | Actual、Estimated、Allocated、Shared 四种成本：每个 AWS service 的账单、每个 task 和 deployment 的估算、每个 component 的估算、ib-gateway 运行分钟数的估算 | AWS/Billing；`oxs_run`、`oxs_step`；ECS service metric |
| 03. Runtime & Scheduling | 基础设施等待（拉 image、注入密钥）和 task 运行时间、程序耗时、锁被占用的次数、EventBridge Scheduler 的调用和出错 | ECS 停止事件；`oxs_run`；AWS/Scheduler |
| 04. Research | `oxs-research` 每一步的耗时、每次运行、当天的 LLM 费用和是否到上限；本机的研究是 N/A | `/ecs/oxs-research`；metric `LlmCost`、`LlmCapped` |
| 05. Strategy | RB4、RB5 每一步的耗时 | `oxs_step` |
| 06. ETL | RB3、MD1–MD7、FN1–FN2 每一步的耗时、每次 data update 的结果、ETL 错误日志 | `oxs_step`、`oxs_run` |
| 07. Simulation | DS1–DS2 每一步的耗时；RB、PF 和每日仿真并排：耗时、P95、峰值内存、成功率、估算成本，两边都有的步骤，每天的平均耗时 | `oxs_step`、`oxs_run` |
| 08. Live & IBKR Gateway | ib-gateway CPU、内存，RB1、RB2 的耗时，每个 deployment 用的账户，Gateway 登录、断线日志；API 延迟 N/A | ECS service metric；`oxs_step`、`oxs_event` |
| 09. Pre-trade Risk | RB7–RB9 的耗时、被挡住的调仓和原因 | `oxs_step`、`oxs_event` |
| 10. Execution | RB10–RB15 的耗时、发出和被拒的订单 | `oxs_step`、`oxs_event` |
| 11. Post-trade Risk | PF1–PF9、RB6 的耗时、切换结算 | `oxs_step`、`oxs_event` |
| 12. Storage, Network & Security | S3 数据量和文件数、权限和认证错误；网络流量 N/A | AWS/S3；日志 |
| 13. Alerts & Incidents | 每小时的成功次数、失败的 task 停止事件、所有 log group 的错误日志 | metric filter；`/aws/events/oxs-task-stopped`；日志 |
| 14. Engineering Metrics | 7 个工程指标的汇总：每种运行的 P95 耗时（Latency）、退出码 0 的比例（Reliability）、每个 agent 的 LLM 调用次数、P95 耗时、token 和费用（Cost）、摘要和假设的校验失败率、假设采纳率、多 agent 的修改次数和 critic 与评审的一致率（AI Evaluation）、每天下载的新闻（Throughput）；Scalability、Productivity 是 N/A | `oxs_run`；`oxs_event`（hypothesis、llm_call）；metric `NewsBytes` |

`OXS-Strategy` 默认显示最近 90 天：

| section | 内容 | 数据 |
|---|---|---|
| 01. Overview | 回撤 alarm、每个 deployment 的累计收益、回撤、每日 PnL（红线是回撤阈值）、最近一次 performance 的净值、收益、Sharpe、deployment 时间线 | 策略 metric；`oxs_event` |
| 02. Research | N/A：IC、因子表现在本机的研究报告里 | — |
| 03. Strategy | 每轮的目标权重个数、总敞口、配置版本 | `oxs_event`（rebalance） |
| 04. ETL & Data Quality | 最近一次成功的 data update；完整性、覆盖率 N/A | `oxs_run` |
| 05. Simulation | 账户和每日仿真并排：累计收益、每日收益、回撤的线图，收益差、原因和 tracking error，收盘持仓差，每日仿真的结果 | `oxs_event`（comparison、position_gap、daily_sim） |
| 06. Live Portfolio | 总敞口、保证金变化、净值；持仓明细 N/A（在 records/） | `oxs_event` |
| 07. Pre-trade Risk | 回撤、降仓比例、保证金、上一轮未成交比例、被挡住的原因 | `oxs_event`（rebalance） |
| 08. Execution | 订单数、发出、被拒、换手率、估算成本、滑点、没成交 | `oxs_event` |
| 09. Post-trade Risk & Attribution | 收益、回撤、波动、Sharpe、归因 | `oxs_event`（performance） |
| 10. IBKR Reconciliation | OXS 盈亏、IBKR 净值变化和差额，没有 IBKR 净值的交易日数 | `oxs_event`（reconciliation） |
| 11. Rebalance & Deployment History | 调仓历史、切换结算、每个 deployment 的运行结果 | `oxs_event`、`oxs_run` |

上线前、实盘不足 1 个交易日时策略 metric 没有点。deployment 上线、切换后要 deploy `oxs-ops`，回撤 alarm 和 `OXS-Strategy` 的图才会加上或去掉。dashboard 只用来看；alarm、通知都不依赖它。

每个下拉框包含哪些表，见 [OXS-Infra](../../../6_fund_record/infra/OXS-Infra-filters.svg) 和 [OXS-Strategy](../../../6_fund_record/fund/OXS-Strategy-filters.svg) 两张图，由 `make dashboard-filters` 从 `infra/dashboards.py` 生成。

两个 dashboard 的样例 PDF 在 `docs/6_fund_record/infra/`（OXS-Infra）和 `docs/6_fund_record/fund/fund_example/S01_futures_momentum/aws_dashboard/`（OXS-Strategy）：`make dashboard-examples` 读 prod 上部署的 dashboard，逐个运行 widget 的查询、读 metric，没有数据的 widget 用示例数字并在页面上标出。`infra/dashboards.py` 加减表格的列或 metric 时，要同时改 `docs/render/dashboard_example/build.py` 的示例值，改 widget 标题或加减 section 时要同时改 `docs/render/dashboard_example/reading-guide.md`（样例 PDF 每节后面的「怎么看」）；`tests/3_unit_test/infra/test_dashboard_example.py` 会报出缺的或多的；deploy `oxs-ops` 后重新生成样例。`stats` 的别名不能和查询读的字段同名（例如 `latest(status) as status`），否则 Logs Insights 拒绝这条查询，或者丢掉用到这个字段的列。`@timestamp` 的聚合（`latest`、`min`、`max`）Logs Insights 给的是 epoch 毫秒数，查询里先命名成 `*_ms`，再用 `fromMillis` 转成时间、`display` 只显示要的列（`infra/dashboards.py` 的 `_times`）。

收到通知后，Developer 按下面的步骤处理：

- **task 失败、Gateway 掉线、data_update 没跑完、调仓没有运行审计**：按 [Infra README](../README.md) 第 4 节对应故障的“怎么恢复”处理。
- **预测超过 $10**：在 Cost Explorer 按 service 看当月用量，确认是不是预期内的。
- **实际超过 $7**：在 Cost Explorer 找出花钱最多的 service 和资源；不是预期内的，手动停掉它。
- **实际到 $10，已自动停用**：
  1. 确认 schedule group `oxs-live-sg`、`oxs-research-sg` 里的 schedule 都是 DISABLED，`ib-gateway` 的 desired count 是 0。没收到 Lambda 的邮件（例如 Lambda 出错），或者 Budgets 的通知到了但还没停用时，手动停用。
  2. 停掉 Gateway 不会撤单、平仓，IBKR 上的挂单和持仓不变；要撤单、平仓时，Trader 在 TWS 里做。
  3. 在 Cost Explorer 找出原因并处理。
  4. 要恢复时，全天运行的 Gateway（live）手动把 `ib-gateway` 的 desired count 改回 1；paper 阶段不用改，下一个窗口的启动 schedule 会改。再 deploy `oxs-compute`，schedule 按 `cdk.json` 重新启用（AD-50）。同一个月里 $10 这一档不会再触发，这个月剩下的时间不再自动停用。
- **看一次 `oxs-research` 运行的 trace**（AD-67）：打开 console 的 CloudWatch → GenAI Observability，或者在 Logs Insights 里查 log group `/aws/bedrock-agentcore/runtimes/oxs-research`，按 `session.id` = `run_id` 筛选；一次运行一条 trace，能看到每个 agent、每次模型调用的 prompt 和 token、每次工具调用。dashboard 只放汇总，不放 trace。没有 trace 但运行成功时，在 `/ecs/oxs-research` 里搜 `Failed to export`。
- **Amazon Bedrock 实际超过 $2**：在 `/ecs/oxs-research` 的日志里看每次调用的 token 数，确认是不是预期内的。
- **Amazon Bedrock 实际到 $3，已自动停用 `oxs-research-sg`**：
  1. 确认 `oxs-research-sg` 里的 schedule 都是 DISABLED；`oxs-live-sg` 和 Gateway 不受影响。
  2. 在 Cost Explorer 看 Bedrock 的用量，在 `/ecs/oxs-research` 的日志里找出 token 用得多的那几天，再改每天的 token 上限。
  3. 当月不恢复：$3 这一档当月不会再触发，恢复后这个月剩下的时间不再自动停用。下个月 1 日后 deploy `oxs-compute`，schedule 按 `cdk.json` 重新启用。

## 2. 运维

运维指日志看哪里、退出码是什么意思，以及人平时要做的操作。
| 项目 | 状态 | 内容 |
|---|---|---|
| 日志 | 已决定 | 标准输出、错误输出写到 CloudWatch Logs，每个 ECS service、task 一个 log group（`/ecs/…`），保留 30 天；task 停止事件在 `/aws/events/oxs-task-stopped`，也保留 30 天（AD-40）；要长期留的运行记录、运行审计在 S3 |
| 状态 | 已决定 | dashboard `OXS-Infra` 按 component 看运行、耗时、成本和异常，`OXS-Strategy` 看每个 deployment 的收益、风控、执行和对账（AD-60）；见第 1 节 |
| 策略 metric | 已决定 | S3 上运行的 `oxs-live` 每个 metric 打印一行 `{"oxs_metric": …}` 的 JSON 日志，metric filter 按它生成 metric（AD-54） |
| 退出码 | 已决定 | `oxs-live`、`oxs-data-update` 返回 0 / 1 / 2（含义见 [Infra README](../README.md) 第 4 节）；performance 在上线前、实盘收益不足 2 天时只打印原因，返回 0 |
| 成功日志 | 已决定 | S3 上运行的 task 最后一行是 `task finished: {命令} exit_code={退出码}`，alarm 按它计数（AD-46） |
| 每个环节的耗时 | 已决定 | S3 上运行的 task 把每个环节的耗时写进运行审计的 `steps`，并在日志里打印一行 `step timings: …`（`oxs.runtime.timing`）；每个环节另打印一行 `oxs_step`、整个任务一行 `oxs_run` 的 JSON，给 `OXS-Infra` 算耗时和估算成本（AD-60） |
| 运行时间图 | 已决定 | `make strategy-diagrams` 从 EventBridge Scheduler、ECS task definition 和 S3 上的运行审计画出每个已部署策略和 News agent 每条定时每天几点触发、每个环节多长时间，放在 [docs/4_Deployed_Schedule/](../../../4_Deployed_Schedule/README.md)；调仓间隔最短 5 分钟（AD-57） |

人工操作（已决定）：

- **策略上线**：Developer 把这个策略 `config.yaml` 的 `paper.enabled` 改成 true，用 `python -m oxs.live deployment create ID 策略 账户 --mode paper`（mode 等于这个环境的 `trading_mode`）和 `deployment activate ID` 登记一个 deployment（AD-59），确认 `cdk.json` 里这个环境的 `schedules_enabled` 是 true、`client_id_base` 有这个账户，提交后 deploy `oxs-compute`（AD-50），再 deploy `oxs-ops` 建回撤 alarm 和 dashboard 的图（AD-60）。
- **策略下线**：Developer 把 `paper.enabled` 改成 false 后 deploy `oxs-compute` 和 `oxs-ops`，再停掉正在运行的 `oxs-live` task；Trader 在 TWS 撤单、平仓。急的时候先在 console 里停用 schedule，下一次 deploy 前把 `config.yaml` 改好。
- **切换 deployment**（flat switch，AD-59）：同一账户换策略、或要停下一个 deployment 时，按顺序做：
  1. `python -m oxs.live deployment stop ID`，提交后 deploy `oxs-compute`：rebalance 的 schedule 变成 DISABLED，performance 继续跑。急的时候 `deployment pause ID` 也能马上让 rebalance 不下单（任务开始时核对状态）。
  2. `python -m oxs.live flatten 策略 --deployment ID --yes`：撤掉这个账户的挂单，平仓单走订单账本，成交和手续费算旧 deployment 的。
  3. 收盘后 `python -m oxs.live performance 策略 --deployment ID --settle`：没有持仓、没有挂单、手续费都到了，就写 `records/settlement.json` 并释放账户 fence；不行时退出码 1，按打印的原因处理后第二天再跑。
  4. `python -m oxs.live deployment close ID`，结算时间成为它的结束时间。
  5. `deployment create --mode` 新的（或再部署原来的策略，用新 id；mode 和这个账户原来的相同）、`deployment activate`，提交后 deploy `oxs-compute` 和 `oxs-ops`。
  回滚：pause 的 deployment 可以 `deployment resume`；stop 以后不能恢复，要按本流程关闭，再给同一个策略建一个新 id 的 deployment。registry 在 git 里，没跑第 2 步之前退回提交再 deploy 就回到原来的 schedule；fence 文件在 S3 开了 versioning，可以恢复上一版。
- **IBKR 登录**：真钱账户大约每周在 IBKR Mobile 批准一次登录（2FA）；paper 账户一般不需要。
- **查看、紧急停止**：`python -m oxs.live status / halt / flatten`；不拿锁、不上传，S3 不通时也能用。

待办：

- [ ] PD-21：事故处理步骤（S3 文件丢失或损坏时按版本恢复；Gateway 长时间连不上）

## 3. 资源

资源指本 domain 在 AWS 里实际建出的每个资源，包括 log group、metric filter、EventBridge rule、alarm、dashboard、SNS topic 和 Lambda。表由 `make infra-resources` 先运行 `cdk synth`，再用 [render/resources.py](../render/resources.py) 读 `infra/cdk.out` 的 CloudFormation template 生成，和部署的资源一致；名字以这张表为准。

<!-- resources:start -->
本表由 `make infra-resources` 从 `cdk synth` 的 CloudFormation template 生成，共 42 个资源，不要手改。

| AWS service | 资源类型 | 名字 | 主要设置 | CDK 文件 |
| --- | --- | --- | --- | --- |
| CloudWatch | Alarm | `oxs-data-update-missing` | metric math LessThanThreshold 1，24 个周期 | `infra/monitoring.py` |
| CloudWatch | Alarm | `oxs-drawdown-strategy_example` | Drawdown GreaterThanOrEqualToThreshold 0.1，1 个周期 | `infra/monitoring.py` |
| CloudWatch | Alarm | `oxs-rebalance-audit-missing` | metric math LessThanThreshold 1，24 个周期 | `infra/monitoring.py` |
| CloudWatch | Dashboard | `OXS-Infra` | — | `infra/dashboards.py` |
| CloudWatch | Dashboard | `OXS-Strategy` | — | `infra/dashboards.py` |
| CloudWatch Logs | LogGroup | `/aws/bedrock-agentcore/runtimes/oxs-research` | 保留 30 天 | `infra/compute_stack.py` |
| CloudWatch Logs | LogGroup | `/aws/events/oxs-task-stopped` | 保留 30 天 | `infra/monitoring.py` |
| CloudWatch Logs | LogGroup | `/aws/lambda/oxs-cost-stop` | 保留 30 天 | `infra/monitoring.py` |
| CloudWatch Logs | LogGroup | `/aws/lambda/oxs-research-stop` | 保留 30 天 | `infra/monitoring.py` |
| CloudWatch Logs | LogGroup | `/ecs/ib-gateway` | 保留 30 天 | `infra/compute_stack.py` |
| CloudWatch Logs | LogGroup | `/ecs/oxs-data-update` | 保留 30 天 | `infra/compute_stack.py` |
| CloudWatch Logs | LogGroup | `/ecs/oxs-live` | 保留 30 天 | `infra/compute_stack.py` |
| CloudWatch Logs | LogGroup | `/ecs/oxs-research` | 保留 30 天 | `infra/compute_stack.py` |
| CloudWatch Logs | MetricFilter | `/ecs/oxs-data-update` | /ecs/oxs-data-update → metric oxs/DataUpdateSucceeded | `infra/monitoring.py` |
| CloudWatch Logs | MetricFilter | `/ecs/oxs-data-update` | /ecs/oxs-data-update → metric oxs/NewsBytes | `infra/monitoring.py` |
| CloudWatch Logs | MetricFilter | `/ecs/oxs-data-update` | /ecs/oxs-data-update → metric oxs/NewsCapped | `infra/monitoring.py` |
| CloudWatch Logs | MetricFilter | `/ecs/oxs-live` | /ecs/oxs-live → metric oxs/CumulativeReturn | `infra/monitoring.py` |
| CloudWatch Logs | MetricFilter | `/ecs/oxs-live` | /ecs/oxs-live → metric oxs/DailyPnl | `infra/monitoring.py` |
| CloudWatch Logs | MetricFilter | `/ecs/oxs-live` | /ecs/oxs-live → metric oxs/Drawdown | `infra/monitoring.py` |
| CloudWatch Logs | MetricFilter | `/ecs/oxs-live` | /ecs/oxs-live → metric oxs/RebalanceFailed | `infra/monitoring.py` |
| CloudWatch Logs | MetricFilter | `/ecs/oxs-live` | /ecs/oxs-live → metric oxs/RebalanceSucceeded | `infra/monitoring.py` |
| CloudWatch Logs | MetricFilter | `/ecs/oxs-research` | /ecs/oxs-research → metric oxs/LlmCapped | `infra/monitoring.py` |
| CloudWatch Logs | MetricFilter | `/ecs/oxs-research` | /ecs/oxs-research → metric oxs/LlmCost | `infra/monitoring.py` |
| CloudWatch Logs | ResourcePolicy | `StopEvents/Policy/ResourcePolicy` | 允许 EventBridge 写 log group | `infra/monitoring.py` |
| EventBridge | Rule | `oxs-ib-gateway-stopped` | ib-gateway stopped，ENABLED | `infra/monitoring.py` |
| EventBridge | Rule | `oxs-oxs-data-update-stopped` | oxs-data-update stopped with an exit code other than 0，ENABLED | `infra/monitoring.py` |
| EventBridge | Rule | `oxs-oxs-live-stopped` | oxs-live stopped with an exit code other than 0，ENABLED | `infra/monitoring.py` |
| EventBridge | Rule | `oxs-oxs-research-stopped` | oxs-research stopped with an exit code other than 0，ENABLED | `infra/monitoring.py` |
| EventBridge | Rule | `oxs-task-stopped` | every task stop of the cluster，ENABLED | `infra/monitoring.py` |
| Lambda | Function | `oxs-cost-stop` | python3.12，超时 60 秒；环境变量 ALERT_TOPIC_ARN、CLUSTER、MESSAGE、SCHEDULE_GROUPS、SERVICE、STOP_GATEWAY | `infra/monitoring.py`、`infra/cost_stop.py` |
| Lambda | Function | `oxs-research-stop` | python3.12，超时 60 秒；环境变量 ALERT_TOPIC_ARN、CLUSTER、MESSAGE、SCHEDULE_GROUPS、SERVICE、STOP_GATEWAY | `infra/monitoring.py`、`infra/cost_stop.py` |
| Lambda | Permission | `CostStop/AllowInvoke:oxsopsCostStopTopicBE904DCE` | 允许 sns 调用 oxs-cost-stop | `infra/monitoring.py` |
| Lambda | Permission | `ResearchStop/AllowInvoke:oxsopsResearchStopTopicE667990F` | 允许 sns 调用 oxs-research-stop | `infra/monitoring.py` |
| SNS | Subscription | `Alerts/<e-mail>/Resource` | email 订阅 oxs-alerts | `infra/monitoring.py` |
| SNS | Subscription | `CostStop/CostStopTopic/Resource` | lambda 订阅 oxs-cost-stop | `infra/monitoring.py` |
| SNS | Subscription | `ResearchStop/ResearchStopTopic/Resource` | lambda 订阅 oxs-research-stop | `infra/monitoring.py` |
| SNS | Topic | `oxs-alerts` | — | `infra/monitoring.py` |
| SNS | Topic | `oxs-cost-stop` | — | `infra/monitoring.py` |
| SNS | Topic | `oxs-research-stop` | — | `infra/monitoring.py` |
| SNS | TopicPolicy | `Alerts/Policy/Resource` | 允许 budgets、events 发消息 | `infra/monitoring.py` |
| SNS | TopicPolicy | `CostStopTopic/Policy/Resource` | 允许 budgets 发消息 | `infra/monitoring.py` |
| SNS | TopicPolicy | `ResearchStopTopic/Policy/Resource` | 允许 budgets 发消息 | `infra/monitoring.py` |
<!-- resources:end -->
