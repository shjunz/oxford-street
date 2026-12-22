# Infra Architecture 基础设施架构

本文件讲 Oxford Street 的程序在 AWS 上**怎么运行**。程序怎么分见 C4（[workspace.dsl](../C4_System_architecture/workspace.dsl)，哪个代码包跑在哪个节点上见 [C2-deployment-ibkr.svg](../C4_System_architecture/C2-deployment-ibkr.svg)）；数据怎么流、桶里的路径和保留规则见 D4（[D3.1](../D4_Data_architecture/D3_physical/D3-1-storage-layout.svg)、[D3.2](../D4_Data_architecture/D3_physical/D3-2-retention.svg)）。

除了 S3 桶（`infra/storage_stack.py`），这里的设计都还没部署，部署在 PR 5 做（见 [PR 计划](../src_next_update/2026_12_13_pr_plan.md)）。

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

每个交易日，EventBridge Scheduler 按策略的调仓时间、收盘后、休市后各启动一次临时的 ECS Fargate 任务。任务跑几分钟：从 S3 取回上次的记录，经常驻的 ib-gateway 服务连 IBKR 读账户、下单，再把记录存回 S3，然后停止。ib-gateway 一直登录 IBKR，是唯一常驻的部分。所有数据和运行记录都在一个 S3 桶里；回测和部署在 Quant Developer 本机做。

![I1 总览](I1-overview.svg)

## 2. 约束和非功能需求

非功能需求指设计要满足的目标，2026-12-22 定下。第 3 节的每个决策都要能追溯到这里的某一条；设计和某一条冲突时，在第 3 节标"冲突"。

### 2.1 环境

| 环境 | IBKR 账户 | 在哪运行 | AWS 账号 | 选法 |
|---|---|---|---|---|
| prod | Account Owner 的账户（先 paper，再真实资金） | AWS | prod 账号 | `cdk -c env=prod` |
| dev | Quant Developer 的账户（paper） | 本机；以后部署到 AWS 时另开一个账号 | — | `cdk -c env=dev` |

### 2.2 非功能需求

