# Infra Architecture 基础设施架构

本文件讲 Oxford Street 的程序在 AWS 上**怎么运行**。程序怎么分见 C4（[workspace.dsl](../System_architecture/render/workspace.dsl)，哪个代码包跑在哪个节点上见 [I0 部署总览](I0-deployment-ibkr.svg)）；数据怎么流、bucket 里的路径和保留规则见 D4（[D3.1](../Data_architecture/D3_physical/D3-1-storage-layout.svg)）。

`oxs-storage`、`oxs-network`、`oxs-identity`、`oxs-compute`、`oxs-ops` 五个 stack 都已部署，CDK 代码在 `infra/`；`strategy_example` 的 paper schedule 已启用；部署步骤见第 5.7、5.8 节，还没做的事见 [待办计划](../../next_update/src_update/2026_12_28_plan.md) 第 2、7 部分。

本文件分为 8 节，第一次读按顺序读前 5 节：

1. 总览：一段话和一张图
2. 约束和非功能需求：设计要满足什么
3. 关键决策：已经决定了什么、为什么，还有什么没决定
4. 故障模式：出了问题系统会怎样
5. 视图：I1–I5 五张图，以及运维、环境与 stack、发布流程三节文字
6. 费用：I6 一张图
7. 写法约定
8. 修改和重新生成

## 1. 总览

每个交易日，EventBridge Scheduler 按策略的调仓时间、收盘后、休市后各启动一次临时的 ECS Fargate task。task 跑几分钟：从 S3 取回上次的记录，经 ib-gateway 服务连 IBKR 读账户、下单，再把记录存回 S3，然后停止。ib-gateway 一直登录 IBKR，是唯一长时间运行的部分；paper 阶段它只在这些 task 前后的时间窗口内运行（AD-55）。所有数据和运行记录都在一个 S3 bucket 里；回测和部署在 Quant Developer 本机做。

我们在 AWS 里创建的资源如下表，每种资源类型占一行。名字按 AD-27 的规则起；资源本身还没定的写"未定义"或"建议"，对应第 3.2 节的 PD。表里的资源都已部署。这张表是资源的唯一清单，I 图里不再重复列。

| AWS service | 资源类型 | 我们创建的（名字） | 细看 |
| --- | --- | --- | --- |
| VPC | VPC | `oxs` | I1 |
| VPC | subnet | 2 个 public subnet：`subnet-public-a`、`subnet-public-b` | I1 |
| VPC | Internet Gateway | `igw-oxs` | I1 |
| VPC | S3 gateway endpoint | `vpce-s3` | I1、I4 |
| VPC | route table | `rt-public-a`、`rt-public-b`（每个 subnet 一张，路由相同） | I1 |
| VPC | security group | `sg-ib-gateway`、`sg-oxs-task`、`sg-oxs-research`（AD-63） | I1 |
| Cloud Map | private DNS namespace | `oxs.local`，记录 `ib-gateway.oxs.local` | I1 |
| ECS | cluster | `oxs` | I1、I2 |
| ECS | task definition | `oxs-live`、`oxs-data-update`；`daily_sim` 未定义（PD-22） | I2 |
| ECS | service | `ib-gateway` | I2 |
| ECR | repository | `oxs`、`ib-gateway` | I2、5.8 |
| EventBridge Scheduler | schedule | schedule group `oxs-live-sg`、`oxs-research-sg`（AD-65）；`oxs-research-sg` 里只有 `oxs-research`（每个交易日 17:15，AD-63）；`oxs-live-sg` 里：`oxs-rebalance-{strategy}-{HHMM}`（每个策略的每个调仓时间点一条）、`oxs-performance-{strategy}`（每个策略一条）、`oxs-data-update-{provider}`（每个数据供应商一条）；paper 阶段每个 Gateway 时间窗口两条 `oxs-gateway-start-{HHMM}`、`oxs-gateway-stop-{HHMM}`（AD-55） | I2 |
| IAM | role | task execution role `oxs-task-execution`、task role `oxs`、task role `oxs-research`（AD-63）、task role `ib-gateway`、EventBridge Scheduler 的 role `oxs-scheduler`、Lambda 的 role `oxs-cost-stop`、`oxs-research-stop` | I3 |
| SSM Parameter Store | standard parameter（String） | `/oxs/ibkr/IBKR_*_ACCOUNT_ID`（手动放入，AD-52）、`_HOST`、`_PORT`、`_CLIENT_ID`（路径 `/oxs/ibkr/` 加环境变量名） | I3 |
| SSM Parameter Store | standard parameter（SecureString） | `/oxs/ibkr/PAPER_TWS_USERID`、`/oxs/ibkr/PAPER_TWS_PASSWORD`，live 账户是 `LIVE_` 开头的两个（IBKR 用户名、密码，手动放入，AD-9、AD-56） | I3 |
| CloudWatch Logs | log group | `/ecs/oxs-live`、`/ecs/oxs-data-update`、`/ecs/oxs-research`、`/ecs/ib-gateway`、`/aws/lambda/oxs-cost-stop`、`/aws/lambda/oxs-research-stop`、`/aws/events/oxs-task-stopped`（task 停止事件，AD-40） | I2、I5、5.6 |
| CloudWatch Logs | resource policy | 允许 EventBridge 写 `/aws/events/oxs-task-stopped`（AD-40） | I5 |
| S3 | bucket | `oxs-s3-bucket-1213`（已部署） | I4 |
| CloudFormation | stack | `oxs-storage`、`oxs-network`、`oxs-identity`、`oxs-compute`、`oxs-ops`（都已部署） | 5.7 |
| EventBridge | rule | `oxs-oxs-live-stopped`、`oxs-oxs-data-update-stopped`、`oxs-oxs-research-stopped`（task 失败，AD-36）、`oxs-ib-gateway-stopped`（Gateway 掉线，AD-46）；邮件文字见 `infra/alert_messages.py`（AD-48） | I5 |
| CloudWatch | alarm | `oxs-data-update-missing`、`oxs-rebalance-audit-missing`（AD-46），各带一个 CloudWatch Logs metric filter；`oxs-drawdown-{strategy}`（每个上线的策略一个，AD-54） | I5 |
| CloudWatch | metric | 命名空间 `oxs`：`DataUpdateSucceeded`、`RebalanceSucceeded`（AD-46）；`RebalanceFailed`、`DailyPnl`、`CumulativeReturn`、`Drawdown`，dimension `Strategy`（AD-54）；`LlmCost`、`LlmCapped`，dimension `Research`（AD-61）；都由 `/ecs/…` 上的 metric filter 生成 | I5 |
| CloudWatch | dashboard | `OXS-Infra`、`OXS-Strategy`（AD-60） | I5、5.5 |
| SNS | topic | `oxs-alerts`（所有通知，AD-37）、`oxs-cost-stop`（只收 `oxs-live-budget` 的 $10 这一档，AD-47）、`oxs-research-stop`（只收 `oxs-research-budget` 的 $3 这一档，AD-65） | I5 |
| AWS Budgets | budget | `oxs-live-budget`（不算 Amazon Bedrock，AD-22、AD-37）、`oxs-research-budget`（只算 Amazon Bedrock，AD-65），都按不扣 credit 的用量算（AD-66） | I5 |
| Lambda | function | `oxs-cost-stop`（AD-47）、`oxs-research-stop`（AD-65），同一份代码 | I5 |

总览图 I0 是 C4 的 Deployment 视图，由 [workspace.dsl](../System_architecture/render/workspace.dsl) 生成（`make diagrams` 写到本文件夹）：它画出哪些 task 跑在 AWS 的哪个节点上、各自装着哪些代码包，每个节点写了细看哪张 I 图；箭头只画每个 task 怎么启动、拿到哪些设置（TK1–TK5）、怎么结束保存（TK6），另加 HY2 `oxs-research` 调用 Amazon Bedrock；业务步骤见 C4 `C2_Container/` 各任务文件夹 的任务流程图。网络连接（连线标号 Ⓐ–Ⓜ）从 I1 开始看。

![I0 部署总览](I0-deployment-ibkr.svg)

## 2. 约束和非功能需求

非功能需求指设计要满足的目标，2026-12-22 定下。第 3 节的每个决策都要能追溯到这里的某一条；设计和某一条冲突时，在第 3 节标"冲突"。

### 2.1 环境

| 环境 | IBKR 账户 | 在哪运行 | AWS 账号 | 选法 |
|---|---|---|---|---|
| prod | Account Owner 的账户（先 paper，再真实资金） | AWS | prod 账号（ID 在 `.env` 的 `OXS_PROD_AWS_ACCOUNT`，AD-42） | `cdk -c env=prod` |
| dev | Quant Developer 的账户（paper） | 本机；以后部署到 AWS 时另开一个账号 | — | `cdk -c env=dev` |

### 2.2 非功能需求

| ID | 类别 | 要求 |
|---|---|---|
| NFR-1 | 可用性 | 一个调仓时间点没跑成可以接受；只在调仓时间点后 10 分钟内可以重跑，超过就跳过这一轮并 alarm |
| NFR-2 | 可用性 | performance 某天没跑，第二天补跑 |
| NFR-3 | 可用性 | data_update 某天失败，第二天整体重跑，只发提醒 |
| NFR-4 | 可用性 | 一个 AZ 故障时，Gateway 在另一个 AZ 重启、断开几分钟可以接受，不做多活 |
| NFR-5 | 可用性 | 接受每周在 IBKR Mobile 手动批准一次 2FA；批准前不下单 |
| NFR-6 | 数据 | IBKR 账本（订单、成交、净值、持仓）RPO = 0，不能丢 |
| NFR-7 | 数据 | 账本损坏或误删后，下一个调仓时间点之前恢复（RTO）；恢复前停用这个策略的 schedule |
| NFR-8 | 数据 | MVP 不做账号外的备份，用真实资金前再定 |
| NFR-9 | 数据 | 日志保留 30 天；S3 上的运行记录永久保留，不加对象锁 |
| NFR-10 | 安全 | 个人或家庭账户，没有合规要求 |
| NFR-11 | 安全 | 只有 Quant Developer 进 AWS |
| NFR-12 | 安全 | 接受 public subnet 加 public IP、只靠 security group 挡 inbound |
| NFR-13 | 安全 | 所有进 AWS 的人（含 root）都必须开 MFA |
| NFR-14 | 成本 | 测试阶段：AWS 当月用量（不算 Amazon Bedrock，Bedrock 见 NFR-21；不扣 credit）预测超过 $10 提前通知，实际超过 $7 通知，实际到 $10 自动停用；正式上线前重新定 |
| NFR-15 | 运维 | 只有 Quant Developer 处理问题；交易时段 30 分钟内看 alarm |
| NFR-16 | 运维 | alarm 发邮件加手机推送，不打电话 |
| NFR-17 | 运维 | 只在周末或收盘后部署 |
| NFR-18 | 规模 | 一年内同时上线的策略不超过 5 个 |
| NFR-19 | 规模 | 一年内数据供应商不超过 3 个 |
| NFR-20 | 规模 | dev 暂时不部署到 AWS；以后部署时和 prod 分账号 |
| NFR-21 | 成本 | 测试阶段：LLM（Amazon Bedrock）每月最多 $3，写摘要和 agent 提出假设共用，由 AWS Budgets 的 `oxs-research-budget` 管，只算 Bedrock 的用量（不扣 credit）；到线后经济假设当月停止，交易不受影响 |

## 3. 关键决策

关键决策是本文件的事实来源：图只画结果，原因、其他方案和状态写在这里。状态有三种：

- **已决定**：图上画成实线框。
- **建议**：有建议的做法，但还没确认，图上仍画成橙色点线框。
- **待定**：图上画成橙色点线框。

### 3.1 已决定

