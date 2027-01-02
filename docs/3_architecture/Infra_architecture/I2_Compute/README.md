# I2 计算

本文件讲计算 domain：ECS cluster、每个 task 和 service、EventBridge schedule，每个 task 跑哪个 image、哪个命令，以及环境、stack 和发布流程。CDK 代码在 `infra/compute_stack.py`、`infra/app.py`、`infra/cdk.json`、`infra/deploy_config.py`。

AD、NFR、PD 编号（决策、非功能需求、待定）和故障模式见上一级的 [Infra README](../README.md)；7 个 domain 怎么连在一起见 [I0 AWS 总览](../I0-aws-overview.svg)。

本文件分为 5 节：

1. 计算与调度：每个 service、task 的运行配置，谁在什么时间启动它
2. 策略运行时间图：每个已部署的策略每天几点运行、每个环节多长时间，图怎么生成
3. 环境与 stack：每个 CDK stack 建哪些资源，第一次部署的顺序
4. 发布流程：代码从仓库到正在运行的 task 的步骤和回滚
5. 资源：从 cdk synth 生成的资源表

## 1. 计算与调度

计算与调度指每个 ECS service、task 的运行配置（规格、架构、image、命令、超时、重试），以及谁在什么时间启动它。

每个 ECS service、task 的运行配置如下；一次临时 task 从开始到结束的请求顺序见 [I1 网络](../I1_Network/README.md)。

| 运行单元 | 启动方式 | 架构 | image（ECR repository） | 命令 | 环境变量 | 规格（vCPU / 内存） | 运行时长、超时 | 失败后 | log group |
|---|---|---|---|---|---|---|---|---|---|
| ECS service `ib-gateway` | live 全天 desired count = 1；paper 阶段 schedule 4 在窗口内改成 1、窗口外 0（同一 IBKR 用户名同时只能有一个会话）；service discovery `ib-gateway.oxs.local` | x86_64（IBKR 只有 x64 安装包） | `ib-gateway`（linux/amd64）：社区 image gnzsnz/ib-gateway（IB Gateway + IBC + Xvfb，AD-44） | image 自带 | IBKR 用户名、密码（I5 安全） | 0.5 vCPU / 2 GB（AD-33） | live 一直运行，paper 阶段只在窗口内；每天 16:05（芝加哥时间，CME 每日休市内）由 IBC 在 container 里重启，不停 task（AD-45） | ECS service 保持 desired count 个在运行 | `/ecs/ib-gateway` |
| ECS task `oxs-live` | schedule 1、2、6；每个请求启动一次，每次独立运行、互不重叠 | ARM64（Graviton） | `oxs`（linux/arm64）；1 个 container、无 sidecar | `rebalance {name} --submit`、`performance {name}`、`daily-sim {name}`（AD-71，不连 IBKR） | `OXS_S3_BUCKET`、`IBKR_*` | 0.5 vCPU / 2 GB（AD-49） | 50 分钟后自己停止；task lock 60 分钟后过期，task 被强制停止时这个策略最多 60 分钟不能调仓，做日内调仓前要缩短 | 启动失败由 EventBridge 重试，最多 10 分钟（AD-28）；`rebalance --submit` 只在调仓时间点后 10 分钟内运行（AD-24） | `/ecs/oxs-live` |
| ECS task `oxs-data-update` | schedule 3；每个交易日休市后一次 | ARM64（Graviton） | `oxs`（和 oxs-live 同一个） | `data_update_{provider}` | `OXS_S3_BUCKET`、`IBKR_*`（I5 安全）；`data_update_fed` 不用 `IBKR_*` | 先用 1 vCPU / 4 GB，部署后按用量调整 | 没有时间限制；增量更新 | 整体重跑（每一步幂等）；启动失败由 EventBridge 重试，最多 10 分钟（AD-28） | `/ecs/oxs-data-update` |
| ECS task `oxs-research` | schedule 5；每个交易日一次 | ARM64（Graviton） | `oxs-agent`（AD-67） | `research_hypothesis` | `OXS_S3_BUCKET`、发送 trace 的 `OTEL_*` 等（AD-67） | 0.5 vCPU / 2 GB（AD-63） | 每次约 5 分钟 | 不重试；当天的 token 到上限时标出触顶、正常结束（AD-61） | `/ecs/oxs-research` |