| ID | 类别 | 要求 |
|---|---|---|
| NFR-1 | 可用性 | 一个调仓时间点没跑成可以接受；30 分钟内可以重试，超过就跳过这一轮并告警 |
| NFR-2 | 可用性 | performance 某天没跑，第二天补跑 |
| NFR-3 | 可用性 | data_update 某天失败，第二天整体重跑，只发提醒 |
| NFR-4 | 可用性 | 一个 AZ 故障时，Gateway 在另一个 AZ 重启、断开几分钟可以接受，不做多活 |
| NFR-5 | 可用性 | 接受每周在 IBKR Mobile 手动批准一次 2FA；批准前不下单 |
| NFR-6 | 数据 | IBKR 账本（订单、成交、净值、持仓）RPO = 0，不能丢 |
| NFR-7 | 数据 | 账本损坏或误删后，下一个调仓时间点之前恢复（RTO）；恢复前停用这个策略的规则 |
| NFR-8 | 数据 | MVP 不做账号外的备份，用真实资金前再定 |
| NFR-9 | 数据 | 日志保留 30 天；S3 上的运行记录永久保留，不加对象锁 |
| NFR-10 | 安全 | 个人或家庭账户，没有合规要求 |
| NFR-11 | 安全 | 只有 Quant Developer 进 AWS |
| NFR-12 | 安全 | 接受 public subnet 加公网 IP、只靠安全组挡入站 |
| NFR-13 | 安全 | 所有进 AWS 的人（含 root）都必须开 MFA |
| NFR-14 | 成本 | AWS 每月上限 $50，超过 $30 告警 |
| NFR-15 | 运维 | 只有 Quant Developer 处理问题；交易时段 30 分钟内看告警 |
| NFR-16 | 运维 | 告警发邮件加手机推送，不打电话 |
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
| AD-1 | 只用 ECS Fargate：临时任务加一个常驻服务，不管服务器 | 任务每次只跑几分钟；不用打补丁、不用管主机 | 一台常驻 EC2 跑所有东西 | PR 计划 | I3 |
| AD-2 | oxs 镜像 ARM64（Graviton）；ib-gateway 镜像 x86_64 | Graviton 更便宜；IBKR 只有 x64 安装包 | 全部 x86_64 | PR 计划 | I3、I10 |
| AD-3 | ib-gateway 是 desired count = 1 的 ECS service，每天收盘后重启 | 同一 IBKR 用户名同时只能有一个会话；IB Gateway 本身每天要重启一次，定在收盘后才不会撞上调仓 | 主备两个 Gateway（同一用户名做不到） | NFR-4 | I3 |
| AD-4 | 一个 VPC，两个 AZ 各一个 public subnet，没有 private subnet 和 NAT Gateway；入站靠安全组挡住 | 省 NAT 的钱；任务只需要出站 | private subnet + NAT Gateway（每月约 $32 起）；每个 AWS 服务一个 interface endpoint（每个每月约 $7） | NFR-12、NFR-14 | I2、I5 |
| AD-5 | S3 走 S3 gateway endpoint；其余出站经 Internet Gateway | gateway endpoint 免费，S3 流量不出 AWS 网络 | 全部经 Internet Gateway | 成本 | I2 |
| AD-6 | ib-gateway 用 Cloud Map 私有域名 `ib-gateway.oxs.local`，TTL 10 秒；SSM 的 `IBKR_*_HOST` 写域名不写 IP | Fargate 每次重启换内网 IP | 内网 NLB 提供固定地址（每月约 $16 起） | 成本 | I2 |
| AD-7 | 安全组规则的来源写安全组，不写 IP 段；sg-ib-gateway 只放行 sg-oxs-task 的 4001 / 4002 | 任务 IP 每次都变 | 按子网网段放行 | — | I5 |
| AD-8 | 服务和任务都设 `assignPublicIp = ENABLED` | 没有 NAT，不开就拉不到镜像 | — | AD-4 | I2、I3 |
| AD-9 | 机密（IBKR 用户名、密码）只放 Secrets Manager，只注入 ib-gateway；不是机密的连接设置放 SSM 标准参数 | 标准参数免费；代码运行时拿不到密码 | 全部放 Secrets Manager（每个每月 $0.4） | 成本 | I6 |
| AD-10 | 执行角色只在启动容器时用；任务角色 oxs 只能读写这一个桶；ib-gateway 的任务角色没有权限 | 最小权限 | 一个角色给所有权限 | — | I6 |
| AD-11 | S3 用 SSE-S3，不用 KMS | `oxs.runtime.storage` 把对象的 ETag 当 MD5 用，KMS 加密后 ETag 不是 MD5 | SSE-KMS | — | I6、I7 |
| AD-12 | 一个桶 `oxs-s3-bucket-1213`：版本控制、禁止公开访问、只接受 HTTPS、删 stack 时保留、stack 开启删除保护 | 账本只存在这里（NFR-6）；版本控制让误删、误写可以按版本恢复 | 每个策略一个桶 | NFR-6 | I7 |
| AD-13 | gold、feature 的旧版本 30 天后删除；strategy、providers 的旧版本永久保留 | gold、feature 能重建；账本不能 | 全部永久保留 | NFR-9 | I7 |
| AD-14 | CloudWatch Logs 每个 log group 保留 30 天；要长期留的记录在 S3 | 日志只用来排查问题 | — | NFR-9 | I3、I8 |
| AD-15 | 策略任务 50 分钟后自己停止；任务锁 60 分钟后自动过期 | 任务被强制停掉、没来得及删锁时，锁最多挡住 60 分钟（`oxs.runtime.task`） | 人工清锁 | NFR-7 | I8 |
| AD-16 | AWS 资源用 AWS CDK（Python）定义，代码在 `infra/` | 和项目同一种语言 | Terraform、手动建 | PR 计划 | I9 |
| AD-17 | 现在只部署 prod；dev 在本机，以后部署到 AWS 时另开账号 | 先跑通 prod；分账号让 dev 碰不到 prod 的数据 | 同一账号分环境 | NFR-20 | I9 |
| AD-18 | 只在周末或收盘后发布 | 发布时 Gateway 可能断开 | 随时发布 | NFR-17 | I10 |
| AD-19 | 所有人（含 root）开 MFA；root 不用于日常操作 | — | — | NFR-13 | I6 |
| AD-20 | MVP 不做跨账号、跨 Region 备份 | 版本控制已能防误删；账号级事故的风险暂时接受 | S3 复制到另一个账号、AWS Backup | NFR-8 | I7 |
| AD-21 | 告警发邮件加手机推送，只发给 Quant Developer | 只有一个人处理 | 打电话 | NFR-15、NFR-16 | I8 |
| AD-22 | 每月预算上限 $50，超过 $30 告警 | — | — | NFR-14 | I8 |
| AD-23 | 真钱账户每周手动批准 2FA；没批准时 Gateway 连不上，任务报错退出、不下单 | IBKR 的要求 | — | NFR-5 | I8 |

