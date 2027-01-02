# Dashboard 怎么看

本文件是 dashboard 样例 PDF 里每节后面那一页「怎么看」的文字，`docs/render/dashboard_example/build.py` 读它，每个 `##` 节画成一页，放在同名 section 后面。改完运行 `make dashboard-examples FROM_JSON=1` 重画 PDF，不用登录 AWS。

写法：

- `#` 是 dashboard 名，`##` 是 section 标题，和 dashboard 上的完全一样。
- 每节固定三个 `###`：这一节回答什么问题、每个 widget 怎么看、异常时做什么。
- `####` 是 widget 标题，和 dashboard 上的完全一样；没有标题的 N/A 文字不用写。
- 表格的每一列在 widget 下面占一个子条目，写成 `  - \`列名\`：一句话含义`；几列含义相同时写在同一个子条目里，例如 `` `first_run`、`last_run`：…``。图的每条线、alarm 的每个名字也各占一个子条目。
- 每个 widget 再写一条「正常：」和一条「异常：」。
- `# {dashboard}` 和它的第一个 `##` 之间的文字画在 PDF 的首页（例如 filter 怎么填）。
- dashboard 多了或少了 section、widget、表格的列，build.py 和它的测试会停下并列出来。

数字以 strategy_example 为例：每个交易日芝加哥时间 08:30–15:00 每 30 分钟调仓一次（一天 14 次），16:15 performance，16:45 data_update，IB Gateway 08:15 启动、17:35 停止；`paper.capital` 是 300,000 美元。表格里的时间都是 UTC。

# OXS-Infra

### 页面顶部的 6 个 filter

- 在 CloudWatch 上打开 dashboard，页面顶部有 6 个下拉框，默认都是“全部”。平时不用动；想缩小范围时选一项，表格自动重新查询。选了几个时，表格只留同时符合的行。
  - `Fund`：看哪个基金。选项是 `fund.yaml` 里的基金名；没有写进任何基金的策略在“没有登记基金”里。
  - `Strategy`：看哪个策略，选项是策略编号和名字。每个策略在自己的 IBKR additional account 上运行，所以选策略就是选账户。
  - `Mode`：看 paper 账户还是 live 账户。选项是“Paper 和每日仿真”“Live 和每日仿真”：每日仿真按 deployment 运行，跟着它对比的那个账户一起显示，paper 和 live 不会混在一起。
  - `Workflow`：RB 调仓、PF 表现评估、MD 行情数据更新、FN Fed 新闻下载、HY 经济假设、DS 每日仿真。每一步算在启动它的那次运行里：RB 补下载行情时跑的 MD 步骤，选 RB 才看得到。
  - `Container`：步骤属于哪个 container。耗时表和 component 成本表按每行的 `component` 筛；其他表整张属于一个 container，选别的 container 时整张表没有数据。
  - `Role`：哪个岗位要看这张表。选一个岗位后，不归它看的表没有数据。
- 看一个基金里的一个策略：选 `Fund` 和 `Strategy`，其他保持“全部”。两个下拉框不会互相缩小选项，选了别的基金的策略时表格是空的。同一个策略上线过几次时，几段运行都在，表格里按 deployment 分开。
- 新增基金或 deployment 后，要部署 `oxs-ops`，选项才会更新。
- 被筛掉的表仍占位置，显示没有数据，不是出错；看异常前先把下拉框选回“全部”。标题写着“不按 … 筛”的表不跟着写出的下拉框变：一行是一次完整的运行，经过多个 container；或者日志里没有基金和策略。
- 一个环境只交易一种账户（paper 或 live，`infra/cdk.json` 的 `trading_mode`），prod 现在是 paper，所以 `Mode` 选 Live 时只剩全部策略共用的行。加上 `Mode` 以前写的调仓、表现评估日志没有记账户种类，选哪一项都会显示，30 天后过期。
- 选了 `Fund` 或 `Strategy` 后，别的策略的行不显示；行情更新、新闻下载和经济假设的行一直显示，因为它们由全部策略共用。只想看策略自己的行，`Workflow` 再选 RB、PF 或 DS。
- 03 节的等待时间和锁、06 节的 ETL 错误日志、08 节的 Gateway 登录日志、12 节的权限日志，只认得出是哪个 task 写的。选一个 workflow 时显示它用到的 task：RB、PF 是 `oxs-live` 和 `ib-gateway`，DS 是 `oxs-live`，MD 是 `oxs-data-update` 和 `ib-gateway`，FN 是 `oxs-data-update`，HY 是 `oxs-research`。所以这几张表里，RB 和 PF 的内容相同。
- FN 步骤改算 ETL 以后还没重做 image：重做并部署之前写的日志仍记成 Research，看这些 FN 步骤时 Container 选 Research。
- 图、alarm 和 13 节的两张表不跟着任何 filter 变，标题里写明；13 节不筛，是为了不漏看错误。

## 01. Overview

### 这一节回答什么问题

系统现在有没有告警、哪些 deployment 在运行、每种任务最近 7 天跑成功了几次。

### 每个 widget 怎么看

#### alarm 状态（不跟着 filter 变）

- 每个 alarm 一行，左边是状态：OK 正常，ALARM 已触发，INSUFFICIENT_DATA 还没有数据。
  - `oxs-data-update-missing`：data_update_ibkr 连续 24 小时没有成功（周六、周日按 UTC 不算）。
  - `oxs-rebalance-audit-missing`：rebalance 连续 24 小时没有成功（同上）。
  - `oxs-drawdown-{deployment}`：这个 deployment 的实盘回撤到了阈值，见 `OXS-Strategy` 第 01 节。
- 正常：全部 OK。
- 异常：任何一个 ALARM；ALARM 都会发邮件。

#### RB 在运行的 deployment（最近一次运行时的状态）

- 每个 deployment 一行，取它最近一次运行时记下的值。
  - `deployment`：deployment id。
  - `last_status`：`deployments.yaml` 里的状态（created、active、paused、stopped、closed）。
  - `last_account`：它用的 IBKR 账户（账户别名，不是账户号）。
  - `last_strategy`：它运行的策略。
  - `last_run`：最近一次运行的时间。
- 正常：要交易的 deployment 是 active，`last_run` 是今天或最近一个交易日。
- 异常：状态不是你以为的；`last_run` 停在几天前。

#### task 运行结果（次数）（不按 container 筛）

- 每种运行、每个退出码、每个归属一行。
  - `oxs_run`：运行的命令，例如 rebalance、performance、data_update。
  - `exit_code`：退出码。0 正常；1 被挡住或被拒（调仓被风控拦下、订单被拒、锁被占）；2 运行中出错；143 被 ECS 停止。
  - `owner`：这次运行属于哪个 deployment；data_update 写数据源（ibkr、fed）。
  - `runs`：最近 7 天的次数。
- 正常：几乎全是 0；rebalance 每个交易日 14 次，performance、data_update 每个交易日 1 次。
- 异常：出现 2 或 143；1 的次数增加；某种运行的次数比交易日数少。

#### 每个 workflow 最近一次运行（退出码、秒）（不按 container 筛）

- 每个 workflow 一行，取它最近一次运行。
  - `command`、`provider`：合起来认出 workflow：rebalance 是 RB，performance 是 PF，data_update 加 ibkr 是 MD、加 fed 是 FN，research_hypothesis 是 HY。
  - `last_run`：最近一次运行结束的时间。
  - `last_exit_code`：这次运行的退出码，含义和上一张表的 `exit_code` 相同。
  - `last_seconds`：这次运行的秒数。
- 正常：5 行都在，`last_run` 是最近一个交易日，`last_exit_code` 是 0。
- 异常：少一行，说明这个 workflow 在所选时间范围内没有运行；`last_exit_code` 不是 0。

### 异常时做什么

- 每个 alarm 的邮件里写了先看什么、看日志的命令；处理见 `docs/3_architecture/Infra_architecture/README.md` 第 4 节对应的故障。
- 退出码不是 0 的运行，每次都会收到 task 失败的邮件；同一节的故障模式表写了每种情况怎么恢复。

## 02. Cost Control

### 这一节回答什么问题

花了多少钱、钱花在哪个 deployment 和哪个 component 上。

