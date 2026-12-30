# 经济假设（oxs.agent_hypothesis）

oxs_hypothesis 每个交易日读当天下载的新闻，经 Amazon Bedrock 调用 Amazon Nova Micro 过滤新闻、写摘要、提出经济假设，交给 Quant Researcher 挑选；Quant Researcher 用 review 命令写回每条假设的状态和否决原因。过滤和写摘要由代码固定分批做，每篇新闻都问到；提出假设由 agent 做，模型自己决定还要读哪些正文、查哪些背景和行情。

本文按从业务到技术的顺序分为 5 部分，技术索引附在文末：01. Business Overview、02. Business Workflow、03. Available Resources、04. Daily Operations、05. Current Status & Roadmap。

## 01. Business Overview

Business Overview 指这个模块替谁做什么、在整个系统的哪一步。

| 项目 | 内容 |
| --- | --- |
| 业务目标 | 每天把当天的新闻变成几条可以检验的经济假设，Quant Researcher 不用自己读完所有新闻 |
| 适用岗位 | ETL / Quant Researcher（主）、Strategy / Portfolio Manager、Operations / Quant Developer |
| 职责 | HY1 读当天新闻和以前提出过的假设；HY2 过滤、写摘要、提出经济假设；HY3 写出摘要和假设；HY4、HY5 Quant Researcher 查看假设、写回状态 |
| 不做的事 | 不写数学公式、不写因子定义、不做统计检验；不写策略包、不进 rebalance、不下单；不读写 `strategy/`、`accounts/` |
| 什么时候运行 | `run`：ECS task `oxs-research`，每个交易日芝加哥时间 17:15，在新闻下载之后（schedule group `oxs-research-sg`）；`list`、`review`：Quant Researcher 在本机手动运行 |

### 谁验收哪个 component

下表列出本模块 C3 图上每个 component 的负责岗位（别人改这个文件时要它批准）、验收岗位（审查它的业务规则、确认结果对不对）和协作岗位（用到它的结果），C3 图上每个框也标着验收岗位。各岗位的职责范围见 [根目录 README](../../../README.md) 第 3 部分。

<!-- component-owners:start（make diagrams 从 workspace.dsl 生成，不要手改） -->
| C3 分组 | 状态 | 负责岗位 | 验收岗位 | 协作岗位 | component |
| --- | --- | --- | --- | --- | --- |
| 入口和配置 | 已实现 | Developer | Developer | Researcher | `__main__.py` |
| 入口和配置 | 已实现 | Researcher | Researcher | Developer | `config.yaml` |
| 运行流程 | 已实现 | Researcher | Researcher | Portfolio Manager | `workflow_hy.py` |
| agents：三个 agent | 已实现 | Portfolio Manager | Portfolio Manager | Researcher | `agents/supervisor.py` |
| agents：三个 agent | 已实现 | Portfolio Manager | Portfolio Manager | Researcher | `agents/hypothesis.py` |
| agents：三个 agent | 已实现 | Portfolio Manager | Portfolio Manager | Researcher | `agents/critic.py` |
| engines：两个引擎 | 已实现 | Portfolio Manager | Portfolio Manager | Researcher | `engines/native.py` |
| engines：两个引擎 | 已实现 | Portfolio Manager | Portfolio Manager | Researcher | `engines/graph.py` |
| common：共用 | 已实现 | Portfolio Manager | Portfolio Manager | Researcher | `common/desk.py` |
| common：共用 | 已实现 | Developer | Developer | Researcher | `common/chat_agent.py` |
| common：共用 | 已实现 | Developer | Developer | Researcher | `common/llm.py` |
| 评审 | 已实现 | Researcher | Researcher | — | `review.py` |
<!-- component-owners:end -->

## 02. Business Workflow

Business Workflow 指一次运行从读新闻到写出假设经过的步骤。

**场景和步骤**：本 container 的代码执行 [Workflow_HY](../../../docs/3_architecture/System_architecture/C2_Container/HY_Hypothesis/Workflow_HY.svg) 的 HY1–HY5；编号和每一步的转移数据见 [workflow_registry.md](../../../docs/2_Core_Entity/Workflow_Entity/workflow_registry.md)。

![C3 经济假设](../../../docs/3_architecture/System_architecture/C3_Component/C3-agent_hypothesis.svg)

```mermaid
flowchart LR
    N[新闻目录、bronze 正文<br>research/news/、providers/fed/bronze/news/] --> S[HY2 过滤、写摘要<br>每批最多 10 篇]
    S --> M[research/news/date=…/summary.jsonl]
    S --> H[HY2 agent 提出经济假设<br>最多 10 轮、每次最多 3 条]
    P[工具：当天正文、以前的摘要、<br>最近 30 天的假设和评审、gold 日线] --> H
    H --> R[research/hypothesis/date=…/run_id.json]
    R --> Q[Quant Researcher<br>list、review]
    Q --> V[research/hypothesis_review/]
```