### 3.2 建议和待定

按应该决定的先后排列：前面的会挡住后面的。

| ID | 待定的事 | 状态 | 建议 | 什么时候必须定 | 图 |
|---|---|---|---|---|---|
| PD-1 | **冲突**：NFR-1 要求 30 分钟内可以重试，但代码里 `rebalance --submit` 只在调仓时间点之后 `rebalance.window_minutes` 分钟内运行，默认 10 分钟；EventBridge 失败后是否自动重试也没定 | 待定 | 二选一：把 NFR-1 改成 10 分钟；或把默认的 `window_minutes` 改成 30，同时给 EventBridge 设重试 | 启用定时之前 | I3 |
| PD-2 | AWS 账号 ID，是否用 AWS Organizations | 待定 | — | 部署 S3 桶之前 | I9 |
| PD-3 | Region | 待定 | — | 部署 S3 桶之前（桶建好后不能换 Region） | I1、I2、I9 |
| PD-4 | Quant Developer 进 AWS 的方式：IAM Identity Center 还是 IAM 用户，权限范围 | 待定 | IAM Identity Center | 部署 S3 桶之前 | I6 |
| PD-5 | stack 怎么划分、叫什么名字 | 待定 | 网络、身份与密钥、计算、定时、运维各一个 | 写计算部分的 CDK 之前 | I9 |
| PD-6 | 镜像在哪构建：本机还是 CI | 待定 | 先在本机（amd64 镜像用 buildx 模拟构建） | 写计算部分的 CDK 之前 | I10 |
| PD-7 | 镜像 tag 规则 | 建议 | 用 git sha，不用 latest；和 `OXS_GIT_SHA` 一致 | 和 PD-6 一起 | I10 |
| PD-8 | EventBridge 指向 task definition 的哪个版本 | 待定 | 写死版本号，回滚时改回去 | 和 PD-7 一起 | I10 |
| PD-9 | ib-gateway 镜像的来源，IB Gateway 怎么升级 | 待定 | — | 写计算部分的 CDK 之前 | I10 |
| PD-10 | EventBridge Scheduler 的 IAM 角色 | 建议 | 只给 `ecs:RunTask` 和 `iam:PassRole`，限定在这几个 task definition | 写定时部分的 CDK 时 | I6 |
| PD-11 | ib-gateway 的规格 | 建议 | 0.5 vCPU / 2 GB；1 vCPU 每月约 $36，会超过 NFR-14 的告警线（见第 6 节） | 写计算部分的 CDK 之前 | I3 |
| PD-12 | oxs-live 的规格 | 待定 | 先猜一个值，部署后按用量调整 | 写计算部分的 CDK 之前 | I3 |
| PD-13 | ib-gateway 每天重启的具体时间 | 待定 | 已定要避开调仓时间点、performance（16:15）、data_update（16:45） | 写计算部分的 CDK 之前 | I3 |
| PD-14 | 同时运行的程序怎么分 client ID：最多 5 个策略可能同一时间调仓，再加 data_update、status、halt、flatten | 待定 | 每个策略、每种命令各一个固定的 client ID | 第二个策略上线之前 | I3 |
| PD-15 | Secrets Manager 的轮换方式 | 建议 | 手动：IBKR 改密码后更新 secret | 写身份与密钥部分的 CDK 时 | I6 |
| PD-16 | 告警规则：任务退出码不是 0、调仓时间点没有运行审计、data_update 没跑完、Gateway 掉线 | 待定 | 第一版至少要有"退出码不是 0" | 启用定时之前 | I8 |
| PD-17 | 通知和预算告警用哪个服务 | 建议 | SNS 发邮件，手机推送用邮件 App 的通知；预算用 AWS Budgets | 和 PD-16 一起 | I8 |
| PD-18 | ib-gateway 怎么换成新版本 | 建议 | 先停旧的再起新的（ECS 的 minimumHealthyPercent = 0）；发布只在收盘后（AD-18），短暂断开可以接受 | 第一次更新 ib-gateway 之前 | I10 |
| PD-19 | 出问题时怎么回到上一个版本 | 待定 | 有了 PD-7、PD-8，回滚就是把版本号改回去 | 用真实资金之前 | I10 |
| PD-20 | 发布前要通过哪些检查 | 待定 | — | 用真实资金之前 | I10 |
| PD-21 | 事故处理步骤：账本按版本恢复、Gateway 长时间连不上 | 待定 | — | 用真实资金之前（NFR-7） | I7、I8 |
| PD-22 | daily_sim 的触发方式和 task definition | 待定 | — | 和其他事无关，随时 | I3、I7 |
| PD-23 | 监控面板 | 建议 | 不做，有告警就够 | 随时 | I8 |

