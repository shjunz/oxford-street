# infra：AWS 资源定义

AWS 资源用 AWS CDK（Python）定义，分成 5 个 stack，每个 stack 部署成一个 CloudFormation stack。设计见 [I 基础设施架构](../docs/I_Infra_architecture/README.md)，部署到哪一步见[部署待办清单](../docs/src_next_update/2026_12_23.md)。

| 内容 | 文件 | 图 |
|---|---|---|
| CDK 入口：创建 5 个 stack，把 network、identity 传给 compute | [app.py](app.py) | — |
| 每个环境的账号、桶名、开关、告警邮箱 | [cdk.json](cdk.json) | — |
| 共用的名字（cluster、端口、SSM 路径），读 `cdk.json` | [deploy_config.py](deploy_config.py) | — |
| `oxs-storage`：S3 bucket | [storage_stack.py](storage_stack.py) | I4 |
| `oxs-network`：VPC、subnet、security group、`oxs.local` | [network_stack.py](network_stack.py) | I1 |
| `oxs-identity`：IAM role、secret、SSM 参数 | [identity_stack.py](identity_stack.py) | I3 |
| `oxs-compute`：ECS cluster、task definition、ib-gateway service、ECR、schedule | [compute_stack.py](compute_stack.py) | I2 |
| `oxs-ops`：告警、task 停止事件的 log group、dashboard `oxs`、budget `oxs-monthly`、$3 自动停用 | [ops_stack.py](ops_stack.py) | I5 |
| Lambda `oxs-cost-stop` 的代码 | [cost_stop.py](cost_stop.py) | I5 |
| 所有告警邮件的文字（AD-48） | [alert_messages.py](alert_messages.py) | I5 |

按表格从上到下读；每个 stack 的测试在 [tests/unit_test/infra/](../tests/unit_test/infra/)，测试的 docstring 写了这个 stack 必须保证什么。

在 `infra/` 下运行，需要 Node.js，每个命令都要带 `-c env=prod`：

```bash
npx aws-cdk synth -c env=prod                  # 只生成 CloudFormation 模板到 cdk.out/，不连 AWS
npx aws-cdk diff <stack> -c env=prod           # 和已部署的比较
npx aws-cdk deploy <stack> -c env=prod         # 部署
```

- **第一次部署的顺序**：见 I 文档第 5.7 节；日常发布见第 5.8 节。
- **桶名**：写在 `cdk.json` 的 `bucket_name`，部署后不要改，改了会新建一个空桶。
- **删除 stack**：`oxs-storage` 开了 termination protection，要先关掉才能删；删了 stack，桶和数据也会保留（`RemovalPolicy.RETAIN`）。
- **告警邮件**：在仓库根目录运行 `make alert-preview` 预览；`make alert-preview EVENT=event.json` 用存下来的真实 ECS 事件预览。不需要 CDK 和 Node.js。
