# 经济假设（oxs.research.hypothesis）

oxs_hypothesis 的第一版是 workflow：每个交易日读当天下载的新闻，经 Amazon Bedrock 调用 Amazon Nova Micro 过滤新闻、写摘要、提出经济假设，交给 Quant Researcher 挑选；Quant Researcher 用 review 命令写回每条假设的状态和否决原因。步骤由代码固定，质量稳定后再把提出假设这一步升级成 agent。

本文按从业务到技术的顺序分为 5 部分，技术索引附在文末：01. Business Overview、02. Business Workflow、03. Available Resources、04. Daily Operations、05. Current Status & Roadmap。

## 01. Business Overview

Business Overview 指这个模块替谁做什么、在整个系统的哪一步。

| 项目 | 内容 |
| --- | --- |
| 业务目标 | 每天把当天的新闻变成几条可以检验的经济假设，Quant Researcher 不用自己读完所有新闻 |
| 适用岗位 | ETL / Quant Researcher（主）、Strategy / Portfolio Manager、Operations / Quant Developer |
| 职责 | ②.3 读当天新闻和以前提出过的假设；②.4 过滤、写摘要、提出经济假设；②.5 写出摘要和假设；②.6、②.7 Quant Researcher 查看假设、写回状态 |
| 不做的事 | 不写数学公式、不写因子定义、不做统计检验；不写策略包、不进 rebalance、不下单；不读写 `strategy/`、`accounts/` |
| 什么时候运行 | `run`：ECS task `oxs-research`，每个交易日芝加哥时间 17:15，在新闻下载之后（schedule group `oxs-research-sg`）；`list`、`review`：Quant Researcher 在本机手动运行 |

### 谁验收哪个 component

下表列出本模块 C3 图上每个 component 的验收岗位（审查它的业务规则、确认结果对不对）和协作岗位（用到它的结果），C3 图上每个框也标着验收岗位。各岗位的职责范围见 [根目录 README](../../../../README.md) 第 3 部分。

<!-- component-owners:start（make diagrams 从 workspace.dsl 生成，不要手改） -->
| C3 分组 | 状态 | 验收岗位 | 协作岗位 | component |
| --- | --- | --- | --- | --- |
| 入口和配置 | 已实现 | Operations / Quant Developer | ETL / Researcher | `__main__.py` |
| 入口和配置 | 已实现 | ETL / Researcher | Operations / Quant Developer | `config.yaml` |
| ②.3-②.5 workflow | 已实现 | ETL / Researcher | Strategy / Portfolio Manager | `workflow.py` |
| ②.4 Bedrock 调用 | 已实现 | Operations / Quant Developer | ETL / Researcher | `llm.py` |
| ②.6-②.7 评审 | 已实现 | ETL / Researcher | — | `review.py` |
<!-- component-owners:end -->

## 02. Business Workflow

Business Workflow 指一次运行从读新闻到写出假设经过的步骤。

![C3 经济假设](../../../../docs/architecture/System_architecture/hypothesis/C3-hypothesis.svg)

```mermaid
flowchart LR
    N[新闻目录、bronze 正文<br>research/news/、providers/fed/bronze/news/] --> S[②.4 过滤、写摘要<br>每批最多 10 篇]
    S --> M[research/news/date=…/summary.jsonl]
    S --> H[②.4 提出经济假设<br>每次最多 3 条]
    P[最近 30 天的假设和最新评审] --> H
    H --> R[research/hypothesis/date=…/run_id.json]
    R --> Q[Quant Researcher<br>list、review]
    Q --> V[research/hypothesis_review/]
```

### 每一步做什么

- **②.3 读输入**：从新闻目录找出当天的新闻，再到各供应商的 bronze 取正文；正文已经被删掉的新闻跳过。同时读当天已有的摘要、当天以前的运行和最近 `lookback_days` 天的假设及最新评审。
- **②.4 过滤、写摘要**：还没有摘要的新闻分批发给模型，每批最多 10 篇、输入不超过 10 万 token。模型对每篇新闻回答是否和交易的期货有关，有关的写 2 到 4 句摘要。
- **②.4 提出假设**：用当天有关的摘要和以前的假设提出最多 `max_hypotheses` 条假设，每条写明经济逻辑、传导机制、涉及品种、预期方向、预期时间范围和引用的新闻 ID。
- **②.5 写出**：摘要和假设都先按 D3 schema 校验。引用了当天无关新闻、或者品种不在 `config.yaml` 里的假设直接丢掉。每次运行写一份结果，运行出错也写，这样费用能算进当天。

### 怎么让模型按格式回答

每次调用只给模型一个工具，工具的 input schema 就是要的 JSON，`toolChoice` 指定这个工具，所以回答就是工具的输入，不从文字里解析 JSON。新闻和摘要在请求里用短编号（N1、N2…，S1、S2…），模型回答编号，代码再换回新闻 ID，因为模型会把很长的新闻 ID 缩短。Nova 偶尔返回 `ModelErrorException`（工具调用的输出不完整），同一个请求最多再发 2 次。提出假设的工具 schema 从 D3 的 `economic-hypothesis.schema.json` 生成，去掉 `hypothesis_id`（由代码编号），品种只能从 `config.yaml` 的 `instruments` 里选。