## 4. 故障模式

故障模式指每种出错的情况下，系统会怎样、怎么发现、怎么恢复。"待定"的地方见第 3.2 节。

| 故障 | 影响 | 系统怎么做 | 怎么发现 | 怎么恢复 | 依据 |
|---|---|---|---|---|---|
| Gateway 掉线或没登录（含 2FA 没批准） | 这一轮不能调仓 | 任务连不上，报错退出（返回 2），不下单 | 退出码告警（PD-16） | 批准 2FA 或等 Gateway 重启；在窗口内重新运行（PD-1） | NFR-1、NFR-5 |
| 一个 AZ 故障 | Gateway 断开几分钟 | ECS 在另一个 AZ 的子网重启 Gateway，域名自动指向新 IP；新任务启动在另一个子网 | Gateway 掉线告警（PD-16） | 自动 | NFR-4、AD-6 |
| rebalance、performance 运行中出错 | 这一轮没完成 | 照样上传文件、写审计、删锁，返回 2 | 退出码告警 | 同一个调仓时间点重新运行，不会重复下单 | NFR-1 |
| 任务被正常停止（ECS 发 SIGTERM） | 这一轮没完成 | 照样上传文件、删锁，返回 143 | 退出码告警 | 同上 | AD-15 |
| 任务被强制杀掉（SIGKILL），锁没删 | 这个策略最多 60 分钟内的运行都直接退出（返回 1） | 锁 60 分钟后自动过期 | 退出码告警 | 自动；急的话人工删 `_meta/lock` | AD-15、PD-1 |
| EventBridge 没有触发 | 这一轮没跑 | — | "调仓时间点没有运行审计"告警（PD-16） | 手动运行 | NFR-1 |
| data_update 失败 | 当天的共享数据没更新 | 每一步幂等 | data_update 没跑完的提醒 | 第二天整体重跑；调仓前 oxs-live 自己合并当天下载的数据 | NFR-3 |
| S3 不通 | 任务拿不到锁 | 任务不运行；`status`、`halt`、`flatten` 用本机记录照样能用 | 退出码告警 | 等 S3 恢复 | — |
| 账本误删或损坏 | 可能重复下单，或缺记录 | — | 人工发现 | 先停用这个策略的规则，再按 S3 的旧版本恢复（步骤见 PD-21） | NFR-6、NFR-7、AD-12 |
| 部署出错 | 新任务启动失败或行为不对 | — | 退出码告警 | 回滚（PD-19） | AD-18 |
| 每月费用超出 | 超预算 | — | 超过 $30 的预算告警 | 查看哪个资源超了 | NFR-14 |
| AWS 账号被盗或被封 | 桶和数据可能一起没有 | MFA 降低被盗的概率 | — | MVP 没有账号外的备份，风险暂时接受 | NFR-8、AD-20 |

## 5. 视图

视图按视角分成 5 组。连线标号表在每张图的图例里，其他表格在下面各图的说明里。