| ID | 决定 | 原因 | 考虑过的其他方案 | 依据 | 图 |
|---|---|---|---|---|---|
| AD-1 | 只用 ECS Fargate：临时 task 加一个常驻 ECS service，不管服务器 | task 每次只跑几分钟；不用打补丁、不用管主机 | 一台常驻 EC2 跑所有东西 | PR 计划 | I2 |
| AD-2 | oxs image ARM64（Graviton）；ib-gateway image x86_64 | Graviton 更便宜；IBKR 只有 x64 安装包 | 全部 x86_64 | PR 计划 | I2、5.8 |
| AD-3 | ib-gateway 是 desired count 最多为 1 的 ECS service，每天收盘后重启；paper 阶段只在时间窗口内为 1（AD-55） | 同一 IBKR 用户名同时只能有一个会话；IB Gateway 本身每天要重启一次，定在收盘后才不会撞上调仓 | 主备两个 Gateway（同一用户名做不到） | NFR-4 | I2 |
| AD-4 | 一个 VPC，两个 AZ 各一个 public subnet，没有 private subnet 和 NAT Gateway；inbound 靠 security group 挡住 | 省 NAT 的钱；task 只需要 outbound | private subnet + NAT Gateway（每月约 $32 起）；每个 AWS service 一个 interface endpoint（每个每月约 $7） | NFR-12、NFR-14 | I1 |
| AD-5 | S3 走 S3 gateway endpoint；其余 outbound 经 Internet Gateway | gateway endpoint 免费，S3 流量不出 AWS 网络 | 全部经 Internet Gateway | 成本 | I1 |
| AD-6 | ib-gateway 用 Cloud Map private DNS name `ib-gateway.oxs.local`，TTL 10 秒；SSM 的 `IBKR_*_HOST` 写域名不写 IP | Fargate 每次重启换 private IP | 内网 NLB 提供固定地址（每月约 $16 起） | 成本 | I1 |
| AD-7 | security group rules 的来源写 security group，不写 IP 段；sg-ib-gateway 只放行 sg-oxs-task 的 4003（live）/ 4004（paper） | task IP 每次都变；gnzsnz 的 container 里 IB Gateway 自己的 4001 / 4002 只接受 container 内部的连接，由 socat 转到 4003 / 4004 对外 | 按 subnet 网段放行 | AD-44 | I1 |
| AD-8 | ECS service 和 task 都设 `assignPublicIp = ENABLED` | 没有 NAT，不开就拉不到 image | — | AD-4 | I1、I2 |
| AD-9 | 机密（IBKR 用户名、密码）放 SSM Parameter Store 的 SecureString standard parameter，用 AWS managed KMS key `aws/ssm` 加密，只注入用它的 container；不是机密的连接设置放 String standard parameter。2026-12-27 从 Secrets Manager 改过来；以后要自动 rotation（例如接入 RDS）、跨账户共享或跨 Region 复制时，再把那个机密换成 Secrets Manager | standard parameter 免费，SecureString 也是加密的；Secrets Manager 每个 secret 每月 $0.40，多出来的自动 rotation、跨账户、跨 Region 复制现在都用不到（IBKR 的密码只能手动换，AD-35）；代码运行时拿不到密码 | 机密放 Secrets Manager（每个每月 $0.40）；把几个机密合进一个 secret（换一个机密要重写全部，权限也分不开） | 成本 | I3 |
| AD-10 | task execution role 只在启动 container 时用；oxs-live 的 task role `oxs` 和 oxs-data-update 的 task role `oxs-data-update` 只能读写这一个 bucket 里各自用到的前缀（2026-12-28 从共用一个、读写整个 bucket 收窄）；ib-gateway 的 task role 没有权限 | 最小权限：一个任务的 bug 只会写坏自己的目录，例如 data_update 改不到订单账本和账户锁 | 两个任务共用一个 role、读写整个 bucket（少维护一份前缀清单） | — | I3 |
| AD-11 | S3 用 SSE-S3，不用 KMS | `oxs.runtime.storage` 把对象的 ETag 当 MD5 用，KMS 加密后 ETag 不是 MD5 | SSE-KMS | — | I3、I4 |
| AD-12 | 一个 bucket `oxs-s3-bucket-1213`：versioning、禁止公开访问、只接受 HTTPS、删 stack 时保留、stack 开启 termination protection | 账本只存在这里（NFR-6）；versioning 让误删、误写可以按版本恢复 | 每个策略一个 bucket | NFR-6 | I4 |
| AD-13 | gold、feature 的旧版本 30 天后删除；strategy、providers 的旧版本永久保留 | gold、feature 能重建；账本不能 | 全部永久保留 | NFR-9 | I4 |
| AD-14 | CloudWatch Logs 每个 log group 保留 30 天；要长期留的记录在 S3 | 日志只用来排查问题 | — | NFR-9 | I2、5.6 |
| AD-15 | 策略 task 50 分钟后自己停止；task 锁 60 分钟后自动过期 | task 被强制停掉、没来得及删锁时，锁最多挡住 60 分钟（`oxs.runtime.task`） | 人工清锁 | NFR-7 | 5.6 |
| AD-16 | AWS 资源用 AWS CDK（Python）定义，代码在 `infra/` | 和项目同一种语言 | Terraform、手动建 | PR 计划 | 5.7 |
| AD-17 | 现在只部署 prod；dev 在本机，以后部署到 AWS 时另开账号。不设 UAT；两个环境用同一个 repo、同一份代码，不建长期的环境 branch：功能 branch 在 dev 测试，合并到 `main` 并打 tag 后部署 prod，出问题就重新部署上一个 tag | 先跑通 prod；分账号让 dev 碰不到 prod 的数据 | 同一账号分环境 | NFR-20 | 5.7 |
| AD-18 | 只在周末或收盘后发布；例外：只改 oxs-live 的紧急修复可以在交易时段发布 | 发布时 Gateway 可能断开；只改 oxs-live 不碰 Gateway，也不打断正在跑的 task，下一次定时触发才用新版本 | 随时发布 | NFR-17 | 5.8 |
| AD-19 | 所有人（含 root）开 MFA；root 不用于日常操作 | — | — | NFR-13 | I3 |
| AD-20 | MVP 不做跨账号、跨 Region 备份 | versioning 已能防误删；账号级事故的风险暂时接受 | S3 复制到另一个账号、AWS Backup | NFR-8 | I4 |
| AD-21 | alarm 发邮件加手机推送，只发给 Quant Developer | 只有一个人处理 | 打电话 | NFR-15、NFR-16 | I5 |
| AD-22 | 测试阶段的费用线：budget `oxs-live-budget` 算 Amazon Bedrock 以外的用量（不扣 credit，AD-66），预测当月超过 $10 通知，实际超过 $7 通知，实际到 $10 通知并自动停用（AD-47）；2026-12-27 从 $1 / $2 / $3 提高，paper 阶段每月约 $9.8（第 6 节）；Amazon Bedrock 的费用线见 AD-65；正式上线前重新定 | 现在是测试阶段 | 上限 $50，超过 $30 alarm | NFR-14 | I5 |
| AD-23 | 真钱账户每周手动批准 2FA；没批准时 Gateway 连不上，task 报错退出、不下单 | IBKR 的要求 | — | NFR-5 | 5.6 |
| AD-24 | `rebalance --submit` 只在调仓时间点后 `rebalance.window_minutes`（默认 10 分钟）内运行；过了窗口就跳过这一轮 | 过时的信号不下单（`oxs.execution`） | 迟到也照样下单 | NFR-1 | I2 |
| AD-25 | 除 `oxs-storage` 外再分 4 个 stack：`oxs-network`、`oxs-identity`、`oxs-compute`、`oxs-ops`；EventBridge schedule 和 task definition 一起放在 `oxs-compute` | 网络和身份几乎不改，告警文字常改，分开后各自部署；schedule 要写死 task definition 的版本号（AD-32），放在另一个 stack 时版本号是 CloudFormation export，被引用的 export 不能改，第二次发布就会失败 | 全部放一个 stack；schedule 单独一个 stack `oxs-schedule`（2026-12-22 改掉） | AD-32 | 5.7 |
| AD-26 | EventBridge Scheduler 的 IAM role `oxs-scheduler` 只给 `ecs:RunTask` 和 `iam:PassRole`，限定在 `oxs-live`、`oxs-data-update` 的 task definition | 最小权限：只能启动这两个 task | 用 AWS 自动生成的 role | — | I3 |
| AD-27 | 命名规则：网络资源用类型前缀（`subnet-`、`igw-`、`vpce-`、`rt-`、`sg-`），名字写在 `Name` tag 里，security group 的 GroupName 不设（EC2 不允许以 `sg-` 开头，2026-12-23 部署时发现）；其他资源用 `oxs` 或 `oxs-` 前缀；log group 用 `/ecs/<task 名>`；SSM 参数用 `/oxs/<来源>/<环境变量名>`：IBKR 连接设置 `/oxs/ibkr/IBKR_*`，IBKR 登录 `/oxs/ibkr/{PAPER,LIVE}_TWS_*`（注入时去掉 `PAPER_`、`LIVE_`） | 在 console 里一眼认出是谁的什么资源；SSM 路径和代码里的环境变量名一一对应 | 不起名，只用 AWS 生成的 ID | — | 第 1 节的表 |
| AD-28 | EventBridge Scheduler 只在启动 task 失败（RunTask 调用失败）时重试，事件最多保留 10 分钟；task 启动以后失败不自动重试 | 和 AD-24 的 10 分钟窗口一致，过了窗口再启动也会跳过这一轮 | EventBridge Scheduler 默认的重试（最多 24 小时） | NFR-1、AD-24；原 PD-1 | I2 |
| AD-29 | Quant Developer 用 IAM 用户进 AWS，必须开 MFA | 只有一个账号、一个人进 AWS；不用 AWS Organizations 时，IAM Identity Center 不能用来登录 AWS 账号 | IAM Identity Center（要先有 AWS Organizations，见 AD-42） | NFR-11、NFR-13、AD-42；原 PD-4 | I3 |
| AD-30 | image 先在本机构建；ib-gateway 的 amd64 image 用 buildx 模拟构建 | 只有 Quant Developer 一个人发布，先不搭 CI | CI 构建 | NFR-11；原 PD-6 | 5.8 |
| AD-31 | image tag 用 git sha，不用 latest；和 `OXS_GIT_SHA` 一致 | 每个运行中的 task 都能对上一个提交；回滚时有确定的版本可以指回去 | latest | 原 PD-7 | 5.8 |
| AD-32 | EventBridge schedule 写死 task definition 的版本号 | 新版本只在发布时生效，回滚时把版本号改回去 | 指向最新版本 | 原 PD-8 | 5.8 |
| AD-33 | ib-gateway 用 0.5 vCPU / 2 GB | 1 vCPU 每月约 $36，比 0.5 vCPU 贵约 $15（见第 6 节） | 1 vCPU / 2 GB | NFR-14；原 PD-11 | I2 |
| AD-34 | 同时运行的程序按"每个策略、每种命令各一个固定的 client ID"分配：client ID = 账户的基数 `IBKR_*_CLIENT_ID` + 命令的偏移（rebalance 0、performance 1、status 2、halt 3、flatten 4、data_update 5，`oxs.live.brokers.ibkr.CLIENT_ID_OFFSETS`）；AWS 上每个账户的基数是 10 的倍数，写在 `cdk.json` 的 `client_id_base` | 最多 5 个策略可能同一时间调仓，再加 data_update、status、halt、flatten，固定分配不会撞号；本机不设基数时是 1，rebalance 仍是 1 | 每个命令一个环境变量 | NFR-18；原 PD-14 | I2 |
| AD-35 | 机密手动 rotation：IBKR 改密码后，用 `aws ssm put-parameter --overwrite` 更新 SecureString；新值在 container 下次启动时生效 | 密码在 IBKR 那边改，改完同步更新参数即可 | 自动 rotation（要 Secrets Manager 和 Lambda） | 原 PD-15 | I3 |
| AD-36 | 第一版 alarm 是"task 退出码不是 0" | 第 4 节的大部分故障都靠退出码发现 | — | NFR-1、NFR-15；原 PD-16 的一部分 | I5 |
| AD-37 | 通知用 SNS 发邮件（topic `oxs-alerts`），手机推送用邮件 App 的通知；预算用 AWS Budgets（budget `oxs-live-budget`） | 不需要第三方推送服务 | 第三方推送服务 | NFR-14、NFR-16、AD-21、AD-22；原 PD-17 | I5 |
| AD-38 | ib-gateway 换新版本时先停旧的再起新的（ECS 的 minimumHealthyPercent = 0）；只在收盘后发布 | 同一 IBKR 用户名只能有一个会话，新旧 container 不能同时登录；收盘后短暂断开可以接受 | 先起新的再停旧的 | AD-3、AD-18；原 PD-18 | 5.8 |
| AD-39 | 出问题时回滚：用上一个 git sha deploy `oxs-compute`（`-c image_tag=…`），schedule 指回上一个 image | 有了 AD-31、AD-32，每个版本都能指回去；CDK 管着 schedule，在 console 里改版本号会被下一次 deploy 改回去 | 在 console 里把版本号改回上一个 | AD-31、AD-32；原 PD-19 | 5.8 |
| AD-40 | 用 CloudWatch dashboard 看系统状态（现在的 dashboard 见 AD-60）；ECS 的 task 停止事件整条写进 log group `/aws/events/oxs-task-stopped`，保留 30 天（现在由 AD-60 的一条单独的 rule 写）。告警仍以邮件为准，每封 task 停止的邮件带 dashboard 的链接 | 邮件只说这一次哪里出错，dashboard 一页看到 3 个 task 和 alarm 现在的状态和最近的历史；EventBridge rule 发出的事件本来不留记录。CloudWatch Logs 的 resource policy 每个 Region 最多 10 条，所以只建一条，不用 CDK 的 `CloudWatchLogGroup` target（它每条 rule 建一条） | 不做监控面板，只靠 alarm（2026-12-23 改掉）；开 Container Insights（每月要钱） | NFR-9、NFR-14、NFR-15；原 PD-23 | I5 |
| AD-41 | Region 用 eu-west-2（London） | 团队和交易都在英国运行 | — | 原 PD-3 | I1、5.7 |
| AD-42 | prod 一个账号；账号 ID 和告警邮箱不进 git，写在本机 `.env` 的 `OXS_{ENV}_AWS_ACCOUNT`、`OXS_{ENV}_ALERT_EMAIL`，`infra/deploy_config.py` 读取，缺了 `cdk synth` 报错；Makefile 用当前 AWS 登录的账号；现在不用 AWS Organizations，dev 账号开出来时再建，届时登录方式换成 IAM Identity Center | 三人团队、只有一个账号；仓库是公开的，账号 ID 和个人邮箱不放进去；以后加入 Organizations 不影响账号里已有的资源 | 账号 ID 和邮箱写在 `cdk.json`；现在就建 Organizations | NFR-11、NFR-20、AD-17；原 PD-2 | 5.7 |
| AD-43 | ib-gateway image 用社区做好的 image（IB Gateway + IBC + Xvfb），按 digest 固定版本，复制到我们的 ECR `ib-gateway` 再运行；升级 = 复制新版本到 ECR，按 AD-38 收盘后发布 | 让 IB Gateway 在没有人、没有屏幕的 container 里自动登录、处理弹窗和重启，社区项目已经做好；复制到 ECR 后版本固定，不依赖外部仓库 | 自己写 Dockerfile；ECS 直接从社区仓库拉 | AD-2、AD-31、AD-38；原 PD-9 | 5.8 |
| AD-44 | 社区 image 用 `gnzsnz/ib-gateway`（GitHub `gnzsnz/ib-gateway-docker`），用 stable 系列；第一次复制到 ECR 时记下版本和 digest | 维护最活跃，跟着 IBKR 版本更新，专为没人值守的 container 设计；image 版本号和 IB Gateway 版本号对应 | 其他社区 image；自己写 Dockerfile | AD-43；原 PD-24 | I2、5.8 |
| AD-45 | ib-gateway 每天 16:05（芝加哥时间）重启，由 IBC 在 container 里重启 IB Gateway（gnzsnz 的 `AUTO_RESTART_TIME`），不停 ECS task | 16:05 在 CME 每日休市（16:00–17:00）里：调仓时间点都在开市时间，16:05 也避开了 performance（16:15）、data_update（16:45）；IBC 的重启不用重新批准 2FA，所以 2FA 仍是每周一次 | ECS 每天停掉 task 再起新的（每次都是新登录，真钱账户每天都要批准 2FA） | AD-3、NFR-5、AD-23；原 PD-13 | I1、I2、5.6 |
| AD-46 | 其余 alarm：ib-gateway task 停止的 ECS 事件马上通知（Gateway 掉线），stop code 是 `ServiceSchedulerInitiated` 的按计划停止（窗口结束、发布新版本、desired count 改成 0）不通知（AD-55）；data_update 24 小时内没有成功日志就 alarm；rebalance 工作日 24 小时内没有成功日志就 alarm。成功日志是 task 最后一行 `task finished: {命令} exit_code=0`（`oxs.runtime.task`），由 metric filter 每小时计数；alarm 用 metric math `IF(DAY(m) >= 6, 1, FILL(m, 0))`，周六、周日（UTC）算成功，周末没有运行不报警 | ECS 事件规则和日志过滤器不收钱，每个 alarm 每月约 $0.10；rebalance 的 schedule 每个工作日都触发，不是调仓日也成功退出，所以"工作日没有成功日志"就是 schedule 没触发；精确到每个调仓时间点要另写检查程序，第一版不值得 | 每个调仓时间点单独检查 S3 的运行审计 | NFR-1、NFR-3、NFR-15、AD-36、AD-37；原 PD-16 | I5 |
| AD-47 | `oxs-live-budget` 到 $10 时自动停用：AWS Budgets 把这一档发到 SNS topic `oxs-cost-stop`，触发 Lambda `oxs-cost-stop`，停用 schedule group `oxs-live-sg`、`oxs-research-sg` 的所有 schedule（含 Gateway 的启停 schedule，AD-55），把 ib-gateway 的 desired count 改成 0，再往 `oxs-alerts` 发一封邮件写明停用了什么；不删资源和数据，恢复由人手动做 | Budget action 只能套 IAM policy、SCP 或停 EC2、RDS，停不了 ECS service 和 EventBridge schedule；单独的 topic 让其他 alarm 不会触发停用；Budgets 每条通知只能发给一个 SNS topic，所以 $10 的邮件由 Lambda 发 | Budget action；只通知、不停用 | NFR-14、AD-22、AD-37 | I3、I5 |
| AD-48 | 通知邮件写成几行能直接看懂的文字：ECS 事件经 EventBridge rule 的 input transformer 改写，每个 task 一条 rule，邮件里写 task 名、退出码、停止原因、退出码的含义、看日志的命令和 log group 的链接；CloudWatch alarm 的 description 写先查什么。所有文字写在 `infra/alert_messages.py` 一个文件里，`make alert-preview` 在本机预览 | 收到邮件就知道哪个 task、什么情况、去哪看日志；测试阶段改文字只改一个文件，本机预览后只部署 `oxs-ops` | 原样转发 ECS 事件的 JSON；所有 task 共用一条 rule（log group 名没法从事件里取出来） | NFR-15、NFR-16、AD-36、AD-37、AD-46 | I5 |
| AD-49 | oxs-live 用 0.5 vCPU / 2 GB（ARM64） | 每次只跑几分钟，费用几乎为零；不够时再调大 | 1 vCPU / 2 GB；1 vCPU / 4 GB | NFR-14；原 PD-12 | I2 |
| AD-50 | schedule 是否启用由 `cdk.json` 决定：环境的 `schedules_enabled` 为 true，且策略 `config.yaml` 的 `paper.enabled` 为 true，这个策略的 rebalance、performance schedule 才是 ENABLED；data_update 只看 `schedules_enabled`。改了以后 deploy `oxs-compute` | 在 console 里手动启用的 schedule 下一次 deploy 会被改回去；开关写在 git 里才和部署一致 | 在 console 里手动启用、停用 | AD-32 | I2、5.6 |
| AD-51 | EventBridge Scheduler 经 universal target `aws-sdk:ecs:runTask` 启动 task，输入是完整的 RunTask 请求（cluster、task definition 版本、subnet、security group、command） | 请求和 RunTask API 一一对应，没有歧义；command 按 schedule 写死 | templated target `EcsParameters` | AD-26、AD-32 | I2 |
| AD-52 | IBKR 用户名、密码和每个账户的 `IBKR_*_ACCOUNT_ID` 不进 git，由 Quant Developer 第一次部署后手动放进 SSM（用户名、密码是 SecureString）；CDK 只建其余三个 SSM 参数，登录参数和 `ACCOUNT_ID` 都不在 template 里 | 账户号和密码不进仓库；CloudFormation 建不了 SecureString，也不会覆盖手动放进去的值 | 写在 `cdk.json` | NFR-10、AD-9 | I3 |
| AD-54 | 每个上线的策略在 CloudWatch 上有 4 个 metric（dimension `Strategy`）：`RebalanceFailed`（`--submit` 的一轮被挡住或部分被拒为 1，发出为 0）、`DailyPnl`（最后一个交易日的策略盈亏，USD，扣手续费）、`CumulativeReturn`、`Drawdown`（权益 = 上线以来时间加权日收益的连乘 Π(1 + 日收益)，日收益 = 当天盈亏 ÷ 当天之前的策略权益，和 drawdown 规则同一算法）；`oxs-live` 在 S3 上运行时每个 metric 打印一行 JSON 日志 `{"oxs_metric": 名字, "strategy": …, "value": …}`（`oxs.runtime.task.print_metric`），`oxs-ops` 用 metric filter 生成 metric。每个策略一个回撤 alarm `oxs-drawdown-{strategy}`：当天回撤 ≥ `config.yaml` 的 `drawdown.threshold`（没有规则时 10%）就发邮件；只为 schedule 已启用的策略建（AD-50），策略上线、下线后要 deploy `oxs-ops`。分析（实盘与仿真对比、归因、持仓）仍看表现评估报告 PDF。dimension 已由 AD-60 改成 `Deployment`，alarm 改成每个 deployment 一个 `oxs-drawdown-{deployment}`，dashboard 见 AD-60 | 回答"策略在不在正常跑"；metric filter 不需要给 task 加 IAM 权限，和 AD-46 同一种做法；每个策略 4 个 metric，前 10 个免费，2 个策略以内不收费 | EMF（CloudWatch embedded metric format；要先确认 Fargate 的 awslogs 日志驱动下会不会自动解析，metric filter 不用确认）；task 调 `PutMetricData`（要加 IAM 权限）；Redshift 或 Athena 做策略报表（数据量很小，用不上） | NFR-14、NFR-15 | I5、5.5 |
| AD-55 | paper 阶段（`cdk.json` 的 `trading_mode` 是 paper）ib-gateway 只在时间窗口内运行：每个工作日按启用的 rebalance 时间点、performance（16:15）、data_update（16:45），从第一次运行前 15 分钟到最后一次运行后 50 分钟（task 的时间上限，AD-15），相隔不到 60 分钟的窗口合成一个；每个窗口两条 EventBridge Scheduler schedule `oxs-gateway-start-{HHMM}`、`oxs-gateway-stop-{HHMM}`（芝加哥时间），经 universal target `aws-sdk:ecs:updateService` 把 desired count 改成 1、0，放在 schedule group `oxs-live-sg`；deploy 只在 ib-gateway 的 service 或 task definition 有变化时，才把 desired count 设成 `cdk.json` 的 `ib_gateway_count`（paper 阶段 0），窗口内会停掉 Gateway；只换 `oxs` image 或改 schedule 时 Gateway 不受影响。strategy_example 现在的窗口是 08:15–17:35（08:30–15:00 每 30 分钟调仓）。`trading_mode` 改成 live 时不建窗口，`ib_gateway_count` 改成 1，回到全天运行 | Gateway 全天运行每月约 $28，只在窗口内运行约 $7.9（strategy_example 现在的窗口）；rebalance 每个工作日都先连 IBKR 读时钟再判断是不是调仓日，所以窗口每个工作日都要有；paper 账户登录一般不需要 2FA，每次启动重新登录可以接受 | 全天运行（真钱账户仍用，NFR-5：每次登录都要批准 2FA）；Fargate Spot 全天运行（约 $11，随时被回收后要重新登录） | NFR-5、NFR-14、AD-3、AD-45、AD-47 | I2、I6 |
| AD-56 | paper 账户和真钱账户用不同的 IBKR 用户名、密码：SSM 里存两套 SecureString `/oxs/ibkr/PAPER_TWS_USERID`、`PAPER_TWS_PASSWORD`、`LIVE_TWS_USERID`、`LIVE_TWS_PASSWORD`，ib-gateway 按 `cdk.json` 的 `trading_mode` 只注入那一套到 `TWS_USERID`、`TWS_PASSWORD`；换成 live 时改 `trading_mode` 再 deploy `oxs-compute`。没有 live 账户时只放 paper 两个 | IBKR 的 paper 账户有自己单独的用户名和密码；参数免费，每套单独一个参数，切换只改一个设置 | 一个 container 同时跑 paper 和 live（gnzsnz 的 `TRADING_MODE=both`，现在不需要） | NFR-10、NFR-14、AD-9、AD-52 | I3 |
| AD-53 | 第一次部署 `oxs-compute` 时 ib-gateway 的 desired count 先设成 0（`-c ib_gateway_count=0`；paper 阶段 `cdk.json` 本来就是 0），推完两个 image 再设成 1 | ECR repository 在 `oxs-compute` 里，第一次部署前还没有 image；desired count 为 1 时 service 一直起不来，部署会卡住 | ECR repository 单独一个 stack | AD-25 | 5.7 |
| AD-57 | 两个调仓时间点最短相隔 5 分钟：`every_minutes` 至少 5，`times` 里相邻两个时间点（含最后一个到第二天第一个）至少隔 5 分钟，`loader` 校验时拒绝更短的 | 每个时间点启动一个新的 `oxs-live` task（AD-1），2026-12-23–24 实测触发到结束中位 58 秒、最长 84 秒，其中约 50 秒是 Fargate 启动 task；同一策略同时只能有一个 task（AD-15 的锁），间隔再短上一轮可能还没结束；用到的 IBKR 日内 K 线最短 5 分钟（`INTRADAY_BAR_SIZES`） | 每分钟调仓：改成常驻进程每分钟循环一次，要改 AD-1、AD-15、AD-24、AD-55 | AD-1、AD-15、AD-24、NFR-1 | 5.6 |
| AD-58 | `oxs` image 只装 task 用到的依赖：研究用的 scipy、statsmodels、numba 和还没用到的 fastapi、uvicorn 放进 `research` extra，不装进 image；uv 的下载缓存用构建缓存，不留在 image 里；构建时不加 provenance、SBOM 记录（`--provenance=false --sbom=false`），每次 push 在 ECR 只有一条带 tag 的记录；ECR `oxs` 只保留最近 3 个带 tag 的 image（正在运行的和两个可以回滚的），不带 tag 的记录没有规则 | 2026-12-24 实测 image 解压后从 2.52 GB 降到 0.9 GB，压缩后从 0.59 GB 降到约 0.22 GB；每次 task 启动拉 image 原来约 20 秒，是触发到程序开始的最大一段；回滚只需要退回前一两个提交（AD-39）；不带 tag 的记录可能属于保留着的 image index，删了会让它拉不下来 | 保留 30 个 image；多阶段构建去掉 uv（再省约 50 MB） | AD-31、AD-39、AD-57 | I6 |
| AD-59 | 策略按 deployment 上线：deployment 是一个策略在一个账户上的一段运行（id、账户、mode、资金、开始和结束时间、配置版本、状态 created / active / paused / stopped / closed），登记在 git 里的 `strategy/deployments.yaml`，用 `python -m oxs.live deployment …` 修改，deploy `oxs-compute` 后 schedule 跟着变：占着账户（active、paused、stopped）的 deployment 每个调仓时间点一条 `oxs-rebalance-{deployment}-{HHMM}`（只有 active 是 ENABLED）、一条 `oxs-performance-{deployment}`，命令带 `--deployment`；created、closed 的没有 schedule。mode 是 paper 或 live，必填：一个账户只有一种 mode（registry 和账户 fence 都核对），deployment 的 mode 要等于环境的 `trading_mode`，不等时 `cdk synth` 直接报错，因为 ib-gateway 只用一种账户登录（AD-56）；live 的 deployment 在开放真钱交易前仍被 broker 拒绝。一个账户同一时间只有一个 deployment，切换用 flat switch（第 5.6 节）。并发保护有三层：任务开始时核对 registry 里的状态和时间段；账户锁 `accounts/{账户}/_meta/lock` 让同一账户同时只有一个任务；账户 fence `accounts/{账户}/_meta/deployment.json` 记着占着账户的 deployment，撤单前、下单前各核对一次，所以旧 image 里的任务也下不了单。记录在 `strategy/{策略}/deployments/{id}/`，订单号前缀是 deployment id；这个文件出现之前的 deployment 的 id 是策略名、文件夹是策略文件夹，原有记录、订单号和 schedule 名都不变 | 同一账户换策略、一个策略跑多个账户时，订单、成交、盈亏不混在一起；不加数据库和常驻服务，registry 在 git 里能 review 和回滚，fence 用已有的 S3 条件写；IBKR 撤单原来用 `reqGlobalCancel`，会撤掉 Gateway 登录的所有账户的单，改成只撤本账户的 | DynamoDB 表做 registry 和锁（多一个服务）；registry 放在 S3（不能 review）；同一账户同时跑多个策略（持仓分不开，见 D4 registry R8） | NFR-14、AD-15、AD-24、AD-50 | I2、5.6 |
| AD-60 | 只保留两个 CloudWatch dashboard：`OXS-Infra`（13 个 section，默认最近 7 天）和 `OXS-Strategy`（11 个 section，默认最近 90 天），取代 AD-40 的 `oxs-infra` 和 AD-54 的 `oxs-strategies`，定义在 `infra/dashboards.py`。两个 dashboard 共用按 步骤编号分的 component（`oxs.runtime.timing.COMPONENTS`）。数据来自 `oxs-live`、`oxs-data-update` 在 S3 上运行时打印的三种 JSON 日志行：每个环节一行 `oxs_step`、每次运行一行 `oxs_run`、业务事件 `oxs_event`，由 Logs Insights 查询；只有 AD-54 的 4 个策略 metric 是 CloudWatch metric，dimension 改成 `Deployment`（历史 deployment 的值仍是策略名）；run id、账户、deployment 只在日志里，不做 dimension。账户、策略、deployment、task 的筛选用 dashboard 的 pattern variable。成本分四种：Actual（AWS/Billing `EstimatedCharges`，在 us-east-1，要先打开 billing alerts）、Estimated（运行秒数 × Fargate 单价）、Allocated（`oxs-live` 的估算按 deployment、账户和 component 归属，component 只算最外层环节）、Shared（ib-gateway、data update、S3、CloudWatch，不分摊）。基础设施启动等待从 ECS 停止事件的 `createdAt`、`startedAt` 算，所以另建一条 rule `oxs-task-stopped` 把 cluster 里每个 task 的停止事件写进 `/aws/events/oxs-task-stopped`，告警的 rule 只发邮件。没有测量的写 N/A，不当成 0 | 一处看全部组件；不加 metric 就不加钱：dashboard 前 3 个免费，Logs Insights 按扫描量收费（每 GB 不到 $0.01），现在的日志每天不到 1 MB；嵌套环节只算最外层，成本不重复计算 | 每个 component、每个 deployment 一个 metric（每个每月 $0.30）；每个策略一个 dashboard；开 Container Insights；Athena 做成本报表 | NFR-14、NFR-15、AD-40、AD-46、AD-54 | I5、I6、5.5 |
| AD-61 | LLM 经 Amazon Bedrock 调用 Amazon Nova Micro（`amazon.nova-micro-v1:0`，eu-west-2 直接调用，不经 cross-region inference profile），用 `boto3` 的 `bedrock-runtime` client 的 Converse API，每次调用的输入不超过 100K token；凭证来自 task role `oxs-research`，它有 `bedrock:InvokeModel` 权限（只限这个 foundation model 的 ARN），不存 API key；模型 ID 写在配置里。当天的 token 到上限时 `oxs-research` 在运行审计里标出触顶，正常结束（返回 0），schedule 不停用；当月 Bedrock 的用量到 $3 时由 `oxs-research-budget` 停用 `oxs-research-sg`（NFR-21） | 2026-12-27 AWS 账户的地区改了以后，Bedrock 可以调用 Nova Micro（当天在 eu-west-2 调用成功），所以从 Claude Console 改回 Bedrock；Claude Haiku 5.5 在 Bedrock 上仍对这个账户拒绝；费用进 AWS 账单，由 AWS Budgets 管，不用另开账户、存 API key；Nova Micro 每百万 token 输入 $0.049、输出 $0.196，上下文 128K token | Anthropic API（Claude Console）调用 Claude Haiku 5.5（要存、手动换 API key，费用不进 AWS 账单）；经 cross-region inference profile 调用 | NFR-14、NFR-21 | I1、I3、6 |
| AD-62 | 新闻只用 Federal Reserve Board 的 RSS（`press_all.xml`、`speeches.xml`），由 `data_update_fed` 每个交易日 16:45 下载，当天正文到 1 MB 就停止，下载记录写 `capped`，并推两个 CloudWatch metric `NewsBytes`、`NewsCapped`（dimension `Provider`，AD-60 只允许策略 metric，这两个是例外）；RSS 里约 6 周的旧新闻用新闻目录去重，同一天再运行只追加新的；全文原样存在 `providers/fed/bronze/news/`，15 天后删除（当前版本变旧版本，旧版本再过 1 天删）；`oxs-data-update-missing` 只数 `data_update_ibkr` 的成功日志；新闻目录和摘要存在 `research/news/`，写入时直接用 Glacier Instant Retrieval，永不删除 | Fed 的网站内容是公有领域，注明来源即可；RSS 只有标题、链接、时间，正文要从网页取；全文 15 天够写摘要和重跑，摘要留下来给以后的 agent 查；文件小于 128 KB，lifecycle 规则默认不转存，所以写入时就指定 storage class | 付费新闻 API；全文永久保存；触顶只写日志不推 metric | NFR-9、NFR-14 | I2、I4 |
| AD-63 | 新的 ECS task definition `oxs-research`（ARM64，0.5 vCPU / 2 GB，用 image `oxs`），由 schedule group `oxs-research-sg` 里的 `oxs-research` 每个交易日 17:15 启动，不连 ib-gateway；用单独的 task role `oxs-research`，只能读写 S3 的 `research/`、读 `providers/fed/` 和公有 `gold/`（PR 11 起，agent 的 `price_history` 读日线），并有 `bedrock:InvokeModel` 权限（AD-61）；用单独的 security group `sg-oxs-research`，inbound 无，`sg-ib-gateway` 不放行它；log group `/ecs/oxs-research` | 和交易分开停用（NFR-21）；task role 不给 strategy/、accounts/ 的权限，security group 连不到 ib-gateway，LLM 的输出碰不到账本和下单 | 放进 `oxs-live` 或 `oxs-data-update`；共用 task role `oxs`、security group `sg-oxs-task` | NFR-12、NFR-14、NFR-21、AD-26、AD-49 | I1、I2、I3、I4 |
| AD-64 | schedule group `oxs` 改名成 `oxs-live-sg`，budget `oxs-monthly` 改名成 `oxs-live-budget`（2026-12-27），只改名，不改规则和金额；`oxs-cost-stop` 读 `infra/deploy_config.py` 的 `SCHEDULE_GROUP`。schedule 换 group 时名字不变，CloudFormation 只按名字认 schedule，一次部署换不了 group，所以 `oxs-compute` 分两次部署；budget 名字变了，新建再删旧，当月的花费从账单重新算 | 后面要加 `oxs-research-sg`，名字要看得出哪个 group 是交易的、哪个是研究的；只改名的部署出问题时能直接看出是这一步 | 保留 `oxs`，只新增 `oxs-research-sg` | NFR-14、NFR-17、AD-22、AD-47 | I1、I2、I3、I5 |
| AD-65 | Amazon Bedrock 的费用和交易分开停用：`oxs-live-budget` 用 Budgets 的 FilterExpression（Not SERVICE = `Amazon Bedrock`）不算 Bedrock；新的 budget `oxs-research-budget` 只算 Bedrock，实际超过 $2 发邮件到 `oxs-alerts`，到 $3 发到 SNS topic `oxs-research-stop`，触发 Lambda `oxs-research-stop`，只停用 schedule group `oxs-research-sg`，不动 `oxs-live-sg` 和 ib-gateway，再往 `oxs-alerts` 发邮件。两个 Lambda 用同一份 `infra/cost_stop.py`，由环境变量 `SCHEDULE_GROUPS`、`STOP_GATEWAY` 决定停什么；每个 role 只能改自己要停的 group，`oxs-research-stop` 没有 `ecs:UpdateService` 权限。`oxs-research-sg` 在 `oxs-compute` 里，`oxs-research` 部署前是空的 | LLM 的费用不让交易停下来，交易到 $10 时研究也停（NFR-14、NFR-21）；两个 budget 都在 Budgets 前 2 个免费的额度内；一份代码少一处要维护 | 一个 budget 管全部；Bedrock 只靠代码里每天的 token 上限 | NFR-14、NFR-21、AD-22、AD-47、AD-61、AD-63 | I3、I5、I6 |
| AD-66 | 两个 budget 按不扣 credit 的用量算（2026-12-27）：FilterExpression 再加 Not RECORD_TYPE = `Credit`、`Refund`，`Metrics` 写 `UnblendedCost`；以前没写，Budgets 按扣 credit 以后的费用算，12 月 1–27 日的用量 $6.09 被 credit 全部抵掉、显示 $0，停用线不会触发 | 停用线管的是用了多少资源，不随 credit 余额变化；credit 用完以前也能发现费用超出 | 按扣 credit 以后的费用算，只在真正付钱时停用 | NFR-14、NFR-21、AD-22、AD-65 | I5 |

