# I4 身份

本文件讲身份 domain：task role、task execution role、EventBridge Scheduler 和 Lambda 的 role，人用什么身份进 AWS，谁用哪个 IBKR 用户名。CDK 代码在 `infra/identity_stack.py`；`oxs-scheduler` 在 `infra/compute_stack.py`，Lambda 的 role 在 `infra/monitoring.py`。

AD、NFR、PD 编号（决策、非功能需求、待定）和故障模式见上一级的 [Infra README](../README.md)；7 个 domain 怎么连在一起见 [I0 AWS 总览](../I0-aws-overview.svg)。

本文件分为 4 节：

1. IAM role：每个 role 给谁用、能做什么、不能做什么
2. AWS 账号与权限：三个人各用哪个 IAM 用户、能做什么
3. IBKR 用户名：谁用哪个 IBKR 用户名
4. 资源：从 cdk synth 生成的资源表

## 1. IAM role

IAM role 指 AWS 里给 container、AWS service 用的身份，每个 role 只能访问列出的资源（AD-10）。

| IAM role | 谁用 | 能做什么 | 不能做什么 |
|---|---|---|---|
| task execution role `oxs-task-execution` | Fargate 启动 container 时用（oxs-live、oxs-data-update、oxs-research、ib-gateway） | (1) 从 ECR 拉 `oxs`、`oxs-agent`、`ib-gateway` image<br>(2) 读 SSM 里的 IBKR 连接设置（Ⓒ）<br>(3) 读 SSM SecureString 里的 IBKR 用户名、密码，只给 ib-gateway（Ⓓ）<br>(4) 往 CloudWatch Logs 写日志 | — |
| task role `oxs` | oxs-live 的代码运行时用 | 读写 S3 的 `providers/`、`gold/`（调仓前增量更新数据）、`strategy/`、`accounts/`，读 `feature/`；能列出桶里的文件名（Ⓗ，AD-10） | 不能写 `feature/`、`research/`；不能读 SSM |
| task role `oxs-data-update` | oxs-data-update 的代码运行时用 | 读写 S3 的 `providers/`、`gold/`、`feature/`、`research/news/`；能列出桶里的文件名（Ⓗ，AD-10） | 不能读写 `strategy/`、`accounts/`；不能读 SSM |
| task role `oxs-research` | oxs-research 的代码运行时用 | (1) 读写 S3 的 `research/`，读 `providers/fed/` 和 `gold/`（只读，PR 11）；能列出桶里的文件名，这样没有的文件读成没有，不是没权限（Ⓗ，AD-63）<br>(2) 调用 Bedrock 的 Amazon Nova Micro（`bedrock:InvokeModel`，只限 `amazon.nova-micro-v1:0` 的 foundation model ARN，Ⓢ，AD-61）<br>(3) 发送 trace：`xray:PutTraceSegments`，和只限 log group `/aws/bedrock-agentcore/runtimes/oxs-research` 的 `logs:CreateLogStream`、`logs:PutLogEvents`（Ⓤ，AD-67） | 不能读写 `strategy/`、`accounts/`；不能读 SSM |
| task role `ib-gateway` | ib-gateway | 无（不访问任何 AWS 资源） | — |
| EventBridge Scheduler 的 IAM role `oxs-scheduler` | EventBridge Scheduler | (1) 启动 oxs-live、oxs-data-update、oxs-research 的 task（`ecs:RunTask`，和限定在它们的 role 的 `iam:PassRole`，AD-26）<br>(2) 改 ib-gateway 的 desired count（`ecs:UpdateService`），按窗口启停 Gateway（AD-55） | — |
| Lambda 的 IAM role `oxs-cost-stop` | Lambda `oxs-cost-stop`（AD-47） | (1) 列出、停用 schedule group `oxs-live-sg`、`oxs-research-sg` 里的 schedule；停用时要把 `oxs-scheduler` 交回给 schedule（`iam:PassRole`）<br>(2) 把 ib-gateway 的 desired count 改成 0（`ecs:UpdateService`）<br>(3) 往 CloudWatch Logs 写自己的日志 | 不能删除任何资源 |
| Lambda 的 IAM role `oxs-research-stop` | Lambda `oxs-research-stop`（AD-65） | (1) 列出、停用 schedule group `oxs-research-sg` 里的 schedule；停用时要把 `oxs-scheduler` 交回给 schedule（`iam:PassRole`）<br>(2) 往 CloudWatch Logs 写自己的日志 | 不能删除任何资源；不能改 `oxs-live-sg` 和 ib-gateway |

