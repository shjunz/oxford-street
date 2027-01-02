# AWS 资源定义（infra）

AWS 资源用 AWS CDK（Python）定义，分成 5 个 stack，每个 stack 部署成一个 CloudFormation stack。设计见 [I 基础设施架构](../docs/3_architecture/Infra_architecture/README.md)，还没做的事见 [llx 的 next_update](../docs/8_Project_Management/code_next_update/llx/next_update.md)。

本文按从业务到技术的顺序分为 5 部分，技术索引附在文末：01. Business Overview、02. Business Workflow、03. Available Resources、04. Daily Operations、05. Current Status & Roadmap。

## 01. Business Overview

Business Overview 指 AWS 上运行着什么、替谁做什么。

| 项目 | 内容 |
| --- | --- |
| 业务目标 | 让策略按时自动调仓、收盘后自动评估、休市后自动更新数据，出了问题发邮件，每月费用不失控 |
| 适用岗位 | Ops（主）；其他岗位只需要知道每天的时间表和去哪里看 dashboard |
| 职责 | 定时启动任务（EventBridge Scheduler）、运行任务（ECS Fargate）、连接 IBKR（ib-gateway）、保存文件（S3）、告警和 dashboard（CloudWatch）、费用控制（AWS Budgets） |
| 不做的事 | 不含任何交易逻辑：算权重、风控、下单都在 `oxs` image 里的 Python 代码 |
| 什么时候运行 | 每个工作日按下面的时间表；region 是 eu-west-2（London），时间按芝加哥时间 |

## 02. Business Workflow

Business Workflow 指 AWS 上每个工作日的时间表，以及出问题时系统怎么做。

### 每个工作日的时间表（芝加哥时间，paper 阶段）

| 时间 | 发生什么 | 运行的 task |
| --- | --- | --- |
| 08:15 | ib-gateway 启动（窗口开始） | `ib-gateway` |
| 08:30–15:00 | strategy_example 每 30 分钟调仓一次，一天 14 次 | `oxs-live`（rebalance） |
| 16:05 | IB Gateway 每日重启（IBC，不用重新批准 2FA） | `ib-gateway` |
| 16:15 | 收盘后表现评估 | `oxs-live`（performance） |
| 16:45 | 休市后更新数据：IBKR 日线和 Fed 新闻各一个 task | `oxs-data-update` |
| 17:15 | 读当天的 Fed 新闻，经 Amazon Bedrock 提出经济假设；schedule 在 `oxs-research-sg` 里，不连 Gateway | `oxs-research` |
| 17:35 | ib-gateway 停止（窗口结束） | `ib-gateway` |

窗口由启用的调仓时间点决定：从第一次运行前 15 分钟到最后一次运行后 50 分钟。上真钱（`trading_mode` 改成 live）后 Gateway 改回全天运行。

```mermaid
flowchart LR
    SCH[EventBridge Scheduler<br>schedule group oxs-live-sg] -->|按时间点| LIVE[oxs-live task]
    SCH --> DATA[oxs-data-update task]
    SCHR[EventBridge Scheduler<br>schedule group oxs-research-sg] --> RES[oxs-research task]
    RES --> BR[Amazon Bedrock<br>Amazon Nova Micro]
    RES --> S3
    RES --> CW
    LIVE --> GW[ib-gateway<br>ib-gateway.oxs.local]
    DATA --> GW
    GW --> IB[IBKR]
    LIVE --> S3[(S3)]
    DATA --> S3
    LIVE --> CW[CloudWatch<br>日志、dashboard、alarm]
    DATA --> CW
    CW -->|出错、没运行| MAIL[告警邮件]
```

### 出问题时系统怎么做

| 故障 | 系统怎么做 | 你会收到什么 |
| --- | --- | --- |
| Gateway 掉线或没登录 | 这一轮不下单，退出码 2 | task 失败邮件 |
| rebalance 运行中出错 | 照样保存文件、删锁；同一个调仓时间点可以重跑，不会重复下单 | task 失败邮件 |
| EventBridge 没有触发 | 这一轮没跑 | 调仓没有运行审计的 alarm |
| data_update 失败 | 第二天整体重跑；调仓前 oxs-live 自己合并当天下载的数据 | task 失败邮件或 `oxs-data-update-missing` alarm |
| 回撤超过阈值 | 下一次调仓按策略的 `drawdown` 配置降仓 | `oxs-drawdown-{strategy}` alarm |
| 每月用量到 $10（不算 Amazon Bedrock） | Lambda `oxs-cost-stop` 停用 `oxs-live-sg`、`oxs-research-sg` 的 schedule、停止 Gateway，策略不再调仓 | 预测超过 $10、实际超过 $7 的 budget 通知，到 $10 的停用通知 |
| Amazon Bedrock 每月到 $3 | Lambda `oxs-research-stop` 只停用 `oxs-research-sg`，交易照常 | 实际超过 $2 的 budget 通知，到 $3 的停用通知 |