### 3.2 建议和待定

按应该决定的先后排列：前面的会挡住后面的。

| ID | 待定的事 | 状态 | 建议 | 什么时候必须定 | 图 |
|---|---|---|---|---|---|
| PD-4 | Quant Developer 的 IAM 用户的权限范围 | 待定 | — | 部署 S3 bucket 之前 | I3 |
| PD-20 | 发布前要通过哪些检查 | 待定 | — | 用真实资金之前 | 5.8 |
| PD-21 | 事故处理步骤：账本按版本恢复、Gateway 长时间连不上 | 待定 | — | 用真实资金之前（NFR-7） | I4、5.6 |
| PD-22 | daily_sim 的触发方式和 task definition | 待定 | — | 和其他事无关，随时 | I2、I4 |

## 4. 故障模式

故障模式指每种出错的情况下，系统会怎样、怎么发现、怎么恢复。"待定"的地方见第 3.2 节。

| 故障 | 影响 | 系统怎么做 | 怎么发现 | 怎么恢复 | 依据 |
|---|---|---|---|---|---|
| Gateway 掉线或没登录（含 2FA 没批准；paper 阶段窗口开始后还没登录好） | 这一轮不能调仓 | task 连不上，报错退出（返回 2），不下单 | 退出码 alarm（AD-36） | 批准 2FA 或等 Gateway 重启；10 分钟窗口内可以手动重跑，过了就跳过这一轮 | NFR-1、NFR-5、AD-24、AD-55 |
| Gateway 的启停 schedule 没触发（paper 阶段） | 窗口内没有 Gateway，或窗口外一直开着 | — | 没启动：退出码 alarm；没停止：dashboard `OXS-Infra` 第 08 节的 CPU 图窗口外还有数据 | 手动改 desired count：`aws ecs update-service --cluster oxs --service ib-gateway --desired-count 1`（或 0） | AD-55 |
| 一个 AZ 故障 | Gateway 断开几分钟 | ECS 在另一个 AZ 的 subnet 重启 Gateway，域名自动指向新 IP；新 task 启动在另一个 subnet | Gateway 掉线 alarm（AD-46） | 自动 | NFR-4、AD-6 |
| rebalance、performance 运行中出错 | 这一轮没完成 | 照样上传文件、写审计、删锁，返回 2 | 退出码 alarm | 同一个调仓时间点重新运行，不会重复下单 | NFR-1 |
| task 被正常停止（ECS 发 SIGTERM） | 这一轮没完成 | 照样上传文件、删锁，返回 143 | 退出码 alarm | 同上 | AD-15 |
| task 被强制杀掉（SIGKILL），锁没删 | 这个策略最多 60 分钟内的运行都直接退出（返回 1），这段时间里的调仓时间点会错过 | 锁 60 分钟后自动过期 | 退出码 alarm | 自动；急的话人工删 `_meta/lock` | AD-15、AD-24 |
| EventBridge 没有触发 | 这一轮没跑 | — | "调仓没有运行审计"alarm（AD-46） | 手动运行 | NFR-1 |
| data_update 失败 | 当天的共享数据没更新 | 每一步幂等 | data_update 没跑完的提醒 | 第二天整体重跑；调仓前 oxs-live 自己合并当天下载的数据 | NFR-3 |
| S3 不通 | task 拿不到锁 | task 不运行；`status`、`halt`、`flatten` 用本机记录照样能用 | 退出码 alarm | 等 S3 恢复 | — |
| 账本误删或损坏 | 可能重复下单，或缺记录 | — | 人工发现 | 先停用这个策略的 schedule，再按 S3 的旧版本恢复（步骤见 PD-21） | NFR-6、NFR-7、AD-12 |
| 部署出错 | 新 task 启动失败或行为不对 | — | 退出码 alarm | 回滚（AD-39） | AD-18 |
| 每月费用超出 | `oxs-live-budget` 到 $10 后两个 schedule group 停用、Gateway 停止，策略不再调仓；`oxs-research-budget`（Amazon Bedrock）到 $3 后只有经济假设当月停止 | Lambda `oxs-cost-stop`、`oxs-research-stop` 自动停用（AD-47、AD-65） | 预测超过 $10、实际超过 $7 的 budget 通知；Bedrock 实际超过 $2 的通知 | 查出花钱的 service，处理后手动恢复 schedule 和 Gateway | NFR-14、AD-22 |
| AWS 账号被盗或被封 | bucket 和数据可能一起没有 | MFA 降低被盗的概率 | — | MVP 没有账号外的备份，风险暂时接受 | NFR-8、AD-20 |