![I4 身份](I4-identity.svg)

## 2. AWS 账号与权限

AWS 账号与权限指每个人用哪个 IAM 用户登录 AWS、能看和能改什么。三个人登录的是同一个 AWS 账号，每人一个 IAM 用户，不共用（AD-29）。现在不用 AWS Organizations，IAM Identity Center 在开 dev 账号时再用（AD-42）。谁用哪个用户名、能访问什么见下图 I4-2。

![I4-2 AWS 账号与权限](I4-2-aws-users.svg)

| 谁 | username | IAM group | 用来做什么 | 状态 |
|---|---|---|---|---|
| llx（Ops） | `oxs-deployer` | 无 | `cdk deploy`、启停任务、本机回测读 S3 | 在用 |
| zsj（Account Owner、Researcher & PM） | `oxs-zsj` | `oxs-founder`、`oxs-hypothesis-reviewer` | 看全部内容，写回对假设的决定 | 已创建，等验收 |
| gsh（Risk & Trader） | `oxs-gsh` | `oxs-founder` | 看全部内容 | 已创建，等验收 |
| llx | root 账号 | — | 不用于日常操作（AD-19） | 在用 |

三个人都是 founder，都能看全部内容，只有 `oxs-deployer` 能修改。zsj 和 gsh 的 IAM group 和用户都已创建，等三个人验收（AD-70），两个人只差一项：对假设的决定只有 zsj 能写。

| 能访问什么 | `oxs-deployer` | `oxs-zsj` | `oxs-gsh` |
|---|---|---|---|
| CloudWatch 的 dashboard、metric、alarm 和日志 | 读写 | 只读 | 只读 |
| S3 的全部文件，包括 `fund_record/` 里的真实基金和投资人 | 读写 | 只读 | 只读 |
| S3 `research/hypothesis_review/`：对假设的决定 | 读写 | 读写，不能删除 | 只读 |
| ECS、EventBridge Scheduler、IAM 等其他资源的设置 | 读写 | 只读 | 只读 |
| 账单和费用 | 读写 | 只读 | 只读 |
| SSM 参数的值：IBKR 用户名、密码和连接设置 | 读写 | 无 | 无 |
| 部署、启停任务、改 IAM | 读写 | 无 | 无 |
| 自己的密码 | 读写 | 读写 | 读写 |

图和表里看不出的规则如下：

- **MFA**：root 账号必须开 MFA（AD-19）；IAM 用户的登录要求以后再定（PD-4）。
- **IBKR 密码不能看**：这是"什么都能看"的唯一例外。读到密码就能登录 IBKR 下单，等于能修改。AWS 自带的 `ReadOnlyAccess` 能读 SSM 参数的值，所以另加一条禁止（AD-70）；参数的名字仍能看到。
- **不发 access key**：在本机运行命令时用 `aws login` 登录，不创建长期的 access key。
- **`oxs-deployer` 的权限**：现在挂的是 `AdministratorAccess`，要不要收窄还没定（PD-4）。

## 3. IBKR 用户名

IBKR 用户名在 IBKR 里管理，不是 AWS 身份。prod 是 Account Owner 的 IBKR 账户，按用途分五个用户名；dev 是 Developer 的 IBKR 账户，有两个用户名。同一用户名同时只能登录一处（AD-3、AD-56）。IB Gateway 用的自动交易用户名、prod paper 用户名，密码存在 [I5 安全](../I5_Security/README.md) 的 SSM SecureString 里。谁用哪个用户名见下图 I4-1（2026-12-28 从 C1 移来）。

![I4-1 IBKR 用户名](I4-1-ibkr-usernames.svg)

## 4. 资源

资源指本 domain 在 AWS 里实际建出的每个资源，包括每个 role 和挂在它上面的 policy。表由 `make infra-resources` 先运行 `cdk synth`，再用 [render/resources.py](../render/resources.py) 读 `infra/cdk.out` 的 CloudFormation template 生成，和部署的资源一致；名字以这张表为准。