| 组 | 图 | 回答的问题 | 对应的 infra 代码 |
|---|---|---|---|
| 总览 | I1 总览 | 线上跑着什么、在哪里、怎么连？ | — |
| 结构 | I2 网络拓扑与路由 | 有哪些网络、子网和出口，每个服务挂在哪里；名字怎么解析成地址，流量走哪个出口？ | 网络 stack（PD-5） |
| 结构 | I3 计算与调度 | 每个 ECS 服务、任务用什么规格和镜像运行，谁在什么时间启动它？ | 计算、定时 stack（PD-5） |
| 行为 | I4 网络流量路径 | 一次 rebalance 运行里，每个请求走哪个出口、用什么协议？ | — |
| 横切关注点 | I5 网络安全 | 谁能连谁、被什么挡住、每段连接是否加密？ | 网络 stack（PD-5） |
| 横切关注点 | I6 身份与密钥 | 每个角色能访问什么，密钥存在哪里、怎么交给容器，存下来的数据怎么加密？ | 身份与密钥 stack（PD-5） |
| 横切关注点 | I7 存储 | S3 桶怎么配置，谁从哪条路读写，哪些文件丢了不能重建？ | `infra/storage_stack.py` |
| 运维 | I8 运维与可观测性 | 运行中看什么，出错时谁知道、按什么步骤处理？ | 运维 stack（PD-5） |
| 构建与发布 | I9 环境与 stack | 每个 CDK stack 建哪些资源，stack 之间谁依赖谁？ | `infra/app.py` |
| 构建与发布 | I10 发布流程 | 代码从仓库到正在运行的任务要经过哪些步骤？ | Dockerfile、CI（PD-6） |

### 5.1 结构

#### I2 网络拓扑与路由

![I2 网络拓扑与路由](I2-network-topology.svg)

每个服务和任务的网络配置相同：子网 = public subnet a、b（ECS 自己挑一个），`assignPublicIp = ENABLED`（AD-8）。

#### I3 计算与调度

![I3 计算与调度](I3-compute-scheduling.svg)

一次临时任务从开始到结束（oxs-live、oxs-data-update 相同；data_update 不拿策略的任务锁，公有 gold 有自己的写锁）：

| 顺序 | 做什么 |
|---|---|
| 1 | ㉘.1 EventBridge 启动任务，Fargate 拉镜像，注入环境变量 ㉘.2 |
| 2 | ㉘.5 建 `_meta/lock`（被占用就退出，返回 1），从 S3 取回 `records/`；config 用镜像里的 |
| 3 | 运行命令；行情数据直接读写 S3 上的公有 gold；策略任务 50 分钟后自己停止，data_update 没有时间限制 |
| 4 | ㉙ 成功、失败都上传文件、写运行审计、删 `_meta/lock`；出错返回 2 |
| 5 | 任务退出，Fargate 清空磁盘 |

### 5.2 行为

#### I4 网络流量路径

![I4 网络流量路径](I4-traffic-flow.svg)

### 5.3 横切关注点

#### I5 网络安全

![I5 网络安全](I5-network-security.svg)

| 安全组 | 入站 | 出站 |
|---|---|---|
| sg-ib-gateway | 只允许来源 = sg-oxs-task，TCP 4002（paper）、4001（live） | 全部放行（连 IBKR、ECR、Secrets Manager、CloudWatch Logs） |
| sg-oxs-task | 无 | 全部放行（连 ib-gateway、ECR、SSM、S3、CloudWatch Logs） |

传输加密：到 AWS 服务和 IBKR 的连接都是 TLS；Ⓖ TWS API 是明文 TCP，只在 VPC 内网走，靠 sg-ib-gateway 只放行 sg-oxs-task 保护。

#### I6 身份与密钥

![I6 身份与密钥](I6-identity-secrets.svg)

密钥和连接设置都在容器启动前由 Fargate 用执行角色读取、作为环境变量注入，不用本机的环境变量文件；代码运行时不能读 Secrets Manager。

| 内容 | 存在哪里 | 是否机密 | 注入给谁 |
|---|---|---|---|
| IBKR 用户名、密码（IBKR 没有 API key） | Secrets Manager，1 个 secret | 是 | ib-gateway |
| `IBKR_*_ACCOUNT_ID` / `_HOST` / `_PORT` / `_CLIENT_ID` | SSM Parameter Store 标准参数 | 否 | oxs-live、oxs-data-update |
| `OXS_S3_BUCKET` | task definition 的环境变量 | 否 | oxs-live、oxs-data-update |