### 每个 widget 怎么看

#### Actual：每个 AWS service 本月累计（USD）（不跟着 filter 变）

- 每个 AWS service 一条线，是 AWS Billing 给的本月累计费用（us-east-1 的 `EstimatedCharges`，大约每 6 小时更新）。
  - `AmazonECS`、`AmazonS3`、`AmazonCloudWatch` 等：这个 service 本月到现在的费用（USD）。
- 正常：每条线在月内一直上升，每月 1 日回到 0；合计远低于 $10。
- 异常：某条线突然变陡；合计接近 budget 的线：$7 发邮件，预测 $10 发邮件，实际 $10 自动停用全部 schedule 和 ib-gateway。没有线说明 Billing preferences 没打开 billing alerts（N/A）。

#### Shared：ib-gateway 运行分钟数的估算成本（所选时间范围）（不跟着 filter 变）

- 一个数字。
  - `ib-gateway（USD）`：所选时间范围内 ib-gateway 运行的分钟数 × $0.0385/小时（Fargate x86 单价，含 public IPv4）。
- 正常：每个工作日约 9 小时 20 分钟（08:15–17:35 芝加哥时间），约 $0.36，7 天约 $1.8。
- 异常：明显更高，说明 Gateway 在时间窗口外还开着。

#### /ecs/oxs-live：估算成本（USD，运行秒数 × Fargate 单价）（不按 container 筛）

- 每个 deployment、每种运行一行；单价 $0.0318/小时，只算程序运行的秒数，不含拉 image、注入密钥的等待。
  - `deployment`、`account`、`strategy`：发起运行的 deployment、它的账户和策略。
  - `oxs_run`：运行的命令（rebalance、performance）。
  - `runs`：次数。
  - `total_s`：这些运行的秒数之和。
  - `outside_steps_s`：不在任何计时步骤里的秒数（启动、导入、上传文件）。
  - `estimated_usd`：`total_s` × 单价。
- 正常：rebalance 每次约 1–2 秒；整张表一周在 $0.01 以下。
- 异常：某个 deployment 的 `total_s` 突然变大；`outside_steps_s` 占 `total_s` 的大部分，说明时间花在步骤以外。

#### /ecs/oxs-data-update：估算成本（USD，运行秒数 × Fargate 单价）

- 每个数据源、每种运行一行；单价 $0.0586/小时。
  - `provider`：数据源（ibkr、fed）。
  - `oxs_run`：运行的命令（data_update）。
  - `runs`：次数。
  - `total_s`：这些运行的秒数之和。
  - `outside_steps_s`：不在任何计时步骤里的秒数。
  - `estimated_usd`：`total_s` × 单价。
- 正常：ibkr 每次约 3 分钟（下载占大部分）。
- 异常：`total_s` 每次明显变长；`runs` 比工作日数少。

#### /ecs/oxs-live：每个 component 的估算成本（USD，只算最外层的步骤）

- 每个 component、每种运行一行；嵌套在别的步骤里的步骤不重复算。
  - `component`：步骤所属的 component（Live、ETL、Strategy、Pre-trade Risk、Execution、Post-trade Risk、Runtime 等）。
  - `command`：运行的命令。
  - `total_s`：这个 component 的步骤秒数之和。
  - `estimated_usd`：`total_s` × 单价。
- 正常：rebalance 里 Live（连接 IBKR、读时钟和日历）占大部分。
- 异常：某个 component 的秒数突然变大，说明它里面有一步变慢了。

#### /ecs/oxs-data-update：每个 component 的估算成本（USD，只算最外层的步骤）

- 每个 component、每种运行一行。
  - `component`：步骤所属的 component（ETL、Research、Runtime）。
  - `command`：运行的命令。
  - `total_s`：这个 component 的步骤秒数之和。
  - `estimated_usd`：`total_s` × 单价。
- 正常：ETL 占几乎全部。
- 异常：Runtime（上传、锁）的秒数变大。

### 异常时做什么

- 费用到 $10 时 Lambda `oxs-cost-stop` 自动停用全部 schedule 并把 ib-gateway 改成 0；Amazon Bedrock 到 $3 时只停用 research。恢复步骤在停用邮件里，处理见 `docs/3_architecture/Infra_architecture/I6_Monitoring/README.md` 第 1 节。
- 找出花钱的 service：AWS console → Cost Explorer，按 service 分组。

## 03. Runtime & Scheduling

### 这一节回答什么问题

任务有没有按时启动、启动要等多久、程序跑多久、有没有互相抢锁。

### 每个 widget 怎么看

#### 基础设施等待和 task 运行时间（秒，ECS 停止事件；created→started 是拉 image、注入密钥）（不按 fund、strategy、mode、container 筛）

- 每种 task 一行，按 ECS 的停止事件算。
  - `task`：task 的种类（`family:oxs-live`、`family:oxs-data-update`、`service:ib-gateway` 等）。
  - `tasks`：停止的 task 数。
  - `avg_wait_s`、`max_wait_s`：从创建到容器启动的平均、最长秒数（拉 image、注入密钥）。
  - `avg_run_s`：从容器启动到停止的平均秒数。
- 正常：`tasks` 和 01 节的运行次数差不多；等待时间每次差不多。
- 异常：`max_wait_s` 比平常大很多，说明拉 image 或取密钥慢；`tasks` 明显多于运行次数，说明有 task 没跑到程序就停了。

#### 程序耗时（秒，oxs_run；steps_s 是最外层步骤之和）（不按 container 筛）

- 每种运行一行，按程序自己记的秒数算。
  - `oxs_run`：运行的命令。
  - `runs`：次数。
  - `avg_s`、`p95_s`、`max_s`：每次运行的平均、95% 分位（95% 的运行不超过它）、最长秒数。
  - `steps_s`：每次运行里最外层步骤的平均秒数之和。
- 正常：rebalance 约 1–2 秒，performance 几秒，data_update 约 3 分钟。
- 异常：`max_s` 比 `avg_s` 大很多；rebalance 接近 10 分钟的调仓窗口。

#### 锁：被另一个 task 占着（次数）（不按 fund、strategy、mode 筛）

- 每天一行，数同一个策略的锁被占着的日志。
  - `bin(1d)`：哪一天。
  - `times`：那天被占的次数。
- 正常：表是空的。
- 异常：有行；被强制杀掉的 task 留下的锁 60 分钟后才过期，这段时间的调仓时间点都会错过（退出码 1）。

#### EventBridge Scheduler：调用、目标出错（次）（不跟着 filter 变）

- 每小时一个点。
  - `InvocationAttemptCount`：schedule 尝试启动 task 的次数。
  - `TargetErrorCount`：启动 task 失败的次数。
- 正常：交易日每小时都有调用（调仓时间里每小时 2 次，加上 performance、data_update 和 Gateway 启停）；`TargetErrorCount` 是 0。
- 异常：交易时间里某个小时没有调用；`TargetErrorCount` 大于 0。

### 异常时做什么

- 没有调用：在 EventBridge Scheduler 里看 schedule group `oxs-live-sg` 的 schedule 是不是 ENABLED（费用到 $10 时会被自动停用）。
- 启动失败、等待过长：看 ECS 的 task 停止事件（`aws logs tail /aws/events/oxs-task-stopped --since 24h`）里的 `stopCode`；处理见 `docs/3_architecture/Infra_architecture/README.md` 第 4 节。
- 锁被占：急的话人工删 S3 上这个策略的 `_meta/lock`。

## 04. Research

### 这一节回答什么问题

AWS 上的经济假设任务跑了多久、花了多少 LLM 费用。

### 每个 widget 怎么看

#### Research：每一步的耗时（秒）

- 每个步骤、每种运行一行，只算 Research component 的步骤（LC、HY）。
  - `oxs_step`：步骤名，前面是步骤编号。
  - `command`：运行的命令。
  - `runs`：这一步跑了几次。
  - `avg_s`、`p95_s`、`max_s`：这一步的平均、95% 分位（95% 的运行不超过它）、最长秒数。
- 正常：每一步每次差不多。
- 异常：某一步的 `max_s` 突然变大。

#### HY oxs-research 每次运行（秒、退出码）