完整的故障模式见 [I 文档第 4 节](../docs/3_architecture/Infra_architecture/README.md#4-故障模式)。

## 03. Available Resources

Available Resources 指你能看的 dashboard、邮件和费用。

| 资源 | 内容 | 位置 |
| --- | --- | --- |
| dashboard `OXS-Infra` | 14 个 section：运行、耗时、成本、异常，第 14 节汇总工程指标（P95、成功率、AI Evaluation），按 步骤编号分 component，默认最近 7 天 | AWS console → CloudWatch → Dashboards |
| dashboard `OXS-Strategy` | 11 个 section：每个 deployment 的收益、风控、执行和对账，默认最近 90 天 | AWS console → CloudWatch → Dashboards |
| 告警邮件 | task 失败、Gateway 掉线、没有成功运行、回撤、费用；邮件里写了先查什么 | SNS topic `oxs-alerts` 订阅的邮箱 |
| 任务日志 | `/ecs/oxs-live`、`/ecs/oxs-data-update`、`/ecs/oxs-research`、`/ecs/ib-gateway`、`/aws/events/oxs-task-stopped`，保留 30 天 | CloudWatch Logs |
| 费用 | paper 阶段每月约 $9.7，最大的一项是 ib-gateway（约 $7.9）；明细见 [I7 费用](../docs/3_architecture/Infra_architecture/I7_Cost/README.md#1-费用) | budget `oxs-live-budget` |

## 04. Daily Operations

Daily Operations 指 Operations 平时要做的事。完整步骤见 [I6 监控第 2 节](../docs/3_architecture/Infra_architecture/I6_Monitoring/README.md#2-运维)。

**每天：**

1. 没收到告警邮件就不用处理；收到了按邮件里写的先查什么处理。
2. 需要时打开 dashboard `OXS-Infra` 看当天每个 task 是否成功、耗时、估算成本。

**每周：** 真钱账户大约每周在 IBKR Mobile 批准一次登录（2FA）；paper 账户一般不需要。

**每月：** 测试阶段的停用线是 $10（按不扣 credit 的用量），paper 阶段每月约 $9.7，Gateway 运行得比估算久的月份会在月底前被自动停用；停用后查出花钱的 service，处理后手动恢复 schedule 和 Gateway。

**策略上线、下线、切换：** 由 Ops 按 [deployment：策略在哪个账户上运行](../src/oxs/live/README.md#deployment策略在哪个账户上运行) 改 `strategy/deployments.yaml`，再 deploy `oxs-compute` 和 `oxs-ops`（见技术索引）。

**权限边界：** 部署用 IAM 用户 `oxs-deployer`；`cdk.json` 的 `trading_mode`、`schedules_enabled`、`ib_gateway_count` 属于生产配置，要经过评审；在 console 里手动改的 schedule 下一次 deploy 会被改回去。

## 05. Current Status & Roadmap

Current Status & Roadmap 指已经部署的资源、现在的限制和计划。

| 类别 | 内容 |
| --- | --- |
| 已实现 | 5 个 stack 都已部署到 prod；strategy_example 的 rebalance、performance 和 data_update 每个工作日自动运行；两个 dashboard、告警、$10 自动停用 |
| 现有限制 | 测试阶段的停用线 $10 只比 paper 阶段的月费（约 $9.7）高一点，Gateway 运行得久的月份会被自动停用；没有账号外的备份 |
| 计划 | 部署每日仿真的 schedule 和 dashboard 的 Mode 下拉框（代码已写完，I 文档 AD-71）；Flex 对账用的新 secret（[IBKR Flex 结单对账的草案](../docs/8_Project_Management/Draft/llx/flex_reconciliation.md)，每月约多 $0.40） |
| 待确认 | 正式上线前的费用线（NFR-14）；事故处理步骤（PD-21） |

提出改进的方法见 [新员工阅读导航](../README.md) 第 4 部分。

## 技术索引

### 文件

| 内容 | 文件 | 图 |
|---|---|---|
| CDK 入口：创建 5 个 stack，把 network、identity 传给 compute | [app.py](app.py) | — |
| 每个环境的桶名、开关、Gateway 版本 | [cdk.json](cdk.json) | — |
| 共用的名字（cluster、端口、SSM 路径），读 `cdk.json` 和 `.env` | [deploy_config.py](deploy_config.py) | — |
| `oxs-storage`：S3 bucket | [storage_stack.py](storage_stack.py) | I3 |
| `oxs-network`：VPC、subnet、security group、`oxs.local` | [network_stack.py](network_stack.py) | I1 |
| `oxs-identity`：IAM role（含 `oxs-research` 的 S3 和 Bedrock 权限）、zsj 和 gsh 用的两个 IAM group、SSM 参数 | [identity_stack.py](identity_stack.py) | I4、I5 |
| `oxs-identity` 里的 SSM 连接设置 | [security.py](security.py) | I5 |
| `oxs-compute`：ECS cluster、task definition、ib-gateway service、ECR、schedule | [compute_stack.py](compute_stack.py) | I2 |
| `oxs-ops`：把下面的监控和费用装进一个 stack | [ops_stack.py](ops_stack.py) | I6、I7 |
| 监控：告警、task 停止事件的 log group、dashboard `OXS-Infra`、`OXS-Strategy` 和每个上线 deployment 的回撤 alarm，$10 和 Amazon Bedrock $3 的自动停用 | [monitoring.py](monitoring.py) | I6 |
| 费用：budget `oxs-live-budget`、`oxs-research-budget` | [cost.py](cost.py) | I7 |
| 两个 dashboard 的 section 和 widget、估算成本的单价 | [dashboards.py](dashboards.py) | I6 |
| Lambda `oxs-cost-stop`、`oxs-research-stop` 共用的代码 | [cost_stop.py](cost_stop.py) | I6 |
| 所有告警邮件的文字（AD-48） | [alert_messages.py](alert_messages.py) | I5 |

按表格从上到下读；每个 stack 的测试在 [tests/3_unit_test/infra/](../tests/3_unit_test/infra/)，测试的 docstring 写了这个 stack 必须保证什么。

### 命令

在 `infra/` 下运行，需要 Node.js，每个命令都要带 `-c env=prod`。CDK 读不到 `aws login` 的登录，`diff`、`deploy` 前先在同一个终端把登录导出成环境变量（`synth` 不用）：

```bash
aws login --region eu-west-2                                                   # 用 IAM 用户 oxs-deployer 登录
eval "$(aws configure export-credentials --region eu-west-2 --format env)"     # 导出给 CDK，只对这个终端有效
export AWS_REGION=eu-west-2                                                    # ~/.aws/config 里没写 region
```

导出的凭证会过期；过期后 CDK 报 "no credentials have been configured" 或 "ExpiredToken"，重新运行上面三行。

```bash
npx aws-cdk synth -c env=prod                  # 只生成 CloudFormation 模板到 cdk.out/，不连 AWS
npx aws-cdk diff <stack> -c env=prod           # 和已部署的比较
npx aws-cdk deploy <stack> -c env=prod         # 部署
```

### 规则

- **第一次部署的顺序**：见 I 文档第 5.7 节；日常发布见第 5.8 节。
- **账号和告警邮箱**：仓库是公开的，这两项不写在 `cdk.json`，写在仓库根目录 `.env` 的 `OXS_PROD_AWS_ACCOUNT`、`OXS_PROD_ALERT_EMAIL`（格式见 `.env.example`，I 文档 AD-42）；缺了 `cdk synth` 报错，邮箱留空表示不发邮件。`make push-image`、`make ib-gateway-image` 推到当前 AWS 登录的账号。
- **桶名**：写在 `cdk.json` 的 `bucket_name`，部署后不要改，改了会新建一个空桶。
- **删除 stack**：`oxs-storage` 开了 termination protection，要先关掉才能删；删了 stack，桶和数据也会保留（`RemovalPolicy.RETAIN`）。
- **Gateway 的时间窗口**：paper 阶段 `cdk.json` 的 `ib_gateway_count` 是 0，ib-gateway 只在每个工作日的时间窗口内运行（I 文档 AD-55）；窗口内 deploy `oxs-compute` 时，只有 ib-gateway 自己的资源有变化（`cdk diff` 里出现 `GatewayService` 或 `GatewayTask`，例如改了 `ib_gateway_digest`、密钥或 service 设置），CloudFormation 才会按 `ib_gateway_count` 把 desired count 改回 0、停掉 Gateway；只换 oxs image 或改 schedule 时 Gateway 继续运行。所以先看 `cdk diff`：有这两项就在窗口外发布，或发布后手动启动。要临时启动：`aws ecs update-service --cluster oxs --service ib-gateway --desired-count 1 --region eu-west-2`。
- **策略上线、下线**：改了 `strategy/deployments.yaml`、`paper.enabled` 或 `cdk.json` 的 `schedules_enabled` 后，deploy `oxs-compute` 和 `oxs-ops`；`oxs-compute` 给每个占着账户的 deployment 建 schedule（paused、stopped 的 rebalance 是 DISABLED），`oxs-ops` 按 schedule 已启用的 deployment 建回撤 alarm 和 `OXS-Strategy` 的图。
- **告警邮件**：在仓库根目录运行 `make alert-preview` 预览；`make alert-preview EVENT=event.json` 用存下来的真实 ECS 事件预览。不需要 CDK 和 Node.js。
