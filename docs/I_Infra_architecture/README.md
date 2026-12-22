# Infra Architecture 基础设施架构

本文件讲 Oxford Street 的程序在 AWS 上**怎么运行**。程序怎么分见 C4（[workspace.dsl](../C4_System_architecture/workspace.dsl)，哪个代码包跑在哪个节点上见 [C2-deployment-ibkr.svg](../C4_System_architecture/C2-deployment-ibkr.svg)）；数据怎么流、bucket 里的路径和保留规则见 D4（[D3.1](../D4_Data_architecture/D3_physical/D3-1-storage-layout.svg)、[D3.2](../D4_Data_architecture/D3_physical/D3-2-retention.svg)）。

除了 S3 bucket（`infra/storage_stack.py`），这里的设计都还没部署，部署在 PR 5 做（见 [PR 计划](../src_next_update/2026_12_13_pr_plan.md)）。

本文件分为 8 节，第一次读按顺序读前 5 节：

1. 总览：一段话和一张图
2. 约束和非功能需求：设计要满足什么
3. 关键决策：已经决定了什么、为什么，还有什么没决定
4. 故障模式：出了问题系统会怎样
5. 视图：按视角分组的 I2–I10
6. 费用
7. 写法约定
8. 修改和重新生成

## 1. 总览

每个交易日，EventBridge Scheduler 按策略的调仓时间、收盘后、休市后各启动一次临时的 ECS Fargate task。task 跑几分钟：从 S3 取回上次的记录，经常驻的 ib-gateway 服务连 IBKR 读账户、下单，再把记录存回 S3，然后停止。ib-gateway 一直登录 IBKR，是唯一常驻的部分。所有数据和运行记录都在一个 S3 bucket 里；回测和部署在 Quant Developer 本机做。

我们在 AWS 里创建的资源如下表，每种资源类型占一行。名字按 AD-27 的规则起；资源本身还没定的写"未定义"或"建议"，对应第 3.2 节的 PD。目前已部署的只有 S3 bucket 和它的 stack。I1 的图例和这张表列的是同样的行。

| AWS service | 资源类型 | 我们创建的（名字） | 细看 |
| --- | --- | --- | --- |
| VPC | VPC | `oxs` | I2 |
| VPC | subnet | 2 个 public subnet：`subnet-public-a`、`subnet-public-b` | I2 |
| VPC | Internet Gateway | `igw-oxs` | I2 |
| VPC | S3 gateway endpoint | `vpce-s3` | I2、I7 |
| VPC | route table | `rt-public` | I2 |
| VPC | security group | `sg-ib-gateway`、`sg-oxs-task` | I5 |
| Cloud Map | private DNS namespace | `oxs.local`，记录 `ib-gateway.oxs.local` | I2 |
| ECS | cluster | `oxs` | I2、I3 |
| ECS | task definition | `oxs-live`、`oxs-data-update`；`daily_sim` 未定义（PD-22） | I3 |
| ECS | service | `ib-gateway` | I3 |
| ECR | repository | `oxs`、`ib-gateway` | I3、I10 |
| EventBridge Scheduler | schedule | schedule group `oxs`；`oxs-rebalance-{strategy}-{HHMM}`（每个策略的每个调仓时间点一条）、`oxs-performance-{strategy}`（每个策略一条）、`oxs-data-update-{provider}`（每个数据供应商一条） | I3 |
| IAM | role | task execution role `oxs-task-execution`、task role `oxs`、task role `ib-gateway`、EventBridge Scheduler 的 role `oxs-scheduler` | I6 |
| Secrets Manager | secret | `oxs/ibkr/credentials`（IBKR 用户名、密码） | I6 |
| SSM Parameter Store | standard parameter | `/oxs/ibkr/IBKR_*_ACCOUNT_ID`、`_HOST`、`_PORT`、`_CLIENT_ID`（路径 `/oxs/ibkr/` 加环境变量名） | I6 |
| CloudWatch Logs | log group | `/ecs/oxs-live`、`/ecs/oxs-data-update`、`/ecs/ib-gateway` | I3、I8 |
| S3 | bucket | `oxs-s3-bucket-1213`（已部署） | I7 |
| CloudFormation | stack | `oxs-storage`（已部署）、`oxs-network`、`oxs-identity`、`oxs-compute`、`oxs-schedule`、`oxs-ops` | I9 |
| CloudWatch | alarm | task 退出码不是 0（AD-36）；Gateway 掉线、data_update 没跑完、调仓没有运行审计（AD-46） | I8 |
| SNS、AWS Budgets | topic、budget | `oxs-alerts`、`oxs-monthly`（AD-37） | I8 |