- 每次运行一行，最新的在上面。
  - `@timestamp`：运行结束的时间。
  - `exit_code`：退出码，0 正常。
  - `seconds`：这次运行的秒数。
  - `steps_seconds`：其中最外层步骤的秒数之和。
- 正常：每次 `exit_code` 是 0。
- 异常：`exit_code` 不是 0；`seconds` 和 `steps_seconds` 差很多。

#### Amazon Bedrock：当天的 LLM 费用（USD）、是否到每天的上限（不跟着 filter 变）

- 每天一个点。
  - `LlmCost`（左轴）：当天 LLM 调用的费用（USD），同一交易日的几次运行加在一起。
  - `LlmCapped`（右轴）：1 = 当天的调用停在了每天的上限，0 = 没到。
- 正常：`LlmCost` 在每天的上限以下（每月 $3 ÷ 22 个交易日，约 $0.136）；`LlmCapped` 是 0。
- 异常：`LlmCapped` 是 1，说明当天的假设没做完。

### 异常时做什么

- 每次调用的 token 数在 `/ecs/oxs-research` 的日志里；上限在 `src/oxs/agent_hypothesis/config.yaml`（`monthly_budget_usd`、`trading_days_per_month`）。
- Research 的其他步骤在本机运行，没有 AWS 耗时，结果看策略的研究报告。

## 05. Strategy

### 这一节回答什么问题

调仓时算目标权重用了多久。

### 每个 widget 怎么看

#### Strategy：每一步的耗时（秒）

- 每个步骤、每种运行一行，只算 Strategy component 的步骤（RB4–RB5：读数据、算权重）。
  - `oxs_step`：步骤名，前面是步骤编号。
  - `command`：运行的命令。
  - `runs`：这一步跑了几次。
  - `avg_s`、`p95_s`、`max_s`：这一步的平均、95% 分位（95% 的运行不超过它）、最长秒数。
- 正常：每次不到一秒到几秒，每次差不多。
- 异常：`max_s` 突然变大。

### 异常时做什么

看 `OXS-Strategy` 第 03 节这一轮的目标权重，以及这一轮的 `records/{执行日}T{时间点}-rebalance.json`。

## 06. ETL

### 这一节回答什么问题

每晚的数据更新跑了多久、有没有出错。

### 每个 widget 怎么看

#### ETL：每一步的耗时（秒）

- 每个步骤、每种运行一行，只算 ETL component 的步骤（MD 行情数据更新，FN Fed 新闻下载，RB3 调仓时补下载）。
  - `oxs_step`：步骤名，前面是步骤编号。
  - `command`：运行的命令。
  - `runs`：这一步跑了几次。
  - `avg_s`、`p95_s`、`max_s`：这一步的平均、95% 分位（95% 的运行不超过它）、最长秒数。
- 正常：下载占大部分时间（约 2–3 分钟），写 gold、算特征几秒。
- 异常：下载明显变长（IBKR 限速或连接慢）。

#### oxs-data-update 每次运行（秒、退出码）

- 每次运行一行，最新的在上面。
  - `@timestamp`：运行结束的时间。
  - `provider`：数据源（ibkr、fed）。
  - `exit_code`：退出码，0 正常，2 出错。
  - `seconds`：这次运行的秒数。
  - `steps_seconds`：其中最外层步骤的秒数之和。
- 正常：每个工作日一行 ibkr，`exit_code` 是 0。
- 异常：`exit_code` 是 2；工作日缺行。

#### ETL 错误日志（不按 fund、strategy、mode 筛）

- 每条含 error、exception、traceback 的日志一行，最新的在上面。
  - `@timestamp`：日志的时间。
  - `@message`：日志内容。
- 正常：表是空的。
- 异常：有行。

### 异常时做什么

- data_update 连续 24 小时没成功时 alarm `oxs-data-update-missing` 会发邮件；处理见 `docs/3_architecture/Infra_architecture/README.md` 第 4 节「data_update 失败」。
- 完整日志：`aws logs tail /ecs/oxs-data-update --since 24h`。

## 07. Simulation

### 这一节回答什么问题

每日仿真跑得正常吗，和 paper 或 live 的运行比，时间花在哪里。

### 每个 widget 怎么看

#### Simulation：每一步的耗时（秒）

- 每个步骤、每种运行一行，只算 Simulation component 的步骤（BT 回测、DS 每日仿真）。
  - `oxs_step`：步骤名，前面是步骤编号。
  - `command`：运行的命令。
  - `runs`：这一步跑了几次。
  - `avg_s`、`p95_s`、`max_s`：这一步的平均、95% 分位（95% 的运行不超过它）、最长秒数。
- 正常：每个交易日一次，DS1.3 取数最长。
- 异常：某一步的 `max_s` 突然变大。

#### RB、PF 和 DS：耗时（秒）、峰值内存（MiB）、成功率（%）、估算成本（USD）

- 每种运行、每种账户一行。
  - `command`：rebalance 调仓、performance 表现评估、daily-sim 每日仿真。
  - `trading_mode`：paper 或 live；每日仿真写的是它对比的账户。
  - `runs`：运行次数。
  - `avg_s`、`p95_s`：从程序开始到结束的平均、95% 分位秒数，不含等 task 启动的时间。
  - `peak_mb`：用过的最大内存；task 的上限是 2048 MiB。加上这一列以前的日志是空的。
  - `success_pct`：退出码 0 的比例。
  - `estimated_usd`：运行秒数乘 Fargate 单价。
- 正常：rebalance 和 performance 比每日仿真慢，因为要等 IBKR；所以只并排看，不比谁更快。
- 异常：`success_pct` 低于 100；`peak_mb` 接近 2048。

#### RB 和 DS 都有的步骤：取数、算权重的耗时（秒）

- 每个步骤、每种账户一行，只有调仓和每日仿真都做的两件事：取数（RB3–RB4、DS1.3）和算权重（RB5、DS1.4）。
  - `oxs_step`：步骤名，前面是步骤编号。
  - `trading_mode`：paper 或 live。
  - `runs`：这一步跑了几次。
  - `avg_s`、`p95_s`、`max_s`：这一步的平均、95% 分位、最长秒数。
- 正常：取数时 RB 较慢，因为它先从 IBKR 补下载当天行情，每日仿真只读 gold；算权重两边差不多。
- 异常：算权重的时间两边差很多。

#### RB、PF 和 DS：每天的平均耗时（秒）

- 三条线，一种运行一条，每天一个点。
  - `bin(1d)`：日期（UTC）。
  - `rebalance_s`、`performance_s`、`daily_sim_s`：当天调仓、表现评估、每日仿真的平均秒数。
- 正常：三条线都平稳；没有运行的日子没有点。
- 异常：某一条线连续几天往上走。

### 异常时做什么

- 每日仿真失败（退出码 1）：多半是 gold 还没有当天的行情，先看 06 节的行情更新；更新以后按 `src/oxs/simulation/README.md` 的命令用 `--session` 补跑。
- Backtest 在本机运行，结果看本机的回测报告。

## 08. Live & IBKR Gateway

### 这一节回答什么问题

IB Gateway 有没有在该运行的时候运行、连 IBKR 用了多久、每个 deployment 走的是哪个账户。

### 每个 widget 怎么看

#### ib-gateway CPU、内存（%，没有数据 = 没在运行；paper 阶段只在时间窗口内运行）（不跟着 filter 变）

- 每 5 分钟一个点。
  - `CPUUtilization`：ib-gateway 的 CPU 使用率（%）。
  - `MemoryUtilization`：内存使用率（%）。
- 正常：只在工作日 08:15–17:35（芝加哥时间）有点；CPU 一二十，内存四十左右，平稳。
- 异常：时间窗口内没有点，说明 Gateway 没启动；窗口外还有点，说明没停止；内存一直上升。

#### Live：每一步的耗时（秒）

- 每个步骤、每种运行一行，只算 Live component 的步骤（RB1–RB2：读 deployment、连 IBKR、读时钟和日历）。
  - `oxs_step`：步骤名，前面是步骤编号。
  - `command`：运行的命令。
  - `runs`：这一步跑了几次。
  - `avg_s`、`p95_s`、`max_s`：这一步的平均、95% 分位（95% 的运行不超过它）、最长秒数。
