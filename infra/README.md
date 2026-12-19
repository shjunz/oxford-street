# infra：AWS 资源定义

AWS 资源用 AWS CDK（Python）定义。现在只有一个 stack `oxs-storage`：存放全部数据和运行记录的 S3 桶。

| 文件 | 内容 |
|---|---|
| [app.py](app.py) | CDK 入口 |
| [storage_stack.py](storage_stack.py) | S3 桶：版本控制、SSE-S3 加密、禁止公开访问、只接受 HTTPS、[D3.2](../docs/D4_architecture/D3_physical/D3-2-retention.svg) 的保留规则 |
| [cdk.json](cdk.json) | CDK CLI 的配置和桶名 |

在 `infra/` 下运行，需要 Node.js：

```bash
npx aws-cdk synth                              # 只生成 CloudFormation 模板，不连 AWS
npx aws-cdk diff                               # 和已部署的比较
npx aws-cdk deploy                             # 部署
```

- **桶名**：写在 `cdk.json` 的 `bucket_name`，部署后不要改，改了会新建一个空桶。部署后输出 `BucketName`，就是环境变量 `OXS_S3_BUCKET` 的值。
- **新增策略或数据供应商**：要重新部署，保留规则按仓库里的策略和供应商逐个生成。
- **删除 stack**：桶和数据会保留。