![I1 总览](I1-overview.svg)

## 2. 约束和非功能需求

非功能需求指设计要满足的目标，2026-12-22 定下。第 3 节的每个决策都要能追溯到这里的某一条；设计和某一条冲突时，在第 3 节标"冲突"。

### 2.1 环境

| 环境 | IBKR 账户 | 在哪运行 | AWS 账号 | 选法 |
|---|---|---|---|---|
| prod | Account Owner 的账户（先 paper，再真实资金） | AWS | prod 账号 `444533562476` | `cdk -c env=prod` |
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
| NFR-14 | 成本 | AWS 每月上限 $50，超过 $30 alarm |
| NFR-15 | 运维 | 只有 Quant Developer 处理问题；交易时段 30 分钟内看 alarm |
| NFR-16 | 运维 | alarm 发邮件加手机推送，不打电话 |
| NFR-17 | 运维 | 只在周末或收盘后部署 |
| NFR-18 | 规模 | 一年内同时上线的策略不超过 5 个 |
| NFR-19 | 规模 | 一年内数据供应商不超过 3 个 |
| NFR-20 | 规模 | dev 暂时不部署到 AWS；以后部署时和 prod 分账号 |

## 3. 关键决策

关键决策是本文件的事实来源：图只画结果，原因、其他方案和状态写在这里。状态有三种：

- **已决定**：图上画成实线框。
- **建议**：有建议的做法，但还没确认，图上仍画成橙色点线框。
- **待定**：图上画成橙色点线框。

### 3.1 已决定

