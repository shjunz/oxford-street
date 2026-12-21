# Network Architecture 网络架构

C4 图（`docs/C4_System_architecture/`）讲程序怎么分，D4 图讲数据怎么流；这里的图讲 AWS 上的**网络**：VPC、子网、出口、安全组、DNS 和路由。容器里跑哪些代码、执行哪些步骤不在这里另画，见 C4 的 [C2-deployment-ibkr.svg](../C4_System_architecture/C2-deployment-ibkr.svg)。这是已经决定的设计，还没部署，部署在 PR 5 做（见 [PR 计划](../src_next_update/2026_12_13_pr_plan.md)）。

本文件按从上到下的顺序分为 4 部分：图清单、网络规则、费用、修改和重新生成。

## 1. 图清单

| ID | 图 | 回答的问题 | 文件 |
|---|---|---|---|
| N1 | 网络拓扑 | 有哪些网络、子网和出口，每个服务挂在哪里？ | [svg](N1-network-topology.svg) · [源](N1-network-topology.puml) |
| N2 | 网络流量路径 | 一次 rebalance 运行里，每个请求走哪个出口、用什么协议？ | [svg](N2-traffic-flow.svg) · [源](N2-traffic-flow.puml) |
| N3 | 网络安全 | 谁能连谁、被什么挡住、每个角色能访问什么？ | [svg](N3-network-security.svg) · [源](N3-network-security.puml) |
| N4 | 部署 | 每个 ECS 服务、任务部署在哪些子网，用什么网络配置？ | [svg](N4-deployment.svg) · [源](N4-deployment.puml) |
| N5 | DNS 与路由 | 名字怎么解析成地址，发往每个地址的流量走哪个出口？ | [svg](N5-dns-routing.svg) · [源](N5-dns-routing.puml) |

### N1 网络拓扑

![N1 网络拓扑](N1-network-topology.svg)

### N2 网络流量路径

![N2 网络流量路径](N2-traffic-flow.svg)

### N3 网络安全

![N3 网络安全](N3-network-security.svg)

### N4 部署

![N4 部署](N4-deployment.svg)

### N5 DNS 与路由

![N5 DNS 与路由](N5-dns-routing.svg)

## 2. 网络规则

网络规则指 N1–N5 共用的决定，图上只画结果，原因写在这里。

- **子网**：一个 VPC，两个 AZ 各一个 public subnet，没有 private subnet，也没有 NAT Gateway。ib-gateway 和 oxs 任务都放在 public subnet 里，各有一个公网 IP，只用于出站。
- **出口**：S3 走免费的 S3 gateway endpoint（ECR 的镜像层也存在 S3，同样走它）；其余出站（ECR API、SSM、Secrets Manager、CloudWatch Logs、IBKR）经 Internet Gateway 走公网地址。
- **入站**：靠安全组挡住公网。sg-ib-gateway 只放行来源是 sg-oxs-task 的 TWS API 端口（paper 4002，live 4001）；sg-oxs-task 没有入站规则。规则的来源写安全组，不写 IP 段。
- **固定域名**：ib-gateway 每次重启都换内网 IP，所以 ECS 服务发现（Cloud Map 私有 DNS 命名空间 `oxs.local`）给它一个固定的域名 `ib-gateway.oxs.local`，A 记录的 TTL 是 10 秒。SSM 里的 `IBKR_*_HOST` 写这个域名，不写 IP。
- **公网 IP**：ECS 服务和 RunTask 的网络配置都要设 `assignPublicIp = ENABLED`，否则在 public subnet 里拉不到镜像，任务启动失败。
- **CPU 架构**：oxs 镜像是 ARM64（Graviton），ib-gateway 镜像是 x86_64（IBKR 只有 x64 安装包）。
- **编号**：图上的步骤编号（例如 ㉘.2、⑩）和 C4 的 [workspace.dsl](../C4_System_architecture/workspace.dsl) 是同一套编号、同一个含义；拉镜像、写日志、DNS 查询是 ECS 和 VPC 自己做的事，C4 不画，所以没有编号。
- **连线标号**：线上的圈字母（Ⓐ–Ⓛ）是网络连接的标号，每个标号是一种连接（从谁到谁、走哪个出口、用什么协议），在 [common/links.iuml](common/links.iuml) 里定义一次，N1–N5 共用；每张图上方的标号表只列这张图用到的行。一条线上写几个标号，就有几种连接走这条线。用圈字母不用圈数字，是为了不和 C4 的步骤编号混用。

## 3. 费用

费用指这套网络本身每月要付的钱，按 us-east-1 的价格估算；ECS 的 vCPU、内存和 S3 存储不算在内。

| 项目 | 每月 |
|---|---|
| ib-gateway 的公网 IPv4（常驻） | 约 $3.6 |
| oxs 任务的公网 IPv4（每次只跑几分钟） | 不到 $0.1 |
| Cloud Map 私有 DNS 命名空间（含一个 Route 53 私有托管区） | 约 $0.6 |
| Internet Gateway、S3 gateway endpoint、路由表、安全组 | 免费 |

## 4. 修改和重新生成

改了子网、出口、安全组、DNS 或任务的网络配置时，先改对应的 `.puml`，再在仓库根目录运行 `make network-diagrams`。`common/style.iuml` 是 5 张图共用的颜色和 AWS 图标；`common/links.iuml` 是共用的连线标号，新增一种连接时先在这里加一行，再在用到它的图的标号表里加上。容器之间的数据流也变了时，同步改 C4 的 workspace.dsl。