### 每一步做什么

- **HY1 读输入**：从新闻目录找出当天的新闻，再到各供应商的 bronze 取正文；正文已经被删掉的新闻跳过。同时读当天已有的摘要、当天以前的运行和最近 `lookback_days` 天的假设及最新评审。
- **HY2 过滤、写摘要**：还没有摘要的新闻分批发给模型，每批最多 10 篇、输入不超过 10 万 token。模型对每篇新闻回答是否和交易的期货有关，有关的写 2 到 4 句摘要。模型漏答或没通过校验的新闻在同一次运行里再问，先每批最多 3 篇，再每批 1 篇；仍然没有的计入 `summaries_missing`，到费用上限时不再补问。
- **HY2 提出假设（agent）**：agent 的第一条消息是当天新的有关摘要（编号 N1、N2…）。之后每一轮模型选工具调用，代码执行后把结果放进下一轮：`read_articles` 读这些新闻的正文（每次最多 `max_read_articles` 篇，每篇最多 `max_article_chars` 字符）、`search_news` 查以前几天的有关摘要、`past_hypotheses` 查最近 `lookback_days` 天的假设和最新评审、`price_history` 读公有 gold 里连续合约的日线收盘价（最多 `max_price_days` 天）。模型调用 `record_hypotheses` 就结束，最多 `max_hypotheses` 条假设，每条写明经济逻辑、传导机制、涉及品种、预期方向、预期时间范围和引用的新闻。最多 `max_rounds` 轮，最后一轮只能调用 `record_hypotheses`；对话快超过输入上限时，已经读过的正文从对话里去掉。工具出错（编号不对、品种不在配置里）时把错误作为工具结果交回模型，运行继续。
- **HY3 写出**：摘要和假设都先按 D3 schema 校验。引用了当天无关新闻、或者品种不在 `config.yaml` 里的假设直接丢掉。每次运行写一份结果，记下 agent 用了几轮（`rounds`）；运行出错也写，这样费用能算进当天。

### 为什么摘要不交给 agent

本机用 2026-12-27 的 35 篇真实新闻试过让 agent 自己读新闻、写摘要：Nova Micro 在 10 轮内常常只看标题就把讲话和 FOMC 纪要判成无关，漏写摘要，假设也更少。所以摘要仍由代码分批做，agent 只负责提出假设。

### 怎么让模型按格式回答

每次调用都用 Converse API 的工具，`toolChoice` 让模型只能用工具回答，不从文字里解析 JSON：写摘要的每一批只给 `record_summaries` 并指定它；agent 的每一轮给 5 个工具、由模型选，最后一轮只给 `record_hypotheses` 并指定它。新闻在请求里用短编号（N1、N2…），模型回答编号，代码再换回新闻 ID，因为模型会把很长的新闻 ID 缩短。Nova 偶尔返回 `ModelErrorException`（工具调用的输出不完整），同一个请求最多再发 2 次。提出假设的工具 schema 从 D3 的 `economic-hypothesis.schema.json` 生成，去掉 `hypothesis_id`（由代码编号），品种只能从 `config.yaml` 的 `instruments` 里选。

### 多 agent 引擎（langgraph）

提出假设有两个引擎，由 `config.yaml` 的 `engine` 选。默认的 `langgraph` 用 LangChain 和 LangGraph 跑三个 agent；`native` 是上面的单个 agent，`langgraph` 出问题时改回它。

- **Supervisor**：每一步调用一次模型，选下一步是提出（`propose`）、批评（`criticise`）、修改（`revise`）还是结束（`finish`）。代码检查两条规则：没有批评的假设不能结束，最多修改 `max_revisions` 次。选了不允许的一步时，代码改走允许的那一步，并计入 `overruled`。
- **Hypothesis agent**：提示词和工具与 `native` 相同。修改时只重写 critic 判为 `revise` 的假设，编号不变；重写后没通过校验的保留原来的版本。
- **Critic agent**：用同样的只读工具核对每条假设，给出 `accept`、`revise` 或 `reject` 和理由。被 `reject` 的假设也写出，批评写在假设的 `critique` 里，采纳与否仍由 Quant Researcher 决定。
- **费用上限和审计**：LangChain 自己调用模型，`common/chat_agent.py` 的 middleware 在每次调用前查输入上限和当天的费用上限，调用后把费用和内容记进运行审计，`agent` 字段写明是谁发的。

- **Trace**：AWS 上用 `opentelemetry-instrument` 启动，每次运行一条 trace，能看到每个 agent、每次模型调用的 prompt 和 token、每次工具调用；`session.id` 就是 `run_id`，和运行审计对得上。在 console 的 CloudWatch → GenAI Observability 里看，发不出去时运行照常结束。本机运行不发 trace。

