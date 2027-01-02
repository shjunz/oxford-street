# I1 网络

本文件讲网络 domain：VPC、subnet、route table、security group、S3 gateway endpoint、DNS 和 Cloud Map。CDK 代码在 `infra/network_stack.py`，ib-gateway 的 service discovery 在 `infra/compute_stack.py`。

AD、NFR、PD 编号（决策、非功能需求、待定）和故障模式见上一级的 [Infra README](../README.md)；7 个 domain 怎么连在一起见 [I0 AWS 总览](../I0-aws-overview.svg)。

本文件分为 3 节：

1. 网络：有哪些网络和出口，谁能连谁，一次运行的请求顺序
2. 细节图：subnet 和路由、security group、endpoint 和 DNS 各一张
3. 资源：从 cdk synth 生成的资源表

## 1. 网络

网络指 VPC、subnet、出口、DNS 和 security group：task 发出的每个请求走哪个出口，谁能连进来。

每个 ECS service 和 task 的网络配置相同：subnet = public subnet a、b（ECS 自己挑一个），`assignPublicIp = ENABLED`（AD-8）。

图上 ECS cluster `oxs` 到两个 subnet 的虚线表示 task 可以落的位置，不表示 task 同时在两个 AZ 运行：

- **Scheduled Tasks**：EventBridge Scheduler 每次调用 `RunTask` 启动 1 个独立的 task，task 跑完就退出，不由 ECS service 管理。
- **ECS Service `ib-gateway`**：desired count 最多为 1，任何时候最多只有 1 个 ib-gateway task；task 停了，ECS 会补启一个新的。这是单实例自动恢复，不是两个 AZ 同时运行的多活（AD-3）。paper 阶段 desired count 只在时间窗口内是 1，由 Gateway 的启停 schedule 修改（AD-55）。
- **Placement**：每个 task 每次启动只在一个 subnet 里建一块新 ENI。一个 AZ 故障时，ECS 在另一个 AZ 的 subnet 补启 ib-gateway，断开几分钟（NFR-4）。
- **Private IP**：新 ENI 的 private IP 由 subnet 分配，可能和上一次不同，不能指定。ECS service 每次启动 task 后，通过 Cloud Map 把 `ib-gateway.oxs.local` 的 A record（DNS 里把一个域名对应到一个 IPv4 地址的记录）改成新 IP（Ⓚ，TTL 10 秒），task 按域名连接（AD-6）。

没有 private subnet：task 和 Gateway 都有 public IP，挡住 internet inbound 的是 security group，不是"没有 public IP"。

DNS 查询（Ⓕ Ⓙ）发给 VPC DNS，不经 route table，security group 也管不到。

| security group | 挂在 | inbound | outbound |
|---|---|---|---|
| sg-ib-gateway | ib-gateway | 只允许来源 = sg-oxs-task，TCP 4004（paper）、4003（live） | 全部放行（连 IBKR、ECR、SSM、CloudWatch Logs） |
| sg-oxs-task | oxs-live、oxs-data-update | 无 | 全部放行（连 ib-gateway、ECR、SSM、S3、CloudWatch Logs） |
| sg-oxs-research | oxs-research | 无；sg-ib-gateway 不放行它（AD-63） | 全部放行（连 Bedrock、X-Ray、ECR、S3、CloudWatch Logs） |

| 连接 | encryption in transit | 保护方式 |
|---|---|---|
| Ⓖ task → ib-gateway（TWS API） | 明文 TCP | 只在 VPC 内走；sg-ib-gateway 只放行 sg-oxs-task |
| Ⓔ ib-gateway → IBKR 交易服务器 | TLS | — |
| Ⓗ task → S3 | HTTPS | bucket 只接受 HTTPS |
| 到其他 AWS service | TLS | — |

一次 rebalance 运行按下表的顺序发请求，也就是一次临时 task 从开始到结束的过程。performance、data_update 的路径相同（oxs-research 也相同，但不连 ib-gateway，AD-63），只是 TWS API 上的请求和 S3 上读写的文件不同；data_update 不拿策略的 task lock，公有 gold 有自己的写锁。

| 顺序 | 标号 | 步骤 | 从 → 到 | 做什么 |
|---|---|---|---|---|
| 1 | Ⓐ | TK1 | EventBridge Scheduler → ECS control plane → task | 启动 task，分配 public IP + private IP |
| 2 | Ⓑ | — | task → ECR | 拉 image `oxs`（linux/arm64） |
| 3 | Ⓒ | TK2 | task → SSM Parameter Store | 读连接设置 `IBKR_*_ACCOUNT_ID` / `_HOST` / `_PORT` / `_CLIENT_ID` |
| 4 | Ⓗ | TK5 | task → S3 | 建账户锁 `accounts/{账户}/_meta/lock`（AD-59；被占用就退出，返回 1），取回 `strategy/{name}/records/`；config 用 image 里的 |
| 5 | Ⓕ | — | task → VPC DNS | 解析 `ib-gateway.oxs.local` |
| 6 | Ⓖ Ⓔ | RB2 RB3 RB7 RB8 RB14 | task → ib-gateway → IBKR | TWS API 请求和订单，Gateway 转发给 IBKR |
| 7 | Ⓗ | RB3 RB4 | task → S3 | 读写共享数据（bronze、公有 gold） |
| 8 | Ⓗ | TK6 | task → S3 | 成功、失败都保存 `strategy/{name}/`、写运行审计、删账户锁；出错返回 2 |
| 9 | — | — | task | task 退出，Fargate 清空磁盘 |
| 整个运行期间 | Ⓘ | — | task → CloudWatch Logs | 标准输出、错误输出 |

