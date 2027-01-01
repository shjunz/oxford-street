# AWS 资源按 workflow 命名

- **需求编号**：FR-INFRA-004

## 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：AWS 上的名字（`oxs-data-update-fed`、`oxs-research`）和 workflow 的名字对不上，要查表才知道哪条是 FN、哪条是 HY。改完以后，在 AWS console 里看名字就知道是哪个 workflow

## 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：改名在 AWS 上是建新的、删旧的。业务数据在 S3，路径按策略和供应商分，不含 schedule 和 task 的名字，所以不用迁移、不会丢

  | 资源 | 改名的后果 | 建议 |
  | --- | --- | --- |
  | schedule，例如 `oxs-data-update-fed` | 没有历史数据；新旧交替时可能漏跑或重复触发 | 改 |
  | alarm | 状态和历史从头开始 | 名字里有 workflow 的改 |
  | task definition、log group，例如 `oxs-live` | 一个 task 跑两个 workflow（RB 和 PF、MD 和 FN），对不上一个名字；旧 log group 现在的设置是跟着删除，30 天日志会丢 | 不改 |
  | IAM role、budget、SNS topic | 权限和订阅要重建，邮件订阅要重新确认 | 不改 |
  | S3 bucket、ECR repository | 要搬数据或重新上传 image | 不改 |

  新名字把 workflow 放在最前，保留 deployment 和时间：`oxs-RB-{deployment}-{HHMM}`、`oxs-PF-{deployment}`、`oxs-MD-ibkr`、`oxs-FN-fed`、`oxs-HY`。`ib-gateway` 的启停不属于 workflow，不改
- **待决定**：只改 schedule 和 alarm，还是也把 task 拆成每个 workflow 一个。建议只改 schedule 和 alarm；按 workflow 看日志用 dashboard 的 Workflow 下拉框
- **验收标准**：改名前后每条 schedule 的时间、命令、开关相同；部署后第一个交易日 5 个 workflow 都按时运行，没有漏跑或重复；S3 的文件和日志都还在

## 代码

- **谁做**：llx
- **状态**：没开始
- **步骤**：
  1. 改 `infra/compute_stack.py`、`infra/deploy_config.py` 的名字，`src/oxs/live/deployments.py` 里 id 长度的说明，以及测试
  2. 改 `deployed-strategy.py` 的 `AGENTS`、`infra/alert_messages.py`、Deployed_Schedule 的对照表和 Infra 文档；在 Infra README 加一条决策

## 部署

- **谁做**：llx
- **状态**：没开始；暂时不动 AWS，llx 同意后再做
- **步骤**：
  3. 先存下现在全部 schedule 的配置，再用 `cdk diff` 确认只有 schedule 和 alarm 变了、task 和 log group 没变
  4. 周末部署 `oxs-compute`、`oxs-ops`，再核对没有旧名字的 schedule 留下；出错时部署上一个提交
