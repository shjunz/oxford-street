# Infra Architecture 基础设施架构

本文件讲 Oxford Street 的程序在 AWS 上**怎么运行**。程序怎么分见 C4（[workspace.dsl](../System_architecture/render/workspace.dsl)）；数据怎么流、bucket 里的路径和保留规则见 D4（[D3.1](../Data_architecture/D3_physical/D3-1-storage-layout.svg)）。

`oxs-storage`、`oxs-network`、`oxs-identity`、`oxs-compute`、`oxs-ops` 五个 stack 都已部署，CDK 代码在 `infra/`；`strategy_example` 的 paper schedule 已启用；部署步骤见 [I2 计算](I2_Compute/README.md) 的环境与 stack、发布流程，还没做的事见 [llx 的 next_update](../../8_Project_Management/code_next_update/llx/next_update.md)。

基础设施文档分三级，和 C4 的 System_architecture 一样从总览往下看：

- **第 1 级**：本文件和 AWS 总览图 I0，只讲跨 domain 的事：7 个 domain、非功能需求、关键决策、故障模式。
- **第 2 级**：每个 domain 一个文件夹（`I1_Network/`–`I7_Cost/`），README 里有这个 domain 的图、文字和资源表。
- **第 3 级**：domain 里的细节图（例如 I1-1 subnet 和路由），以及从 `cdk synth` 生成的资源表：每个资源一行，写名字、AWS service、主要设置和定义它的 CDK 文件。

本文件分为 6 节，第一次读按顺序读前 4 节：

1. 总览：一段话、7 个 domain 和一张图
2. 约束和非功能需求：设计要满足什么
3. 关键决策：已经决定了什么、为什么，还有什么没决定
4. 故障模式：出了问题系统会怎样
5. 写法约定
6. 修改和重新生成

## 1. 总览

每个交易日，EventBridge Scheduler 按策略的调仓时间、收盘后、休市后各启动一次临时的 ECS Fargate task。task 跑几分钟：从 S3 取回上次的记录，经 ib-gateway 服务连 IBKR 读账户、下单，再把记录存回 S3，然后停止。ib-gateway 一直登录 IBKR，是唯一长时间运行的部分；paper 阶段它只在这些 task 前后的时间窗口内运行（AD-55）。所有数据和运行记录都在一个 S3 bucket 里；回测和部署在 Developer 本机做。

基础设施按 domain 分成 7 个文件夹，每个 domain 管一组 AWS service。我们创建的资源只列在各 domain README 的资源表里，表由 `cdk synth` 生成，名字以它为准。CDK 自己用的资源不在表里：stack `CDKToolkit` 和它建的 5 个 IAM role、1 个 S3 bucket、1 个 ECR repository、1 个 SSM 参数，由 `cdk bootstrap` 创建。

| domain | 管什么 | 主要 AWS service | CDK 代码 | 图 |
| --- | --- | --- | --- | --- |
| [I1 网络](I1_Network/README.md) | VPC、subnet、route table、security group、S3 endpoint、DNS | VPC、Route 53、Cloud Map | `network_stack.py` | I1、I1-1、I1-2、I1-3 |
| [I2 计算](I2_Compute/README.md) | ECS cluster、task、service、schedule，每个 task 跑哪个 image 和命令；环境、stack、发布流程 | ECS、Fargate、ECR、EventBridge Scheduler | `compute_stack.py`、`app.py`、`cdk.json` | I2 |
| [I3 存储](I3_Storage/README.md) | bucket 的配置、lifecycle rules、versioning | S3 | `storage_stack.py` | I3 |
| [I4 身份](I4_Identity/README.md) | task role、task execution role、人的登录、IBKR 用户名 | IAM | `identity_stack.py` | I4、I4-1、I4-2 |
| [I5 安全](I5_Security/README.md) | 密钥、连接设置、静态加密 | SSM Parameter Store、KMS | `security.py` | I5 |
| [I6 监控](I6_Monitoring/README.md) | 日志、metric、dashboard、alarm、通知、自动停用；运维 | CloudWatch、EventBridge、SNS、Lambda | `monitoring.py`、`dashboards.py`、`alert_messages.py`、`cost_stop.py` | I6 |
| [I7 费用](I7_Cost/README.md) | 费用线、每个 service 的费用估算 | AWS Budgets、Cost Explorer | `cost.py` | I7 |

总览图 I0 只画 AWS 账号和 Region、7 个 domain 和外部系统（IBKR、Amazon Bedrock、Federal Reserve Board、Developer 本机），不画代码；每个 task 怎么启动、开始和结束时读写哪些文件见 I2，哪个代码包跑在哪个任务里见 C2。

![I0 AWS 总览](I0-aws-overview.svg)

## 2. 约束和非功能需求

非功能需求指设计要满足的目标，2026-12-22 定下。第 3 节的每个决策都要能追溯到这里的某一条；设计和某一条冲突时，在第 3 节标"冲突"。

### 2.1 环境

