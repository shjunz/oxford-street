# I7 费用

本文件讲费用 domain：每月要付的钱按 service 怎么分，费用线在哪里。到线时的通知和自动停用见 [I6 监控](../I6_Monitoring/README.md)。budget 的 CDK 代码在 `infra/cost.py`（装进 `oxs-ops` stack）。

AD、NFR、PD 编号（决策、非功能需求、待定）和故障模式见上一级的 [Infra README](../README.md)；7 个 domain 怎么连在一起见 [I0 AWS 总览](../I0-aws-overview.svg)。

本文件分为 2 节：

1. 费用：每个 service 每月大约多少钱
2. 资源：从 cdk synth 生成的资源表

## 1. 费用

费用指每月要付的钱，按 eu-west-2（London）的单价估算；单价来自 AWS Pricing API，2026-12-23 查询。一个月按 730 小时、22 个交易日算；按次运行的时长是估计值，部署 `oxs-compute` 后按 CloudWatch Logs 里的实际时长修正。

| 项目 | 类别 | 每月 |
|---|---|---|
| ib-gateway 的 Fargate（x86_64，0.5 vCPU / 2 GB，AD-33）：paper 阶段每个工作日 08:15–17:35，每月约 205.3 小时（AD-55） | 时间窗口 | $6.88（全天运行 $24.46） |
| ib-gateway 的 public IPv4：同上 | 时间窗口 | $1.03（全天运行 $3.65） |
| `oxs-live`（ARM64，0.5 vCPU / 2 GB，含 public IPv4）：strategy_example 每天 14 次调仓和 1 次 performance，每月约 17.2 小时；每日仿真部署后每天多一次约 1 分钟的运行（AD-71） | 按次运行 | strategy_example 约 $0.55，每日仿真约多 $0.01 |
| `oxs-data-update`（ARM64，1 vCPU / 4 GB，含 public IPv4）：IBKR 每月约 5.5 小时，Fed 新闻每次约 1 分钟 | 按次运行 | IBKR 约 $0.32，Fed 新闻约 $0.02 |
| Cloud Map private DNS namespace `oxs.local`（Route 53 private hosted zone $0.50，注册的 Gateway $0.10） | 固定月费 | $0.60 |
| `oxs-research`（ARM64，0.5 vCPU / 2 GB，含 public IPv4，AD-63）：每个交易日一次，每次约 5 分钟 | 按次运行 | 约 $0.06 |
| Amazon Bedrock 的 Amazon Nova Micro（输入 $0.049、输出 $0.196 / 百万 token，AD-61）：摘要由代码分批写、假设由 agent 提出（PR 11），2026-12-27 在本机对 35 篇新闻试跑一次 $0.004；每月约 594 万输入、33 万输出；改用三个 agent 每次约多 $0.0025（AD-67） | 按 token | 约 $0.42，不算进合计（最多 $3，NFR-21） |
| S3（$0.024 / GB·月；2027-01-01 当前版本约 11 MB，按 5 GB 估算） | 按存储量 | 约 $0.12 |
| ECR（$0.10 / GB·月；`oxs` 最多 3 个 image，每个约 0.22 GB，`oxs-agent` 最多 3 个，每个约 0.22 GB，`ib-gateway` 约 0.57 GB，共约 1.9 GB，AD-58、AD-67） | 按存储量 | 约 $0.19 |
| CloudWatch：metric 2 + 每个上线的 deployment 4 个、alarm 2 + 每个 deployment 1 个、dashboard 2 个（AD-60）、Logs 5 GB 以内、Logs Insights 查询（打开 dashboard 时按扫描量，每月不到 $0.01） | 免费额度内 | $0；第 3 个 deployment 起 metric 每个 deployment +$1.20 |
| `oxs-research` 的 trace（AD-67）：写进 CloudWatch Logs，每次运行估计不到 5 MB，每月约 0.1 GB；算在 CloudWatch 里，由 `oxs-live-budget` 管 | 免费额度内 | $0；超出免费额度时约 $0.1 |
| Lambda、SNS 邮件、EventBridge rule 和 Scheduler、Budgets、SSM standard parameter（含 SecureString，AD-9）、KMS managed key `aws/ssm`、IAM、VPC、Internet Gateway、S3 gateway endpoint、security group、CloudFormation、每月 100 GB 以内的流出流量 | 免费额度内 | $0 |
| **合计**（schedule 已启用，strategy_example、1 个数据供应商，paper 阶段） | — | **约 $9.8**（全天运行约 $30.0） |

![I7 费用](I7-cost.svg)

最大的一项是 ib-gateway。paper 阶段它只在时间窗口内运行，Fargate 和 public IPv4 一共约 $7.9，占 82%；上真钱改回全天运行后约 $28.1，占 94%。窗口的长短由策略的调仓时间决定：strategy_example 从 08:30 到 15:00 每 30 分钟调仓，窗口有 9 小时 20 分钟。成本超标时，先看 Gateway 的运行时间和规格。

schedule 没启用时 Gateway 不运行，每月只有固定月费约 $0.6。启用以后（现在的状态），paper 阶段合计约 $9.8，略低于测试阶段 $10 的停用线（NFR-14）；调仓次数多、Gateway 运行时间比估算长的月份会在月底前到线、自动停用（[I6 监控](../I6_Monitoring/README.md)），AWS 预测当月超过 $10 时先发邮件；全天运行时合计约 $30.0，每月 10 号前后就会停用。budget 按不扣 credit 的用量算（AD-66），所以账户有 credit 时这些线照样起作用。停用后每月还剩约 $0.9 的固定月费和存储。

实际用量（AWS Budgets，不扣 credit）：2026 年 12 月 Bedrock 以外 $7.74，过了 $7 的通知线；Bedrock $0.06。12 月下旬才陆续部署，不是完整的一个月。

## 2. 资源

资源指本 domain 在 AWS 里实际建出的每个资源，包括两个 budget 和它们的通知线。表由 `make infra-resources` 先运行 `cdk synth`，再用 [render/resources.py](../render/resources.py) 读 `infra/cdk.out` 的 CloudFormation template 生成，和部署的资源一致；名字以这张表为准。

<!-- resources:start -->
本表由 `make infra-resources` 从 `cdk synth` 的 CloudFormation template 生成，共 2 个资源，不要手改。

| AWS service | 资源类型 | 名字 | 主要设置 | CDK 文件 |
| --- | --- | --- | --- | --- |
| AWS Budgets | Budget | `oxs-live-budget` | MONTHLY 10 USD，UnblendedCost；3 条通知线 | `infra/cost.py` |
| AWS Budgets | Budget | `oxs-research-budget` | MONTHLY 3 USD，UnblendedCost；2 条通知线 | `infra/cost.py` |
<!-- resources:end -->