- 正常：每次约 1 秒。
- 异常：`max_s` 变大，说明连 Gateway 慢；IBKR API 每个请求的耗时没有记录，只能看这一步。

#### RB 账户路由：每个 deployment 用的账户

- 每个账户、deployment、策略一行。
  - `account`：IBKR 账户别名。
  - `deployment`：deployment id。
  - `strategy`：策略。
  - `runs`：最近 7 天的运行次数。
  - `last_run`：最近一次运行的时间。
- 正常：一个账户只对应一个在交易的 deployment。
- 异常：同一个账户出现两个都在运行的 deployment；账户和 `deployments.yaml` 登记的不一样。

#### ib-gateway 登录、断线（不按 fund、strategy、mode 筛）

- 每条含 login、2fa、disconnect、connection lost、restart 的 Gateway 日志一行，最新的在上面。
  - `@timestamp`：日志的时间。
  - `@message`：日志内容。
- 正常：每天启动时的登录日志，和 16:05（芝加哥时间）IBC 的每日自动重启。
- 异常：交易时间里出现 disconnect、connection lost；登录要求 2FA。

### 异常时做什么

- Gateway 没启动或没停止：手动改 desired count，`aws ecs update-service --cluster oxs --service ib-gateway --desired-count 1`（或 0）。
- 掉线、没登录：这一轮不下单（退出码 2）；批准 2FA 或等 Gateway 重启，10 分钟窗口内可以手动重跑。处理见 `docs/3_architecture/Infra_architecture/README.md` 第 4 节。
- 账户对不上：先 `deployment pause`，再核对 `strategy/deployments.yaml`。

## 09. Pre-trade Risk

### 这一节回答什么问题

下单前的风控检查用了多久、哪些调仓被挡住了。

### 每个 widget 怎么看

#### Pre-trade Risk：每一步的耗时（秒）

- 每个步骤、每种运行一行，只算 Pre-trade Risk component 的步骤（RB7–RB9：核对上一轮订单、读账户、检查）。
  - `oxs_step`：步骤名，前面是步骤编号。
  - `command`：运行的命令。
  - `runs`：这一步跑了几次。
  - `avg_s`、`p95_s`、`max_s`：这一步的平均、95% 分位（95% 的运行不超过它）、最长秒数。
- 正常：每次一两秒以内。
- 异常：`max_s` 突然变大。

#### RB 调仓结果和被挡住的原因

- 每次 rebalance 一行，最新的在上面。
  - `@timestamp`：这次调仓的时间。
  - `deployment`：deployment id。
  - `status`：submitted 全部提交、partial 有订单被拒、blocked 没下单、dry_run 干跑。
  - `failures.0`、`failures.1`：前两条没通过的原因。
- 正常：`status` 是 submitted，两列原因都是空。
- 异常：blocked 或 partial。

### 异常时做什么

全部原因在这一轮 `rebalance.json` 的 `failures`；每条规则和上限见 `src/oxs/risk/pre_trade/README.md` 第 02 节；实际值看 `OXS-Strategy` 第 07 节。

## 10. Execution

### 这一节回答什么问题

算订单、下单用了多久，发出了几笔、被拒了几笔。

### 每个 widget 怎么看

#### Execution：每一步的耗时（秒）

- 每个步骤、每种运行一行，只算 Execution component 的步骤（RB10–RB15：算订单、检查保证金、提交、写记录）。
  - `oxs_step`：步骤名，前面是步骤编号。
  - `command`：运行的命令。
  - `runs`：这一步跑了几次。
  - `avg_s`、`p95_s`、`max_s`：这一步的平均、95% 分位（95% 的运行不超过它）、最长秒数。
- 正常：每次几秒以内；提交订单的步骤只在换仓时出现。
- 异常：提交订单的 `max_s` 很大，说明在重试（每次最多重试 2 次，每次等 5 秒）。

#### RB 发出、被拒的订单（笔）

- 每次 rebalance 一行，最新的在上面。
  - `@timestamp`：这次调仓的时间。
  - `deployment`：deployment id。
  - `mode`：submit 定时下单，dry_run 干跑。
  - `orders`：计划的订单数。
  - `submitted`：提交的订单数。
  - `rejected`：被 IBKR 拒的订单数。
- 正常：没换仓时 `orders` 是 0；换仓时 `submitted` 等于 `orders`，`rejected` 是 0。
- 异常：`rejected` 大于 0；`submitted` 小于 `orders`。

### 异常时做什么

被拒的原因在这一轮 `rebalance.json` 的 `submitted` 和 `ibkr-orders.json`；成交和滑点看 `OXS-Strategy` 第 08 节。

## 11. Post-trade Risk

### 这一节回答什么问题

收盘后的 performance 各步骤用了多久，deployment 的切换结算有没有通过。

### 每个 widget 怎么看

#### Post-trade Risk：每一步的耗时（秒）

- 每个步骤、每种运行一行，只算 Post-trade Risk component 的步骤（PF 收盘后评估，RB6 调仓时的回撤降仓）。
  - `oxs_step`：步骤名，前面是步骤编号。
  - `command`：运行的命令。
  - `runs`：这一步跑了几次。
  - `avg_s`、`p95_s`、`max_s`：这一步的平均、95% 分位（95% 的运行不超过它）、最长秒数。
- 正常：每一步每次差不多。
- 异常：某一步的 `max_s` 突然变大（例如向 IBKR 要收盘价、成交慢）。

#### PF 切换结算

- 只有停下 deployment 后运行 `performance --settle` 才有行。
  - `@timestamp`：结算的时间。
  - `deployment`：deployment id。
  - `account`：它的账户别名。
  - `ok`：true = 可以关闭这个 deployment。
  - `failures.0`：第一条不能关闭的原因（还有持仓、还有挂单、手续费没到、还没收盘等）。
- 正常：平时是空；结算那天 `ok` 是 true。
- 异常：`ok` 是 false。

### 异常时做什么

按 `failures` 处理后第二天再跑 `performance --settle`，步骤见 `docs/3_architecture/Infra_architecture/I6_Monitoring/README.md` 第 2 节「切换 deployment」。

## 12. Storage, Network & Security

### 这一节回答什么问题

S3 里的数据有多少、有没有权限或保存出错。

### 每个 widget 怎么看

#### S3：数据量（bytes）、文件数（每天）（不跟着 filter 变）

- 每天一个点。
  - `StandardStorage BucketSizeBytes`（左轴）：bucket 里 Standard 存储的数据量（bytes）。
  - `AllStorageTypes NumberOfObjects`（右轴）：bucket 里的文件数。
- 正常：两条线每天小幅上升（每晚 data_update 写新数据、每次调仓写记录）。
- 异常：突然大涨，说明有任务重复写；突然下降，说明有文件被删。

#### 权限、认证、文件没保存（不按 fund、strategy、mode、container 筛）

- 每条含 accessdenied、unauthorized、expiredtoken、forbidden、not saved 的日志一行，最新的在上面。
  - `@timestamp`：日志的时间。
  - `@log`：哪个 log group（哪个 task）。
  - `@message`：日志内容。
- 正常：表是空的。
- 异常：有行，说明 task role 少了权限或文件没上传到 S3。

### 异常时做什么

- 权限不够：对照 `docs/3_architecture/Infra_architecture/I4_Identity/README.md` 里这个 task role 的权限。
- 文件被删：bucket 开了 versioning，可以恢复上一版。

## 13. Alerts & Incidents

### 这一节回答什么问题

告警背后的数字是多少，最近有哪些 task 失败、有哪些错误日志。

### 每个 widget 怎么看

#### 每小时的成功次数（不跟着 filter 变）

- 每小时一个点，是两个缺失告警用的计数。
  - `DataUpdateSucceeded`：这一小时 data_update_ibkr 成功的次数。
  - `RebalanceSucceeded`：这一小时 rebalance 成功的次数。
- 正常：工作日每天都有 `DataUpdateSucceeded` 的点；交易时间里每小时 2 次 `RebalanceSucceeded`。
- 异常：工作日连续 24 小时没有点，01 节对应的 alarm 会变成 ALARM。

#### task 停止事件（task 失败、Gateway 掉线）（不跟着 filter 变）