| 环境 | IBKR 账户 | 在哪运行 | AWS 账号 | 选法 |
|---|---|---|---|---|
| prod | Account Owner 的账户（先 paper，再真实资金） | AWS | prod 账号（ID 在 `.env` 的 `OXS_PROD_AWS_ACCOUNT`，AD-42） | `cdk -c env=prod` |
| dev | Developer 的账户（paper） | 本机；以后部署到 AWS 时另开一个账号 | — | `cdk -c env=dev` |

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
| NFR-11 | 安全 | 只有三个 founder 进 AWS：都能看全部内容，只有 Developer（llx）能修改；例外是 zsj 能写回对假设的决定（llx，2027-01-01 改；原来只有 Developer 进 AWS） |
| NFR-12 | 安全 | 接受 public subnet 加 public IP、只靠 security group 挡 inbound |
| NFR-13 | 安全 | root 账号必须开 MFA；IAM 用户的登录要求以后再定（PD-4） |
| NFR-14 | 成本 | 测试阶段：AWS 当月用量（不算 Amazon Bedrock，Bedrock 见 NFR-21；不扣 credit）预测超过 $10 提前通知，实际超过 $7 通知，实际到 $10 自动停用；正式上线前重新定 |
| NFR-15 | 运维 | 只有 Developer 处理问题；交易时段 30 分钟内看 alarm |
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
| AD-2 | oxs image ARM64（Graviton）；ib-gateway image x86_64 | Graviton 更便宜；IBKR 只有 x64 安装包 | 全部 x86_64 | PR 计划 | I2 |
| AD-3 | ib-gateway 是 desired count 最多为 1 的 ECS service，每天收盘后重启；paper 阶段只在时间窗口内为 1（AD-55） | 同一 IBKR 用户名同时只能有一个会话；IB Gateway 本身每天要重启一次，定在收盘后才不会撞上调仓 | 主备两个 Gateway（同一用户名做不到） | NFR-4 | I2 |
| AD-4 | 一个 VPC，两个 AZ 各一个 public subnet，没有 private subnet 和 NAT Gateway；inbound 靠 security group 挡住 | 省 NAT 的钱；task 只需要 outbound | private subnet + NAT Gateway（每月约 $32 起）；每个 AWS service 一个 interface endpoint（每个每月约 $7） | NFR-12、NFR-14 | I1 |
| AD-5 | S3 走 S3 gateway endpoint；其余 outbound 经 Internet Gateway | gateway endpoint 免费，S3 流量不出 AWS 网络 | 全部经 Internet Gateway | 成本 | I1 |
| AD-6 | ib-gateway 用 Cloud Map private DNS name `ib-gateway.oxs.local`，TTL 10 秒；SSM 的 `IBKR_*_HOST` 写域名不写 IP | Fargate 每次重启换 private IP | 内网 NLB 提供固定地址（每月约 $16 起） | 成本 | I1 |
| AD-7 | security group rules 的来源写 security group，不写 IP 段；sg-ib-gateway 只放行 sg-oxs-task 的 4003（live）/ 4004（paper） | task IP 每次都变；gnzsnz 的 container 里 IB Gateway 自己的 4001 / 4002 只接受 container 内部的连接，由 socat 转到 4003 / 4004 对外 | 按 subnet 网段放行 | AD-44 | I1 |
| AD-8 | ECS service 和 task 都设 `assignPublicIp = ENABLED` | 没有 NAT，不开就拉不到 image | — | AD-4 | I1、I2 |
| AD-9 | 机密（IBKR 用户名、密码）放 SSM Parameter Store 的 SecureString standard parameter，用 AWS managed KMS key `aws/ssm` 加密，只注入用它的 container；不是机密的连接设置放 String standard parameter。2026-12-27 从 Secrets Manager 改过来；以后要自动 rotation（例如接入 RDS）、跨账户共享或跨 Region 复制时，再把那个机密换成 Secrets Manager | standard parameter 免费，SecureString 也是加密的；Secrets Manager 每个 secret 每月 $0.40，多出来的自动 rotation、跨账户、跨 Region 复制现在都用不到（IBKR 的密码只能手动换，AD-35）；代码运行时拿不到密码 | 机密放 Secrets Manager（每个每月 $0.40）；把几个机密合进一个 secret（换一个机密要重写全部，权限也分不开） | 成本 | I5 |
| AD-10 | task execution role 只在启动 container 时用；oxs-live 的 task role `oxs` 和 oxs-data-update 的 task role `oxs-data-update` 只能读写这一个 bucket 里各自用到的前缀（2026-12-28 从共用一个、读写整个 bucket 收窄）；ib-gateway 的 task role 没有权限 | 最小权限：一个任务的 bug 只会写坏自己的目录，例如 data_update 改不到订单账本和账户锁 | 两个任务共用一个 role、读写整个 bucket（少维护一份前缀清单） | — | I4 |
| AD-11 | S3 用 SSE-S3，不用 KMS | `oxs.runtime.storage` 把对象的 ETag 当 MD5 用，KMS 加密后 ETag 不是 MD5 | SSE-KMS | — | I5、I3 |
| AD-12 | 一个 bucket `oxs-s3-bucket-1213`：versioning、禁止公开访问、只接受 HTTPS、删 stack 时保留、stack 开启 termination protection | 账本只存在这里（NFR-6）；versioning 让误删、误写可以按版本恢复 | 每个策略一个 bucket | NFR-6 | I3 |
| AD-13 | gold、feature 的旧版本 30 天后删除；strategy、providers 的旧版本永久保留 | gold、feature 能重建；账本不能 | 全部永久保留 | NFR-9 | I3 |
| AD-14 | CloudWatch Logs 每个 log group 保留 30 天；要长期留的记录在 S3 | 日志只用来排查问题 | — | NFR-9 | I2、I6 |
| AD-15 | 策略 task 50 分钟后自己停止；task 锁 60 分钟后自动过期 | task 被强制停掉、没来得及删锁时，锁最多挡住 60 分钟（`oxs.runtime.task`） | 人工清锁 | NFR-7 | I6 |
| AD-16 | AWS 资源用 AWS CDK（Python）定义，代码在 `infra/` | 和项目同一种语言 | Terraform、手动建 | PR 计划 | I2 |
| AD-17 | 现在只部署 prod；dev 在本机，以后部署到 AWS 时另开账号。不设 UAT；两个环境用同一个 repo、同一份代码，不建长期的环境 branch：功能 branch 在 dev 测试，合并到 `main` 并打 tag 后部署 prod，出问题就重新部署上一个 tag | 先跑通 prod；分账号让 dev 碰不到 prod 的数据 | 同一账号分环境 | NFR-20 | I2 |
| AD-18 | 只在周末或收盘后发布；例外：只改 oxs-live 的紧急修复可以在交易时段发布 | 发布时 Gateway 可能断开；只改 oxs-live 不碰 Gateway，也不打断正在跑的 task，下一次定时触发才用新版本 | 随时发布 | NFR-17 | I2 |
| AD-19 | root 开 MFA，不用于日常操作 | — | — | NFR-13 | I4 |
| AD-20 | MVP 不做跨账号、跨 Region 备份 | versioning 已能防误删；账号级事故的风险暂时接受 | S3 复制到另一个账号、AWS Backup | NFR-8 | I3 |
| AD-21 | alarm 发邮件加手机推送，只发给 Developer | 只有一个人处理 | 打电话 | NFR-15、NFR-16 | I6 |
| AD-22 | 测试阶段的费用线：budget `oxs-live-budget` 算 Amazon Bedrock 以外的用量（不扣 credit，AD-66），预测当月超过 $10 通知，实际超过 $7 通知，实际到 $10 通知并自动停用（AD-47）；2026-12-27 从 $1 / $2 / $3 提高，paper 阶段每月约 $9.8（I7 费用）；Amazon Bedrock 的费用线见 AD-65；正式上线前重新定 | 现在是测试阶段 | 上限 $50，超过 $30 alarm | NFR-14 | I6、I7 |
| AD-23 | 真钱账户每周手动批准 2FA；没批准时 Gateway 连不上，task 报错退出、不下单 | IBKR 的要求 | — | NFR-5 | I6 |
| AD-24 | `rebalance --submit` 只在调仓时间点后 `rebalance.window_minutes`（默认 10 分钟）内运行；过了窗口就跳过这一轮 | 过时的信号不下单（`oxs.execution`） | 迟到也照样下单 | NFR-1 | I2 |
| AD-25 | 除 `oxs-storage` 外再分 4 个 stack：`oxs-network`、`oxs-identity`、`oxs-compute`、`oxs-ops`；EventBridge schedule 和 task definition 一起放在 `oxs-compute` | 网络和身份几乎不改，告警文字常改，分开后各自部署；schedule 要写死 task definition 的版本号（AD-32），放在另一个 stack 时版本号是 CloudFormation export，被引用的 export 不能改，第二次发布就会失败 | 全部放一个 stack；schedule 单独一个 stack `oxs-schedule`（2026-12-22 改掉） | AD-32 | I2 |
| AD-26 | EventBridge Scheduler 的 IAM role `oxs-scheduler` 给 `ecs:RunTask` 和 `iam:PassRole`，限定在 `oxs-live`、`oxs-data-update`、`oxs-research` 的 task definition 和它们的 role；另给 `ecs:UpdateService`，只用来启停 ib-gateway（AD-55） | 最小权限：只能启动这三个 task、启停 Gateway | 用 AWS 自动生成的 role | — | I4 |
| AD-27 | 命名规则：网络资源用类型前缀（`subnet-`、`igw-`、`vpce-`、`rt-`、`sg-`），名字写在 `Name` tag 里，security group 的 GroupName 不设（EC2 不允许以 `sg-` 开头，2026-12-23 部署时发现）；其他资源用 `oxs` 或 `oxs-` 前缀；log group 用 `/ecs/<task 名>`；SSM 参数用 `/oxs/<来源>/<环境变量名>`：IBKR 连接设置 `/oxs/ibkr/IBKR_*`，IBKR 登录 `/oxs/ibkr/{PAPER,LIVE}_TWS_*`（注入时去掉 `PAPER_`、`LIVE_`） | 在 console 里一眼认出是谁的什么资源；SSM 路径和代码里的环境变量名一一对应 | 不起名，只用 AWS 生成的 ID | — | 各 domain 的资源表 |
| AD-28 | EventBridge Scheduler 只在启动 task 失败（RunTask 调用失败）时重试，事件最多保留 10 分钟；task 启动以后失败不自动重试 | 和 AD-24 的 10 分钟窗口一致，过了窗口再启动也会跳过这一轮 | EventBridge Scheduler 默认的重试（最多 24 小时） | NFR-1、AD-24；原 PD-1 | I2 |
| AD-29 | 每个人用自己的 IAM 用户进 AWS：`oxs-deployer`、`oxs-zsj`、`oxs-gzh`（后两个 2027-01-01 创建，等验收），权限见 AD-70 | 只有一个账号、三个人进 AWS；不用 AWS Organizations 时，IAM Identity Center 不能用来登录 AWS 账号 | IAM Identity Center（要先有 AWS Organizations，见 AD-42）；三个人共用一个用户（分不清是谁做的） | NFR-11、NFR-13、AD-42；原 PD-4 | I4 |
| AD-30 | image 先在本机构建；ib-gateway 的 amd64 image 用 buildx 模拟构建 | 只有 Developer 一个人发布，先不在 CI 里构建；CI 只做检查（AD-68） | CI 构建 | NFR-11；原 PD-6 | I2 |
| AD-31 | image tag 用 git sha，不用 latest；和 `OXS_GIT_SHA` 一致 | 每个运行中的 task 都能对上一个提交；回滚时有确定的版本可以指回去 | latest | 原 PD-7 | I2 |
| AD-32 | EventBridge schedule 写死 task definition 的版本号 | 新版本只在发布时生效，回滚时把版本号改回去 | 指向最新版本 | 原 PD-8 | I2 |
| AD-33 | ib-gateway 用 0.5 vCPU / 2 GB | 1 vCPU 每月约 $36，比 0.5 vCPU 贵约 $15（见 I7 费用） | 1 vCPU / 2 GB | NFR-14；原 PD-11 | I2 |
| AD-34 | 同时运行的程序按"每个策略、每种命令各一个固定的 client ID"分配：client ID = 账户的基数 `IBKR_*_CLIENT_ID` + 命令的偏移（rebalance 0、performance 1、status 2、halt 3、flatten 4、data_update 5，`oxs.live.brokers.ibkr.CLIENT_ID_OFFSETS`）；AWS 上每个账户的基数是 10 的倍数，写在 `cdk.json` 的 `client_id_base` | 最多 5 个策略可能同一时间调仓，再加 data_update、status、halt、flatten，固定分配不会撞号；本机不设基数时是 1，rebalance 仍是 1 | 每个命令一个环境变量 | NFR-18；原 PD-14 | I2 |
| AD-35 | 机密手动 rotation：IBKR 改密码后，用 `aws ssm put-parameter --overwrite` 更新 SecureString；新值在 container 下次启动时生效 | 密码在 IBKR 那边改，改完同步更新参数即可 | 自动 rotation（要 Secrets Manager 和 Lambda） | 原 PD-15 | I5 |
| AD-36 | 第一版 alarm 是"task 退出码不是 0" | 第 4 节的大部分故障都靠退出码发现 | — | NFR-1、NFR-15；原 PD-16 的一部分 | I6 |
| AD-37 | 通知用 SNS 发邮件（topic `oxs-alerts`），手机推送用邮件 App 的通知；预算用 AWS Budgets（budget `oxs-live-budget`） | 不需要第三方推送服务 | 第三方推送服务 | NFR-14、NFR-16、AD-21、AD-22；原 PD-17 | I6 |
| AD-38 | ib-gateway 换新版本时先停旧的再起新的（ECS 的 minimumHealthyPercent = 0）；只在收盘后发布 | 同一 IBKR 用户名只能有一个会话，新旧 container 不能同时登录；收盘后短暂断开可以接受 | 先起新的再停旧的 | AD-3、AD-18；原 PD-18 | I2 |
| AD-39 | 出问题时回滚：用上一个 git sha deploy `oxs-compute`（`-c image_tag=…`），schedule 指回上一个 image | 有了 AD-31、AD-32，每个版本都能指回去；CDK 管着 schedule，在 console 里改版本号会被下一次 deploy 改回去 | 在 console 里把版本号改回上一个 | AD-31、AD-32；原 PD-19 | I2 |
| AD-40 | 用 CloudWatch dashboard 看系统状态（现在的 dashboard 见 AD-60）；ECS 的 task 停止事件整条写进 log group `/aws/events/oxs-task-stopped`，保留 30 天（现在由 AD-60 的一条单独的 rule 写）。告警仍以邮件为准，每封 task 停止的邮件带 dashboard 的链接 | 邮件只说这一次哪里出错，dashboard 一页看到 3 个 task 和 alarm 现在的状态和最近的历史；EventBridge rule 发出的事件本来不留记录。CloudWatch Logs 的 resource policy 每个 Region 最多 10 条，所以只建一条，不用 CDK 的 `CloudWatchLogGroup` target（它每条 rule 建一条） | 不做监控面板，只靠 alarm（2026-12-23 改掉）；开 Container Insights（每月要钱） | NFR-9、NFR-14、NFR-15；原 PD-23 | I6 |
| AD-41 | Region 用 eu-west-2（London） | 团队和交易都在英国运行 | — | 原 PD-3 | I1、I2 |
| AD-42 | prod 一个账号；账号 ID 和告警邮箱不进 git，写在本机 `.env` 的 `OXS_{ENV}_AWS_ACCOUNT`、`OXS_{ENV}_ALERT_EMAIL`，`infra/deploy_config.py` 读取，缺了 `cdk synth` 报错；Makefile 用当前 AWS 登录的账号；现在不用 AWS Organizations，dev 账号开出来时再建，届时登录方式换成 IAM Identity Center | 三人团队、只有一个账号；仓库是公开的，账号 ID 和个人邮箱不放进去；以后加入 Organizations 不影响账号里已有的资源 | 账号 ID 和邮箱写在 `cdk.json`；现在就建 Organizations | NFR-11、NFR-20、AD-17；原 PD-2 | I2 |
| AD-43 | ib-gateway image 用社区做好的 image（IB Gateway + IBC + Xvfb），按 digest 固定版本，复制到我们的 ECR `ib-gateway` 再运行；升级 = 复制新版本到 ECR，按 AD-38 收盘后发布 | 让 IB Gateway 在没有人、没有屏幕的 container 里自动登录、处理弹窗和重启，社区项目已经做好；复制到 ECR 后版本固定，不依赖外部仓库 | 自己写 Dockerfile；ECS 直接从社区仓库拉 | AD-2、AD-31、AD-38；原 PD-9 | I2 |
| AD-44 | 社区 image 用 `gnzsnz/ib-gateway`（GitHub `gnzsnz/ib-gateway-docker`），用 stable 系列；第一次复制到 ECR 时记下版本和 digest | 维护最活跃，跟着 IBKR 版本更新，专为没人值守的 container 设计；image 版本号和 IB Gateway 版本号对应 | 其他社区 image；自己写 Dockerfile | AD-43；原 PD-24 | I2 |
| AD-45 | ib-gateway 每天 16:05（芝加哥时间）重启，由 IBC 在 container 里重启 IB Gateway（gnzsnz 的 `AUTO_RESTART_TIME`），不停 ECS task | 16:05 在 CME 每日休市（16:00–17:00）里：调仓时间点都在开市时间，16:05 也避开了 performance（16:15）、data_update（16:45）；IBC 的重启不用重新批准 2FA，所以 2FA 仍是每周一次 | ECS 每天停掉 task 再起新的（每次都是新登录，真钱账户每天都要批准 2FA） | AD-3、NFR-5、AD-23；原 PD-13 | I1、I2、I6 |
| AD-46 | 其余 alarm：ib-gateway task 停止的 ECS 事件马上通知（Gateway 掉线），stop code 是 `ServiceSchedulerInitiated` 的按计划停止（窗口结束、发布新版本、desired count 改成 0）不通知（AD-55）；data_update 24 小时内没有成功日志就 alarm；rebalance 工作日 24 小时内没有成功日志就 alarm。成功日志是 task 最后一行 `task finished: {命令} exit_code=0`（`oxs.runtime.task`），由 metric filter 每小时计数；alarm 用 metric math `IF(DAY(m) >= 6, 1, FILL(m, 0))`，周六、周日（UTC）算成功，周末没有运行不报警 | ECS 事件规则和日志过滤器不收钱，每个 alarm 每月约 $0.10；rebalance 的 schedule 每个工作日都触发，不是调仓日也成功退出，所以"工作日没有成功日志"就是 schedule 没触发；精确到每个调仓时间点要另写检查程序，第一版不值得 | 每个调仓时间点单独检查 S3 的运行审计 | NFR-1、NFR-3、NFR-15、AD-36、AD-37；原 PD-16 | I6 |
| AD-47 | `oxs-live-budget` 到 $10 时自动停用：AWS Budgets 把这一档发到 SNS topic `oxs-cost-stop`，触发 Lambda `oxs-cost-stop`，停用 schedule group `oxs-live-sg`、`oxs-research-sg` 的所有 schedule（含 Gateway 的启停 schedule，AD-55），把 ib-gateway 的 desired count 改成 0，再往 `oxs-alerts` 发一封邮件写明停用了什么；不删资源和数据，恢复由人手动做 | Budget action 只能套 IAM policy、SCP 或停 EC2、RDS，停不了 ECS service 和 EventBridge schedule；单独的 topic 让其他 alarm 不会触发停用；Budgets 每条通知只能发给一个 SNS topic，所以 $10 的邮件由 Lambda 发 | Budget action；只通知、不停用 | NFR-14、AD-22、AD-37 | I4、I6 |
| AD-48 | 通知邮件写成几行能直接看懂的文字：ECS 事件经 EventBridge rule 的 input transformer 改写，每个 task 一条 rule，邮件里写 task 名、退出码、停止原因、退出码的含义、看日志的命令和 log group 的链接；CloudWatch alarm 的 description 写先查什么。所有文字写在 `infra/alert_messages.py` 一个文件里，`make alert-preview` 在本机预览 | 收到邮件就知道哪个 task、什么情况、去哪看日志；测试阶段改文字只改一个文件，本机预览后只部署 `oxs-ops` | 原样转发 ECS 事件的 JSON；所有 task 共用一条 rule（log group 名没法从事件里取出来） | NFR-15、NFR-16、AD-36、AD-37、AD-46 | I6 |
| AD-49 | oxs-live 用 0.5 vCPU / 2 GB（ARM64） | 每次只跑几分钟，费用几乎为零；不够时再调大 | 1 vCPU / 2 GB；1 vCPU / 4 GB | NFR-14；原 PD-12 | I2 |
| AD-50 | schedule 是否启用由 `cdk.json` 决定：环境的 `schedules_enabled` 为 true，且策略 `config.yaml` 的 `paper.enabled` 为 true，这个策略的 rebalance、performance schedule 才是 ENABLED；data_update 只看 `schedules_enabled`。改了以后 deploy `oxs-compute` | 在 console 里手动启用的 schedule 下一次 deploy 会被改回去；开关写在 git 里才和部署一致 | 在 console 里手动启用、停用 | AD-32 | I2、I6 |
| AD-51 | EventBridge Scheduler 经 universal target `aws-sdk:ecs:runTask` 启动 task，输入是完整的 RunTask 请求（cluster、task definition 版本、subnet、security group、command） | 请求和 RunTask API 一一对应，没有歧义；command 按 schedule 写死 | templated target `EcsParameters` | AD-26、AD-32 | I2 |
| AD-52 | IBKR 用户名、密码和每个账户的 `IBKR_*_ACCOUNT_ID` 不进 git，由 Developer 第一次部署后手动放进 SSM（用户名、密码是 SecureString）；CDK 只建其余三个 SSM 参数，登录参数和 `ACCOUNT_ID` 都不在 template 里 | 账户号和密码不进仓库；CloudFormation 建不了 SecureString，也不会覆盖手动放进去的值 | 写在 `cdk.json` | NFR-10、AD-9 | I5 |
| AD-54 | 每个上线的策略在 CloudWatch 上有 4 个 metric（dimension `Strategy`）：`RebalanceFailed`（`--submit` 的一轮被挡住或部分被拒为 1，发出为 0）、`DailyPnl`（最后一个交易日的策略盈亏，USD，扣手续费）、`CumulativeReturn`、`Drawdown`（权益 = 上线以来时间加权日收益的连乘 Π(1 + 日收益)，日收益 = 当天盈亏 ÷ 当天之前的策略权益，和 drawdown 规则同一算法）；`oxs-live` 在 S3 上运行时每个 metric 打印一行 JSON 日志 `{"oxs_metric": 名字, "strategy": …, "value": …}`（`oxs.runtime.task.print_metric`），`oxs-ops` 用 metric filter 生成 metric。每个策略一个回撤 alarm `oxs-drawdown-{strategy}`：当天回撤 ≥ `config.yaml` 的 `drawdown.threshold`（没有规则时 10%）就发邮件；只为 schedule 已启用的策略建（AD-50），策略上线、下线后要 deploy `oxs-ops`。分析（实盘与仿真对比、归因、持仓）仍看表现评估报告 PDF。dimension 已由 AD-60 改成 `Deployment`，alarm 改成每个 deployment 一个 `oxs-drawdown-{deployment}`，dashboard 见 AD-60 | 回答"策略在不在正常跑"；metric filter 不需要给 task 加 IAM 权限，和 AD-46 同一种做法；每个策略 4 个 metric，前 10 个免费，2 个策略以内不收费 | EMF（CloudWatch embedded metric format；要先确认 Fargate 的 awslogs 日志驱动下会不会自动解析，metric filter 不用确认）；task 调 `PutMetricData`（要加 IAM 权限）；Redshift 或 Athena 做策略报表（数据量很小，用不上） | NFR-14、NFR-15 | I6 |
| AD-55 | paper 阶段（`cdk.json` 的 `trading_mode` 是 paper）ib-gateway 只在时间窗口内运行：每个工作日按启用的 rebalance 时间点、performance（16:15）、data_update（16:45），从第一次运行前 15 分钟到最后一次运行后 50 分钟（task 的时间上限，AD-15），相隔不到 60 分钟的窗口合成一个；每个窗口两条 EventBridge Scheduler schedule `oxs-gateway-start-{HHMM}`、`oxs-gateway-stop-{HHMM}`（芝加哥时间），经 universal target `aws-sdk:ecs:updateService` 把 desired count 改成 1、0，放在 schedule group `oxs-live-sg`；deploy 只在 ib-gateway 的 service 或 task definition 有变化时，才把 desired count 设成 `cdk.json` 的 `ib_gateway_count`（paper 阶段 0），窗口内会停掉 Gateway；只换 `oxs` image 或改 schedule 时 Gateway 不受影响。strategy_example 现在的窗口是 08:15–17:35（08:30–15:00 每 30 分钟调仓）。`trading_mode` 改成 live 时不建窗口，`ib_gateway_count` 改成 1，回到全天运行 | Gateway 全天运行每月约 $28，只在窗口内运行约 $7.9（strategy_example 现在的窗口）；rebalance 每个工作日都先连 IBKR 读时钟再判断是不是调仓日，所以窗口每个工作日都要有；paper 账户登录一般不需要 2FA，每次启动重新登录可以接受 | 全天运行（真钱账户仍用，NFR-5：每次登录都要批准 2FA）；Fargate Spot 全天运行（约 $11，随时被回收后要重新登录） | NFR-5、NFR-14、AD-3、AD-45、AD-47 | I2、I7 |
| AD-56 | paper 账户和真钱账户用不同的 IBKR 用户名、密码：SSM 里存两套 SecureString `/oxs/ibkr/PAPER_TWS_USERID`、`PAPER_TWS_PASSWORD`、`LIVE_TWS_USERID`、`LIVE_TWS_PASSWORD`，ib-gateway 按 `cdk.json` 的 `trading_mode` 只注入那一套到 `TWS_USERID`、`TWS_PASSWORD`；换成 live 时改 `trading_mode` 再 deploy `oxs-compute`。没有 live 账户时只放 paper 两个 | IBKR 的 paper 账户有自己单独的用户名和密码；参数免费，每套单独一个参数，切换只改一个设置 | 一个 container 同时跑 paper 和 live（gnzsnz 的 `TRADING_MODE=both`，现在不需要） | NFR-10、NFR-14、AD-9、AD-52 | I5 |
| AD-53 | 第一次部署 `oxs-compute` 时 ib-gateway 的 desired count 先设成 0（`-c ib_gateway_count=0`；paper 阶段 `cdk.json` 本来就是 0），推完两个 image 再设成 1 | ECR repository 在 `oxs-compute` 里，第一次部署前还没有 image；desired count 为 1 时 service 一直起不来，部署会卡住 | ECR repository 单独一个 stack | AD-25 | I2 |
| AD-57 | 两个调仓时间点最短相隔 5 分钟：`every_minutes` 至少 5，`times` 里相邻两个时间点（含最后一个到第二天第一个）至少隔 5 分钟，`loader` 校验时拒绝更短的 | 每个时间点启动一个新的 `oxs-live` task（AD-1），2026-12-23–24 实测触发到结束中位 58 秒、最长 84 秒，其中约 50 秒是 Fargate 启动 task；同一策略同时只能有一个 task（AD-15 的锁），间隔再短上一轮可能还没结束；用到的 IBKR 日内 K 线最短 5 分钟（`INTRADAY_BAR_SIZES`） | 每分钟调仓：改成常驻进程每分钟循环一次，要改 AD-1、AD-15、AD-24、AD-55 | AD-1、AD-15、AD-24、NFR-1 | I6 |
| AD-58 | `oxs` image 只装 task 用到的依赖：研究用的 scipy、statsmodels、numba 和还没用到的 fastapi、uvicorn 放进 `research` extra，不装进 image；uv 的下载缓存用构建缓存，不留在 image 里；构建时不加 provenance、SBOM 记录（`--provenance=false --sbom=false`），每次 push 在 ECR 只有一条带 tag 的记录；ECR `oxs` 只保留最近 3 个带 tag 的 image（正在运行的和两个可以回滚的），不带 tag 的记录没有规则 | 2026-12-24 实测 image 解压后从 2.52 GB 降到 0.9 GB，压缩后从 0.59 GB 降到约 0.22 GB；每次 task 启动拉 image 原来约 20 秒，是触发到程序开始的最大一段；回滚只需要退回前一两个提交（AD-39）；不带 tag 的记录可能属于保留着的 image index，删了会让它拉不下来 | 保留 30 个 image；多阶段构建去掉 uv（再省约 50 MB） | AD-31、AD-39、AD-57 | I7 |
| AD-59 | 策略按 deployment 上线：deployment 是一个策略在一个账户上的一段运行（id、账户、mode、资金、开始和结束时间、配置版本、状态 created / active / paused / stopped / closed），登记在 git 里的 `strategy/deployments.yaml`，用 `python -m oxs.live deployment …` 修改，deploy `oxs-compute` 后 schedule 跟着变：占着账户（active、paused、stopped）的 deployment 每个调仓时间点一条 `oxs-rebalance-{deployment}-{HHMM}`（只有 active 是 ENABLED）、一条 `oxs-performance-{deployment}`，命令带 `--deployment`；created、closed 的没有 schedule。mode 是 paper 或 live，必填：一个账户只有一种 mode（registry 和账户 fence 都核对），deployment 的 mode 要等于环境的 `trading_mode`，不等时 `cdk synth` 直接报错，因为 ib-gateway 只用一种账户登录（AD-56）；live 的 deployment 在开放真钱交易前仍被 broker 拒绝。一个账户同一时间只有一个 deployment，切换用 flat switch（I6 监控的运维）。并发保护有三层：任务开始时核对 registry 里的状态和时间段；账户锁 `accounts/{账户}/_meta/lock` 让同一账户同时只有一个任务；账户 fence `accounts/{账户}/_meta/deployment.json` 记着占着账户的 deployment，撤单前、下单前各核对一次，所以旧 image 里的任务也下不了单。记录在 `strategy/{策略}/deployments/{id}/`，订单号前缀是 deployment id；这个文件出现之前的 deployment 的 id 是策略名、文件夹是策略文件夹，原有记录、订单号和 schedule 名都不变 | 同一账户换策略、一个策略跑多个账户时，订单、成交、盈亏不混在一起；不加数据库和常驻服务，registry 在 git 里能 review 和回滚，fence 用已有的 S3 条件写；IBKR 撤单原来用 `reqGlobalCancel`，会撤掉 Gateway 登录的所有账户的单，改成只撤本账户的 | DynamoDB 表做 registry 和锁（多一个服务）；registry 放在 S3（不能 review）；同一账户同时跑多个策略（持仓分不开，见 D4 registry R8） | NFR-14、AD-15、AD-24、AD-50 | I2、I6 |
| AD-60 | 只保留两个 CloudWatch dashboard：`OXS-Infra`（14 个 section，默认最近 7 天；第 14 节汇总工程指标：P95 耗时、task 成功率、LLM 回答的校验失败率和假设采纳率，都用 Logs Insights 从已有的日志行算，不加 metric）和 `OXS-Strategy`（11 个 section，默认最近 90 天），取代 AD-40 的 `oxs-infra` 和 AD-54 的 `oxs-strategies`，定义在 `infra/dashboards.py`。两个 dashboard 共用按 步骤编号分的 component（`oxs.runtime.timing.COMPONENTS`）。数据来自 `oxs-live`、`oxs-data-update` 在 S3 上运行时打印的三种 JSON 日志行：每个环节一行 `oxs_step`、每次运行一行 `oxs_run`、业务事件 `oxs_event`，由 Logs Insights 查询；只有 AD-54 的 4 个策略 metric 是 CloudWatch metric，dimension 改成 `Deployment`（历史 deployment 的值仍是策略名）；run id、账户、deployment 只在日志里，不做 dimension。基金、策略、workflow、container、岗位的筛选都是 dashboard 的 pattern variable（下拉框）：基金和策略从 `fund.yaml`、`strategy/deployments.yaml` 换成 deployment id 来筛，不单独筛账户（每个策略一个 additional account）；workflow 由日志已有的命令、事件和供应商拼出来，普通文字的日志按它用到的 task 认，container 和岗位写在每张表的定义里，所以不改日志、不重做 image，旧日志也能筛。第 6 个下拉框 Mode（2027-01-02 写完，还没部署）按日志的 `trading_mode` 分开 paper 和 live，各自带上它的每日仿真（AD-71）；账户和每日仿真的对比也只用日志，保留 30 天，不加 metric。成本分四种：Actual（AWS/Billing `EstimatedCharges`，在 us-east-1，要先打开 billing alerts）、Estimated（运行秒数 × Fargate 单价）、Allocated（`oxs-live` 的估算按 deployment、账户和 component 归属，component 只算最外层环节）、Shared（ib-gateway、data update、S3、CloudWatch，不分摊）。基础设施启动等待从 ECS 停止事件的 `createdAt`、`startedAt` 算，所以另建一条 rule `oxs-task-stopped` 把 cluster 里每个 task 的停止事件写进 `/aws/events/oxs-task-stopped`，告警的 rule 只发邮件。没有测量的写 N/A，不当成 0 | 一处看全部组件；不加 metric 就不加钱：dashboard 前 3 个免费，Logs Insights 按扫描量收费（每 GB 不到 $0.01），现在的日志每天不到 1 MB；嵌套环节只算最外层，成本不重复计算 | 每个 component、每个 deployment 一个 metric（每个每月 $0.30）；每个策略一个 dashboard；开 Container Insights；Athena 做成本报表 | NFR-14、NFR-15、AD-40、AD-46、AD-54 | I6、I7 |
| AD-61 | LLM 经 Amazon Bedrock 调用 Amazon Nova Micro（`amazon.nova-micro-v1:0`，eu-west-2 直接调用，不经 cross-region inference profile），用 `boto3` 的 `bedrock-runtime` client 的 Converse API，每次调用的输入不超过 100K token；凭证来自 task role `oxs-research`，它有 `bedrock:InvokeModel` 权限（只限这个 foundation model 的 ARN），不存 API key；模型 ID 写在配置里。当天的 token 到上限时 `oxs-research` 在运行审计里标出触顶，正常结束（返回 0），schedule 不停用；当月 Bedrock 的用量到 $3 时由 `oxs-research-budget` 停用 `oxs-research-sg`（NFR-21） | 2026-12-27 AWS 账户的地区改了以后，Bedrock 可以调用 Nova Micro（当天在 eu-west-2 调用成功），所以从 Claude Console 改回 Bedrock；Claude Haiku 5.5 在 Bedrock 上仍对这个账户拒绝；费用进 AWS 账单，由 AWS Budgets 管，不用另开账户、存 API key；Nova Micro 每百万 token 输入 $0.049、输出 $0.196，上下文 128K token | Anthropic API（Claude Console）调用 Claude Haiku 5.5（要存、手动换 API key，费用不进 AWS 账单）；经 cross-region inference profile 调用 | NFR-14、NFR-21 | I1、I4、I7 |
| AD-62 | 新闻只用 Federal Reserve Board 的 RSS（`press_all.xml`、`speeches.xml`），由 `data_update_fed` 每个交易日 16:45 下载，当天正文到 1 MB 就停止，下载记录写 `capped`，并推两个 CloudWatch metric `NewsBytes`、`NewsCapped`（dimension `Provider`，AD-60 只允许策略 metric，这两个是例外）；RSS 里约 6 周的旧新闻用新闻目录去重，同一天再运行只追加新的；全文原样存在 `providers/fed/bronze/news/`，15 天后删除（当前版本变旧版本，旧版本再过 1 天删）；`oxs-data-update-missing` 只数 `data_update_ibkr` 的成功日志；新闻目录和摘要存在 `research/news/`，写入时直接用 Glacier Instant Retrieval，永不删除 | Fed 的网站内容是公有领域，注明来源即可；RSS 只有标题、链接、时间，正文要从网页取；全文 15 天够写摘要和重跑，摘要留下来给以后的 agent 查；文件小于 128 KB，lifecycle 规则默认不转存，所以写入时就指定 storage class | 付费新闻 API；全文永久保存；触顶只写日志不推 metric | NFR-9、NFR-14 | I2、I3 |
| AD-63 | 新的 ECS task definition `oxs-research`（ARM64，0.5 vCPU / 2 GB，用 image `oxs`，AD-67 改成 `oxs-agent`），由 schedule group `oxs-research-sg` 里的 `oxs-research` 每个交易日 17:15 启动，不连 ib-gateway；用单独的 task role `oxs-research`，只能读写 S3 的 `research/`、读 `providers/fed/` 和公有 `gold/`（PR 11 起，agent 的 `price_history` 读日线），并有 `bedrock:InvokeModel` 权限（AD-61）；用单独的 security group `sg-oxs-research`，inbound 无，`sg-ib-gateway` 不放行它；log group `/ecs/oxs-research` | 和交易分开停用（NFR-21）；task role 不给 strategy/、accounts/ 的权限，security group 连不到 ib-gateway，LLM 的输出碰不到账本和下单 | 放进 `oxs-live` 或 `oxs-data-update`；共用 task role `oxs`、security group `sg-oxs-task` | NFR-12、NFR-14、NFR-21、AD-26、AD-49 | I1、I2、I4、I3 |
| AD-64 | schedule group `oxs` 改名成 `oxs-live-sg`，budget `oxs-monthly` 改名成 `oxs-live-budget`（2026-12-27），只改名，不改规则和金额；`oxs-cost-stop` 读 `infra/deploy_config.py` 的 `SCHEDULE_GROUP`。schedule 换 group 时名字不变，CloudFormation 只按名字认 schedule，一次部署换不了 group，所以 `oxs-compute` 分两次部署；budget 名字变了，新建再删旧，当月的花费从账单重新算 | 后面要加 `oxs-research-sg`，名字要看得出哪个 group 是交易的、哪个是研究的；只改名的部署出问题时能直接看出是这一步 | 保留 `oxs`，只新增 `oxs-research-sg` | NFR-14、NFR-17、AD-22、AD-47 | I1、I2、I4、I6 |
| AD-65 | Amazon Bedrock 的费用和交易分开停用：`oxs-live-budget` 用 Budgets 的 FilterExpression（Not SERVICE = `Amazon Bedrock`）不算 Bedrock；新的 budget `oxs-research-budget` 只算 Bedrock，实际超过 $2 发邮件到 `oxs-alerts`，到 $3 发到 SNS topic `oxs-research-stop`，触发 Lambda `oxs-research-stop`，只停用 schedule group `oxs-research-sg`，不动 `oxs-live-sg` 和 ib-gateway，再往 `oxs-alerts` 发邮件。两个 Lambda 用同一份 `infra/cost_stop.py`，由环境变量 `SCHEDULE_GROUPS`、`STOP_GATEWAY` 决定停什么；每个 role 只能改自己要停的 group，`oxs-research-stop` 没有 `ecs:UpdateService` 权限。`oxs-research-sg` 在 `oxs-compute` 里，`oxs-research` 部署前是空的 | LLM 的费用不让交易停下来，交易到 $10 时研究也停（NFR-14、NFR-21）；两个 budget 都在 Budgets 前 2 个免费的额度内；一份代码少一处要维护 | 一个 budget 管全部；Bedrock 只靠代码里每天的 token 上限 | NFR-14、NFR-21、AD-22、AD-47、AD-61、AD-63 | I4、I6、I7 |
| AD-66 | 两个 budget 按不扣 credit 的用量算（2026-12-27）：FilterExpression 再加 Not RECORD_TYPE = `Credit`、`Refund`，`Metrics` 写 `UnblendedCost`；以前没写，Budgets 按扣 credit 以后的费用算，12 月 1–27 日的用量 $6.09 被 credit 全部抵掉、显示 $0，停用线不会触发 | 停用线管的是用了多少资源，不随 credit 余额变化；credit 用完以前也能发现费用超出 | 按扣 credit 以后的费用算，只在真正付钱时停用 | NFR-14、NFR-21、AD-22、AD-65 | I6、I7 |
| AD-67 | `oxs-research` 改用单独的 image `oxs-agent`（同一个 `Dockerfile`，只有依赖不同：`aws`、`agent` 两个 extra），ECR repository `oxs-agent` 也只保留 3 个带 tag 的 image，tag 和 `oxs` 一样是 git sha；`oxs-live`、`oxs-data-update` 仍用 `oxs`。每次运行的 trace 用 AgentCore Observability 看：启动命令前加 `opentelemetry-instrument`，AWS 的 OpenTelemetry distro 把 span 发到 X-Ray 的 OTLP endpoint，写进我们自己的 log group `/aws/bedrock-agentcore/runtimes/oxs-research`（保留 30 天），`session.id` = `run_id`；不打开 Transaction Search，不发 OpenTelemetry 的 log 和 metric；task role 只加 `xray:PutTraceSegments` 和写这一个 log group 的权限。trace 在后台发送，发不出去只写日志，运行不失败 | LangChain、LangGraph、OpenTelemetry 不进交易用的 image，它们出问题碰不到下单；Transaction Search 是整个账户的设置，会改变以后所有 trace 的存法和收费，写进自己的 log group 不用打开它，保留期和权限也能单独定；日志行已经在 `/ecs/oxs-research`，metric 每个每月 $0.30 | 把 `agent` extra 装进 `oxs`；打开 Transaction Search；第三方的 LangChain instrumentation（AWS distro 已经自带）；LangSmith（数据发到 AWS 以外） | NFR-12、NFR-14、AD-31、AD-58、AD-63 | I1、I2、I4、I6、I7 |
| AD-68 | CI 用 GitHub Actions，只做检查：`pytest`、`cdk synth`、岗位职责范围；不登录 AWS，不放密钥，`cdk synth` 用假的账号；image 仍按 AD-30 在本机构建。每个 PR 另要 llx 批准（CODEOWNERS），llx 自己的 PR 由仓库所有者用 bypass 合并 | 有 3 个人改代码，要拦下没通过测试的改动和改到别人负责的文件的改动；仓库公开，CI 里不放任何 AWS 权限 | 用 CODEOWNERS 按岗位批准（作者是唯一负责人时，GitHub 不让作者批准自己的 PR，合并不了） | AD-30、AD-42 | I2 |
| AD-69 | `infra/` 的代码按 domain 分文件，stack 不跟着拆：`oxs-ops` 由 `monitoring.py`（I6）和 `cost.py`（I7）组成，`oxs-identity` 的 SSM 连接设置在 `security.py`（I5）；`ops_stack.py`、`identity_stack.py` 把它们装进 stack | 看文件名就知道对应哪个 domain；资源有固定的名字，搬到另一个 stack 要删掉重建：邮件订阅要重新确认，停止事件的日志会丢，中间没有告警和自动停用 | stack 也按 domain 拆开或改名（2027-01-01 决定暂时不做） | AD-25、AD-27 | I5、I6、I7 |
| AD-70 | 2027-01-01 部署两个 group、创建两个用户，等验收：zsj、gzh 权限相同，都在 IAM group `oxs-founder` 里：AWS 自带的 `ReadOnlyAccess`，再禁止读 SSM 参数的值；zsj 另在 `oxs-hypothesis-reviewer` 里，能写 `research/hypothesis_review/`。两个 group 写在 `oxs-identity`；IAM 用户和密码由 Developer 在 console 里建 | 三个人都是 founder，什么都能看，只有 Developer 能改；IBKR 密码存在 SSM 里，读到就能登录 IBKR 下单，等于能修改，所以单独禁止；评审要写回 S3，只读不够；密码不进 CDK | 只用 `ReadOnlyAccess`（能读出 IBKR 密码）；按岗位给不同的 S3 prefix（同是 founder，没必要分） | NFR-11、AD-10、AD-29 | I4 |
| AD-71 | daily_sim 每个持有账户的 deployment 一条 schedule `oxs-daily-sim-{deployment}`，每个工作日 17:15（芝加哥时间），用 `oxs-live` 的 task definition；命令写明 deployment、account、mode、capital 和文件夹，paper 和 live 各算各的。llx 2027-01-02 定，当天已部署，等 Risk & Trader 确认时间 | data_update 16:45 开始、约 3 分钟做完，固定时间不用加触发机制；仿真和 performance 读写同一个 `records/`，规格和权限都相同，不用新的 task definition；`oxs.simulation` 不读 deployment 登记表，所以由命令带上；performance 在 16:15 运行，所以和实盘的对比晚一个交易日 | data_update 成功后触发（多一个 EventBridge rule 和失败处理，只早几分钟）；单独的 task definition（多一份要维护的配置）；把 performance 改到仿真之后（报告和回撤告警会变晚） | NFR-1、AD-28、AD-49、AD-59；原 PD-22 | I2、I3 |

