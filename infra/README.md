# infra：AWS 资源定义

AWS 资源用 AWS CDK（Python）定义。现在只有一个 stack `oxs-storage`：存放全部数据和运行记录的 S3 bucket。

| 文件 | 内容 |
|---|---|
| [app.py](app.py) | CDK 入口 |
| [storage_stack.py](storage_stack.py) | S3 bucket：versioning、SSE-S3 encryption、禁止公开访问、只接受 HTTPS、[D3.1](../docs/D4_Data_architecture/D3_physical/D3-1-storage-layout.svg) 的保留规则 |
| [alert_messages.py](alert_messages.py) | 所有告警邮件的文字（AD-48）；`oxs-ops` stack（PR 5）用它，`make alert-preview` 在本机预览 |
| [cdk.json](cdk.json) | CDK CLI 的配置和桶名 |

在 `infra/` 下运行，需要 Node.js：

```bash
npx aws-cdk synth                              # 只生成 CloudFormation 模板，不连 AWS
npx aws-cdk diff                               # 和已部署的比较
npx aws-cdk deploy                             # 部署
```

- **桶名**：写在 `cdk.json` 的 `bucket_name`，部署后不要改，改了会新建一个空桶。部署后输出 `BucketName`，就是环境变量 `OXS_S3_BUCKET` 的值。
- **删除 stack**：桶和数据会保留。
- **告警邮件**：文字都在 `alert_messages.py`。在仓库根目录运行 `make alert-preview` 预览；`make alert-preview EVENT=event.json` 用存下来的真实 ECS 事件预览。不需要 CDK 和 Node.js。