## 5. 视图

本节按视角分为 8 部分。前 5 部分各有一张图；后 3 部分写成文字，没有图。总览图是 I0（见第 1 节）。

| 部分 | 图 | 回答的问题 | 对应的 infra 代码 |
|---|---|---|---|
| 5.1 网络 | I1 | 有哪些网络、subnet 和出口，名字怎么解析，谁能连谁，每段连接是否加密？ | `infra/network_stack.py` |
| 5.2 计算与调度 | I2 | 每个 ECS service、task 用什么规格和 image 运行，谁在什么时间启动它？ | `infra/compute_stack.py` |
| 5.3 身份与密钥 | I3 | 每个 role 能访问什么，密钥存在哪里、怎么交给 container，存下来的数据怎么加密？谁用哪个 IBKR 用户名？ | `infra/identity_stack.py` |
| 5.4 存储 | I4 | S3 bucket 怎么配置，谁从哪条路读写，哪些文件丢了不能重建？ | `infra/storage_stack.py` |
| 5.5 告警与自动停用 | I5 | 哪些情况会通知人，费用到哪条线自动停用，收到通知后怎么处理？ | `infra/ops_stack.py`、`infra/cost_stop.py`、`infra/alert_messages.py` |
| 5.6 运维 | — | 日志看哪里，人平时要做哪些操作？ | `infra/ops_stack.py` |
| 5.7 环境与 stack | — | 每个 CDK stack 建哪些资源，stack 之间谁依赖谁？ | `infra/app.py`、`infra/cdk.json`、`infra/deploy_config.py` |
| 5.8 发布流程 | — | 代码从仓库到正在运行的 task 要经过哪些步骤？ | `Dockerfile`、Makefile 的 `image`、`push-image`、`ib-gateway-image`（AD-30） |

