# I5 安全

本文件讲安全 domain：密钥和连接设置存在哪里、怎么交给 container，存下来的数据怎么加密。连接的加密（encryption in transit）见 [I1 网络](../I1_Network/README.md)，谁能读这些参数见 [I4 身份](../I4_Identity/README.md)。CDK 代码在 `infra/security.py`（装进 `oxs-identity` stack）。

AD、NFR、PD 编号（决策、非功能需求、待定）和故障模式见上一级的 [Infra README](../README.md)；7 个 domain 怎么连在一起见 [I0 AWS 总览](../I0-aws-overview.svg)。

本文件分为 3 节：

1. 密钥和连接设置：存在哪里、注入给谁、怎么换
2. 静态加密：每种存储怎么加密
3. 资源：从 cdk synth 生成的资源表

## 1. 密钥和连接设置

密钥和连接设置指 IBKR 的用户名、密码和每个账户的连接设置。密钥和连接设置都在 container 启动前由 Fargate 用 task execution role 读取、作为环境变量注入，不用本机的环境变量文件；代码运行时不能读 SSM。机密是 SecureString，不是机密的是 String，都是免费的 standard parameter（AD-9）。

| 内容 | 存在哪里 | 是否机密 | 注入给谁 | rotation |
|---|---|---|---|---|
| IBKR 用户名、密码（IBKR 没有 API key）：paper、live 各一套，`/oxs/ibkr/{PAPER,LIVE}_TWS_USERID`、`_TWS_PASSWORD`（AD-56） | SSM Parameter Store SecureString（手动放入，AD-52） | 是 | ib-gateway，只拿 `trading_mode` 那一套 | 手动：IBKR 改密码后 `put-parameter --overwrite`（AD-35） |
| `IBKR_*_ACCOUNT_ID` / `_HOST` / `_PORT` / `_CLIENT_ID`：每个账户一套，paper（DU 开头）、live 账户都在这里；账户是 paper 还是 live 写在 deployment 的 mode（AD-59） | SSM Parameter Store String | 否 | oxs-live、oxs-data-update | — |
| `OXS_S3_BUCKET` | task definition 的环境变量 | 否 | oxs-live、oxs-data-update、oxs-research | — |

![I5 安全](I5-security.svg)

## 2. 静态加密

静态加密指存下来的数据（encryption at rest）用什么方式加密。

| 资源 | encryption at rest |
|---|---|
| S3 bucket | SSE-S3（AD-11） |
| SSM SecureString parameter | AWS managed KMS key `aws/ssm`（不用另给 `kms:Decrypt`） |
| CloudWatch Logs | 默认加密 |

## 3. 资源

资源指本 domain 在 AWS 里实际建出的每个资源，只有 CDK 建的 String 参数；IBKR 用户名、密码和 `IBKR_*_ACCOUNT_ID` 是手动放入的（AD-52），不在 template 里，见第 1 节的表。表由 `make infra-resources` 先运行 `cdk synth`，再用 [render/resources.py](../render/resources.py) 读 `infra/cdk.out` 的 CloudFormation template 生成，和部署的资源一致；名字以这张表为准。

<!-- resources:start -->
本表由 `make infra-resources` 从 `cdk synth` 的 CloudFormation template 生成，共 3 个资源，不要手改。

| AWS service | 资源类型 | 名字 | 主要设置 | CDK 文件 |
| --- | --- | --- | --- | --- |
| SSM Parameter Store | Parameter | `/oxs/ibkr/IBKR_STRATEGY_EXAMPLE_CLIENT_ID` | String，Standard；值 10 | `infra/security.py` |
| SSM Parameter Store | Parameter | `/oxs/ibkr/IBKR_STRATEGY_EXAMPLE_HOST` | String，Standard；值 ib-gateway.oxs.local | `infra/security.py` |
| SSM Parameter Store | Parameter | `/oxs/ibkr/IBKR_STRATEGY_EXAMPLE_PORT` | String，Standard；值 4004 | `infra/security.py` |
<!-- resources:end -->