| ID | 决定 | 原因 | 考虑过的其他方案 | 依据 | 图 |
|---|---|---|---|---|---|
| AD-1 | 只用 ECS Fargate：临时 task 加一个常驻 ECS service，不管服务器 | task 每次只跑几分钟；不用打补丁、不用管主机 | 一台常驻 EC2 跑所有东西 | PR 计划 | I3 |
| AD-2 | oxs image ARM64（Graviton）；ib-gateway image x86_64 | Graviton 更便宜；IBKR 只有 x64 安装包 | 全部 x86_64 | PR 计划 | I3、I10 |
| AD-3 | ib-gateway 是 desired count = 1 的 ECS service，每天收盘后重启 | 同一 IBKR 用户名同时只能有一个会话；IB Gateway 本身每天要重启一次，定在收盘后才不会撞上调仓 | 主备两个 Gateway（同一用户名做不到） | NFR-4 | I3 |
| AD-4 | 一个 VPC，两个 AZ 各一个 public subnet，没有 private subnet 和 NAT Gateway；inbound 靠 security group 挡住 | 省 NAT 的钱；task 只需要 outbound | private subnet + NAT Gateway（每月约 $32 起）；每个 AWS service 一个 interface endpoint（每个每月约 $7） | NFR-12、NFR-14 | I2、I5 |
| AD-5 | S3 走 S3 gateway endpoint；其余 outbound 经 Internet Gateway | gateway endpoint 免费，S3 流量不出 AWS 网络 | 全部经 Internet Gateway | 成本 | I2 |
| AD-6 | ib-gateway 用 Cloud Map private DNS name `ib-gateway.oxs.local`，TTL 10 秒；SSM 的 `IBKR_*_HOST` 写域名不写 IP | Fargate 每次重启换 private IP | 内网 NLB 提供固定地址（每月约 $16 起） | 成本 | I2 |
| AD-7 | security group rules 的来源写 security group，不写 IP 段；sg-ib-gateway 只放行 sg-oxs-task 的 4001 / 4002 | task IP 每次都变 | 按 subnet 网段放行 | — | I5 |
| AD-8 | ECS service 和 task 都设 `assignPublicIp = ENABLED` | 没有 NAT，不开就拉不到 image | — | AD-4 | I2、I3 |
| AD-9 | 机密（IBKR 用户名、密码）只放 Secrets Manager，只注入 ib-gateway；不是机密的连接设置放 SSM standard parameter | standard parameter 免费；代码运行时拿不到密码 | 全部放 Secrets Manager（每个每月 $0.4） | 成本 | I6 |
| AD-10 | task execution role 只在启动 container 时用；task role oxs 只能读写这一个 bucket；ib-gateway 的 task role 没有权限 | 最小权限 | 一个 role 给所有权限 | — | I6 |
| AD-11 | S3 用 SSE-S3，不用 KMS | `oxs.runtime.storage` 把对象的 ETag 当 MD5 用，KMS 加密后 ETag 不是 MD5 | SSE-KMS | — | I6、I7 |
| AD-12 | 一个 bucket `oxs-s3-bucket-1213`：versioning、禁止公开访问、只接受 HTTPS、删 stack 时保留、stack 开启 termination protection | 账本只存在这里（NFR-6）；versioning 让误删、误写可以按版本恢复 | 每个策略一个 bucket | NFR-6 | I7 |
| AD-13 | gold、feature 的旧版本 30 天后删除；strategy、providers 的旧版本永久保留 | gold、feature 能重建；账本不能 | 全部永久保留 | NFR-9 | I7 |
| AD-14 | CloudWatch Logs 每个 log group 保留 30 天；要长期留的记录在 S3 | 日志只用来排查问题 | — | NFR-9 | I3、I8 |
| AD-15 | 策略 task 50 分钟后自己停止；task 锁 60 分钟后自动过期 | task 被强制停掉、没来得及删锁时，锁最多挡住 60 分钟（`oxs.runtime.task`） | 人工清锁 | NFR-7 | I8 |
| AD-16 | AWS 资源用 AWS CDK（Python）定义，代码在 `infra/` | 和项目同一种语言 | Terraform、手动建 | PR 计划 | I9 |
| AD-17 | 现在只部署 prod；dev 在本机，以后部署到 AWS 时另开账号 | 先跑通 prod；分账号让 dev 碰不到 prod 的数据 | 同一账号分环境 | NFR-20 | I9 |
| AD-18 | 只在周末或收盘后发布；例外：只改 oxs-live 的紧急修复可以在交易时段发布 | 发布时 Gateway 可能断开；只改 oxs-live 不碰 Gateway，也不打断正在跑的 task，下一次定时触发才用新版本 | 随时发布 | NFR-17 | I10 |
| AD-19 | 所有人（含 root）开 MFA；root 不用于日常操作 | — | — | NFR-13 | I6 |
| AD-20 | MVP 不做跨账号、跨 Region 备份 | versioning 已能防误删；账号级事故的风险暂时接受 | S3 复制到另一个账号、AWS Backup | NFR-8 | I7 |
| AD-21 | alarm 发邮件加手机推送，只发给 Quant Developer | 只有一个人处理 | 打电话 | NFR-15、NFR-16 | I8 |
| AD-22 | 每月预算上限 $50，超过 $30 alarm | — | — | NFR-14 | I8 |
| AD-23 | 真钱账户每周手动批准 2FA；没批准时 Gateway 连不上，task 报错退出、不下单 | IBKR 的要求 | — | NFR-5 | I8 |
| AD-24 | `rebalance --submit` 只在调仓时间点后 `rebalance.window_minutes`（默认 10 分钟）内运行；过了窗口就跳过这一轮 | 过时的信号不下单（`oxs.execution`） | 迟到也照样下单 | NFR-1 | I3 |
| AD-25 | 除 `oxs-storage` 外再分 5 个 stack：`oxs-network`、`oxs-identity`、`oxs-compute`、`oxs-schedule`、`oxs-ops` | 改动频率不同：schedule 跟着策略配置常改，网络和身份几乎不改；分开后改一个不会重建其他资源 | 全部放一个 stack | — | I9 |
| AD-26 | EventBridge Scheduler 的 IAM role `oxs-scheduler` 只给 `ecs:RunTask` 和 `iam:PassRole`，限定在 `oxs-live`、`oxs-data-update` 的 task definition | 最小权限：只能启动这两个 task | 用 AWS 自动生成的 role | — | I6 |
| AD-27 | 命名规则：网络资源用类型前缀（`subnet-`、`igw-`、`vpce-`、`rt-`、`sg-`）；其他资源用 `oxs` 或 `oxs-` 前缀；log group 用 `/ecs/<task 名>`；SSM 参数用 `/oxs/ibkr/<环境变量名>`；secret 用 `oxs/ibkr/credentials` | 在 console 里一眼认出是谁的什么资源；SSM 路径和代码里的环境变量名一一对应 | 不起名，只用 AWS 生成的 ID | — | I1 |
| AD-28 | EventBridge Scheduler 只在启动 task 失败（RunTask 调用失败）时重试，事件最多保留 10 分钟；task 启动以后失败不自动重试 | 和 AD-24 的 10 分钟窗口一致，过了窗口再启动也会跳过这一轮 | EventBridge Scheduler 默认的重试（最多 24 小时） | NFR-1、AD-24；原 PD-1 | I3 |
| AD-29 | Quant Developer 用 IAM 用户进 AWS，必须开 MFA | 只有一个账号、一个人进 AWS；不用 AWS Organizations 时，IAM Identity Center 不能用来登录 AWS 账号 | IAM Identity Center（要先有 AWS Organizations，见 AD-42） | NFR-11、NFR-13、AD-42；原 PD-4 | I6 |
| AD-30 | image 先在本机构建；ib-gateway 的 amd64 image 用 buildx 模拟构建 | 只有 Quant Developer 一个人发布，先不搭 CI | CI 构建 | NFR-11；原 PD-6 | I10 |
| AD-31 | image tag 用 git sha，不用 latest；和 `OXS_GIT_SHA` 一致 | 每个运行中的 task 都能对上一个提交；回滚时有确定的版本可以指回去 | latest | 原 PD-7 | I10 |
| AD-32 | EventBridge schedule 写死 task definition 的版本号 | 新版本只在发布时生效，回滚时把版本号改回去 | 指向最新版本 | 原 PD-8 | I10 |
| AD-33 | ib-gateway 用 0.5 vCPU / 2 GB | 1 vCPU 每月约 $36，会超过 NFR-14 的 alarm 线（见第 6 节） | 1 vCPU / 2 GB | NFR-14；原 PD-11 | I3 |
| AD-34 | 同时运行的程序按"每个策略、每种命令各一个固定的 client ID"分配 | 最多 5 个策略可能同一时间调仓，再加 data_update、status、halt、flatten，固定分配不会撞号 | — | NFR-18；原 PD-14 | I3 |
| AD-35 | Secrets Manager 手动 rotation：IBKR 改密码后更新 secret | IBKR 的密码在 IBKR 那边改，改完同步更新 secret 即可 | 自动 rotation | 原 PD-15 | I6 |
| AD-36 | 第一版 alarm 是"task 退出码不是 0" | 第 4 节的大部分故障都靠退出码发现 | — | NFR-1、NFR-15；原 PD-16 的一部分 | I8 |
| AD-37 | 通知用 SNS 发邮件（topic `oxs-alerts`），手机推送用邮件 App 的通知；预算用 AWS Budgets（budget `oxs-monthly`） | 不需要第三方推送服务 | 第三方推送服务 | NFR-14、NFR-16、AD-21、AD-22；原 PD-17 | I8 |
| AD-38 | ib-gateway 换新版本时先停旧的再起新的（ECS 的 minimumHealthyPercent = 0）；只在收盘后发布 | 同一 IBKR 用户名只能有一个会话，新旧 container 不能同时登录；收盘后短暂断开可以接受 | 先起新的再停旧的 | AD-3、AD-18；原 PD-18 | I10 |
| AD-39 | 出问题时回滚：把 task definition 的版本号改回上一个 | 有了 AD-31、AD-32，每个版本都能指回去 | — | AD-31、AD-32；原 PD-19 | I10 |
| AD-40 | 不做监控面板，有 alarm 就够 | 只有 Quant Developer 一个人处理问题 | CloudWatch dashboard | NFR-15；原 PD-23 | I8 |
| AD-41 | Region 用 eu-west-2（London） | 团队和交易都在英国运行 | — | 原 PD-3 | I1、I2、I9 |
| AD-42 | prod 账号 ID `444533562476`；现在不用 AWS Organizations，dev 账号开出来时再建，届时登录方式换成 IAM Identity Center | 三人团队、只有一个账号；以后加入 Organizations 不影响账号里已有的资源 | 现在就建 Organizations | NFR-11、NFR-20、AD-17；原 PD-2 | I9 |
| AD-43 | ib-gateway image 用社区做好的 image（IB Gateway + IBC + Xvfb），按 digest 固定版本，复制到我们的 ECR `ib-gateway` 再运行；升级 = 复制新版本到 ECR，按 AD-38 收盘后发布 | 让 IB Gateway 在没有人、没有屏幕的 container 里自动登录、处理弹窗和重启，社区项目已经做好；复制到 ECR 后版本固定，不依赖外部仓库 | 自己写 Dockerfile；ECS 直接从社区仓库拉 | AD-2、AD-31、AD-38；原 PD-9 | I10 |
| AD-44 | 社区 image 用 `gnzsnz/ib-gateway`（GitHub `gnzsnz/ib-gateway-docker`），用 stable 系列；第一次复制到 ECR 时记下版本和 digest | 维护最活跃，跟着 IBKR 版本更新，专为没人值守的 container 设计；image 版本号和 IB Gateway 版本号对应 | 其他社区 image；自己写 Dockerfile | AD-43；原 PD-24 | I3、I10 |
| AD-45 | ib-gateway 每天 16:05（芝加哥时间）重启，由 IBC 在 container 里重启 IB Gateway（gnzsnz 的 `AUTO_RESTART_TIME`），不停 ECS task | 16:05 在 CME 每日休市（16:00–17:00）里：调仓时间点都在开市时间，16:05 也避开了 performance（16:15）、data_update（16:45）；IBC 的重启不用重新批准 2FA，所以 2FA 仍是每周一次 | ECS 每天停掉 task 再起新的（每次都是新登录，真钱账户每天都要批准 2FA） | AD-3、NFR-5、AD-23；原 PD-13 | I1、I3、I4、I8 |
| AD-46 | 其余 alarm：ib-gateway task 停止的 ECS 事件马上通知（Gateway 掉线）；data_update 24 小时内没有成功日志就 alarm；调仓每天检查一次，有调仓的日子没有成功日志就 alarm | ECS 事件规则和日志过滤器不收钱，每个 alarm 每月约 $0.10；精确到每个调仓时间点要另写检查程序，第一版不值得 | 每个调仓时间点单独检查 S3 的运行审计 | NFR-1、NFR-3、NFR-15、AD-36、AD-37；原 PD-16 | I8 |

