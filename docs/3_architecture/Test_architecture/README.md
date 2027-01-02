# 测试架构

本文件讲 `tests/` 里的每个测试文件测什么、检查什么，以及哪些地方没有测到。测试怎么写见 [test.md](../../../.claude/rules/code_style/test.md)，怎么运行见 [tests/README.md](../../../tests/README.md)。本文分为 6 部分：

1. 三类测试的区别（T0）
2. 端到端测试（T1）
3. 集成测试（T2）
4. 单元测试（T3）
5. 没有测到什么
6. 修改和重新生成

## 1. 三类测试的区别（T0）

T0 指三类测试的总览，看它们从哪里进入、哪些代码是真的、哪些是假的、核对什么：

![T0 测试总览](T0_overview/T0-test-overview.svg)

编号和 C4 一样从大到小：T1 跑一条命令的全部代码，T2 跑一个 workflow 的流程函数，T3 只跑一个函数或 class。三类测试按不同的方式分文件：

| 测试 | 回答什么 | 怎么分 |
| --- | --- | --- |
| 端到端测试 | 从命令行开始，几个 workflow 连起来对不对 | 按使用者的场景 |
| 集成测试 | 一个 workflow 里的几个 container 接起来对不对 | 按 workflow |
| 单元测试 | 一个函数或 class 的规则对不对 | 按 container |

图说明哪些功能有测试，不是代码行覆盖率。`src/` 里 docstring 的例子（doctest）也会运行，不画在图上。

## 2. 端到端测试（T1）

T1 指端到端测试的图，一行是一个场景，写明它依次经过哪些 workflow：

![T1 端到端测试](T1_end_to_end/T1-end-to-end-test.svg)

## 3. 集成测试（T2）

T2 指集成测试的图，一行是一个测试文件，写明它测哪个 workflow。workflow 的缩写和 [9_Workflows](../System_architecture/C2_Container/README.md) 相同：

![T2 集成测试](T2_integration/T2-integration-test.svg)

集成测试测的是一条命令背后的流程：它直接调用流程函数，从命令行输入命令的是端到端测试。9 个 workflow 里有命令的 8 个都有集成测试；LC 是人工流程，没有自己的命令。

测试文件按 workflow 在哪里运行分文件夹，和 9_Workflows 相同：`1_Manual/`（现在没有测试）、`2_Local/`、`3_AWS/`。检查几个 workflow 共用规则的文件直接放在 `2_integration_test/` 下。

`test_record_schemas.py` 检查几个 workflow 写的 JSON 记录，所以文件名不带缩写。

## 4. 单元测试（T3）

T3 指单元测试的图，每个 container 一张，名字和 C3 图对应。看完 C3 知道一个 container 有哪些代码文件，再看同名的 T3 就知道它们怎么测：

| container | 测试 | 代码 |
| --- | --- | --- |
| 数据ETL | [T3-etl](T3_unit/T3-etl.svg) | [C3-etl](../System_architecture/C3_Component/etl/C3-etl.svg) |
| 策略研究 | [T3-research](T3_unit/T3-research.svg) | [C3-research](../System_architecture/C3_Component/research/C3-research.svg) |
| 经济假设 | [T3-agent_hypothesis](T3_unit/T3-agent_hypothesis.svg) | [C3-agent_hypothesis](../System_architecture/C3_Component/agent_hypothesis/C3-agent_hypothesis.svg) |
| 仿真交易 | [T3-simulation](T3_unit/T3-simulation.svg) | [C3-simulation](../System_architecture/C3_Component/simulation/C3-simulation.svg) |
| 基金 | [T3-fund](T3_unit/T3-fund.svg) | [C3-fund](../System_architecture/C3_Component/fund/C3-fund.svg) |
| 任务运行与存储 | [T3-runtime](T3_unit/T3-runtime.svg) | [C3-runtime](../System_architecture/C3_Component/runtime/C3-runtime.svg) |
| 实盘交易 | [T3-live](T3_unit/T3-live.svg) | [C3-live](../System_architecture/C3_Component/live/C3-live.svg) |
| Pre-trade 风控 | [T3-risk-pre-trade](T3_unit/T3-risk-pre-trade.svg) | [C3-risk-pre-trade](../System_architecture/C3_Component/risk-pre-trade/C3-risk-pre-trade.svg) |
| Post-trade 风控 | [T3-risk-post-trade](T3_unit/T3-risk-post-trade.svg) | [C3-risk-post-trade](../System_architecture/C3_Component/risk-post-trade/C3-risk-post-trade.svg) |
| 订单生成与提交 | [T3-execution](T3_unit/T3-execution.svg) | [C3-execution](../System_architecture/C3_Component/execution/C3-execution.svg) |
| 策略加载 | [T3-strategy-loader](T3_unit/T3-strategy-loader.svg) | [C3-strategy-loader](../System_architecture/C3_Component/strategy-loader/C3-strategy-loader.svg) |
| 券商接口定义 | [T3-broker-interface](T3_unit/T3-broker-interface.svg) | [C3-broker-interface](../System_architecture/C3_Component/broker-interface/C3-broker-interface.svg) |
| 基础设施 | [T3-infra](T3_unit/T3-infra.svg) | [Infra_architecture](../Infra_architecture/README.md) |