- 每次需要注意的 task 停止一行：任务退出码不是 0 或没能启动，或 ib-gateway 不是按计划停止。
  - `@timestamp`：停止的时间。
  - `detail.group`：哪个 task（`family:oxs-live` 等）或 service（`service:ib-gateway`）。
  - `detail.containers.0.exitCode`：容器的退出码，含义同 01 节。
  - `detail.stopCode`：ECS 给的停止原因代码，例如 EssentialContainerExited（程序退出）、TaskFailedToStart（没能启动）。
  - `detail.stoppedReason`：ECS 给的停止原因说明。
- 正常：表是空的。
- 异常：有行；每一行都已经发过 task 失败的邮件。

#### 最近的错误日志（不跟着 filter 变）

- 每条含 error、exception、traceback 的日志一行，来自所有 task 和 Lambda `oxs-cost-stop`，最新的在上面。
  - `@timestamp`：日志的时间。
  - `@log`：哪个 log group。
  - `@message`：日志内容。
- 正常：表是空的，或只有已经处理过的旧错误。
- 异常：有新的行，尤其是 Traceback。

### 异常时做什么

- 按 `detail.group` 和退出码在 `docs/3_architecture/Infra_architecture/README.md` 第 4 节找到对应的故障，按「怎么恢复」做。
- 完整日志：`aws logs tail /ecs/oxs-live --since 24h`（换成对应的 log group）。

## 14. Engineering Metrics

### 这一节回答什么问题

系统的 7 个工程指标（Latency、Throughput、Scalability、Reliability、Cost、AI Evaluation、Productivity）现在各是多少，哪些还没有测量。

### 每个 widget 怎么看

#### Latency：每种运行的耗时（秒，P95）（不按 container 筛）

- 每种运行一行，读 oxs-live、oxs-data-update、oxs-research 的 `oxs_run` 行，P95 最大的在上面。
  - `oxs_run`：运行的命令，含义同 01 节。
  - `runs`：所选时间范围里的次数。
  - `avg_s`、`p95_s`、`max_s`：每次运行的平均、95% 分位（95% 的运行不超过它）、最长秒数。
- 正常：`p95_s` 和 `avg_s` 差不多；rebalance 的 `p95_s` 远小于 10 分钟的调仓窗口。
- 异常：`p95_s` 比 `avg_s` 大很多，说明有一部分运行明显变慢，到 03 节和对应 component 的那一节看是哪一步。

#### Reliability：task 成功率（%，退出码 0 的次数 ÷ 运行次数）（不按 container 筛）

- 每种运行一行，成功率最低的在上面；没能启动的 task 没有 `oxs_run` 行，不算在里面，见 13 节的 task 停止事件。
  - `oxs_run`：运行的命令。
  - `runs`：运行次数。
  - `succeeded`：退出码是 0 的次数。
  - `success_pct`：`succeeded` 占 `runs` 的百分比。
- 正常：100；rebalance 被风控挡住时退出码是 1，也会让成功率低于 100。
- 异常：低于 100 时，到 01 节的 task 运行结果看是哪个退出码。

#### HY AI Evaluation：LLM 回答的校验失败率、假设采纳率（%）

- 一行，读 oxs-research 每次运行最后的 `hypothesis` 事件。
  - `runs`：oxs-research 的运行次数。
  - `summary_checks`：模型给出的新闻摘要条数，每条都按 D3 `news-summary.schema.json` 校验，也检查 ref 是不是请求里的文章。
  - `summary_invalid_pct`：摘要校验没通过、被丢掉的百分比；被丢掉的文章在同一次运行里再问。
  - `hypothesis_checks`：模型交给 `record_hypotheses` 的假设条数，每条按 D3 `economic-hypothesis.schema.json` 校验，也检查引用的新闻和品种。
  - `hypothesis_invalid_pct`：假设校验没通过、被丢掉的百分比。
  - `adopted_now`、`rejected_now`、`pending_now`：最近一次运行读到的最近 30 天的假设里，最新评审是采纳、否决、待看的条数。
  - `adoption_pct`：`adopted_now` 占已评审（采纳加否决）的百分比；还没有评审时是空的。
- 正常：两个校验失败率接近 0；`pending_now` 不一直增加。
- 异常：校验失败率变高，多半是改了 prompt 或换了模型；`pending_now` 一直增加，说明假设没人看；`adoption_pct` 一直很低，说明 prompt 要改。

#### HY AI Evaluation：多 agent（修改、supervisor 被纠正的次数，critic 的结论、和评审的一致率 %，没有摘要的新闻）

- 每个引擎一行，读 oxs-research 每次运行最后的 `hypothesis` 事件；`native` 引擎 2027-01-02 已删掉，只有旧的运行有；它没有 supervisor 和 critic，它们的列是 0 或空的。
  - `engine`：提出假设的引擎，现在都是 `langgraph`。
  - `runs`：用这个引擎的运行次数。
  - `revised`：critic 退回后，hypothesis agent 修改的次数。
  - `corrected`：supervisor 选了不允许的下一步、被代码纠正的次数。
  - `accepts`、`revises`、`rejects`：critic 判为接受、要修改、拒绝的次数；一条假设改过以后会再判一次。
  - `reviewed_now`：最近一次运行读到的最近 30 天的假设里，有 critic 结论并且 Researcher 已评审的条数。
  - `agreement_pct`：其中 critic 和 Researcher 一致的百分比：critic 接受并且被采纳，或者 critic 没接受并且被否决。
  - `missing`：补问以后仍然没有摘要的新闻篇数。
- 正常：`missing` 是 0；`corrected` 远小于 `runs`。
- 异常：`agreement_pct` 一直很低，说明 critic 的提示词或模型要换；`accepts` 占全部结论的绝大部分，说明 critic 没起作用。

#### HY Cost：每个 agent 的 LLM 调用（次数、耗时秒、token、USD）

- 每个 agent 的每个模型一行，读每次 Amazon Bedrock 调用的 `llm_call` 事件。
  - `agent`：`summary` 是写摘要，`supervisor`、`hypothesis`、`critic` 是三个 agent。
  - `model`：模型 ID，见 `src/oxs/agent_hypothesis/config.yaml`。
  - `calls`：调用次数。
  - `p95_s`：一次调用耗时的 95% 分位（秒）。
  - `input_total`、`output_total`：输入、输出 token 的总数。
  - `usd`：这些调用的费用（USD），按 config.yaml 的单价算。
- 正常：`usd` 除以交易日数在每天的上限以下（约 $0.136）。
- 异常：`usd` 接近上限，或 `input_total` 突然变大；AWS 的其他费用在 02 节。

#### Throughput：每天下载的新闻（bytes，每个数据源）（不跟着 filter 变）

- 每个数据源一条线，每天一个点，是 data_update 当天下载的新闻正文字节数（`NewsBytes`）。
  - `NewsBytes`：当天下载的 UTF-8 字节数，最多到每天的上限。
- 正常：工作日有点，周末和假日可以是 0。
- 异常：连续几个工作日是 0，看 06 节的 ETL 错误日志。

### 异常时做什么

- 成功率低：按 01 节的退出码和 13 节的停止事件，在 `docs/3_architecture/Infra_architecture/README.md` 第 4 节找到对应的故障。
- 校验失败率高：在 `/ecs/oxs-research` 的日志里搜 `dropped`，看被丢掉的原因。
- 采纳率的评审写法见 `src/oxs/agent_hypothesis/README.md` 的 Daily Operations。

# OXS-Strategy

### 页面顶部的 6 个 filter

- 在 CloudWatch 上打开 dashboard，页面顶部有 6 个下拉框，默认都是“全部”。平时不用动；想缩小范围时选一项，表格自动重新查询。选了几个时，表格只留同时符合的行。
  - `Fund`：看哪个基金。选项是 `fund.yaml` 里的基金名；没有写进任何基金的策略在“没有登记基金”里。
  - `Strategy`：看哪个策略，选项是策略编号和名字。每个策略在自己的 IBKR additional account 上运行，所以选策略就是选账户。
  - `Mode`：看 paper 账户还是 live 账户。选项是“Paper 和每日仿真”“Live 和每日仿真”：每日仿真按 deployment 运行，跟着它对比的那个账户一起显示，paper 和 live 不会混在一起。
  - `Workflow`：RB 调仓、PF 表现评估、MD 行情数据更新、FN Fed 新闻下载、HY 经济假设、DS 每日仿真。每一步算在启动它的那次运行里：RB 补下载行情时跑的 MD 步骤，选 RB 才看得到。
  - `Container`：步骤属于哪个 container。耗时表和 component 成本表按每行的 `component` 筛；其他表整张属于一个 container，选别的 container 时整张表没有数据。
  - `Role`：哪个岗位要看这张表。选一个岗位后，不归它看的表没有数据。