### 3.2 建议和待定

按应该决定的先后排列：前面的会挡住后面的。

| ID | 待定的事 | 状态 | 建议 | 什么时候必须定 | 图 |
|---|---|---|---|---|---|
| PD-4 | Quant Developer 的 IAM 用户的权限范围 | 待定 | — | 部署 S3 bucket 之前 | I6 |
| PD-12 | oxs-live 的规格 | 待定 | 先猜一个值，部署后按用量调整 | 写计算部分的 CDK 之前 | I3 |
| PD-20 | 发布前要通过哪些检查 | 待定 | — | 用真实资金之前 | I10 |
| PD-21 | 事故处理步骤：账本按版本恢复、Gateway 长时间连不上 | 待定 | — | 用真实资金之前（NFR-7） | I7、I8 |
| PD-22 | daily_sim 的触发方式和 task definition | 待定 | — | 和其他事无关，随时 | I3、I7 |

## 4. 故障模式

故障模式指每种出错的情况下，系统会怎样、怎么发现、怎么恢复。"待定"的地方见第 3.2 节。

| 故障 | 影响 | 系统怎么做 | 怎么发现 | 怎么恢复 | 依据 |
|---|---|---|---|---|---|
| Gateway 掉线或没登录（含 2FA 没批准） | 这一轮不能调仓 | task 连不上，报错退出（返回 2），不下单 | 退出码 alarm（AD-36） | 批准 2FA 或等 Gateway 重启；10 分钟窗口内可以手动重跑，过了就跳过这一轮 | NFR-1、NFR-5、AD-24 |
| 一个 AZ 故障 | Gateway 断开几分钟 | ECS 在另一个 AZ 的 subnet 重启 Gateway，域名自动指向新 IP；新 task 启动在另一个 subnet | Gateway 掉线 alarm（AD-46） | 自动 | NFR-4、AD-6 |
| rebalance、performance 运行中出错 | 这一轮没完成 | 照样上传文件、写审计、删锁，返回 2 | 退出码 alarm | 同一个调仓时间点重新运行，不会重复下单 | NFR-1 |
| task 被正常停止（ECS 发 SIGTERM） | 这一轮没完成 | 照样上传文件、删锁，返回 143 | 退出码 alarm | 同上 | AD-15 |
| task 被强制杀掉（SIGKILL），锁没删 | 这个策略最多 60 分钟内的运行都直接退出（返回 1），这段时间里的调仓时间点会错过 | 锁 60 分钟后自动过期 | 退出码 alarm | 自动；急的话人工删 `_meta/lock` | AD-15、AD-24 |
| EventBridge 没有触发 | 这一轮没跑 | — | "调仓没有运行审计"alarm（AD-46） | 手动运行 | NFR-1 |
| data_update 失败 | 当天的共享数据没更新 | 每一步幂等 | data_update 没跑完的提醒 | 第二天整体重跑；调仓前 oxs-live 自己合并当天下载的数据 | NFR-3 |
| S3 不通 | task 拿不到锁 | task 不运行；`status`、`halt`、`flatten` 用本机记录照样能用 | 退出码 alarm | 等 S3 恢复 | — |
| 账本误删或损坏 | 可能重复下单，或缺记录 | — | 人工发现 | 先停用这个策略的 schedule，再按 S3 的旧版本恢复（步骤见 PD-21） | NFR-6、NFR-7、AD-12 |
| 部署出错 | 新 task 启动失败或行为不对 | — | 退出码 alarm | 回滚（AD-39） | AD-18 |
| 每月费用超出 | 超预算 | — | 超过 $30 的 budget alert | 查看哪个资源超了 | NFR-14 |
| AWS 账号被盗或被封 | bucket 和数据可能一起没有 | MFA 降低被盗的概率 | — | MVP 没有账号外的备份，风险暂时接受 | NFR-8、AD-20 |