### 5.1 网络

网络指 VPC、subnet、出口、DNS 和 security group：task 发出的每个请求走哪个出口，谁能连进来。

每个 ECS service 和 task 的网络配置相同：subnet = public subnet a、b（ECS 自己挑一个），`assignPublicIp = ENABLED`（AD-8）。

图上 ECS cluster `oxs` 到两个 subnet 的虚线表示 task 可以落的位置，不表示 task 同时在两个 AZ 运行：

- **Scheduled Tasks**：EventBridge Scheduler 每次调用 `RunTask` 启动 1 个独立的 task，task 跑完就退出，不由 ECS service 管理。
- **ECS Service `ib-gateway`**：desired count 最多为 1，任何时候最多只有 1 个 ib-gateway task；task 停了，ECS 会补启一个新的。这是单实例自动恢复，不是两个 AZ 同时运行的多活（AD-3）。paper 阶段 desired count 只在时间窗口内是 1，由 Gateway 的启停 schedule 修改（AD-55）。
- **Placement**：每个 task 每次启动只在一个 subnet 里建一块新 ENI。一个 AZ 故障时，ECS 在另一个 AZ 的 subnet 补启 ib-gateway，断开几分钟（NFR-4）。
- **Private IP**：新 ENI 的 private IP 由 subnet 分配，可能和上一次不同，不能指定。ECS service 每次启动 task 后，通过 Cloud Map 把 `ib-gateway.oxs.local` 的 A record（DNS 里把一个域名对应到一个 IPv4 地址的记录）改成新 IP（Ⓚ，TTL 10 秒），task 按域名连接（AD-6）。

没有 private subnet：task 和 Gateway 都有 public IP，挡住 internet inbound 的是 security group，不是"没有 public IP"。

DNS 查询（Ⓕ Ⓙ）发给 VPC DNS，不经 route table，security group 也管不到。

| security group | 挂在 | inbound | outbound |
|---|---|---|---|
| sg-ib-gateway | ib-gateway | 只允许来源 = sg-oxs-task，TCP 4004（paper）、4003（live） | 全部放行（连 IBKR、ECR、SSM、CloudWatch Logs） |
| sg-oxs-task | oxs-live、oxs-data-update | 无 | 全部放行（连 ib-gateway、ECR、SSM、S3、CloudWatch Logs） |
| sg-oxs-research | oxs-research | 无；sg-ib-gateway 不放行它（AD-63） | 全部放行（连 Bedrock、ECR、S3、CloudWatch Logs） |

| 连接 | encryption in transit | 保护方式 |
|---|---|---|
| Ⓖ task → ib-gateway（TWS API） | 明文 TCP | 只在 VPC 内走；sg-ib-gateway 只放行 sg-oxs-task |
| Ⓔ ib-gateway → IBKR 交易服务器 | TLS | — |
| Ⓗ task → S3 | HTTPS | bucket 只接受 HTTPS |
| 到其他 AWS service | TLS | — |

一次 rebalance 运行按下表的顺序发请求，也就是一次临时 task 从开始到结束的过程。performance、data_update 的路径相同（oxs-research 计划相同，AD-63），只是 TWS API 上的请求和 S3 上读写的文件不同；data_update 不拿策略的 task lock，公有 gold 有自己的写锁。

| 顺序 | 标号 | 步骤 | 从 → 到 | 做什么 |
|---|---|---|---|---|
| 1 | Ⓐ | TK1 | EventBridge Scheduler → ECS control plane → task | 启动 task，分配 public IP + private IP |
| 2 | Ⓑ | — | task → ECR | 拉 image `oxs`（linux/arm64） |
| 3 | Ⓒ | TK2 | task → SSM Parameter Store | 读连接设置 `IBKR_*_ACCOUNT_ID` / `_HOST` / `_PORT` / `_CLIENT_ID` |
| 4 | Ⓗ | TK5 | task → S3 | 建 `_meta/lock`（被占用就退出，返回 1），取回 `strategy/{name}/records/`；config 用 image 里的 |
| 5 | Ⓕ | — | task → VPC DNS | 解析 `ib-gateway.oxs.local` |
| 6 | Ⓖ Ⓔ | RB2 RB3 RB7 RB8 RB14 | task → ib-gateway → IBKR | TWS API 请求和订单，Gateway 转发给 IBKR |
| 7 | Ⓗ | RB3 RB4 | task → S3 | 读写共享数据（bronze、公有 gold） |
| 8 | Ⓗ | TK6 | task → S3 | 成功、失败都保存 `strategy/{name}/`、写运行审计、删 `_meta/lock`；出错返回 2 |
| 9 | — | — | task | task 退出，Fargate 清空磁盘 |
| 整个运行期间 | Ⓘ | — | task → CloudWatch Logs | 标准输出、错误输出 |

ib-gateway 的 task 由 ECS 启动时（发布、AZ 故障，和 rebalance 无关）：Ⓑ 拉 image `ib-gateway`（linux/amd64），Ⓓ TK3 读 IBKR 用户名、密码，Ⓔ TK4 登录 IBKR 并一直保持连接，Ⓚ ECS 把 `ib-gateway.oxs.local` 改成新的 private IP。每天 16:05 的重启在 container 里进行，只重新登录 Ⓔ（AD-45）。

![I1 网络](I1-network.svg)

### 5.2 计算与调度

计算与调度指每个 ECS service、task 的运行配置（规格、架构、image、命令、超时、重试），以及谁在什么时间启动它。

每个 ECS service、task 的运行配置如下；一次临时 task 从开始到结束的请求顺序见第 5.1 节。

| 运行单元 | 启动方式 | 架构 | image（ECR repository） | 命令 | 环境变量 | 规格（vCPU / 内存） | 运行时长、超时 | 失败后 | log group |
|---|---|---|---|---|---|---|---|---|---|
| ECS service `ib-gateway` | live 全天 desired count = 1；paper 阶段 schedule 4 在窗口内改成 1、窗口外 0（同一 IBKR 用户名同时只能有一个会话）；service discovery `ib-gateway.oxs.local` | x86_64（IBKR 只有 x64 安装包） | `ib-gateway`（linux/amd64）：社区 image gnzsnz/ib-gateway（IB Gateway + IBC + Xvfb，AD-44） | image 自带 | IBKR 用户名、密码（第 5.3 节） | 0.5 vCPU / 2 GB（AD-33） | live 一直运行，paper 阶段只在窗口内；每天 16:05（芝加哥时间，CME 每日休市内）由 IBC 在 container 里重启，不停 task（AD-45） | ECS service 保持 desired count 个在运行 | `/ecs/ib-gateway` |
| ECS task `oxs-live` | schedule 1、2；每个请求启动一次，每次独立运行、互不重叠 | ARM64（Graviton） | `oxs`（linux/arm64）；1 个 container、无 sidecar | `rebalance {name} --submit`、`performance {name}` | `OXS_S3_BUCKET`、`IBKR_*` | 0.5 vCPU / 2 GB（AD-49） | 50 分钟后自己停止；task lock 60 分钟后过期，task 被强制停止时这个策略最多 60 分钟不能调仓，做日内调仓前要缩短 | 启动失败由 EventBridge 重试，最多 10 分钟（AD-28）；`rebalance --submit` 只在调仓时间点后 10 分钟内运行（AD-24） | `/ecs/oxs-live` |
| ECS task `oxs-data-update` | schedule 3；每个交易日休市后一次 | ARM64（Graviton） | `oxs`（和 oxs-live 同一个） | `data_update_{provider}` | `IBKR_*`（第 5.3 节）；`data_update_fed` 不用 | 先用 1 vCPU / 4 GB，部署后按用量调整 | 没有时间限制；增量更新 | 整体重跑（每一步幂等）；启动失败由 EventBridge 重试，最多 10 分钟（AD-28） | `/ecs/oxs-data-update` |
| ECS task `oxs-research` | schedule 5；每个交易日一次 | ARM64（Graviton） | `oxs`（和 oxs-live 同一个） | `research_hypothesis` | `OXS_S3_BUCKET` | 0.5 vCPU / 2 GB（AD-63） | 每次约 5 分钟 | 不重试；当天的 token 到上限时标出触顶、正常结束（AD-61） | `/ecs/oxs-research` |
| ECS task `daily_sim` | 未定义（PD-22） | 未定义 | 未定义 | 未定义 | 未定义 | 未定义 | 未定义 | 未定义 | 未定义 |

- **重试和 client ID**：task 启动以后失败不自动重试（AD-28）；同时运行的程序每个策略、每种命令各一个固定的 client ID（AD-34）。
- **rebalance 的时间点**：来自 `config.yaml` 的 `rebalance.times`；每个工作日都触发，不是调仓日就直接结束。
- **时区和日志**：所有 schedule 都用芝加哥时间；log group 都保留 30 天。

![I2 计算与调度](I2-compute-scheduling.svg)