- 看一个基金里的一个策略：选 `Fund` 和 `Strategy`，其他保持“全部”。两个下拉框不会互相缩小选项，选了别的基金的策略时表格是空的。同一个策略上线过几次时，几段运行都在，表格里按 deployment 分开。
- 新增基金或 deployment 后，要部署 `oxs-ops`，选项才会更新。
- 被筛掉的表仍占位置，显示没有数据，不是出错；看异常前先把下拉框选回“全部”。标题写着“不按 … 筛”的表不跟着写出的下拉框变：一行是一次完整的运行，经过多个 container；或者日志里没有基金和策略。
- 一个环境只交易一种账户（paper 或 live，`infra/cdk.json` 的 `trading_mode`），prod 现在是 paper，所以 `Mode` 选 Live 时只剩全部策略共用的行。加上 `Mode` 以前写的调仓、表现评估日志没有记账户种类，选哪一项都会显示，30 天后过期。
- 04 节的数据新鲜度不按基金和策略筛：行情和新闻由全部基金共用。
- 01 节的回撤 alarm 和两张图读的是 metric，不跟着 filter 变，标题里写明，总是显示全部 deployment。

## 01. Overview

### 这一节回答什么问题

每个 deployment 现在赚了多少、离回撤 alarm 还有多远、还在不在正常运行。

### 每个 widget 怎么看

#### 回撤 alarm（不跟着 filter 变）

- 每个 deployment 一个 alarm，左边是状态：OK 正常，ALARM 已触发，INSUFFICIENT_DATA 还没有数据。
  - `oxs-drawdown-{deployment}`：这个 deployment 收盘后算出的实盘回撤到了阈值；阈值是 `config.yaml` 的 `drawdown.threshold`（strategy_example 是 10%），没有这条规则的策略用 10%。
- 正常：OK。INSUFFICIENT_DATA 表示 performance 还没推过回撤，上线头两天是这样。
- 异常：ALARM。

#### 累计收益、回撤（占 capital）（不跟着 filter 变）

- 每个 deployment 两条线，每个交易日收盘后 performance 推一个点。
  - `CumulativeReturn`：从上线到这一天的累计收益，占 capital 的比例。
  - `Drawdown`：从最高点跌下来的比例。
  - 红色虚线：回撤 alarm 的阈值。
- 正常：每个交易日都有新点；回撤线在红线下面。
- 异常：某天起没有新点，说明 performance 没跑或没有实盘收益（看 `OXS-Infra` 第 01 节的运行结果）；回撤线碰到红线。

#### 每日 PnL（USD）（不跟着 filter 变）

- 每个交易日一个点。
  - `DailyPnl`：这一天策略自己的盈亏（USD，扣过手续费），按订单和成交算，不是 IBKR 账户净值的变化。
- 正常：有正有负；单日绝对值和 capital × 每日波动在同一量级。
- 异常：单日亏损远大于平常；连续几天没有点。

#### PF 每个 deployment 最近一次 performance（空 = N/A）

- 每个 deployment 一行，取它最近一次 performance 的值。
  - `deployment`、`account`、`strategy`：deployment id、账户别名和策略。
  - `last_nav`：净值（USD），capital × 累计增长，不是 IBKR 的 NetLiquidation。
  - `last_pnl`：最近一个交易日的盈亏（USD）。
  - `last_cumulative_return`：累计收益（比例）。
  - `last_sharpe`：年化 Sharpe。
  - `last_drawdown`：回撤（比例）。
  - `last_session`：算到哪个交易日。
- 正常：`last_session` 是最近一个已收盘的交易日。
- 异常：`last_session` 落后一天以上；空的值表示实盘收益不到 2 个交易日，或这一项算不出来。

#### RB deployment 时间线（第一次、最后一次运行）

- 每个 deployment 一行。
  - `deployment`、`account`、`strategy`：deployment id、账户别名和策略。
  - `first_run`、`last_run`：第一次、最后一次运行的时间。
  - `last_status`：`deployments.yaml` 里的状态（created、active、paused、stopped、closed）。
  - `start_at`、`end_at`：登记的开始、结束时间；还没结束的是空。
- 正常：active 的 deployment `last_run` 是今天或最近一个交易日。
- 异常：active 的 deployment `last_run` 停在几天前，说明 schedule 没触发；状态和你以为的不一样（例如还是 paused）。

### 异常时做什么

- 回撤 alarm 会发邮件。先打开这个 deployment 最新的 `records/*-live-trading.pdf`，第 1 页看回撤从哪天开始、亏在哪几天。有 `drawdown` 规则时下一轮 rebalance 自动降仓（strategy_example 权重减半，回撤小于 5% 恢复），不用手动操作。
- 要停下 deployment：马上停用 `deployment pause`，要换策略按 `docs/3_architecture/Infra_architecture/I6_Monitoring/README.md` 第 2 节「切换 deployment」做。
- 没有新点、`last_run` 停了：看 `OXS-Infra` 第 01 节的运行结果和告警邮件。

## 02. Research

### 这一节回答什么问题

策略的因子和样本内外表现（IC、IC Decay、IS/OOS）。

### 每个 widget 怎么看

Research 在本机运行，结果不进 CloudWatch，这一节只有一行 N/A。

### 异常时做什么

看策略的研究报告和回测报告（`docs/6_fund_record/fund/fund_example/S01_futures_momentum/backtest_report/` 是样例）。

## 03. Strategy

### 这一节回答什么问题

每次调仓时策略给出了什么目标：多少个品种、总敞口多大、用的是哪个版本的配置。

### 每个 widget 怎么看

#### RB 目标权重个数、总敞口和配置版本

- 每次 rebalance 一行（被拦下的也算），最新的在上面。
  - `@timestamp`：这次调仓写记录的时间。
  - `deployment`：deployment id。
  - `exec_session`：执行日，正在交易的交易日。
  - `slot`：调仓时间点（芝加哥时间）。
  - `targets`：weights.py 给出权重的品种数，权重为 0 的也算。
  - `gross`：目标权重绝对值之和，权重 = 名义金额 / capital。
  - `config_version`：deployment 登记的配置版本（git 提交号）。
- 正常：strategy_example 每个交易日 14 行；`targets` 是 universe 的 6 个；`gross` 是 0.90，回撤降仓时是 0.45；`config_version` 和最近一次部署的一样。
- 异常：某个时间点没有行；`gross` 是 0 或超过 `limits.max_gross`（1.0）；`config_version` 变了但你没部署过。

### 异常时做什么

- 缺行：看 `OXS-Infra` 第 01 节的运行结果和告警邮件。
- `gross`、`targets` 不对：打开这一轮的 `records/{执行日}T{时间点}-rebalance.json`，看 `targets`、`notes`，以及 `drawdown` 里有没有降仓。
- `config_version` 不对：核对 `strategy/deployments.yaml` 和最近一次 deploy。

## 04. ETL & Data Quality

### 这一节回答什么问题

调仓用的数据是不是最新的：每个数据源最近一次成功更新在什么时候。

### 每个 widget 怎么看

#### 数据新鲜度：最近一次成功的 data update（不按 fund、strategy、mode 筛）

- 每个数据源一行。
  - `provider`：数据源（ibkr 行情、fed 新闻）。
  - `last_success`：最近一次退出码 0 的时间。
  - `runs`：最近 90 天成功的次数。
- 正常：工作日 `last_success` 在 24 小时以内（ibkr 每个工作日 16:45 芝加哥时间跑一次）；`runs` 和这段时间的工作日数差不多。
- 异常：`last_success` 超过 24 小时（周末除外）；某个 provider 整行不见。

### 异常时做什么