## 5. 视图

视图按视角分成 5 组。连线标号表在每张图的图例里，其他表格在下面各图的说明里。

| 组 | 图 | 回答的问题 | 对应的 infra 代码 |
|---|---|---|---|
| 总览 | I1 总览 | 线上跑着什么、在哪里、怎么连？ | — |
| 结构 | I2 网络拓扑与路由 | 有哪些网络、subnet 和出口，每个 ECS service、task 挂在哪里；名字怎么解析成地址，流量走哪个出口？ | `oxs-network` |
| 结构 | I3 计算与调度 | 每个 ECS service、task 用什么规格和 image 运行，谁在什么时间启动它？ | `oxs-compute`、`oxs-schedule` |
| 行为 | I4 网络流量路径 | 一次 rebalance 运行里，每个请求走哪个出口、用什么协议？ | — |
| 横切关注点 | I5 网络安全 | 谁能连谁、被什么挡住、每段连接是否加密？ | `oxs-network` |
| 横切关注点 | I6 身份与密钥 | 每个 role 能访问什么，密钥存在哪里、怎么交给 container，存下来的数据怎么加密？ | `oxs-identity` |
| 横切关注点 | I7 存储 | S3 bucket 怎么配置，谁从哪条路读写，哪些文件丢了不能重建？ | `infra/storage_stack.py` |
| 运维 | I8 运维与可观测性 | 运行中看什么，出错时谁知道、按什么步骤处理？ | `oxs-ops` |
| 构建与发布 | I9 环境与 stack | 每个 CDK stack 建哪些资源，stack 之间谁依赖谁？ | `infra/app.py` |
| 构建与发布 | I10 发布流程 | 代码从仓库到正在运行的 task 要经过哪些步骤？ | Dockerfile、本机构建（AD-30） |