### 每天的费用上限

每天的上限 = 月预算 ÷ 每月交易日数，现在是 $3 ÷ 22 ≈ $0.136。每次调用前，按估算的输入 token 和最长的回答算出最多花多少钱，加上当天已经花的会超过上限时就不发，这次运行标出 `capped`、正常结束。

**数值示例**（示例数字）：当天以前的运行已经花了 $0.1350，下一次调用估算有 30000 个输入 token，回答最多 4096 个 token。

```
最多花费 = 30000 × $0.049 ÷ 100 万 + 4096 × $0.196 ÷ 100 万 = $0.00147 + $0.00080 = $0.00227
$0.1350 + $0.00227 = $0.1373 > $0.1364，不发这次调用
```

### 同一天再运行

同一天再运行只补没有摘要的新闻。当天已经有一次运行做完了提出假设这一步（`proposed` 为 true）时，只用那次以后新写的有关摘要再提出假设，以前提出的假设照样放进输入里去重；新的假设编号接在当天已有的编号后面。

## 03. Available Resources

Available Resources 指你能用的命令、配置和数据。

| 资源 | 内容 | 位置 |
| --- | --- | --- |
| 命令 | `run`（②.3–②.5）、`list`（②.6）、`review`（②.7） | `__main__.py` |
| 配置 | 模型 ID、Region、模型自己的请求参数（Nova 的 topK）、提示词版本、单价、月预算、每月交易日数、每次调用的 token 上限、品种、每次最多几条假设、去重读几天 | `config.yaml` |
| 新闻 | 新闻目录 `research/news/date=…/index.jsonl`；正文 `providers/fed/bronze/news/`（15 天后删掉） | 见 [数据ETL](../../etl/README.md) |
| 摘要 | `research/news/date=…/summary.jsonl`，长期保存 | D3 `news-summary.schema.json` |
| 假设 | `research/hypothesis/date=…/{run_id}.json`，每次运行一份 | D3 `economic-hypothesis.schema.json` |
| 评审 | `research/hypothesis_review/{hypothesis_id}/{reviewed_at}.json`，只追加 | D3 `hypothesis-review.schema.json` |
| 每次调用的记录 | 在 S3 上运行时写进运行审计 `research/_meta/audit/{run_id}.json` 的 `llm_calls`：输入、输出、token 数、费用、耗时；日志里每次调用一行 `oxs_event` `llm_call` | D3 `audit-log.schema.json` |

## 04. Daily Operations

Daily Operations 指 Quant Researcher 每天怎么看假设、写回状态。

1. 查看最近的假设：`python -m oxs.research.hypothesis list --status pending`，默认读最近 30 天。
2. 采纳一条：`python -m oxs.research.hypothesis review 2026-12-28-01 --status adopted`。
3. 否决一条，必须写原因：`python -m oxs.research.hypothesis review 2026-12-28-01 --status rejected --reason "已经反映在价格里"`。原因会出现在以后提出假设的输入里，避免模型再提同样的假设。
4. 采纳的假设由 Quant Researcher 写成数学公式和因子，用 [策略研究](../README.md) 的函数检验。

在本机手动运行一次 workflow：`python -m oxs.research.hypothesis run --date 2026-12-28`。读写 S3 时先设 `OXS_S3_BUCKET`，并用 `aws login --region eu-west-2` 登录；Bedrock 的费用进 AWS 账单。

**权限边界：** 本模块在 `oxs` image 里运行，不能导入 `oxs.research` 里用到 research extra（scipy、statsmodels、numba）的模块。

## 05. Current Status & Roadmap

Current Status & Roadmap 指已经能用的功能、现在的限制和计划。

| 类别 | 内容 |
| --- | --- |
| 已实现 | 过滤、写摘要、提出经济假设的 workflow；每天的费用上限；运行审计里记下每次调用；`list`、`review` 命令 |
| 现有限制 | 新闻只有 Fed 一家 |
| 计划 | PR 11 把提出假设这一步升级成 agent |
| 待确认 | 没有 |

## 技术索引

- **C4 代码图**：![C4 经济假设](../../../../docs/architecture/System_architecture/hypothesis/C4-hypothesis.svg)
- **依赖**：`boto3`（aws extra）调用 Bedrock；`jsonschema` 校验回答和写出的文件，D3 schema 由 Dockerfile 拷进 image。本机用 `aws login` 的凭证时要装 `botocore[crt]`（dev extra）。
- **文件**：`__main__.py`（入口）、`config.yaml`、`workflow.py`（②.3–②.5）、`llm.py`（②.4）、`review.py`（②.7）。
- **测试**：`tests/unit_test/research/hypothesis/`，用 `tests/fakes.py` 的 `FakeBedrock` 代替 Bedrock。