### 5.3 身份与密钥

身份与密钥指 IAM role 的权限、密钥和连接设置的存放与注入方式，以及静态数据的加密。

密钥和连接设置都在 container 启动前由 Fargate 用 task execution role 读取、作为环境变量注入，不用本机的环境变量文件；代码运行时不能读 SSM。机密是 SecureString，不是机密的是 String，都是免费的 standard parameter（AD-9）。

| IAM role | 谁用 | 能做什么 | 不能做什么 |
|---|---|---|---|
| task execution role `oxs-task-execution` | Fargate 启动 container 时用（oxs-live、oxs-data-update、ib-gateway） | (1) 从 ECR 拉 `oxs`、`ib-gateway` image<br>(2) 读 SSM 里的 IBKR 连接设置（Ⓒ）<br>(3) 读 SSM SecureString 里的 IBKR 用户名、密码，只给 ib-gateway（Ⓓ）<br>(4) 往 CloudWatch Logs 写日志 | — |
| task role `oxs` | oxs-live 的代码运行时用 | 读写 S3 的 `providers/`、`gold/`（调仓前增量更新数据）、`strategy/`、`accounts/`，读 `feature/`；能列出桶里的文件名（Ⓗ，AD-10） | 不能写 `feature/`、`research/`；不能读 SSM |
| task role `oxs-data-update` | oxs-data-update 的代码运行时用 | 读写 S3 的 `providers/`、`gold/`、`feature/`、`research/news/`；能列出桶里的文件名（Ⓗ，AD-10） | 不能读写 `strategy/`、`accounts/`；不能读 SSM |
| task role `oxs-research` | oxs-research 的代码运行时用 | (1) 读写 S3 的 `research/`，读 `providers/fed/` 和 `gold/`（只读，PR 11）；能列出桶里的文件名，这样没有的文件读成没有，不是没权限（Ⓗ，AD-63）<br>(2) 调用 Bedrock 的 Amazon Nova Micro（`bedrock:InvokeModel`，只限 `amazon.nova-micro-v1:0` 的 foundation model ARN，Ⓢ，AD-61） | 不能读写 `strategy/`、`accounts/`；不能读 SSM |
| task role `ib-gateway` | ib-gateway | 无（不访问任何 AWS 资源） | — |
| EventBridge Scheduler 的 IAM role `oxs-scheduler` | EventBridge Scheduler | 只有 `ecs:RunTask`、`iam:PassRole`，限定在 oxs-live、oxs-data-update、oxs-research 和它们的 role（AD-26） | — |
| Lambda 的 IAM role `oxs-cost-stop` | Lambda `oxs-cost-stop`（AD-47） | (1) 列出、停用 schedule group `oxs-live-sg`、`oxs-research-sg` 里的 schedule；停用时要把 `oxs-scheduler` 交回给 schedule（`iam:PassRole`）<br>(2) 把 ib-gateway 的 desired count 改成 0（`ecs:UpdateService`）<br>(3) 往 CloudWatch Logs 写自己的日志 | 不能删除任何资源 |
| Lambda 的 IAM role `oxs-research-stop` | Lambda `oxs-research-stop`（AD-65） | (1) 列出、停用 schedule group `oxs-research-sg` 里的 schedule；停用时要把 `oxs-scheduler` 交回给 schedule（`iam:PassRole`）<br>(2) 往 CloudWatch Logs 写自己的日志 | 不能删除任何资源；不能改 `oxs-live-sg` 和 ib-gateway |

| 内容 | 存在哪里 | 是否机密 | 注入给谁 | rotation |
|---|---|---|---|---|
| IBKR 用户名、密码（IBKR 没有 API key）：paper、live 各一套，`/oxs/ibkr/{PAPER,LIVE}_TWS_USERID`、`_TWS_PASSWORD`（AD-56） | SSM Parameter Store SecureString（手动放入，AD-52） | 是 | ib-gateway，只拿 `trading_mode` 那一套 | 手动：IBKR 改密码后 `put-parameter --overwrite`（AD-35） |
| `IBKR_*_ACCOUNT_ID` / `_HOST` / `_PORT` / `_CLIENT_ID`：每个账户一套，paper（DU 开头）、live 账户都在这里；账户是 paper 还是 live 写在 deployment 的 mode（AD-59） | SSM Parameter Store String | 否 | oxs-live、oxs-data-update | — |
| `OXS_S3_BUCKET` | task definition 的环境变量 | 否 | oxs-live、oxs-data-update | — |

| 资源 | encryption at rest |
|---|---|
| S3 bucket | SSE-S3（AD-11） |
| SSM SecureString parameter | AWS managed KMS key `aws/ssm`（不用另给 `kms:Decrypt`） |
| CloudWatch Logs | 默认加密 |

| 谁进 AWS | 用来做什么 | 要求 |
|---|---|---|
| Quant Developer | `cdk deploy`、本机回测读 S3 | 用 IAM 用户，必须开 MFA（AD-19、AD-29）；权限范围：未定义（PD-4） |
| root 账号 | 不用于日常操作 | 开 MFA（AD-19） |

![I3 身份与密钥](I3-identity-secrets.svg)

IBKR 用户名在 IBKR 里管理，不是 AWS 身份。prod 是 Account Owner 的 IBKR 账户，按用途分五个用户名；dev 是 Quant Developer 的 IBKR 账户，有两个用户名。同一用户名同时只能登录一处（AD-3、AD-56）。IB Gateway 用的自动交易用户名、prod paper 用户名，密码存在上表的 SSM SecureString 里。谁用哪个用户名见下图（2026-12-28 从 C1 移来）。

![I3 IBKR 用户名](I3-ibkr-usernames.svg)

### 5.4 存储

存储指 S3 bucket 这个资源本身：怎么配置、谁从哪条路读写、哪些文件丢了不能重建、怎么恢复。bucket 里的路径、格式和保留规则见 D4 的 D3.1。

| 配置 | 值 |
|---|---|
| bucket 名 | `oxs-s3-bucket-1213`，写在 `infra/cdk.json`；部署后不能改，改了会新建一个空 bucket |
| versioning | 开启 |
| 加密 | SSE-S3（AD-11） |
| 公开访问 | 全部禁止；只接受 HTTPS |
| 删除 | 删 stack 时保留 bucket 和数据；stack 开启 termination protection |
| storage class | `research/news/` 写入时直接用 Glacier Instant Retrieval（AD-62）；其他全部 Standard：文件小，S3 默认不把 128 KB 以下的对象转到便宜的类别 |
| lifecycle rules | 没传完的 multipart upload 7 天后清理；`gold/`、`feature/` 被覆盖的旧版本 30 天后删除；`providers/fed/bronze/news/` 15 天后删除，旧版本再过 1 天删（AD-62）；其他 prefix 没有规则（D3.1） |

下表的文件只存在这个 bucket 里，丢了不能重建；`strategy/` 没有 lifecycle rules，旧版本一直保留，可以按版本恢复。bronze、gold、feature 能从供应商、bronze、gold 重建。

| 文件 | 丢了的后果 |
|---|---|
| `strategy/{name}/records/ibkr-orders.json` | 会重复下单 |
| `strategy/{name}/records/ibkr-fills.json` | 缺成交记录 |
| `strategy/{name}/records/ibkr-equity.csv` | 缺每日净值 |
| `strategy/{name}/records/ibkr-positions.csv` | 缺持仓快照 |
| `strategy/{name}/deployments/{id}/records/` 里的 4 个账本 | 和上面 4 行相同（AD-59） |
| `accounts/{account}/_meta/deployment.json` | 账户归属丢失，所有 deployment 都不能交易，要按 registry 重写 |

- **备份**：备份到另一个 Region 或账号，MVP 不做（AD-20），用真实资金前再定。
- **恢复**：恢复步骤（找回哪个版本、谁来做、做完怎么核对）未定义（PD-21）。

![I4 存储](I4-storage.svg)

### 5.5 告警与自动停用

告警与自动停用指哪些情况会通知 Quant Developer、费用到哪条线时自动停用，以及收到通知后人怎么处理。这部分在 `oxs-ops` stack（`infra/ops_stack.py`）。所有通知都发到 SNS topic `oxs-alerts`，再发邮件给 Quant Developer，手机推送用邮件 App 的通知（AD-21、AD-37）；现在的状态和最近的历史看 dashboard `OXS-Infra`、`OXS-Strategy`（AD-60），见下面的「dashboard」。邮件写成几行能直接看懂的文字（AD-48），见下面的「通知邮件」。出错时系统怎么做见第 4 节。

| 告警 | 状态 | 怎么判断 | 什么时候通知 |
|---|---|---|---|
| task 失败 | 已决定（AD-36） | EventBridge rule 收到 ECS task 停止事件：`oxs-live`、`oxs-data-update` 退出码不是 0，或 task 没启动起来 | 马上 |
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

![I5 告警与自动停用](I5-alerts.svg)

通知邮件（AD-48）：

| 来源 | 邮件里有什么 | 文字在哪 |
|---|---|---|
| EventBridge rule（task 失败、Gateway 掉线） | 第一行是 task 名和退出码，接着是停止原因、时间、退出码的含义、先查什么、看日志的命令和 log group 的链接、task ARN | `infra/alert_messages.py` 的 `task_stopped`、`TASKS` |
| CloudWatch alarm（data_update 没跑完、调仓没有运行审计） | alarm 名字和 description：先查什么、看日志的命令、第 4 节对应的故障 | `ALARM_DESCRIPTIONS` |
| CloudWatch alarm（deployment 回撤） | deployment、阈值、先看哪份报告和 dashboard `OXS-Strategy`、怎么切换 | `drawdown_alarm` |
| AWS Budgets（`oxs-live-budget` 的预测 $10、实际 $7，`oxs-research-budget` 的 $2） | AWS 的固定格式：到了哪条线、当月花费 | 改不了 |
| Lambda `oxs-cost-stop`（$10） | 停用了哪些 schedule、Gateway 已停、怎么恢复 | `COST_STOPPED` |
| Lambda `oxs-research-stop`（Amazon Bedrock 的 $3） | 停用了哪些 schedule、交易不受影响、当月不要恢复 | `RESEARCH_STOPPED` |

SNS 邮件的标题固定是 "AWS Notification Message"，所以第一行写摘要。task 停止的邮件最后一行是 dashboard `OXS-Infra` 的链接。测试阶段改文字的步骤：

1. 改 `infra/alert_messages.py`，运行 `make alert-preview` 看效果；有真实事件时存成 JSON，用 `make alert-preview EVENT=event.json` 看。
2. 在 `infra/` 下运行 `npx aws-cdk deploy oxs-ops -c env=prod`，只更新告警，不动其他 stack。
3. 用一次真的失败测试整条链路：`aws ecs run-task` 启动 `oxs-data-update`，用 command override 让它直接 `exit 2`，几分钟内应该收到邮件。换行和事件里缺的字段（例如 task 没启动起来时没有退出码）在邮件里长什么样，以这一步为准。

dashboard（AD-60）：

两个 dashboard 在 console 的 CloudWatch → Dashboards 里，每个 section 是一行标题加它的 widget。最上面的四个输入框是账户、策略、deployment、task 的筛选，填正则表达式，默认 `.*` 是全部；它们替换 Logs Insights 查询里的 `__oxs_account__` 这类占位符，metric 图不受影响（筛选在 console 里的效果部署后要确认）。日志里没有的值显示为空，表格的列名或 N/A 文字说明原因，不当成 0。

`OXS-Infra` 默认显示最近 7 天：

| section | 内容 | 数据 |
|---|---|---|
| 01. Overview | alarm 状态、在运行的 deployment、每种 task 的运行结果 | alarm；`oxs_event`、`oxs_run` |
| 02. Cost Control | Actual、Estimated、Allocated、Shared 四种成本：每个 AWS service 的账单、每个 task 和 deployment 的估算、每个 component 的估算、ib-gateway 运行分钟数的估算 | AWS/Billing；`oxs_run`、`oxs_step`；ECS service metric |
| 03. Runtime & Scheduling | 基础设施等待（拉 image、注入密钥）和 task 运行时间、程序耗时、锁被占用的次数、EventBridge Scheduler 的调用和出错 | ECS 停止事件；`oxs_run`；AWS/Scheduler |
| 04. Research | `oxs-research` 每一步的耗时、每次运行、当天的 LLM 费用和是否到上限；本机的研究是 N/A | `/ecs/oxs-research`；metric `LlmCost`、`LlmCapped` |
| 05. Strategy | RB4、RB5 每一步的耗时 | `oxs_step` |
| 06. ETL | RB3、MD1–MD7 每一步的耗时、每次 data update 的结果、ETL 错误日志 | `oxs_step`、`oxs_run` |
| 07. Simulation | BT1–BT2、DS1–DS2 每一步的耗时 | `oxs_step` |
| 08. Live & IBKR Gateway | ib-gateway CPU、内存，RB1、RB2 的耗时，每个 deployment 用的账户，Gateway 登录、断线日志；API 延迟 N/A | ECS service metric；`oxs_step`、`oxs_event` |
| 09. Pre-trade Risk | RB7–RB9 的耗时、被挡住的调仓和原因 | `oxs_step`、`oxs_event` |
| 10. Execution | RB10–RB15 的耗时、发出和被拒的订单 | `oxs_step`、`oxs_event` |
| 11. Post-trade Risk | PF1–PF9、RB6 的耗时、切换结算 | `oxs_step`、`oxs_event` |
| 12. Storage, Network & Security | S3 数据量和文件数、权限和认证错误；网络流量 N/A | AWS/S3；日志 |
| 13. Alerts & Incidents | 每小时的成功次数、失败的 task 停止事件、所有 log group 的错误日志 | metric filter；`/aws/events/oxs-task-stopped`；日志 |