- ibkr 超过 24 小时没有成功，alarm `oxs-data-update-missing` 会发邮件。先运行 `aws logs tail /ecs/oxs-data-update --since 24h`；没有日志说明 task 没启动，查 schedule group `oxs-live-sg`。
- 处理见 `docs/3_architecture/Infra_architecture/README.md` 第 4 节「data_update 失败」。ETL 出错时退出码是 2，不写半截数据。

## 05. Simulation

### 这一节回答什么问题

paper 或 live 账户跟每日仿真差多少，差在哪里。每日仿真用同一份策略代码和当天的行情，假设订单都按规则成交，所以差额就是实际交易造成的。performance 在 16:15 运行，早于行情更新和每日仿真，所以这里最新的一天是上一个交易日。

### 每个 widget 怎么看

#### PF 累计收益：live_line 是账户，sim_line 是每日仿真（先选一个 Strategy）

- 两条线，每天一个点，从两边都有结果的第一天起复利累计。
  - `bin(1d)`：这次 performance 运行的日期（UTC），算的是上一个交易日。
  - `live_line`、`sim_line`：账户、每日仿真的累计收益率。
- 正常：两条线靠得很近。有几个 deployment 时先用 `Strategy` 和 `Mode` 选一个，否则线上是当天最后写的那一个。
- 异常：两条线越走越开。

#### PF 每日收益：live_line 是账户，sim_line 是每日仿真（先选一个 Strategy）

- 两条线，每天一个点。
  - `bin(1d)`：这次 performance 运行的日期（UTC）。
  - `live_line`、`sim_line`：账户、每日仿真当天的收益率。
- 正常：方向相同，大小接近。
- 异常：某一天方向相反，看下面归因表的同一天。

#### PF 回撤：live_line 是账户，sim_line 是每日仿真（先选一个 Strategy）

- 两条线，每天一个点，数值是从最高点跌了多少，正数。
  - `bin(1d)`：这次 performance 运行的日期（UTC）。
  - `live_line`、`sim_line`：账户、每日仿真的回撤。
- 正常：差不多高。账户触发回撤降仓后会不一样，每日仿真不跟着降仓。
- 异常：账户的回撤明显更深，但没有触发过降仓。

#### PF 账户减每日仿真的收益差、原因和 tracking error

- 每次 performance 一行，最新的在上面。收益和原因都占账户当天权益的比例，正数表示让账户更好。
  - `@timestamp`：这次 performance 的时间。
  - `deployment`：deployment id。
  - `trading_mode`：paper 或 live。
  - `session`：算的是哪个交易日。
  - `live_return`、`sim_return`：账户、每日仿真当天的收益率。
  - `diff`：两者的差。
  - `fill_price`：成交价和下单前价格不同。
  - `commission`：手续费和假设不同。
  - `unfilled`：有订单没成交。
  - `rounding`：真实账户只能买整数手。
  - `roll_basis`：真实合约和连续合约的涨跌不同。
  - `residual`：以上都解释不了的部分。
  - `tracking_error`：从第一天起每日收益差的年化标准差；不到 2 天是空的。
- 正常：`residual` 比 `diff` 小得多。
- 异常：`residual` 和 `diff` 差不多大。

#### PF 账户和每日仿真的收盘持仓（手）

- 每个品种一行，最新的在上面，只列有一边持有的品种。
  - `@timestamp`：这次 performance 的时间。
  - `deployment`：deployment id。
  - `trading_mode`：paper 或 live。
  - `session`：哪个交易日的收盘。
  - `product`：品种。
  - `live_qty`：账户持有的手数，各到期月合计。
  - `sim_qty`：每日仿真的手数，不取整。
  - `qty_gap`：账户减每日仿真。
- 正常：`qty_gap` 在 1 手以内，是取整造成的。
- 异常：超过 1 手，或者只有一边持有：看 08 节有没有没成交或被拒的订单。

#### DS 每日仿真的结果（USD）

- 每个交易日一行，当天休市后就有，不用等下一次 performance。
  - `@timestamp`：这次仿真的时间。
  - `deployment`：对比的 deployment id。
  - `trading_mode`：paper 或 live。
  - `session`：仿真的交易日。
  - `capital`：按多少资金算手数。
  - `pnl`：仿真的当天盈亏，已扣成本。
  - `commission`、`slippage`：假设的手续费、滑点。
  - `sim_return`：仿真的当天收益率。
- 正常：每个交易日一行。
- 异常：缺一天：看 OXS-Infra 07 节每日仿真有没有失败。

### 异常时做什么

- 图和归因表是空的：每日仿真还没有结果，或者只有一天；先看 DS 那张表。
- 归因差额大：打开最新的 `records/*-live-trading.pdf` 第 4 页和 `performance-attribution.csv`，看哪一项贡献最大；各项的含义见 `src/oxs/risk/post_trade/README.md`「收益归因」。

## 06. Live Portfolio

### 这一节回答什么问题

账户里现在押了多少：每次调仓后的敞口、保证金，以及策略净值。

### 每个 widget 怎么看

#### RB 总敞口、保证金变化

- 每次 rebalance 一行，最新的在上面。
  - `@timestamp`：这次调仓的时间。
  - `deployment`：deployment id。
  - `exec_session`：执行日。
  - `gross`：目标权重绝对值之和。
  - `margin_change`：这一轮订单让账户初始保证金变了多少（USD，IBKR what-if 估算）。
- 正常：`gross` 和 03 节一样；`margin_change` 不调仓时是空，换仓时有正有负。
- 异常：下单后的初始保证金超过 `limits.max_margin` × capital（strategy_example 是 0.25 × 300,000 = 75,000 美元），这一轮会被拦下，原因写在这一轮 `rebalance.json` 的 `failures`。

#### PF 净值（USD）

- 每次 performance 一行，最新的在上面。
  - `@timestamp`：这次 performance 的时间。
  - `deployment`：deployment id。
  - `last`：算到的交易日。
  - `nav`：capital × 实盘累计增长（USD）。
  - `capital`：deployment 的资金（USD）。
- 正常：`nav` 每个交易日更新，在 `capital` 上下变动。
- 异常：`nav` 不更新；`nav` 和 IBKR 账户净值的变化对不上时看 `records/ibkr-reconciliation.csv`。

### 异常时做什么

- 持仓明细和现金不在这里，在 deployment 的 `records/`：`ibkr-positions.csv`（下单前和收盘后的持仓）、`strategy-pnl.csv`。
- 保证金接近上限：看这一轮 `rebalance.json` 的 `margin`，和 Risk 确认是否调整 `limits.max_margin`。

## 07. Pre-trade Risk

### 这一节回答什么问题

每次调仓下单前的风控有没有通过；没通过是哪一条挡住的。

### 每个 widget 怎么看

#### RB 风控实际值和结果

- 每次 rebalance 一行，最新的在上面。
  - `@timestamp`：这次调仓的时间。
  - `deployment`：deployment id。
  - `status`：submitted 全部提交、partial 有订单被拒、blocked 被风控或提交条件挡住没下单、dry_run 干跑。
  - `drawdown`：调仓时用的实盘回撤（比例）。
  - `drawdown_scale`：降仓倍数，1 = 不降，strategy_example 降仓时是 0.5。
  - `margin_change`：这一轮订单让初始保证金变了多少（USD）。
  - `previous_unfilled`：上一轮没成交的比例。
  - `failures.0`：第一条没通过的原因。
- 正常：`status` 是 submitted；`drawdown_scale` 是 1；`previous_unfilled` 是 0；`failures.0` 空。
- 异常：blocked 或 partial（退出码 1，会收到 task 失败的邮件）；`drawdown_scale` 小于 1，说明在降仓；`previous_unfilled` 大于 0。

### 异常时做什么

- blocked：`failures.0` 只显示第一条原因，全部原因在这一轮的 `rebalance.json` 的 `failures`；每条规则和上限见 `src/oxs/risk/pre_trade/README.md` 第 02 节。规则本身没错时不用改，下一个时间点会重新检查。
- 降仓：这是 `config.yaml` `drawdown` 规则在起作用，回撤回到 `resume`（strategy_example 是 5%）以下自动恢复。
- 风控阈值在 `config.yaml` 的 `paper.limits` 和 `drawdown`；改阈值要和 Risk 确认。