### 5.1 结构

#### I2 网络拓扑与路由

每个 ECS service 和 task 的网络配置相同：subnet = public subnet a、b（ECS 自己挑一个），`assignPublicIp = ENABLED`（AD-8）。

图上 ECS cluster `oxs` 到两个 subnet 的虚线表示 task 可以落的位置，不表示 task 同时在两个 AZ 运行：

- **Scheduled Tasks**：EventBridge Scheduler 每次调用 `RunTask` 启动 1 个独立的 task，task 跑完就退出，不由 ECS service 管理。
- **ECS Service `ib-gateway`**：desired count = 1，任何时候只有 1 个 ib-gateway task；task 停了，ECS 会补启一个新的。这是单实例自动恢复，不是两个 AZ 同时运行的多活（AD-3）。
- **Placement**：每个 task 每次启动只在一个 subnet 里建一块新 ENI。一个 AZ 故障时，ECS 在另一个 AZ 的 subnet 补启 ib-gateway，断开几分钟（NFR-4）。
- **Private IP**：新 ENI 的 private IP 由 subnet 分配，可能和上一次不同，不能指定。ECS service 每次启动 task 后，通过 Cloud Map 把 `ib-gateway.oxs.local` 的 A record 改成新 IP（Ⓚ，TTL 10 秒），task 按域名连接（AD-6）。