- **重试和 client ID**：task 启动以后失败不自动重试（AD-28）；同时运行的程序每个策略、每种命令各一个固定的 client ID（AD-34）。
- **rebalance 的时间点**：来自 `config.yaml` 的 `rebalance.times`；每个工作日都触发，不是调仓日就直接结束。
- **时区和日志**：所有 schedule 都用芝加哥时间；log group 都保留 30 天。
- **TK 步骤**：图里按数据流向画了 TK1–TK6：schedule 启动 task（TK1），task 启动前读 IBKR 连接设置（TK2）、`ib-gateway` 读 IBKR 用户名和密码（TK3），`ib-gateway` 连 IBKR 交易服务器（TK4），task 从 S3 取回上次保存的文件（TK5）、结束时写回 S3（TK6）；`oxs-research` 调用 Amazon Bedrock（HY2.4）。每个任务在每一步具体做什么写在图上方的步骤表里。

![I2 计算与调度](I2-compute.svg)

## 2. 策略运行时间图

策略运行时间图指 [docs/4_Deployed_Schedule/](../../../4_Deployed_Schedule/README.md) 里每个已部署策略和 News agent 每个 workflow 的两张图：每天几点触发、每次运行每个环节多长时间。那里写给 Researcher，不写 AWS 细节；图怎么生成写在这里。`make strategy-diagrams` 运行 `docs/4_Deployed_Schedule/render/deployed-strategy.py`，先登录 AWS（aws CLI），按 `infra/cdk.json` 里这个环境的 region 和 bucket 读：

- **哪些策略有图**：schedule group `oxs-live-sg` 里，这个策略的 rebalance 或 performance schedule 至少有一条是 ENABLED。
- **哪些 agent 定时有图**：脚本的 `AGENTS` 里列出的 schedule（`oxs-live-sg` 的 `oxs-data-update-fed`、`oxs-research-sg` 的 `oxs-research`），状态是 ENABLED。新增 agent 定时要在 `AGENTS` 里加一项，写明 schedule 名、图的文件夹和审计的位置。
- **触发时间**：每条 schedule（`get-schedule`）的 cron 表达式、时区、启动哪个命令和哪个版本的 task definition，以及 ib-gateway 的启停窗口（AD-55）。
- **task 规格**：ECS task definition 的 CPU、内存和架构（`describe-task-definition`），只记进 `run-timeline.json`，不画进图。
- **耗时**：S3 上最近 `DAYS` 天（默认 10 天）每次运行写的运行审计 `strategy/{策略名}/_meta/audit/*.json` 、`providers/{供应商}/_meta/audit/*.json` 和 `research/_meta/audit/*.json`。从 schedule 触发到程序开始的时间按审计的 `started_at` 减去触发时间算；每个环节的耗时取审计的 `steps`（`oxs.runtime.timing`），步骤改编号以前的旧环节名按脚本的 `OLD_STEPS` 换成新编号。没有 `steps` 的旧运行只画总时长；不是 schedule 触发的运行（干跑、手动重跑）不计入。
- **输出**：`docs/4_Deployed_Schedule/Strategy/` 里每个策略一个文件夹，里面按 deployment 的 `mode`（`strategy/deployments.yaml`）分成 `Paper/`、`Live/`；schedule 命令里的 `--deployment` 决定它算哪一个。`docs/4_Deployed_Schedule/Agent/{agent}/` 里每个 workflow 一个文件夹（`FN_FedNews/`、`HY_Hypothesis/`）。`run-timeline.json` 不含账户 ID 和 ARN（AD-42），图只按它画；新图在脚本的 `CHARTS` 里加一项。

```bash
make strategy-diagrams                  # prod，最近 10 天
make strategy-diagrams ENV=dev DAYS=5
uv run --no-project python docs/4_Deployed_Schedule/render/deployed-strategy.py . --from-json   # 只按 .json 重画
```

调仓间隔最短 5 分钟（AD-57）。

## 3. 环境与 stack