流程图由 `make agent-graph` 从 `engines/graph.py` 生成，虚线是 supervisor 可以选的去向：

![LangGraph 流程](agent-graph.svg)

两个引擎用 2026-12-27 的同一批摘要各跑一次，三个 agent 都用 Nova Micro，结果如下。只有一天、各一次，不足以说明哪个更好；采纳率要等盲评。

| 指标 | native | langgraph |
| --- | --- | --- |
| 提出的假设 | 3 | 3 |
| 没通过校验 | 0 / 3 | 0 / 4 |
| 模型调用次数 | 5 | 20 |
| 费用 | $0.0023 | $0.0047 |
| 耗时 | 5.0 秒 | 13.3 秒 |
| 修改次数 | — | 1 |
| supervisor 选错、被规则纠正 | — | 2 |

### 每天的费用上限

每天的上限 = 月预算 ÷ 每月交易日数，现在是 $3 ÷ 22 ≈ $0.136。每次调用前，按估算的输入 token 和最长的回答算出最多花多少钱，加上当天已经花的会超过上限时就不发，这次运行标出 `capped`、正常结束。

**数值示例**（示例数字）：当天以前的运行已经花了 $0.1350，下一次调用估算有 30000 个输入 token，回答最多 4096 个 token。

```
最多花费 = 30000 × $0.049 ÷ 100 万 + 4096 × $0.196 ÷ 100 万 = $0.00147 + $0.00080 = $0.00227
$0.1350 + $0.00227 = $0.1373 > $0.1364，不发这次调用
```

### 同一天再运行

同一天再运行只补没有摘要的新闻。当天已经有一次运行做完了提出假设这一步（`proposed` 为 true）时，只把那次以后新写的有关摘要交给 agent，以前提出的假设照样能用 `past_hypotheses` 查到、用来去重；新的假设编号接在当天已有的编号后面。

## 03. Available Resources

Available Resources 指你能用的命令、配置和数据。

| 资源 | 内容 | 位置 |
| --- | --- | --- |
| 命令 | `run`（HY1–HY3）、`list`（HY4）、`review`（HY5）、`compare`（对比两个引擎） | `__main__.py` |
| 配置 | 模型 ID、Region、模型自己的请求参数（Nova 的 topK）、提示词版本、单价、月预算、每月交易日数、每次调用的 token 上限、品种、每次最多几条假设、去重读几天、agent 的轮数（`max_rounds`）、引擎（`engine`）、最多修改几次（`max_revisions`）、langgraph 每个 agent 自己的模型和轮数（`agents`）、`read_articles` 和 `price_history` 的上限 | `config.yaml` |
| 新闻 | 新闻目录 `research/news/date=…/index.jsonl`；正文 `providers/fed/bronze/news/`（15 天后删掉） | 见 [数据ETL](../etl/README.md) |
| 摘要 | `research/news/date=…/summary.jsonl`，长期保存 | D3 `news-summary.schema.json` |
| 假设 | `research/hypothesis/date=…/{run_id}.json`，每次运行一份 | D3 `economic-hypothesis.schema.json` |
| 评审 | `research/hypothesis_review/{hypothesis_id}/{reviewed_at}.json`，只追加 | D3 `hypothesis-review.schema.json` |
| 行情 | 公有 gold 的 `instrument`、`daily_bar`（`price_history` 只读） | 见 [数据ETL](../etl/README.md) |
| 每次调用的记录 | 在 S3 上运行时写进运行审计 `research/_meta/audit/{run_id}.json` 的 `llm_calls`：输入（agent 只记每轮新增的消息）、输出（工具调用）、token 数、费用、耗时；日志里每次调用一行 `oxs_event` `llm_call`，agent 每次工具调用一行 `agent_tool`、每轮一行 `agent_round` | D3 `audit-log.schema.json` |
| 每次运行的评估 | 日志里每次运行最后一行 `oxs_event` `hypothesis`：摘要和假设各校验了几条、丢掉几条（`summaries_checked`、`summaries_invalid`、`hypotheses_checked`、`hypotheses_invalid`），HY1 读到的最近 `lookback_days` 天的假设里采纳、否决、待看各几条（`adopted`、`rejected`、`pending`）、引擎（`engine`），langgraph 另有修改次数、supervisor 被纠正的次数和 critic 三种结论的条数（`revisions`、`overruled`、`critic_accept`、`critic_revise`、`critic_reject`），已评审的假设里有 critic 结论的条数、其中和评审一致的条数（`critic_reviewed`、`critic_agreed`），补问后仍没有摘要的篇数（`summaries_missing`）；dashboard `OXS-Infra` 第 14 节算成校验失败率、采纳率和一致率 | — |

## 04. Daily Operations