![I2 网络拓扑与路由](I2-network-topology.svg)

#### I3 计算与调度

一次临时 task 从开始到结束（oxs-live、oxs-data-update 相同；data_update 不拿策略的 task lock，公有 gold 有自己的写锁）：

| 顺序 | 做什么 |
|---|---|
| 1 | ㉘.1 EventBridge 启动 task，Fargate 拉 image，注入环境变量 ㉘.2 |
| 2 | ㉘.5 建 `_meta/lock`（被占用就退出，返回 1），从 S3 取回 `records/`；config 用 image 里的 |
| 3 | 运行命令；行情数据直接读写 S3 上的公有 gold；策略 task 50 分钟后自己停止，data_update 没有时间限制 |
| 4 | ㉙ 成功、失败都上传文件、写运行审计、删 `_meta/lock`；出错返回 2 |
| 5 | task 退出，Fargate 清空磁盘 |

![I3 计算与调度](I3-compute-scheduling.svg)

### 5.2 行为

#### I4 网络流量路径

![I4 网络流量路径](I4-traffic-flow.svg)

### 5.3 横切关注点

#### I5 网络安全

| security group | inbound | outbound |
|---|---|---|
| sg-ib-gateway | 只允许来源 = sg-oxs-task，TCP 4002（paper）、4001（live） | 全部放行（连 IBKR、ECR、Secrets Manager、CloudWatch Logs） |
| sg-oxs-task | 无 | 全部放行（连 ib-gateway、ECR、SSM、S3、CloudWatch Logs） |

encryption in transit：到 AWS service 和 IBKR 的连接都是 TLS；Ⓖ TWS API 是明文 TCP，只在 VPC 内走，靠 sg-ib-gateway 只放行 sg-oxs-task 保护。

![I5 网络安全](I5-network-security.svg)

#### I6 身份与密钥

密钥和连接设置都在 container 启动前由 Fargate 用 task execution role 读取、作为环境变量注入，不用本机的环境变量文件；代码运行时不能读 Secrets Manager。

| 内容 | 存在哪里 | 是否机密 | 注入给谁 |
|---|---|---|---|
| IBKR 用户名、密码（IBKR 没有 API key） | Secrets Manager，1 个 secret | 是 | ib-gateway |
| `IBKR_*_ACCOUNT_ID` / `_HOST` / `_PORT` / `_CLIENT_ID` | SSM Parameter Store standard parameter | 否 | oxs-live、oxs-data-update |
| `OXS_S3_BUCKET` | task definition 的环境变量 | 否 | oxs-live、oxs-data-update |

| 资源 | encryption at rest |
|---|---|
| S3 bucket | SSE-S3（AD-11） |
| Secrets Manager | AWS managed KMS key `aws/secretsmanager` |
| CloudWatch Logs | 默认加密 |

![I6 身份与密钥](I6-identity-secrets.svg)

#### I7 存储

| 配置 | 值 |
|---|---|
| bucket 名 | `oxs-s3-bucket-1213`，写在 `infra/cdk.json`；部署后不能改，改了会新建一个空 bucket |
| versioning | 开启 |
| 加密 | SSE-S3（AD-11） |
| 公开访问 | 全部禁止；只接受 HTTPS |
| 删除 | 删 stack 时保留 bucket 和数据；stack 开启 termination protection |
| storage class | 全部 Standard：文件小，S3 默认不把 128 KB 以下的对象转到便宜的类别 |
| lifecycle rules | 没传完的 multipart upload 7 天后清理；`gold/`、`feature/` 被覆盖的旧版本 30 天后删除（D3.2） |

![I7 存储](I7-storage.svg)

### 5.4 运维

#### I8 运维与可观测性

出错时系统怎么做见第 4 节。

![I8 运维与可观测性](I8-operations.svg)

### 5.5 构建与发布

#### I9 环境与 stack

![I9 环境与 stack](I9-environments-stacks.svg)

#### I10 发布流程

![I10 发布流程](I10-delivery.svg)

## 6. 费用

费用指每月要付的钱，按 us-east-1 的价格估算；Region 已定为 eu-west-2（AD-41），按 London 的价格还没重新核算。