### 3.2 建议和待定

按应该决定的先后排列：前面的会挡住后面的。

| ID | 待定的事 | 状态 | 建议 | 什么时候必须定 | 图 |
|---|---|---|---|---|---|
| PD-4 | `oxs-deployer` 的权限要不要收窄：现在是 `AdministratorAccess`；三个 IAM 用户的登录要不要加 MFA | 待定 | — | 正式上线（用真实资金）之前 | I4 |
| PD-20 | 发布前要通过哪些检查 | 待定 | — | 用真实资金之前 | I2 |
| PD-21 | 事故处理步骤：账本按版本恢复、Gateway 长时间连不上 | 待定 | — | 用真实资金之前（NFR-7） | I3、I6 |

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
| AWS 账号被盗或被封 | bucket 和数据可能一起没有 | root 的 MFA 降低被盗的概率 | — | MVP 没有账号外的备份，风险暂时接受 | NFR-8、AD-20 |

## 5. 写法约定

- **编号**：图上的步骤编号（例如 TK2、RB3）和 [workflow_registry.md](../../2_Core_Entity/Workflow_Entity/workflow_registry.md)、任务流程图（C2_Container/9_Workflows/）和 I2 是同一套编号、同一个含义；拉 image、写日志、DNS 查询是 ECS 和 VPC 自己做的事，C4 不画，所以没有编号。用到步骤编号的图，编号表里列出这些编号的含义，行在 [common/steps.iuml](common/steps.iuml) 里定义，名字抄 [workflow_registry.md](../../2_Core_Entity/Workflow_Entity/workflow_registry.md) R4。
- **I0 的箭头编号**：I0 的箭头写 1、2、3…，只在 I0 内有效，含义在 I0 图例的表里。
- **连线标号**：线上的圈字母（Ⓐ–Ⓣ）是连接的标号，每个标号是一种连接（从谁到谁、走哪个出口、用什么协议），在 [Core_Entity/links.iuml](../../2_Core_Entity/links.iuml) 里定义一次，所有 I 图共用。每张图的表只列这张图用到的行；一条线上写几个标号，就有几种连接走这条线。用圈字母不用圈数字，是为了不和 C4 的步骤编号混用。
- **和 C 图同一套画法**：箭头上只写编号或连线标号，写在箭头的起点；含义写在图例的表里（`make infra-diagrams` 用 `side-by-side.py --auto` 把 legend 放在图的上面或右边，哪种的宽高比更接近 16:9 用哪种）。
- **文件夹和图名**：第 2 级的图以 domain 编号命名（I1-network、I2-compute…），第 3 级的细节图再加一个序号（I1-1-subnets、I4-1-ibkr-usernames）。新的细节图放在所属 domain 的文件夹里。
- **未定义**：橙色点线框表示第 3.2 节里"建议"或"待定"的事。决定之后，把它移到第 3.1 节，并在图上改成实线框。
- **文字颜色**：图上 AWS service（ECS、S3、IAM）不上色，紫底白字是 AWS 资源类型和概念（task、security group、public IP），深灰底白字是 ECS task、ECS service 的名字（`oxs-live`、`ib-gateway`），红底白字是我们的命令和任务（`rebalance`、`performance`），绿底白字是我们给 AWS 资源起的名字（`sg-oxs-task`、`oxs-s3-bucket-1213`）；上色的四类都带底色，在白底和蓝色的 container 框里都看得清。颜色由 `$aws`、`$awst`、`$ecs`、`$cmd`、`$res` 五个函数给出，定义在 [render/text-colors.iuml](../System_architecture/render/text-colors.iuml)，C4、D4 的图用同一套。
- **换行**：方框里的文字不自动换行（`common/style.iuml` 关掉了 awslib14 的自动换行），每行在意思完整的地方手动写 `\n`，一行不超过约 28 个汉字。
- **标号都有解释**：图上出现的每个连线标号、步骤编号，都要在这张图图例的表里找得到。
- **资源清单**：我们创建的 AWS 资源只列在各 domain README 的资源表里（`cdk synth` 生成），图上不重复列；I7 按费用列出收费的资源，是唯一的例外。
- **表格**：图上的表只放编号表、连线标号表和步骤编号表；其他表格放在 README，方便搜索和看 diff。
- **决策的依据**：新增一个决策时，在第 3 节写明它满足哪一条 NFR；和 NFR 冲突时标"冲突"，不直接改设计。