ib-gateway 的 task 由 ECS 启动时（发布、AZ 故障，和 rebalance 无关）：Ⓑ 拉 image `ib-gateway`（linux/amd64），Ⓓ TK3 读 IBKR 用户名、密码，Ⓔ TK4 登录 IBKR 并一直保持连接，Ⓚ ECS 把 `ib-gateway.oxs.local` 改成新的 private IP。每天 16:05 的重启在 container 里进行，只重新登录 Ⓔ（AD-45）。

![I1 网络](I1-network.svg)

## 2. 细节图

细节图指 I1 拆开的三张第 3 级图，每张只画一件事，连线标号和 I1 相同。

- **I1-1 subnet 和路由**：两个 AZ 的 public subnet、每个 subnet 的 route table 和三条路由，task 可以落的位置。
- **I1-2 security group**：三个 security group 挂在哪些 task 上，谁能连谁，哪些连接被挡住。
- **I1-3 endpoint 和 DNS**：task 怎么按名字找到 ib-gateway 和 AWS service，S3 走 gateway endpoint。

![I1-1 subnet 和路由](I1-1-subnets.svg)

![I1-2 security group](I1-2-security-groups.svg)

![I1-3 endpoint 和 DNS](I1-3-endpoints-dns.svg)

## 3. 资源

资源指本 domain 在 AWS 里实际建出的每个资源，包括 VPC、subnet、route table、路由、Internet Gateway、endpoint、security group 和 Cloud Map。表由 `make infra-resources` 先运行 `cdk synth`，再用 [render/resources.py](../render/resources.py) 读 `infra/cdk.out` 的 CloudFormation template 生成，和部署的资源一致；名字以这张表为准。

<!-- resources:start -->
本表由 `make infra-resources` 从 `cdk synth` 的 CloudFormation template 生成，共 19 个资源，不要手改。

| AWS service | 资源类型 | 名字 | 主要设置 | CDK 文件 |
| --- | --- | --- | --- | --- |
| Cloud Map | PrivateDnsNamespace | `oxs.local` | private DNS namespace，只有 VPC oxs 能查 | `infra/network_stack.py` |
| Cloud Map | Service | `ib-gateway` | A record，TTL 10 秒 | `infra/compute_stack.py` |
| VPC | InternetGateway | `oxs` | — | `infra/network_stack.py` |
| VPC | Route | `Vpc/publicSubnet1/DefaultRoute` | 0.0.0.0/0 → oxs | `infra/network_stack.py` |
| VPC | Route | `Vpc/publicSubnet2/DefaultRoute` | 0.0.0.0/0 → oxs | `infra/network_stack.py` |
| VPC | RouteTable | `subnet-public-a` | — | `infra/network_stack.py` |
| VPC | RouteTable | `subnet-public-b` | — | `infra/network_stack.py` |
| VPC | SecurityGroup | `sg-ib-gateway` | ib-gateway: TWS API from sg-oxs-task only；outbound 全部放行 | `infra/network_stack.py` |
| VPC | SecurityGroup | `sg-oxs-research` | oxs-research: no inbound, no access to ib-gateway；outbound 全部放行 | `infra/network_stack.py` |
| VPC | SecurityGroup | `sg-oxs-task` | oxs-live, oxs-data-update: no inbound；outbound 全部放行 | `infra/network_stack.py` |
| VPC | SecurityGroupIngress | `GatewaySg/from oxsnetworkTaskSg99741FDE:4003` | sg-ib-gateway 放行来源 sg-oxs-task，tcp 4003（TWS API live） | `infra/network_stack.py` |
| VPC | SecurityGroupIngress | `GatewaySg/from oxsnetworkTaskSg99741FDE:4004` | sg-ib-gateway 放行来源 sg-oxs-task，tcp 4004（TWS API paper） | `infra/network_stack.py` |
| VPC | Subnet | `subnet-public-a` | eu-west-2a，10.0.0.0/24；启动时给 public IP：开 | `infra/network_stack.py` |
| VPC | Subnet | `subnet-public-b` | eu-west-2b，10.0.1.0/24；启动时给 public IP：开 | `infra/network_stack.py` |
| VPC | SubnetRouteTableAssociation | `Vpc/publicSubnet1/RouteTableAssociation` | subnet subnet-public-a 用这张路由表 | `infra/network_stack.py` |
| VPC | SubnetRouteTableAssociation | `Vpc/publicSubnet2/RouteTableAssociation` | subnet subnet-public-b 用这张路由表 | `infra/network_stack.py` |
| VPC | VPC | `oxs` | 10.0.0.0/16；DNS 解析 开、DNS 主机名 开 | `infra/network_stack.py` |
| VPC | VPCEndpoint | `vpce-s3` | Gateway endpoint，service s3；写进 2 张路由表 | `infra/network_stack.py` |
| VPC | VPCGatewayAttachment | `Vpc/VPCGW` | Internet Gateway oxs 挂到 VPC oxs | `infra/network_stack.py` |
<!-- resources:end -->