| 项目 | 每月 |
|---|---|
| ib-gateway 的 Fargate（x86_64，常驻） | 0.5 vCPU / 2 GB 约 $21；1 vCPU / 2 GB 约 $36；选 0.5 vCPU / 2 GB（AD-33） |
| ib-gateway 的 public IPv4（常驻） | 约 $3.6 |
| oxs task 的 Fargate 和 public IPv4（每次只跑几分钟） | 不到 $1 |
| Cloud Map private DNS namespace（含一个 Route 53 private hosted zone） | 约 $0.6 |
| Secrets Manager（1 个 secret） | 约 $0.4 |
| S3、ECR 存储、CloudWatch Logs | 按用量，预计几美元 |
| SSM standard parameter、Internet Gateway、S3 gateway endpoint、route table、security group | 免费 |
| **合计** | Gateway 用 0.5 vCPU 时约 $27–30，接近 NFR-14 的 $30 alarm 线 |

最大的一项是常驻的 ib-gateway。成本超标时，先看 Gateway 的规格。

## 7. 写法约定

- **编号**：图上的步骤编号（例如 ㉘.2、⑩）和 C4 的 [workspace.dsl](../C4_System_architecture/workspace.dsl) 是同一套编号、同一个含义；拉 image、写日志、DNS 查询是 ECS 和 VPC 自己做的事，C4 不画，所以没有编号。用到步骤编号的图，图例里列出这些编号的含义，行在 [common/steps.iuml](common/steps.iuml) 里定义，名字抄 [registry.md](../D4_Data_architecture/registry.md) R4。
- **连线标号**：线上的圈字母（Ⓐ–Ⓞ）是连接的标号，每个标号是一种连接（从谁到谁、走哪个出口、用什么协议），在 [common/links.iuml](common/links.iuml) 里定义一次，本文件夹的图共用。每张图的图例只列这张图用到的行；一条线上写几个标号，就有几种连接走这条线。用圈字母不用圈数字，是为了不和 C4 的步骤编号混用。
- **未定义**：橙色点线框表示第 3.2 节里"建议"或"待定"的事。决定之后，把它移到第 3.1 节，并在图上改成实线框。
- **文字颜色**：图上红色是 AWS service（ECS、S3、IAM），紫色是 AWS 资源类型和概念（task、security group、public IP），蓝色是我们的任务、服务、命令（`oxs-live`、`performance`），绿色是我们给 AWS 资源起的名字（`sg-oxs-task`、`oxs-s3-bucket-1213`）。颜色由 `$aws`、`$awst`、`$job`、`$res` 四个函数给出，定义在 [render/text-colors.iuml](../C4_System_architecture/render/text-colors.iuml)，C4、D4 的图用同一套。
- **换行**：方框里的文字不自动换行（`common/style.iuml` 关掉了 awslib14 的自动换行），每行在意思完整的地方手动写 `\n`，一行不超过约 28 个汉字。
- **标号都有解释**：图上出现的每个连线标号、步骤编号，都要在这张图上方的图例表里找得到。
- **资源清单**：每张图的图例最上面列出这张图里出现的、我们创建的 AWS 资源，行在 [common/resources.iuml](common/resources.iuml) 里定义一次；I1 和 I9 列出全部行，和第 1 节的表一致。I1 的资源清单放在图的下方（`caption`），图例只放连线标号。
- **表格**：图例里只放资源清单、连线标号表和步骤编号表；其他表格放在本 README，方便搜索和看 diff。
- **决策的依据**：新增一个决策时，在第 3 节写明它满足哪一条 NFR；和 NFR 冲突时标"冲突"，不直接改设计。

## 8. 修改和重新生成

改了 `infra/` 的代码，或者改了环境、subnet、出口、security group、role、密钥、存储配置、alarm、发布流程时：

1. 先改第 3 节的决策。
2. 按第 5 节的表改对应的 `.puml`。
3. 在仓库根目录运行 `make infra-diagrams`。

`common/style.iuml` 是所有图共用的颜色和 AWS 图标；`common/links.iuml` 是共用的连线标号，新增一种连接时先在这里加一行，再在用到它的图的图例里加上；`common/resources.iuml` 是共用的资源清单，新建或改名一种 AWS 资源时先改这里，再同步第 1 节的表，并把新名字加进 C4 的 [render/text-colors.py](../C4_System_architecture/render/text-colors.py) 的术语表（C4 的图按这张表上色）。`common/steps.iuml` 是图上用到的 C4 步骤编号，R4 改了步骤名字或编号时同步改这里。container 之间的数据流也变了时，同步改 C4 的 workspace.dsl。