## 6. 修改和重新生成

改了 `infra/` 的代码，或者改了环境、subnet、出口、security group、role、密钥、存储配置、alarm、发布流程时：

1. 先改第 3 节的决策。
2. 按第 1 节的表找到 domain，改它文件夹里的 `.puml` 和 README 的文字；运维在 I6，环境与 stack、发布流程在 I2，没有图的只改文字和待办。
3. 在仓库根目录运行 `make infra-diagrams`：先 `make infra-resources`（`cdk synth`，再由 [render/resources.py](render/resources.py) 重写每个 domain README 的资源表），再画 I0 和各 domain 的图。资源表不手改；新的资源类型不属于任何 domain 时脚本报错，先在 `resources.py` 的 `DOMAINS` 里加一行。

`common/style.iuml` 是所有图共用的颜色和 AWS 图标；[Core_Entity/links.iuml](../../2_Core_Entity/links.iuml) 是共用的连线标号，新增一种连接时先在这里加一行，再在用到它的图的表里加上；新建或改名一种 AWS 资源时，把新名字加进 C4 的 [render/text-colors.py](../System_architecture/render/text-colors.py) 的术语表（C4 的图按这张表上色）。`common/steps.iuml` 是图上用到的步骤编号，R4 改了步骤名字或编号时同步改这里。container 之间的数据流也变了时，同步改 C4 的 workspace.dsl。
