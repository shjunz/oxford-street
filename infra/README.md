# infra：AWS 资源定义

AWS 资源用 AWS CDK（Python）定义，分成 5 个 stack，每个 stack 部署成一个 CloudFormation stack。设计见 [I 基础设施架构](../docs/I_Infra_architecture/README.md)，部署到哪一步见[部署待办清单](../docs/src_next_update/2026_12_23.md)。

| 内容 | 文件 | 图 |
|---|---|---|
| CDK 入口：创建 5 个 stack，把 network、identity 传给 compute | [app.py](app.py) | — |
| 每个环境的桶名、开关、Gateway 版本 | [cdk.json](cdk.json) | — |
| 共用的名字（cluster、端口、SSM 路径），读 `cdk.json` 和 `.env` | [deploy_config.py](deploy_config.py) | — |
| `oxs-storage`：S3 bucket | [storage_stack.py](storage_stack.py) | I4 |
| `oxs-network`：VPC、subnet、security group、`oxs.local` | [network_stack.py](network_stack.py) | I1 |
| `oxs-identity`：IAM role、secret、SSM 参数 | [identity_stack.py](identity_stack.py) | I3 |
| `oxs-compute`：ECS cluster、task definition、ib-gateway service、ECR、schedule | [compute_stack.py](compute_stack.py) | I2 |
| `oxs-ops`：告警、task 停止事件的 log group、dashboard `OXS-Infra`、`OXS-Strategy` 和每个上线 deployment 的回撤 alarm、budget `oxs-monthly`、$3 自动停用 | [ops_stack.py](ops_stack.py) | I5 |
| 两个 dashboard 的 section 和 widget、估算成本的单价 | [dashboards.py](dashboards.py) | I5 |
| Lambda `oxs-cost-stop` 的代码 | [cost_stop.py](cost_stop.py) | I5 |
| 所有告警邮件的文字（AD-48） | [alert_messages.py](alert_messages.py) | I5 |

按表格从上到下读；每个 stack 的测试在 [tests/unit_test/infra/](../tests/unit_test/infra/)，测试的 docstring 写了这个 stack 必须保证什么。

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

- **第一次部署的顺序**：见 I 文档第 5.7 节；日常发布见第 5.8 节。
- **账号和告警邮箱**：仓库是公开的，这两项不写在 `cdk.json`，写在仓库根目录 `.env` 的 `OXS_PROD_AWS_ACCOUNT`、`OXS_PROD_ALERT_EMAIL`（格式见 `.env.example`，I 文档 AD-42）；缺了 `cdk synth` 报错，邮箱留空表示不发邮件。`make push-image`、`make ib-gateway-image` 推到当前 AWS 登录的账号。
- **桶名**：写在 `cdk.json` 的 `bucket_name`，部署后不要改，改了会新建一个空桶。
- **删除 stack**：`oxs-storage` 开了 termination protection，要先关掉才能删；删了 stack，桶和数据也会保留（`RemovalPolicy.RETAIN`）。
- **Gateway 的时间窗口**：paper 阶段 `cdk.json` 的 `ib_gateway_count` 是 0，ib-gateway 只在每个工作日的时间窗口内运行（I 文档 AD-55）；窗口内 deploy `oxs-compute` 时，只有 ib-gateway 自己的资源有变化（`cdk diff` 里出现 `GatewayService` 或 `GatewayTask`，例如改了 `ib_gateway_digest`、密钥或 service 设置），CloudFormation 才会按 `ib_gateway_count` 把 desired count 改回 0、停掉 Gateway；只换 oxs image 或改 schedule 时 Gateway 继续运行。所以先看 `cdk diff`：有这两项就在窗口外发布，或发布后手动启动。要临时启动：`aws ecs update-service --cluster oxs --service ib-gateway --desired-count 1 --region eu-west-2`。
- **策略上线、下线**：改了 `strategy/deployments.yaml`、`paper.enabled` 或 `cdk.json` 的 `schedules_enabled` 后，deploy `oxs-compute` 和 `oxs-ops`；`oxs-compute` 给每个占着账户的 deployment 建 schedule（paused、stopped 的 rebalance 是 DISABLED），`oxs-ops` 按 schedule 已启用的 deployment 建回撤 alarm 和 `OXS-Strategy` 的图。
- **告警邮件**：在仓库根目录运行 `make alert-preview` 预览；`make alert-preview EVENT=event.json` 用存下来的真实 ECS 事件预览。不需要 CDK 和 Node.js。
