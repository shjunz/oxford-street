# OXS-Strategy dashboard 按基金筛选

- **需求编号**：FR-INFRA-004

## 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：dashboard 原来没有基金的 filter，要知道 deployment id 才能只看一个策略；01 节的回撤 alarm、累计收益和每日 PnL 图不跟着 filter 变。改完以后选基金和策略编号就能只看这个策略

## 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：`Fund`、`Strategy` 下拉框已随"两个 dashboard 按 workflow、container 和岗位筛选"第 6 步写完，从 `fund.yaml` 读，不用在 `deployments.yaml` 加字段、不用写进日志。剩下真实基金和 01 节的图；只部署 `oxs-ops`
- **待决定**：
  - 真实基金的 `fund.yaml` 不进 git，只在本机和 S3；部署的电脑上没有它时，这个基金的策略会归到"没有登记基金"。要定好部署前从 S3 取，还是在仓库里登记代号（由 Account Owner 定）
  - 两个基金用同一个策略时，现在 `cdk synth` 会报错：要先在每个 deployment 上登记基金，这要改 `src/oxs/live/deployments.py`
- **验收标准**：`Fund` 选一个基金，表格里只剩这个基金的 deployment

## 代码

- **谁做**：llx；zsj 验收
- **状态**：没开始
- **步骤**：
  1. 有真实基金时，按待决定的结果登记它的策略
  2. 先试 01 节的两张图能不能跟着 `Fund`、`Strategy` 变，不能就保持标题里的"不跟着 filter 变"

## 部署

- **谁做**：llx
- **状态**：没开始；部署 `oxs-ops`
- **步骤**：
  3. 部署，更新 `aws_dashboard/` 样例和它的第一页