环境与 stack 指每个环境由哪些 CDK stack 组成、每个 stack 建哪些资源、stack 之间谁依赖谁。环境和账号见 [Infra README](../README.md) 第 2.1 节；现在不用 AWS Organizations，开 dev 账号时再建（AD-42）。

Developer 在本机 `infra/` 下运行 `npx aws-cdk deploy <stack> -c env=prod`，每个 stack 部署成一个 CloudFormation stack，Region 是 eu-west-2（AD-41）。部署用 IAM 用户 `oxs-deployer`，本机先运行 `aws login --region eu-west-2` 登录；`~/.aws/config` 里没写 region，`aws` 命令都要带 `--region eu-west-2`。每个环境的桶名、stack 名前缀、定时开关、client ID 基数、data_update 用的账户和 Gateway image 版本写在 `infra/cdk.json` 的 `environments`；账号 ID 和告警邮箱不进 git，写在本机 `.env` 的 `OXS_{ENV}_AWS_ACCOUNT`、`OXS_{ENV}_ALERT_EMAIL`（AD-42）；`-c ib_gateway_count=0`、`-c schedules_enabled=false` 只对这一次 deploy 生效。`cdk.json` 的 context 还显式写了 `"@aws-cdk/core:defaultCrossStackReferences": "strong"`，stack 之间的引用方式不随 CDK 的默认改变。

| stack | 状态 | 建哪些资源 | 依赖 |
|---|---|---|---|
| `oxs-storage` | 已部署（`infra/storage_stack.py`） | S3 bucket `oxs-s3-bucket-1213`；termination protection 开启，删 stack 时不删 bucket | — |
| `oxs-network` | 已部署（`infra/network_stack.py`） | VPC、2 个 public subnet、Internet Gateway、S3 gateway endpoint、route table、security group、private DNS namespace `oxs.local` | — |
| `oxs-identity` | 已部署（`infra/identity_stack.py`、`infra/security.py`） | IAM task execution role、task role（`oxs`、`oxs-data-update`、`oxs-research`、`ib-gateway`）、SSM 连接设置（`ACCOUNT_ID` 和登录参数除外，AD-52） | — |
| `oxs-compute` | 已部署（`infra/compute_stack.py`） | ECS cluster、task definition `oxs-live`、`oxs-data-update`、`oxs-research`、`ib-gateway`、ECS service `ib-gateway`、ECR repository、log group、schedule group `oxs-live-sg` 和 schedule（从 `strategy/*/config.yaml` 生成）、schedule group `oxs-research-sg` 和 schedule `oxs-research`（AD-63、AD-65）、role `oxs-scheduler` | `oxs-network`、`oxs-identity` |
| `oxs-ops` | 已部署（`infra/ops_stack.py`、`infra/monitoring.py`、`infra/cost.py`） | EventBridge rule、task 停止事件的 log group、alarm 和 metric filter（含每个上线策略的回撤 alarm）、dashboard `OXS-Infra`、`OXS-Strategy`、SNS topic `oxs-alerts`、`oxs-cost-stop`、`oxs-research-stop`，budget `oxs-live-budget`、`oxs-research-budget`，Lambda `oxs-cost-stop`、`oxs-research-stop` 和它们的 role | `oxs-compute`（metric filter 挂在它建的 log group 上）；读 `strategy/deployments.yaml` 和 `strategy/*/config.yaml` |

第一次部署按下面的顺序做（AD-53）：

