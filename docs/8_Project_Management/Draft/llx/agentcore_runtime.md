# Agent PR 3：搬到 AgentCore Runtime

- **需求编号**：FR-AI-003

## 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：把 graph 搬到 AgentCore Runtime 运行，`oxs-research` 只负责定时启动、读写数据和调用 Runtime。eu-west-2 支持 Runtime。目的是学习和展示 Amazon Bedrock AgentCore

## 草案

- **谁做**：llx
- **状态**：进行中；还有问题待决定
- **范围和接口**：`src/oxs/agent_hypothesis`、`infra/`；C2 新增 AgentCore Runtime
- **待决定**：什么时候开始（可以和期货 PR 并行，也可以排在它们之后）；开工前同意 C2 的改动。都由 Ops 定
- **验收标准**：一次定时运行经 Runtime 完成，结果格式和 ECS 上一致；停用 `oxs-research-sg` 后不会再有 Runtime 调用

### 设计

- **分工**：`oxs-research` 做 HY1、写摘要，再把当天有关新闻的 ID、`run_id` 和当天已花的费用发给 Runtime；Runtime 跑 graph，返回假设、批评和每次模型调用的记录；`oxs-research` 校验后写出（HY3）。
- **权限**：Runtime 用单独的 role，只能读工具用到的 S3 前缀、调用配置里的模型、写自己的日志，没有 S3 写权限；`oxs-research` 只加调用这一个 Runtime 的权限。
- **入口**：`oxs-agent` image 加 Runtime 的 HTTP 入口，和 ECS 用同一份 graph 代码。
- **审计**：费用上限和 `record_llm_call` 现在依赖同一个进程，搬过去以后由返回结果带回。Runtime 中途失败时，从它的日志补算当天已花的费用。
- **退路**：`config.yaml` 新增 `runtime: ecs | agentcore`，Runtime 出问题时改回 `ecs`。
- **架构**：新增 Runtime 会改 C2 和 Infra 图，C2 只在 Ops 明确同意后才改。

## 代码

- **谁做**：llx
- **状态**：没开始
- **步骤**：先查清 Runtime 在账单里的 service 名，再写代码和部署

## 部署

- **谁做**：llx
- **状态**：没开始；先查清 Runtime 在账单里的 service 名，再部署