策略包（`strategy/{name}/`）没有单元测试，它的取数和权重由集成测试 `3_AWS/test_rb_strategy_data.py` 检查。`test_copies.py` 检查仿真和实盘各留一份的文件，画在 T3-simulation。

## 5. 没有测到什么

没有测到的指自动测试覆盖不到的部分，以及只在其他类型的测试里测到的部分。下面的表由 `make test-diagrams` 生成，不手改：

<!-- not-tested:start -->
| 没有测到什么 | 为什么 | 现在靠什么检查 |
| --- | --- | --- |
| 真实的 IB Gateway 和 IBKR 账户（TK3、TK4） | 要登录真实的 IB Gateway | paper 账户上的运行记录和告警邮件 |
| 部署到 AWS 以后的运行 | 测试不登录 AWS | `cdk synth` 检查模板，部署后看 dashboard |
| 策略生命周期（LC） | 人工步骤 | 上线前看回测报告 |
| 策略的品种池有效期（RB4.1） | 还没有代码 | — |

下面的代码文件没有单元测试：

| 代码文件 | 现在在哪里测 |
| --- | --- |
| `src/oxs/etl/transform/market/transform_market.py` | 3_AWS/test_md_data_update.py |
| `src/oxs/etl/extraction/news/extract_news.py` | 3_AWS/test_fn_news_download.py |
| `src/oxs/etl/workflow/workflow_fn.py` | 3_AWS/test_fn_news_download.py |
| `src/oxs/agent_hypothesis/workflow_hy.py` | 3_AWS/test_hy_hypothesis.py |
| `src/oxs/fund/workflow_fs.py` | 2_Local/test_fs_fund_report.py |
| `src/oxs/fund/__main__.py` | 2_Local/test_fs_fund_report.py |
| `src/oxs/fund/scorecard.py` | 2_Local/test_fs_fund_report.py |
| `src/oxs/fund/statement.py` | 2_Local/test_fs_fund_report.py |
| `src/oxs/fund/strategy_pages.py` | 2_Local/test_fs_fund_report.py |
| `src/oxs/fund/report_page.py` | 2_Local/test_fs_fund_report.py |
| `src/oxs/simulation/__main__.py` | test_cli.py、test_trading_round.py |
<!-- not-tested:end -->

## 6. 修改和重新生成

新增、删除、改名测试文件或 `src/` 的代码文件时，先改 [test-diagrams.py](render/test-diagrams.py) 里的说明，再运行 `make test-diagrams`。它数出每个文件的测试个数，生成全部图和第 5 部分的表；有文件没写说明时报错。

| 改什么 | 改 `test-diagrams.py` 的哪里 |
| --- | --- |
| 端到端测试 | `SCENARIOS` |
| 集成测试 | `WORKFLOW_TESTS` |
| 单元测试 | `FILES`；新的 container 或子文件夹加进 `CONTAINERS` |
| 没有测试的部分 | `NOT_TESTED`、`ELSEWHERE` |

`.puml` 和 `.svg` 都是生成的，不手改。