## 08. Execution

### 这一节回答什么问题

这一轮的订单有没有成交、成本合不合理。

### 每个 widget 怎么看

#### RB 订单、换手率、估算交易成本

- 每次 rebalance 一行，最新的在上面。
  - `@timestamp`：这次调仓的时间。
  - `deployment`：deployment id。
  - `exec_session`：执行日。
  - `orders`：计划的订单数。
  - `submitted`：提交的订单数。
  - `rejected`：被 IBKR 拒的订单数。
  - `turnover`：单边成交名义金额 / capital。
  - `cost_estimate`：按 `config.yaml` `costs` 估算的手续费加滑点（USD）。
- 正常：没换仓的时间点 `orders` 是 0；换仓时 `submitted` 等于 `orders`，`rejected` 是 0；`turnover` 换掉全部 3 个品种约 1.8，不超过 `limits.max_turnover`（2.0）。
- 异常：`rejected` 大于 0；`submitted` 小于 `orders`；`turnover` 接近上限。

#### PF 滑点、没成交

- 每次 performance 一行，最新的在上面；数字从第一个实盘交易日累计到 `last`。
  - `@timestamp`：这次 performance 的时间。
  - `deployment`：deployment id。
  - `last`：算到的交易日。
  - `orders`：订单数。
  - `not_filled`：没有全部成交的订单数。
  - `slippage_bps`：按金额加权的滑点（基点），和当天收盘价比，正数 = 比收盘价差。
- 正常：`not_filled` 是 0；`slippage_bps` 在 0 附近。因为比的是收盘价，盘中的市价单也算进了下单到收盘之间的价格变动，单看一天会正负跳，看它长期偏向哪边。
- 异常：`not_filled` 增加；`slippage_bps` 长期为正且比 `costs.slippage_ticks` 的假设大。

### 异常时做什么

- 被拒的订单：拒绝原因在这一轮 `rebalance.json` 的 `submitted`，以及 `ibkr-orders.json`。
- 没成交、滑点大：打开最新 `records/*-live-trading.pdf` 第 3 页看每笔成交；限价单要看限价是否太紧。没成交的订单会在下一轮 rebalance 开始时撤掉（07 节的 `previous_unfilled`）。

## 09. Post-trade Risk & Attribution

### 这一节回答什么问题

收盘后看：策略赚了多少、风险多大、实盘和仿真的差额来自哪里。

### 每个 widget 怎么看

#### PF 收益、回撤、波动

- 每次 performance 一行，最新的在上面。
  - `@timestamp`：这次 performance 的时间。
  - `deployment`：deployment id。
  - `last`：算到的交易日。
  - `pnl`：最近一个交易日的盈亏（USD）。
  - `drawdown`：回撤（比例）。
  - `volatility`：年化波动。
  - `sharpe`：年化 Sharpe。
- 正常：每个交易日一行；`drawdown` 在回撤 alarm 阈值下面。
- 异常：`drawdown` 接近阈值；`volatility` 明显高于回测；`sharpe` 空表示实盘收益不到 2 个交易日。

#### PF 归因

- 每次 performance 一行，最新的在上面。
  - `@timestamp`：这次 performance 的时间。
  - `deployment`：deployment id。
  - `last`：算到的交易日。
  - `attribution_diff`：从第一天起实盘减每日仿真的收益差之和。
  - `attribution_residual`：其中拆不出来的部分（缺价格、缺仿真的交易日也算在这里）。
- 正常：`attribution_residual` 很小；`config.yaml` `attribution` 的最近 20 个交易日差额不超过 1%。
- 异常：`attribution_residual` 占 `attribution_diff` 的大部分；差额超过阈值时 performance 的日志里有 `WARNING`。

### 异常时做什么

- 打开最新 `records/*-live-trading.pdf`：第 1 页收益和回撤，第 2 页持仓，第 4 页归因；逐日数字在 `performance-attribution.csv`。
- 哪一项大怎么查，见 `src/oxs/risk/post_trade/README.md` 的处理表（例如 `unfilled` 大时看限价和上一轮的未成交比例）。
- 回撤接近阈值：同 01 节。

## 10. IBKR Reconciliation

### 这一节回答什么问题

OXS 自己算的盈亏和 IBKR 账户净值的变化对不对得上。

### 每个 widget 怎么看

#### PF OXS vs IBKR（空 = 没有 IBKR 数据）

- 每次 performance 一行，最新的在上面。
  - `@timestamp`：这次 performance 的时间。
  - `deployment`、`account`：deployment id 和账户别名。
  - `session`：对账的交易日。
  - `oxs_pnl`：OXS 算的当天盈亏（USD）。
  - `ibkr_change`：IBKR 账户净值当天的变化（USD）。
  - `difference`：`ibkr_change` − `oxs_pnl`，包含 OXS 不算的现金流、利息、订单以外的费用。
  - `sessions_without_equity`：缺 IBKR 净值的交易日数。
- 正常：`difference` 相对 `oxs_pnl` 很小；`sessions_without_equity` 是 0。
- 异常：`difference` 突然变大或持续同方向；`ibkr_change`、`difference` 空，或 `sessions_without_equity` 增加，说明那几天没记下 IBKR 净值。

### 异常时做什么

- 逐日对账表在 `records/ibkr-reconciliation.csv`，净值账本在 `ibkr-equity.csv`。
- 差额大：先问 Trader 是否在 TWS 手动交易过，再问 Account Owner 当天有没有出入金；都没有就对比 `ibkr-fills.json` 和 IBKR 的成交记录。
- 缺净值：净值是开盘后连上 Gateway 时和收盘后记的，那天 Gateway 没连上就会缺；看 `OXS-Infra` 第 08 节 Gateway 的运行情况。

## 11. Rebalance & Deployment History

### 这一节回答什么问题

调仓和 deployment 有没有按计划运行：每次调仓的结果、换策略时的结算、每种运行的退出码。

### 每个 widget 怎么看

#### RB 调仓历史

- 每次 rebalance 一行，最新的在上面。
  - `@timestamp`：这次调仓的时间。
  - `deployment`：deployment id。
  - `exec_session`：执行日。
  - `slot`：调仓时间点。
  - `mode`：submit 定时下单，dry_run 干跑。
  - `status`：同 07 节。
- 正常：每个交易日 14 行，`mode` 是 submit，`status` 是 submitted。
- 异常：某个时间点缺行；出现 blocked 或 partial；定时运行里出现 dry_run。

#### PF deployment 切换结算

- 只有停下 deployment 后运行 `performance --settle` 才有行。
  - `@timestamp`：结算的时间。
  - `deployment`、`account`：deployment id 和账户别名。
  - `ok`：true = 可以关闭这个 deployment。
  - `failures.0`：第一条不能关闭的原因（还有持仓、还有挂单、手续费没到、还没收盘等）。
- 正常：平时是空；结算那天 `ok` 是 true。
- 异常：`ok` 是 false。

#### 每个 deployment 的运行结果（次数）（不按 container 筛）

- 每个 deployment、每种运行、每个退出码一行。
  - `deployment`：deployment id。
  - `oxs_run`：运行的命令（rebalance、performance）。
  - `exit_code`：0 正常，1 被挡住或被拒（blocked、partial、锁被占、deployment 不允许交易），2 运行中出错（含连不上 Gateway），143 被 ECS 停止。
  - `runs`：最近 90 天的次数。
- 正常：几乎全是 0。
- 异常：出现 2 或 143；1 的次数在增加。

### 异常时做什么

- 缺行：rebalance 一个工作日都没成功时，alarm `oxs-rebalance-audit-missing` 会发邮件；处理见 `docs/3_architecture/Infra_architecture/README.md` 第 4 节「EventBridge 没有触发」。
- 退出码 1、2、143：每次都会收到 task 失败的邮件；各种情况怎么恢复见同一节的故障模式表。同一个时间点 10 分钟窗口内重跑，不会重复下单。
- 结算没通过：按 `failures` 处理后第二天再跑 `performance --settle`，步骤见 `docs/3_architecture/Infra_architecture/I6_Monitoring/README.md` 第 2 节「切换 deployment」。