| 资源 | 静态加密 |
|---|---|
| S3 桶 | SSE-S3（AD-11） |
| Secrets Manager | AWS 管理的 KMS 密钥 `aws/secretsmanager` |
| CloudWatch Logs | 默认加密 |

#### I7 存储

![I7 存储](I7-storage.svg)

| 配置 | 值 |
|---|---|
| 桶名 | `oxs-s3-bucket-1213`，写在 `infra/cdk.json`；部署后不能改，改了会新建一个空桶 |
| 版本控制 | 开启 |
| 加密 | SSE-S3（AD-11） |
| 公开访问 | 全部禁止；只接受 HTTPS |
| 删除 | 删 stack 时保留桶和数据；stack 开启删除保护 |
| 存储类别 | 全部 Standard：文件小，S3 默认不把 128 KB 以下的对象转到便宜的类别 |
| 生命周期规则 | 没传完的分段上传 7 天后清理；`gold/`、`feature/` 被覆盖的旧版本 30 天后删除（D3.2） |

### 5.4 运维

#### I8 运维与可观测性

![I8 运维与可观测性](I8-operations.svg)

出错时系统怎么做见第 4 节。

### 5.5 构建与发布

#### I9 环境与 stack

![I9 环境与 stack](I9-environments-stacks.svg)

#### I10 发布流程

![I10 发布流程](I10-delivery.svg)

## 6. 费用

费用指每月要付的钱，按 us-east-1 的价格估算（Region 还没定，PD-3）。

| 项目 | 每月 |
|---|---|
| ib-gateway 的 Fargate（x86_64，常驻） | 0.5 vCPU / 2 GB 约 $21；1 vCPU / 2 GB 约 $36（PD-11） |
| ib-gateway 的公网 IPv4（常驻） | 约 $3.6 |
| oxs 任务的 Fargate 和公网 IPv4（每次只跑几分钟） | 不到 $1 |
| Cloud Map 私有 DNS 命名空间（含一个 Route 53 私有托管区） | 约 $0.6 |
| Secrets Manager（1 个 secret） | 约 $0.4 |
| S3、ECR 存储、CloudWatch Logs | 按用量，预计几美元 |
| SSM 标准参数、Internet Gateway、S3 gateway endpoint、路由表、安全组 | 免费 |
| **合计** | Gateway 用 0.5 vCPU 时约 $27–30，接近 NFR-14 的 $30 告警线 |

最大的一项是常驻的 ib-gateway。成本超标时，先看 Gateway 的规格。

## 7. 写法约定

- **编号**：图上的步骤编号（例如 ㉘.2、⑩）和 C4 的 [workspace.dsl](../C4_System_architecture/workspace.dsl) 是同一套编号、同一个含义；拉镜像、写日志、DNS 查询是 ECS 和 VPC 自己做的事，C4 不画，所以没有编号。
- **连线标号**：线上的圈字母（Ⓐ–Ⓞ）是连接的标号，每个标号是一种连接（从谁到谁、走哪个出口、用什么协议），在 [common/links.iuml](common/links.iuml) 里定义一次，本文件夹的图共用。每张图的图例只列这张图用到的行；一条线上写几个标号，就有几种连接走这条线。用圈字母不用圈数字，是为了不和 C4 的步骤编号混用。
- **未定义**：橙色点线框表示第 3.2 节里"建议"或"待定"的事。决定之后，把它移到第 3.1 节，并在图上改成实线框。
- **表格**：图例里只放连线标号表；其他表格放在本 README，方便搜索和看 diff。
- **决策的依据**：新增一个决策时，在第 3 节写明它满足哪一条 NFR；和 NFR 冲突时标"冲突"，不直接改设计。

## 8. 修改和重新生成

改了 `infra/` 的代码，或者改了环境、子网、出口、安全组、角色、密钥、存储配置、告警、发布流程时：

1. 先改第 3 节的决策。
2. 按第 5 节的表改对应的 `.puml`。
3. 在仓库根目录运行 `make infra-diagrams`。

`common/style.iuml` 是所有图共用的颜色和 AWS 图标；`common/links.iuml` 是共用的连线标号，新增一种连接时先在这里加一行，再在用到它的图的图例里加上。容器之间的数据流也变了时，同步改 C4 的 workspace.dsl。