Daily Operations 指 Quant Researcher 每天怎么看假设、写回状态。

1. 查看最近的假设：`python -m oxs.agent_hypothesis list --status pending`，默认读最近 30 天。
2. 采纳一条：`python -m oxs.agent_hypothesis review 2026-12-28-01 --status adopted`。
3. 否决一条，必须写原因：`python -m oxs.agent_hypothesis review 2026-12-28-01 --status rejected --reason "已经反映在价格里"`。原因会出现在以后提出假设的输入里，避免模型再提同样的假设。
4. 采纳的假设由 Quant Researcher 写成数学公式和因子，用 [策略研究](../research/README.md) 的函数检验。

在本机手动运行一次（先运行 `uv sync --all-extras`，langgraph 引擎要 `agent` extra）：`python -m oxs.agent_hypothesis run --date 2026-12-28`。读写 S3 时先设 `OXS_S3_BUCKET`，并用 `aws login --region eu-west-2` 登录；Bedrock 的费用进 AWS 账单。

对比两个引擎：先运行 `uv sync --all-extras`（会装 `agent` extra），再运行 `python -m oxs.agent_hypothesis compare --date 2026-12-27`，那一天要已经有摘要。结果写进 `build/agent_compare/{日期}/`，不写进 `research/`：先评 `blind.md`（顺序打乱、不写引擎），评完再打开 `key.json` 看每条来自哪个引擎。它真的调用 Bedrock，每个引擎最多花一天的上限，不计入 `oxs-research` 当天的费用。

**权限边界：** 本模块在 `oxs-agent` image 里运行，不能导入 `oxs.research` 里用到 research extra（scipy、statsmodels、numba）的模块。

## 05. Current Status & Roadmap

Current Status & Roadmap 指已经能用的功能、现在的限制和计划。

| 类别 | 内容 |
| --- | --- |
| 已实现 | 分批过滤、写摘要；提出经济假设的 agent（2026-12-28 起在 AWS 上每个交易日运行）；每天的费用上限；运行审计里记下每次调用；同一次运行里补问漏掉的摘要；langgraph 引擎和 trace（2026-12-30 部署）；`compare` 命令；`list`、`review` 命令 |
| 现有限制 | 新闻只有 Fed 一家；两个引擎哪个更好还没有盲评结论 |
| 计划 | 部署 langgraph 引擎和 trace；把 graph 搬到 AgentCore Runtime |
| 待确认 | 没有 |

## 技术索引

- **C4 代码图**：![C4 经济假设](../../../docs/3_architecture/System_architecture/C4_Code/C4-agent_hypothesis.svg)
- **依赖**：`boto3`（aws extra）调用 Bedrock；`jsonschema` 校验回答和写出的文件，D3 schema 由 Dockerfile 拷进 image。本机用 `aws login` 的凭证时要装 `botocore[crt]`（dev extra）；langgraph 引擎要装 `langchain`、`langgraph`、`langchain-aws`（agent extra），发送 trace 用同一个 extra 的 `aws-opentelemetry-distro`。
- **文件**：根目录放任务和命令，三个文件夹各管一类：

  | 位置 | 文件 | 内容 |
  | --- | --- | --- |
  | 根目录 | `__main__.py`、`config.yaml` | 命令行入口、配置 |
  | 根目录 | `workflow_hy.py` | HY1–HY3 的流程、HY2 写摘要 |
  | 根目录 | `review.py`、`compare.py` | 评审（HY5）、对比两个引擎 |
  | `agents/` | `supervisor.py` | supervisor 的提示词、规则、选下一步 |
  | `agents/` | `hypothesis.py` | hypothesis agent 的提示词、提出和重写假设 |
  | `agents/` | `critic.py` | critic agent 的提示词、批评 |
  | `engines/` | `native.py` | 只用 hypothesis agent 的引擎 |
  | `engines/` | `graph.py` | 三个 agent 的 LangGraph 引擎 |
  | `common/` | `llm.py` | Bedrock 调用、费用上限、审计、schema 校验 |
  | `common/` | `desk.py` | 只读工具、假设的校验 |
  | `common/` | `chat_agent.py` | 用 LangChain 跑一个 agent |
  | `common/` | `tracing.py` | 把一次运行放进一条 trace |

- **从哪读起**：`workflow_hy.py` → `engines/graph.py` → `agents/` 里的三个文件；`common/` 用到再看。
- **流程图**：改了 `engines/graph.py` 的节点或连线后运行 `make agent-graph`。
- **LangSmith**：LangChain 只在设了 `LANGSMITH_TRACING` 时才把 trace 发给外部的 LangSmith；不要设。
- **测试**：`tests/unit_test/agent_hypothesis/`，用 `tests/fakes.py` 的 `FakeBedrock` 代替 Bedrock。