1. 按 `.env.example` 在 `.env` 填 `OXS_PROD_AWS_ACCOUNT`，`OXS_PROD_ALERT_EMAIL` 先留空（AD-42）；再运行 `npx aws-cdk deploy oxs-network oxs-identity -c env=prod`。
2. 手动放入 IBKR 的用户名、密码和每个账户的账户号（AD-52）：`aws ssm put-parameter --name /oxs/ibkr/PAPER_TWS_USERID --type SecureString --value …`，`PAPER_TWS_PASSWORD` 同样（有 live 账户时再放 `LIVE_TWS_USERID`、`LIVE_TWS_PASSWORD`，AD-56）；`aws ssm put-parameter --name /oxs/ibkr/IBKR_STRATEGY_EXAMPLE_ACCOUNT_ID --type String --value DU…`。
3. `npx aws-cdk deploy oxs-compute -c env=prod -c ib_gateway_count=0`：建出 ECR repository 和 log group，Gateway 先不启动。
4. 在 `.env` 填 `OXS_PROD_ALERT_EMAIL`，`npx aws-cdk deploy oxs-ops -c env=prod`，在邮件里确认 SNS 订阅：Gateway 启动前先有告警和 $10 的自动停用；`oxs-ops` 的 metric filter 挂在第 3 步建出的 log group 上，所以排在第 3 步之后。
5. 在仓库根目录运行 `make ib-gateway-image`，把输出的 digest 写进 `cdk.json` 的 `ib_gateway_digest` 并提交，再运行 `make push-image`：oxs image 的 tag 是当前提交（AD-31），提交在推送之后会找不到 image。
6. `npx aws-cdk deploy oxs-compute -c env=prod -c ib_gateway_count=1`：Gateway 启动并登录；查 `/ecs/ib-gateway` 的日志确认登录成功。paper 阶段 `cdk.json` 的 `ib_gateway_count` 是 0，`-c ib_gateway_count=1` 只为这次测试启动 Gateway，下一个窗口结束时会停（AD-55）；测完可以 `aws ecs update-service --cluster oxs --service ib-gateway --desired-count 0` 手动停。
7. 用 `aws ecs run-task` 手动跑一次 `oxs-live` 的 dry run，确认能连上 Gateway、能读写 S3；再把 `schedules_enabled` 改成 true 并 deploy `oxs-compute`。

## 4. 发布流程

发布流程指代码从 Git 仓库到正在运行的 task 要经过的步骤，以及出错时怎么回滚。

1. **测试**：每个 PR 由 GitHub Actions 跑 `pytest`、`cdk synth` 和岗位职责范围检查（AD-68，规则见 [5_CICD](../../../5_CICD/README.md) 第 3 节），合并和启用之前在本机跑 `uv run pytest`。部署前还要通过哪些检查：未定义（PD-20）。
2. **构建**：在 Developer 本机构建、准备三个 image（AD-30）。
   - `oxs`：仓库根目录的 `Dockerfile`，`make image` 构建 linux/arm64（Graviton）；image 里设 `OXS_GIT_SHA` = 当前提交，工作区有没提交的改动时拒绝构建。只装 task 用到的依赖，不加 provenance、SBOM 记录，ECR 只保留最近 3 个（AD-58）。image 里只有 `src/`、`strategy/` 和 `docs/3_architecture/Data_architecture/D3_physical/schemas/`：`oxs.agent_hypothesis` 用这些 D3 schema 校验模型的回答和写出的文件。task 运行时只写 `data/`、`strategy/`、`accounts/`，这三个文件夹归非 root 用户 `oxs`，其他地方不可写；代码新增写本地的文件夹时要同时改 `Dockerfile`，`tests/3_unit_test/runtime/test_task.py` 会检查。
   - `oxs-agent`：同一个 `Dockerfile`，`make image` 一起构建，多装 `agent` extra，不装 `live` extra，只给 `oxs-research` 用（AD-67）；ECR 也只保留最近 3 个。
   - `ib-gateway`：linux/amd64（IBKR 只有 x64 安装包）；社区 image `gnzsnz/ib-gateway` 的 stable 系列（AD-44），版本写在 `cdk.json` 的 `ib_gateway_version`，`make ib-gateway-image` 原样复制到我们的 ECR，打印 digest 写进 `ib_gateway_digest`，task definition 按 digest 引用（AD-43）。
   - image tag 用 git sha 或 IB Gateway 版本号，不用 `latest`；ECR 的 tag 不能覆盖（AD-31）。
