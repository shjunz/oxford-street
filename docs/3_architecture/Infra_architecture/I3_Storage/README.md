# I3 存储

本文件讲存储 domain：S3 bucket 的配置、lifecycle rules、versioning，谁从哪条路读写，哪些文件丢了不能重建。bucket 里的路径和格式见 D 架构的 D3.1。CDK 代码在 `infra/storage_stack.py`。

AD、NFR、PD 编号（决策、非功能需求、待定）和故障模式见上一级的 [Infra README](../README.md)；7 个 domain 怎么连在一起见 [I0 AWS 总览](../I0-aws-overview.svg)。

本文件分为 2 节：

1. 存储：bucket 的配置、丢了不能重建的文件、备份和恢复
2. 资源：从 cdk synth 生成的资源表

## 1. 存储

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
| `fund_record/` 的权限 | 没有给任何 ECS task 权限；Developer 在本机用自己的登录读写，zsj 和 gzh 只读（AD-70）。现在 S3 上还没有这个文件夹，第一个真实基金的文件上传后才有 |

下表的文件只存在这个 bucket 里，丢了不能重建；`strategy/` 没有 lifecycle rules，旧版本一直保留，可以按版本恢复。bronze、gold、feature 能从供应商、bronze、gold 重建。

| 文件 | 丢了的后果 |
|---|---|
| `strategy/{name}/records/ibkr-orders.json` | 会重复下单 |
| `strategy/{name}/records/ibkr-fills.json` | 缺成交记录 |
| `strategy/{name}/records/ibkr-equity.csv` | 缺每日净值 |
| `strategy/{name}/records/ibkr-positions.csv` | 缺持仓快照 |
| `strategy/{name}/deployments/{id}/records/` 里的 4 个账本 | 和上面 4 行相同（AD-59） |
| `accounts/{account}/_meta/deployment.json` | 账户归属丢失，所有 deployment 都不能交易，要按 registry 重写 |
| `fund_record/{fund}/flows.csv`、`investors.csv`、`fund.yaml` | 算不出每个投资人的份额和市值；示例基金在 git 里，不受影响 |
| `fund_record/{fund}/records/issued/` | 缺已经发给投资人的报告 |

- **备份**：备份到另一个 Region 或账号，MVP 不做（AD-20），用真实资金前再定。
- **恢复**：恢复步骤（找回哪个版本、谁来做、做完怎么核对）未定义（PD-21）。

![I3 存储](I3-storage.svg)

## 2. 资源

资源指本 domain 在 AWS 里实际建出的每个资源，包括 bucket 和 bucket policy。表由 `make infra-resources` 先运行 `cdk synth`，再用 [render/resources.py](../render/resources.py) 读 `infra/cdk.out` 的 CloudFormation template 生成，和部署的资源一致；名字以这张表为准。

<!-- resources:start -->
本表由 `make infra-resources` 从 `cdk synth` 的 CloudFormation template 生成，共 2 个资源，不要手改。

| AWS service | 资源类型 | 名字 | 主要设置 | CDK 文件 |
| --- | --- | --- | --- | --- |
| S3 | Bucket | `oxs-s3-bucket-1213` | versioning Enabled，SSE-S3，禁止公开访问 开；lifecycle rule abort-multipart、gold-old-versions、feature-old-versions、fed-news-full-text | `infra/storage_stack.py` |
| S3 | BucketPolicy | `Data/Policy/Resource` | 拒绝不用 HTTPS 的请求 | `infra/storage_stack.py` |
<!-- resources:end -->