<!-- resources:start -->
本表由 `make infra-resources` 从 `cdk synth` 的 CloudFormation template 生成，共 19 个资源，不要手改。

| AWS service | 资源类型 | 名字 | 主要设置 | CDK 文件 |
| --- | --- | --- | --- | --- |
| IAM | Group | `oxs-founder` | AWS 自带的 policy：ReadOnlyAccess、SignInLocalDevelopmentAccess、IAMUserChangePassword | `infra/identity_stack.py` |
| IAM | Group | `oxs-hypothesis-reviewer` | AWS 自带的 policy：无 | `infra/identity_stack.py` |
| IAM | Policy | `CostStopRole/DefaultPolicy/Resource` | 挂在 oxs-cost-stop；ecs:UpdateService、iam:PassRole、scheduler:GetSchedule、scheduler:ListSchedules、scheduler:UpdateSchedule、sns:Publish | `infra/monitoring.py` |
| IAM | Policy | `DataRole/DefaultPolicy/Resource` | 挂在 oxs-data-update；s3:Abort*、s3:DeleteObject*、s3:GetBucket*、s3:GetObject*、s3:List*、s3:PutObject、s3:PutObjectLegalHold、s3:PutObjectRetention、s3:PutObjectTagging、s3:PutObjectVersionTagging | `infra/identity_stack.py` |
| IAM | Policy | `ExecutionRole/DefaultPolicy/Resource` | 挂在 oxs-task-execution；ssm:GetParameters | `infra/identity_stack.py` |
| IAM | Policy | `FounderGroup/DefaultPolicy/Resource` | 挂在 oxs-founder；拒绝 ssm:GetParameter* | `infra/identity_stack.py` |
| IAM | Policy | `ResearchRole/DefaultPolicy/Resource` | 挂在 oxs-research；bedrock:InvokeModel、logs:CreateLogStream、logs:PutLogEvents、s3:Abort*、s3:DeleteObject*、s3:GetBucket*、s3:GetObject*、s3:List*、s3:PutObject、s3:PutObjectLegalHold、s3:PutObjectRetention、s3:PutObjectTagging、s3:PutObjectVersionTagging、xray:PutTraceSegments | `infra/identity_stack.py` |
| IAM | Policy | `ResearchStopRole/DefaultPolicy/Resource` | 挂在 oxs-research-stop；iam:PassRole、scheduler:GetSchedule、scheduler:ListSchedules、scheduler:UpdateSchedule、sns:Publish | `infra/monitoring.py` |
| IAM | Policy | `ReviewerGroup/DefaultPolicy/Resource` | 挂在 oxs-hypothesis-reviewer；s3:PutObject | `infra/identity_stack.py` |
| IAM | Policy | `SchedulerRole/DefaultPolicy/Resource` | 挂在 oxs-scheduler；ecs:RunTask、ecs:UpdateService、iam:PassRole | `infra/compute_stack.py` |
| IAM | Policy | `TaskRole/DefaultPolicy/Resource` | 挂在 oxs；s3:Abort*、s3:DeleteObject*、s3:GetBucket*、s3:GetObject*、s3:List*、s3:PutObject、s3:PutObjectLegalHold、s3:PutObjectRetention、s3:PutObjectTagging、s3:PutObjectVersionTagging | `infra/identity_stack.py` |
| IAM | Role | `ib-gateway` | 给 ecs-tasks 用 | `infra/identity_stack.py` |
| IAM | Role | `oxs` | 给 ecs-tasks 用 | `infra/identity_stack.py` |
| IAM | Role | `oxs-cost-stop` | 给 lambda 用 | `infra/monitoring.py` |
| IAM | Role | `oxs-data-update` | 给 ecs-tasks 用 | `infra/identity_stack.py` |
| IAM | Role | `oxs-research` | 给 ecs-tasks 用 | `infra/identity_stack.py` |
| IAM | Role | `oxs-research-stop` | 给 lambda 用 | `infra/monitoring.py` |
| IAM | Role | `oxs-scheduler` | 给 scheduler 用 | `infra/compute_stack.py` |
| IAM | Role | `oxs-task-execution` | 给 ecs-tasks 用 | `infra/identity_stack.py` |
<!-- resources:end -->