`OXS-Strategy` 默认显示最近 90 天：

| section | 内容 | 数据 |
|---|---|---|
| 01. Overview | 回撤 alarm、每个 deployment 的累计收益、回撤、每日 PnL（红线是回撤阈值）、最近一次 performance 的净值、收益、Sharpe、deployment 时间线 | 策略 metric；`oxs_event` |
| 02. Research | N/A：IC、因子表现在本机的研究报告里 | — |
| 03. Strategy | 每轮的目标权重个数、总敞口、配置版本 | `oxs_event`（rebalance） |
| 04. ETL & Data Quality | 最近一次成功的 data update；完整性、覆盖率 N/A | `oxs_run` |
| 05. Simulation | tracking error、实盘减仿真的差额和剩余项；回测 N/A | `oxs_event`（performance） |
| 06. Live Portfolio | 总敞口、保证金变化、净值；持仓明细 N/A（在 records/） | `oxs_event` |
| 07. Pre-trade Risk | 回撤、降仓比例、保证金、上一轮未成交比例、被挡住的原因 | `oxs_event`（rebalance） |
| 08. Execution | 订单数、发出、被拒、换手率、估算成本、滑点、没成交 | `oxs_event` |
| 09. Post-trade Risk & Attribution | 收益、回撤、波动、Sharpe、归因 | `oxs_event`（performance） |
| 10. IBKR Reconciliation | OXS 盈亏、IBKR 净值变化和差额，没有 IBKR 净值的交易日数 | `oxs_event`（reconciliation） |
| 11. Rebalance & Deployment History | 调仓历史、切换结算、每个 deployment 的运行结果 | `oxs_event`、`oxs_run` |

上线前、实盘不足 1 个交易日时策略 metric 没有点。deployment 上线、切换后要 deploy `oxs-ops`，回撤 alarm 和 `OXS-Strategy` 的图才会加上或去掉。dashboard 只用来看；alarm、通知都不依赖它。

两个 dashboard 的样例 PDF 在 `docs/report_example/2_cloudwatch_dashboard/`：`make dashboard-examples` 读 prod 上部署的 dashboard，逐个运行 widget 的查询、读 metric，没有数据的 widget 用示例数字并在页面上标出。`infra/dashboards.py` 加减表格的列或 metric 时，要同时改 `docs/render/dashboard_example/build.py` 的示例值，`tests/unit_test/infra/test_dashboard_example.py` 会报出缺的或多的；deploy `oxs-ops` 后重新生成样例。`stats` 的别名不能和查询读的字段同名（例如 `latest(status) as status`），否则 Logs Insights 拒绝这条查询，或者丢掉用到这个字段的列。

收到通知后，Quant Developer 按下面的步骤处理：

- **task 失败、Gateway 掉线、data_update 没跑完、调仓没有运行审计**：按第 4 节对应故障的“怎么恢复”处理。
- **预测超过 $10**：在 Cost Explorer 按 service 看当月用量，确认是不是预期内的。
- **实际超过 $7**：在 Cost Explorer 找出花钱最多的 service 和资源；不是预期内的，手动停掉它。
- **实际到 $10，已自动停用**：
  1. 确认 schedule group `oxs-live-sg`、`oxs-research-sg` 里的 schedule 都是 DISABLED，`ib-gateway` 的 desired count 是 0。没收到 Lambda 的邮件（例如 Lambda 出错），或者 Budgets 的通知到了但还没停用时，手动停用。
  2. 停掉 Gateway 不会撤单、平仓，IBKR 上的挂单和持仓不变；要撤单、平仓时，Trader 在 TWS 里做。
  3. 在 Cost Explorer 找出原因并处理。
  4. 要恢复时，全天运行的 Gateway（live）手动把 `ib-gateway` 的 desired count 改回 1；paper 阶段不用改，下一个窗口的启动 schedule 会改。再 deploy `oxs-compute`，schedule 按 `cdk.json` 重新启用（AD-50）。同一个月里 $10 这一档不会再触发，这个月剩下的时间不再自动停用。
- **Amazon Bedrock 实际超过 $2**：在 `/ecs/oxs-research` 的日志里看每次调用的 token 数，确认是不是预期内的。
- **Amazon Bedrock 实际到 $3，已自动停用 `oxs-research-sg`**：
  1. 确认 `oxs-research-sg` 里的 schedule 都是 DISABLED；`oxs-live-sg` 和 Gateway 不受影响。
  2. 在 Cost Explorer 看 Bedrock 的用量，在 `/ecs/oxs-research` 的日志里找出 token 用得多的那几天，再改每天的 token 上限。
  3. 当月不恢复：$3 这一档当月不会再触发，恢复后这个月剩下的时间不再自动停用。下个月 1 日后 deploy `oxs-compute`，schedule 按 `cdk.json` 重新启用。

### 5.6 运维

运维指日志看哪里、退出码是什么意思，以及人平时要做的操作。告警和通知见第 5.5 节。

| 项目 | 状态 | 内容 |
|---|---|---|
| 日志 | 已决定 | 标准输出、错误输出写到 CloudWatch Logs，每个 ECS service、task 一个 log group（`/ecs/…`），保留 30 天；task 停止事件在 `/aws/events/oxs-task-stopped`，也保留 30 天（AD-40）；要长期留的运行记录、运行审计在 S3 |
| 状态 | 已决定 | dashboard `OXS-Infra` 按 component 看运行、耗时、成本和异常，`OXS-Strategy` 看每个 deployment 的收益、风控、执行和对账（AD-60）；见第 5.5 节 |
| 策略 metric | 已决定 | S3 上运行的 `oxs-live` 每个 metric 打印一行 `{"oxs_metric": …}` 的 JSON 日志，metric filter 按它生成 metric（AD-54） |
| 退出码 | 已决定 | `oxs-live`、`oxs-data-update` 返回 0 / 1 / 2（含义见第 4 节）；performance 在上线前、实盘收益不足 2 天时只打印原因，返回 0 |
| 成功日志 | 已决定 | S3 上运行的 task 最后一行是 `task finished: {命令} exit_code={退出码}`，alarm 按它计数（AD-46） |
| 每个环节的耗时 | 已决定 | S3 上运行的 task 把每个环节的耗时写进运行审计的 `steps`，并在日志里打印一行 `step timings: …`（`oxs.runtime.timing`）；每个环节另打印一行 `oxs_step`、整个任务一行 `oxs_run` 的 JSON，给 `OXS-Infra` 算耗时和估算成本（AD-60） |
| 运行时间图 | 已决定 | `make strategy-diagrams` 从 EventBridge Scheduler、ECS task definition 和 S3 上的运行审计画出每个已部署策略每天几点触发、每个环节多长时间，放在 [docs/architecture/Infra_architecture/Strategy_runtime/](Strategy_runtime/README.md)；调仓间隔最短 5 分钟（AD-57） |

人工操作（已决定）：

- **策略上线**：Quant Developer 把这个策略 `config.yaml` 的 `paper.enabled` 改成 true，用 `python -m oxs.live deployment create ID 策略 账户 --mode paper`（mode 等于这个环境的 `trading_mode`）和 `deployment activate ID` 登记一个 deployment（AD-59），确认 `cdk.json` 里这个环境的 `schedules_enabled` 是 true、`client_id_base` 有这个账户，提交后 deploy `oxs-compute`（AD-50），再 deploy `oxs-ops` 建回撤 alarm 和 dashboard 的图（AD-60）。
- **策略下线**：Quant Developer 把 `paper.enabled` 改成 false 后 deploy `oxs-compute` 和 `oxs-ops`，再停掉正在运行的 `oxs-live` task；Trader 在 TWS 撤单、平仓。急的时候先在 console 里停用 schedule，下一次 deploy 前把 `config.yaml` 改好。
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

### 5.7 环境与 stack

环境与 stack 指每个环境由哪些 CDK stack 组成、每个 stack 建哪些资源、stack 之间谁依赖谁。环境和账号见第 2.1 节；现在不用 AWS Organizations，开 dev 账号时再建（AD-42）。

Quant Developer 在本机 `infra/` 下运行 `npx aws-cdk deploy <stack> -c env=prod`，每个 stack 部署成一个 CloudFormation stack，Region 是 eu-west-2（AD-41）。部署用 IAM 用户 `oxs-deployer`，本机先运行 `aws login --region eu-west-2` 登录；`~/.aws/config` 里没写 region，`aws` 命令都要带 `--region eu-west-2`。每个环境的桶名、stack 名前缀、定时开关、client ID 基数、data_update 用的账户和 Gateway image 版本写在 `infra/cdk.json` 的 `environments`；账号 ID 和告警邮箱不进 git，写在本机 `.env` 的 `OXS_{ENV}_AWS_ACCOUNT`、`OXS_{ENV}_ALERT_EMAIL`（AD-42）；`-c ib_gateway_count=0`、`-c schedules_enabled=false` 只对这一次 deploy 生效。`cdk.json` 的 context 还显式写了 `"@aws-cdk/core:defaultCrossStackReferences": "strong"`，stack 之间的引用方式不随 CDK 的默认改变。

| stack | 状态 | 建哪些资源 | 依赖 |
|---|---|---|---|
| `oxs-storage` | 已部署（`infra/storage_stack.py`） | S3 bucket `oxs-s3-bucket-1213`；termination protection 开启，删 stack 时不删 bucket | — |
| `oxs-network` | 已部署（`infra/network_stack.py`） | VPC、2 个 public subnet、Internet Gateway、S3 gateway endpoint、route table、security group、private DNS namespace `oxs.local` | — |
| `oxs-identity` | 已部署（`infra/identity_stack.py`） | IAM task execution role、task role（`oxs`、`oxs-data-update`、`oxs-research`、`ib-gateway`）、SSM 连接设置（`ACCOUNT_ID` 和登录参数除外，AD-52） | — |
| `oxs-compute` | 已部署（`infra/compute_stack.py`） | ECS cluster、task definition `oxs-live`、`oxs-data-update`、`oxs-research`、`ib-gateway`、ECS service `ib-gateway`、ECR repository、log group、schedule group `oxs-live-sg` 和 schedule（从 `strategy/*/config.yaml` 生成）、schedule group `oxs-research-sg` 和 schedule `oxs-research`（AD-63、AD-65）、role `oxs-scheduler` | `oxs-network`、`oxs-identity` |
| `oxs-ops` | 已部署（`infra/ops_stack.py`） | EventBridge rule、task 停止事件的 log group、alarm 和 metric filter（含每个上线策略的回撤 alarm）、dashboard `OXS-Infra`、`OXS-Strategy`、SNS topic `oxs-alerts`、`oxs-cost-stop`、`oxs-research-stop`，budget `oxs-live-budget`、`oxs-research-budget`，Lambda `oxs-cost-stop`、`oxs-research-stop` 和它们的 role | `oxs-compute`（metric filter 挂在它建的 log group 上）；读 `strategy/deployments.yaml` 和 `strategy/*/config.yaml` |

第一次部署按下面的顺序做（AD-53）：

1. 按 `.env.example` 在 `.env` 填 `OXS_PROD_AWS_ACCOUNT`，`OXS_PROD_ALERT_EMAIL` 先留空（AD-42）；再运行 `npx aws-cdk deploy oxs-network oxs-identity -c env=prod`。
2. 手动放入 IBKR 的用户名、密码和每个账户的账户号（AD-52）：`aws ssm put-parameter --name /oxs/ibkr/PAPER_TWS_USERID --type SecureString --value …`，`PAPER_TWS_PASSWORD` 同样（有 live 账户时再放 `LIVE_TWS_USERID`、`LIVE_TWS_PASSWORD`，AD-56）；`aws ssm put-parameter --name /oxs/ibkr/IBKR_STRATEGY_EXAMPLE_ACCOUNT_ID --type String --value DU…`。
3. `npx aws-cdk deploy oxs-compute -c env=prod -c ib_gateway_count=0`：建出 ECR repository 和 log group，Gateway 先不启动。
4. 在 `.env` 填 `OXS_PROD_ALERT_EMAIL`，`npx aws-cdk deploy oxs-ops -c env=prod`，在邮件里确认 SNS 订阅：Gateway 启动前先有告警和 $3 的自动停用；`oxs-ops` 的 metric filter 挂在第 3 步建出的 log group 上，所以排在第 3 步之后。
5. 在仓库根目录运行 `make ib-gateway-image`，把输出的 digest 写进 `cdk.json` 的 `ib_gateway_digest` 并提交，再运行 `make push-image`：oxs image 的 tag 是当前提交（AD-31），提交在推送之后会找不到 image。
6. `npx aws-cdk deploy oxs-compute -c env=prod -c ib_gateway_count=1`：Gateway 启动并登录；查 `/ecs/ib-gateway` 的日志确认登录成功。paper 阶段 `cdk.json` 的 `ib_gateway_count` 是 0，`-c ib_gateway_count=1` 只为这次测试启动 Gateway，下一个窗口结束时会停（AD-55）；测完可以 `aws ecs update-service --cluster oxs --service ib-gateway --desired-count 0` 手动停。
7. 用 `aws ecs run-task` 手动跑一次 `oxs-live` 的 dry run，确认能连上 Gateway、能读写 S3；再把 `schedules_enabled` 改成 true 并 deploy `oxs-compute`。