3. **推送**：`make push-image` 把 `oxs`、`oxs-agent` 推到 ECR，经 internet，HTTPS；两个 image 用同一个 tag，每次都要一起推送。
4. **部署**：本机在 `infra/` 下先运行 `npx aws-cdk diff -c env=prod`，看哪些 stack 有变化，再用 `npx aws-cdk deploy <有变化的 stack> -c env=prod` 一次部署所有有变化的 stack，只在周末或收盘后发布。只改了 `src/`、`strategy/` 时一般只有 `oxs-compute` 有变化；改了 `infra/` 时其他 stack 也可能有变化，例如 dashboard、alarm 在 `oxs-ops`。`oxs-ops` 依赖 `oxs-compute`，一条命令部署时 CDK 先部署 `oxs-compute`；只部署 `oxs-ops` 时 CDK 也会带上 `oxs-compute`，不想动 `oxs-compute` 就加 `--exclusively`。task definition 的 image tag 是当前提交（`-c image_tag=…` 可以指定），ECS 生成新的 task definition 版本；当前提交没有推送 image 时（例如只改了 `infra/`、`docs/`），要用 `-c image_tag=<正在运行的 git sha>`，否则 task 拉不到 image。
5. **换新版本**：
   - `oxs-live`、`oxs-data-update`：schedule 和 task definition 在同一个 stack，同一次 deploy 把 schedule 改成新版本号（AD-25、AD-32）。
   - `ib-gateway`：先停旧的再起新的（`minimumHealthyPercent = 0`），因为同一 IBKR 用户名只能有一个会话；只在收盘后发布，短暂断开可以接受（AD-38）。
   - 名字固定的资源要重建（例如 budget 改通知线）：CloudFormation 先建新的、再删旧的，同名会失败、回滚；`cdk diff` 里名字固定的资源出现 "may be replaced" 时，先用 `aws budgets describe-budget` 之类的命令存下旧配置，删掉旧资源，马上 deploy，不改名字绕过去（2026-12-27）。
   - schedule 换 schedule group（AD-64）：在非交易时间分两次 deploy `oxs-compute`，两次都带正在运行的 `image_tag`。第一次本机临时让 `_schedules` 建好 group 和 role 就返回（不提交），删掉旧 group 和里面的 schedule；第二次用提交的代码在新 group 里建回来，两次之间没有 schedule。原地改会到新 group 里找、找不到；新建再删旧会因为同名、建不出来。之后再 deploy `oxs-ops`，最后核对 ENABLED 的 schedule 和换 group 前一条不差。
6. **回滚**：用上一个提交 deploy：`npx aws-cdk deploy oxs-compute -c env=prod -c image_tag=<上一个 git sha>`，schedule 指向用旧 image 的版本（AD-39）。第一个有 `oxs-agent` 的提交之前的版本没有这个 image：退回它们时要用那个提交的代码 deploy，不能只改 `image_tag`，否则 `oxs-research` 拉不到 image（交易不受影响）。

待办：

- [ ] PD-20：发布前要通过哪些检查

## 5. 资源

资源指本 domain 在 AWS 里实际建出的每个资源，包括 ECS cluster、task definition、service、ECR repository 和每条 schedule。表由 `make infra-resources` 先运行 `cdk synth`，再用 [render/resources.py](../render/resources.py) 读 `infra/cdk.out` 的 CloudFormation template 生成，和部署的资源一致；名字以这张表为准。

<!-- resources:start -->
本表由 `make infra-resources` 从 `cdk synth` 的 CloudFormation template 生成，共 32 个资源，不要手改。