### 5.8 发布流程

发布流程指代码从 Git 仓库到正在运行的 task 要经过的步骤，以及出错时怎么回滚。

1. **测试**：make 里哪些检查要先通过：未定义（PD-20）。
2. **构建**：在 Quant Developer 本机构建、准备两个 image（AD-30）。
   - `oxs`：仓库根目录的 `Dockerfile`，`make image` 构建 linux/arm64（Graviton）；image 里设 `OXS_GIT_SHA` = 当前提交，工作区有没提交的改动时拒绝构建。只装 task 用到的依赖，不加 provenance、SBOM 记录，ECR 只保留最近 3 个（AD-58）。image 里只有 `src/`、`strategy/` 和 `docs/architecture/Data_architecture/D3_physical/schemas/`：`oxs.agent_hypothesis` 用这些 D3 schema 校验模型的回答和写出的文件。task 运行时只写 `data/`、`strategy/`、`accounts/`，这三个文件夹归非 root 用户 `oxs`，其他地方不可写；代码新增写本地的文件夹时要同时改 `Dockerfile`，`tests/unit_test/runtime/test_task.py` 会检查。
   - `ib-gateway`：linux/amd64（IBKR 只有 x64 安装包）；社区 image `gnzsnz/ib-gateway` 的 stable 系列（AD-44），版本写在 `cdk.json` 的 `ib_gateway_version`，`make ib-gateway-image` 原样复制到我们的 ECR，打印 digest 写进 `ib_gateway_digest`，task definition 按 digest 引用（AD-43）。
   - image tag 用 git sha 或 IB Gateway 版本号，不用 `latest`；ECR 的 tag 不能覆盖（AD-31）。
3. **推送**：`make push-image` 把 `oxs` 推到 ECR，经 internet，HTTPS。
4. **部署**：本机在 `infra/` 下先运行 `npx aws-cdk diff -c env=prod`，看哪些 stack 有变化，再用 `npx aws-cdk deploy <有变化的 stack> -c env=prod` 一次部署所有有变化的 stack，只在周末或收盘后发布。只改了 `src/`、`strategy/` 时一般只有 `oxs-compute` 有变化；改了 `infra/` 时其他 stack 也可能有变化，例如 dashboard、alarm 在 `oxs-ops`。`oxs-ops` 依赖 `oxs-compute`，一条命令部署时 CDK 先部署 `oxs-compute`；只部署 `oxs-ops` 时 CDK 也会带上 `oxs-compute`，不想动 `oxs-compute` 就加 `--exclusively`。task definition 的 image tag 是当前提交（`-c image_tag=…` 可以指定），ECS 生成新的 task definition 版本；当前提交没有推送 image 时（例如只改了 `infra/`、`docs/`），要用 `-c image_tag=<正在运行的 git sha>`，否则 task 拉不到 image。
5. **换新版本**：
   - `oxs-live`、`oxs-data-update`：schedule 和 task definition 在同一个 stack，同一次 deploy 把 schedule 改成新版本号（AD-25、AD-32）。
   - `ib-gateway`：先停旧的再起新的（`minimumHealthyPercent = 0`），因为同一 IBKR 用户名只能有一个会话；只在收盘后发布，短暂断开可以接受（AD-38）。
   - 名字固定的资源要重建（例如 budget 改通知线）：CloudFormation 先建新的、再删旧的，同名会失败、回滚；`cdk diff` 里名字固定的资源出现 "may be replaced" 时，先用 `aws budgets describe-budget` 之类的命令存下旧配置，删掉旧资源，马上 deploy，不改名字绕过去（2026-12-27）。
   - schedule 换 schedule group（AD-64）：在非交易时间分两次 deploy `oxs-compute`，两次都带正在运行的 `image_tag`。第一次本机临时让 `_schedules` 建好 group 和 role 就返回（不提交），删掉旧 group 和里面的 schedule；第二次用提交的代码在新 group 里建回来，两次之间没有 schedule。原地改会到新 group 里找、找不到；新建再删旧会因为同名、建不出来。之后再 deploy `oxs-ops`，最后核对 ENABLED 的 schedule 和换 group 前一条不差。
6. **回滚**：用上一个提交 deploy：`npx aws-cdk deploy oxs-compute -c env=prod -c image_tag=<上一个 git sha>`，schedule 指向用旧 image 的版本（AD-39）。

待办：

- [ ] PD-20：发布前要通过哪些检查

## 6. 费用

费用指每月要付的钱，按 eu-west-2（London）的单价估算；单价来自 AWS Pricing API，2026-12-23 查询。一个月按 730 小时、22 个交易日算；按次运行的时长是估计值，部署 `oxs-compute` 后按 CloudWatch Logs 里的实际时长修正。

| 项目 | 类别 | 每月 |
|---|---|---|
| ib-gateway 的 Fargate（x86_64，0.5 vCPU / 2 GB，AD-33）：paper 阶段每个工作日 08:15–17:35，每月约 205.3 小时（AD-55） | 时间窗口 | $6.88（全天运行 $24.46） |
| ib-gateway 的 public IPv4：同上 | 时间窗口 | $1.03（全天运行 $3.65） |
| `oxs-live`（ARM64，0.5 vCPU / 2 GB，含 public IPv4）：strategy_example 每天 14 次调仓和 1 次 performance，每月约 17.2 小时 | 按次运行 | strategy_example 约 $0.55 |
| `oxs-data-update`（ARM64，1 vCPU / 4 GB，含 public IPv4）：IBKR 每月约 5.5 小时，Fed 新闻每次约 1 分钟 | 按次运行 | IBKR 约 $0.32，Fed 新闻约 $0.02 |
| Cloud Map private DNS namespace `oxs.local`（Route 53 private hosted zone $0.50，注册的 Gateway $0.10） | 固定月费 | $0.60 |
| `oxs-research`（ARM64，0.5 vCPU / 2 GB，含 public IPv4，AD-63）：每个交易日一次，每次约 5 分钟 | 按次运行 | 约 $0.06 |
| Amazon Bedrock 的 Amazon Nova Micro（输入 $0.049、输出 $0.196 / 百万 token，AD-61）：摘要由代码分批写、假设由 agent 提出（PR 11），2026-12-27 在本机对 35 篇新闻试跑一次 $0.004；每月约 594 万输入、33 万输出 | 按 token | 约 $0.36，不算进合计（最多 $3，NFR-21） |
| S3（$0.024 / GB·月；现在是空的，假设 5 GB） | 按存储量 | 约 $0.12 |
| ECR（$0.10 / GB·月；`oxs` 最多 3 个 image，每个约 0.22 GB，`ib-gateway` 约 0.57 GB，共约 1.3 GB，AD-58） | 按存储量 | 约 $0.13 |
| CloudWatch：metric 2 + 每个上线的 deployment 4 个、alarm 2 + 每个 deployment 1 个、dashboard 2 个（AD-60）、Logs 5 GB 以内、Logs Insights 查询（打开 dashboard 时按扫描量，每月不到 $0.01） | 免费额度内 | $0；第 3 个 deployment 起 metric 每个 deployment +$1.20 |
| Lambda、SNS 邮件、EventBridge rule 和 Scheduler、Budgets、SSM standard parameter（含 SecureString，AD-9）、KMS managed key `aws/ssm`、IAM、VPC、Internet Gateway、S3 gateway endpoint、security group、CloudFormation、每月 100 GB 以内的流出流量 | 免费额度内 | $0 |
| **合计**（schedule 已启用，strategy_example、1 个数据供应商，paper 阶段） | — | **约 $9.8**（全天运行约 $30.0） |

![I6 费用](I6-costs.svg)

最大的一项是 ib-gateway。paper 阶段它只在时间窗口内运行，Fargate 和 public IPv4 一共约 $7.9，占 82%；上真钱改回全天运行后约 $28.1，占 94%。窗口的长短由策略的调仓时间决定：strategy_example 从 08:30 到 15:00 每 30 分钟调仓，窗口有 9 小时 20 分钟。成本超标时，先看 Gateway 的运行时间和规格。

schedule 没启用时 Gateway 不运行，每月只有固定月费约 $0.6。启用以后（现在的状态），paper 阶段合计约 $9.8，略低于测试阶段 $10 的停用线（NFR-14）；调仓次数多、Gateway 运行时间比估算长的月份会在月底前到线、自动停用（第 5.5 节），AWS 预测当月超过 $10 时先发邮件；全天运行时合计约 $30.0，每月 10 号前后就会停用。budget 按不扣 credit 的用量算（AD-66），所以账户有 credit 时这些线照样起作用。停用后每月还剩约 $0.9 的固定月费和存储。

## 7. 写法约定

- **编号**：图上的步骤编号（例如 TK2、RB3）和 [step-mapping.csv](../System_architecture/render/step-mapping.csv)、任务流程图（C2_Container/ 的各任务文件夹）和 I0 部署总览是同一套编号、同一个含义；拉 image、写日志、DNS 查询是 ECS 和 VPC 自己做的事，C4 不画，所以没有编号。用到步骤编号的图，图例里列出这些编号的含义，行在 [common/steps.iuml](common/steps.iuml) 里定义，名字抄 [registry.md](../Data_architecture/registry.md) R4。
- **连线标号**：线上的圈字母（Ⓐ–Ⓜ）是连接的标号，每个标号是一种连接（从谁到谁、走哪个出口、用什么协议），在 [common/links.iuml](common/links.iuml) 里定义一次，本文件夹的图共用。每张图的图例只列这张图用到的行；一条线上写几个标号，就有几种连接走这条线。用圈字母不用圈数字，是为了不和 C4 的步骤编号混用。
- **未定义**：橙色点线框表示第 3.2 节里"建议"或"待定"的事。决定之后，把它移到第 3.1 节，并在图上改成实线框。
- **文字颜色**：图上 AWS service（ECS、S3、IAM）不上色，紫底白字是 AWS 资源类型和概念（task、security group、public IP），深灰底白字是 ECS task、ECS service 的名字（`oxs-live`、`ib-gateway`），红底白字是我们的命令和任务（`rebalance`、`performance`），绿底白字是我们给 AWS 资源起的名字（`sg-oxs-task`、`oxs-s3-bucket-1213`）；上色的四类都带底色，在白底和蓝色的 container 框里都看得清。颜色由 `$aws`、`$awst`、`$ecs`、`$cmd`、`$res` 五个函数给出，定义在 [render/text-colors.iuml](../System_architecture/render/text-colors.iuml)，C4、D4 的图用同一套。
- **换行**：方框里的文字不自动换行（`common/style.iuml` 关掉了 awslib14 的自动换行），每行在意思完整的地方手动写 `\n`，一行不超过约 28 个汉字。
- **标号都有解释**：图上出现的每个连线标号、步骤编号，都要在这张图上方的图例表里找得到。
- **资源清单**：我们创建的 AWS 资源只列在第 1 节的表里，图上不重复列；I6 按费用列出收费的资源，是唯一的例外。
- **表格**：图例里只放连线标号表和步骤编号表；其他表格放在本 README，方便搜索和看 diff。
- **决策的依据**：新增一个决策时，在第 3 节写明它满足哪一条 NFR；和 NFR 冲突时标"冲突"，不直接改设计。

## 8. 修改和重新生成

改了 `infra/` 的代码，或者改了环境、subnet、出口、security group、role、密钥、存储配置、alarm、发布流程时：

1. 先改第 3 节的决策。
2. 按第 5 节的表改对应的 `.puml`；运维、环境与 stack、发布流程没有图，改第 5.6–5.8 节的文字和待办。
3. 在仓库根目录运行 `make infra-diagrams`。

`common/style.iuml` 是所有图共用的颜色和 AWS 图标；`common/links.iuml` 是共用的连线标号，新增一种连接时先在这里加一行，再在用到它的图的图例里加上；新建或改名一种 AWS 资源时先改第 1 节的表，再把新名字加进 C4 的 [render/text-colors.py](../System_architecture/render/text-colors.py) 的术语表（C4 的图按这张表上色）。`common/steps.iuml` 是图上用到的 步骤编号，R4 改了步骤名字或编号时同步改这里。container 之间的数据流也变了时，同步改 C4 的 workspace.dsl。