| AWS service | 资源类型 | 名字 | 主要设置 | CDK 文件 |
| --- | --- | --- | --- | --- |
| ECR | Repository | `ib-gateway` | tag IMMUTABLE；没有 lifecycle rule | `infra/compute_stack.py` |
| ECR | Repository | `oxs` | tag IMMUTABLE；keep the last 3 tagged images | `infra/compute_stack.py` |
| ECR | Repository | `oxs-agent` | tag IMMUTABLE；keep the last 3 tagged images | `infra/compute_stack.py` |
| ECS | Cluster | `oxs` | — | `infra/compute_stack.py` |
| ECS | Service | `ib-gateway` | desired count 0；minimumHealthyPercent 0、maximumPercent 100 | `infra/compute_stack.py` |
| ECS | TaskDefinition | `ib-gateway` | 0.5 vCPU / 2 GB，X86_64；1 个 container | `infra/compute_stack.py` |
| ECS | TaskDefinition | `oxs-data-update` | 1 vCPU / 4 GB，ARM64；1 个 container | `infra/compute_stack.py` |
| ECS | TaskDefinition | `oxs-live` | 0.5 vCPU / 2 GB，ARM64；1 个 container | `infra/compute_stack.py` |
| ECS | TaskDefinition | `oxs-research` | 0.5 vCPU / 2 GB，ARM64；1 个 container | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-daily-sim-strategy_example` | cron(15 17 ? * MON-FRI *)（America/Chicago），ENABLED；strategy_example strategy_example daily simulation (paper) | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-data-update-fed` | cron(45 16 ? * MON-FRI *)（America/Chicago），ENABLED；fed news data update | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-data-update-ibkr` | cron(45 16 ? * MON-FRI *)（America/Chicago），ENABLED；ibkr data update | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-gateway-start-0815` | cron(15 8 ? * MON-FRI *)（America/Chicago），ENABLED；ib-gateway desired count 1 | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-gateway-stop-1735` | cron(35 17 ? * MON-FRI *)（America/Chicago），ENABLED；ib-gateway desired count 0 | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-performance-strategy_example` | cron(15 16 ? * MON-FRI *)（America/Chicago），ENABLED；strategy_example strategy_example performance | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-rebalance-strategy_example-0830` | cron(30 8 ? * MON-FRI *)（America/Chicago），ENABLED；strategy_example strategy_example rebalance --submit | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-rebalance-strategy_example-0900` | cron(0 9 ? * MON-FRI *)（America/Chicago），ENABLED；strategy_example strategy_example rebalance --submit | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-rebalance-strategy_example-0930` | cron(30 9 ? * MON-FRI *)（America/Chicago），ENABLED；strategy_example strategy_example rebalance --submit | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-rebalance-strategy_example-1000` | cron(0 10 ? * MON-FRI *)（America/Chicago），ENABLED；strategy_example strategy_example rebalance --submit | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-rebalance-strategy_example-1030` | cron(30 10 ? * MON-FRI *)（America/Chicago），ENABLED；strategy_example strategy_example rebalance --submit | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-rebalance-strategy_example-1100` | cron(0 11 ? * MON-FRI *)（America/Chicago），ENABLED；strategy_example strategy_example rebalance --submit | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-rebalance-strategy_example-1130` | cron(30 11 ? * MON-FRI *)（America/Chicago），ENABLED；strategy_example strategy_example rebalance --submit | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-rebalance-strategy_example-1200` | cron(0 12 ? * MON-FRI *)（America/Chicago），ENABLED；strategy_example strategy_example rebalance --submit | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-rebalance-strategy_example-1230` | cron(30 12 ? * MON-FRI *)（America/Chicago），ENABLED；strategy_example strategy_example rebalance --submit | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-rebalance-strategy_example-1300` | cron(0 13 ? * MON-FRI *)（America/Chicago），ENABLED；strategy_example strategy_example rebalance --submit | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-rebalance-strategy_example-1330` | cron(30 13 ? * MON-FRI *)（America/Chicago），ENABLED；strategy_example strategy_example rebalance --submit | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-rebalance-strategy_example-1400` | cron(0 14 ? * MON-FRI *)（America/Chicago），ENABLED；strategy_example strategy_example rebalance --submit | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-rebalance-strategy_example-1430` | cron(30 14 ? * MON-FRI *)（America/Chicago），ENABLED；strategy_example strategy_example rebalance --submit | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-rebalance-strategy_example-1500` | cron(0 15 ? * MON-FRI *)（America/Chicago），ENABLED；strategy_example strategy_example rebalance --submit | `infra/compute_stack.py` |
| EventBridge Scheduler | Schedule | `oxs-research` | cron(15 17 ? * MON-FRI *)（America/Chicago），ENABLED；economic hypotheses from the day's news | `infra/compute_stack.py` |
| EventBridge Scheduler | ScheduleGroup | `oxs-live-sg` | — | `infra/compute_stack.py` |
| EventBridge Scheduler | ScheduleGroup | `oxs-research-sg` | — | `infra/compute_stack.py` |
<!-- resources:end -->
