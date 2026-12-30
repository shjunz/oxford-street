# report_example：报告样例

这里是系统写出的报告和 dashboard 的样例，全部用 [strategy_example](../../../strategy/strategy_example/README.md) 的数据生成：基金报告用下面的回测样例，任务报告用本机重放，dashboard 用 prod 上 strategy_example 运行时的日志和 metric。样例只放在 git 仓库里，不上传 S3；报告或 dashboard 的格式改了，同一个 PR 里重新生成对应的样例。上线后，任务报告的同名文件在 S3 的 `strategy/{name}/records/` 里。

**数字只用来看格式，不代表真实业绩**：任务报告没有连过 IBKR，实盘部分的成交是模拟的，见[怎么生成的](#怎么生成的)；dashboard 样例里标了「示例数字」的 widget 在 prod 上还没有数据，见 [dashboard 样例](#dashboard-样例)。

## 样例的分类

| 文件夹 | 内容 |
| --- | --- |
| [1_Fund_scorecard/](1_Fund_scorecard/) | 基金 Scorecard 和投资人对账单的样例，见 [基金报告样例](#基金报告样例) |
| [2_cloudwatch_dashboard/](2_cloudwatch_dashboard/) | `OXS-Infra`、`OXS-Strategy` 两个 dashboard 的样例 PDF |
| [3_Task_report/](3_Task_report/) | 回测报告、每日仿真、实盘报告的样例 |

## 基金报告样例

基金报告样例指示例基金 [fund_record/example](../../../fund_record/example/fund.yaml) 的两种 PDF。资金A、资金B 是虚拟客户，金额和费率都是虚构的，业绩来自 strategy_example 的回测，每页都标"模拟业绩"。

| 文件 | 给谁看 | 内容 |
| --- | --- | --- |
| `1_Fund_scorecard/{最后交易日}-scorecard.pdf` | 还没投资的人 | 概要、风险、组合、每个策略一页、说明；不出现投资人 |
| `1_Fund_scorecard/{最后交易日}-statement-A.pdf`、`-statement-B.pdf` | 已投资的人，每人一份 | 市值怎么变的、收益率、每笔入金、全部交易 |

- **虚构的设置**：资金A 2024-06-28 入金 350,000、2026-03-02 赎回 50,000，资金B 2025-07-31 入金 150,000（美元）；管理费每年 1%，业绩报酬 5%。
- **怎么生成**：在仓库根目录运行 `make fund-scorecard-example`，由 [build.py](../../render/fund_scorecard_example/build.py) 用 `3_Task_report/backtest/backtest-returns.csv` 和本机 gold 的 MES 日线（基准）生成，几秒，不连 IBKR 和 AWS。重新生成回测样例以后也要运行。
- **写的命令和算法**：见 [oxs.fund](../../../src/oxs/fund/README.md)。

## 三种任务报告

| 文件夹 | 报告 | 什么时候写 | 写它的命令 |
| --- | --- | --- | --- |
| [3_Task_report/backtest/](3_Task_report/backtest/) | 回测报告 PDF | 上线前手动运行 | `python -m oxs.simulation backtest {name}` |
| [3_Task_report/daily_sim/](3_Task_report/daily_sim/) | 每日仿真结果 CSV（没有 PDF） | 上线后每个交易日追加一天 | `python -m oxs.simulation daily-sim {name}` |
| [3_Task_report/live/](3_Task_report/live/) | 实盘报告 PDF | 上线后每个交易日收盘后 | `python -m oxs.live performance {name}` |

每日仿真本身不出 PDF，它和实盘的对比在实盘报告的第 4 页。

真实运行写出的报告不在这里，在下面这些地方（prod 的 bucket 是 `oxs-s3-bucket-1213`）：

- **回测报告**：在本机运行，写进 `strategy/{策略}/records/`；上传到 S3 的同一个文件夹，`backtest-returns.csv` 是实盘报告做对比用的。
- **每日仿真**：还没有部署到 AWS，S3 上没有 `sim-pnl.csv`、`sim-positions.csv`。
- **实盘报告**：S3 `strategy/{策略}/deployments/{id}/records/`，`deployments.yaml` 出现之前的 deployment（例如 strategy_example）在 `strategy/{策略}/records/`；performance 每个交易日收盘后写一份 `{最后交易日}-live-trading.pdf`，文件名带交易日，每天一份；实盘收益不到 2 个交易日时不写。下载：`aws s3 cp s3://oxs-s3-bucket-1213/strategy/strategy_example/records/ . --recursive --exclude "*" --include "*-live-trading.pdf"`。

## 文件

| 文件 | 内容 |
| --- | --- |
| `3_Task_report/backtest/{最后交易日}-backtest_IS-…_OOS-….pdf` | 回测曲线、回撤，以及 IS / Embargo / OOS 各段指标 |
| `3_Task_report/backtest/backtest-returns.csv` | 每日回测收益和等权基准收益，实盘报告拿它做对比 |
| `3_Task_report/daily_sim/sim-pnl.csv` | 每个交易日一行：仿真盈亏、手续费、滑点、用到的成本假设、代码版本 |
| `3_Task_report/daily_sim/sim-positions.csv` | 每个交易日每个品种一行：收盘时的仿真持仓 |
| `3_Task_report/live/{最后交易日}-live-trading.pdf` | 第 1 页实盘收益和回撤，第 2 页持仓和成本，第 3 页成交和滑点，第 4 页实盘减仿真的归因（样例是加持仓页之前生成的，还没有第 2 页） |
| `3_Task_report/live/strategy-pnl.csv` | 策略每日盈亏；启用回撤降仓时，`rebalance` 用它算回撤 |
| `3_Task_report/live/performance-attribution.csv` | 每个交易日的实盘收益减仿真收益，以及拆出的各项 |

各列的含义见 [数据字典](../../2_Core_Entity/Data_Entity/data-dictionary.csv)，归因的算法见 [Post-trade 风控](../../../src/oxs/risk/post_trade/README.md)。

## 怎么生成的

三种任务报告的样例由 [build.py](../../render/task_report_example/build.py) 生成，在仓库根目录运行 `make task-report-examples`，约 30 秒，不连 IBKR 和 AWS，中间文件都在临时文件夹。它用仓库里的代码，把 strategy_example 从 2026-10-01 到 2026-12-11 逐日重放：每月第一个交易日调仓，每天收盘后跑每日仿真和 performance。和真实运行的差别只有这些：

- **行情**：是本机公有 gold 里真实的 IBKR 连续合约日线。gold 里没有微型期货各到期月合约的日线，所以合约价格用同品种的连续合约代替，归因里的 `roll_basis` 因此是 0。
- **成交**：每笔订单按当天收盘价、再差 1 个最小价格变动全部成交，每手手续费 0.62 美元。
- **账户**：模拟账户，起始净值 350,000 美元。
- **配置**：和 [config.yaml](../../../strategy/strategy_example/config.yaml) 相同，只把 `data.download` 改成 false，把调仓从每 30 分钟一次改成每月第一个交易日 14:30 一次，因为重放里一天只有一个价格；`data.today_bar: false` 按重放的时刻判断哪些日线已收盘。
- **缺的一天**：2026-11-26（感恩节）gold 没有日线，所以没有仿真，第二天的归因会有一条 `WARNING`。

## dashboard 样例

dashboard 样例指 `OXS-Infra`、`OXS-Strategy` 两个 CloudWatch dashboard 按 section 画成的 PDF，每个 section 一页，后面跟一页「怎么看」，第一页写数字从哪来。它们由 [build.py](../../render/dashboard_example/build.py) 生成，不手改：

| 文件 | 内容 |
| --- | --- |
| `2_cloudwatch_dashboard/OXS-Infra.pdf`、`OXS-Strategy.pdf` | 样例，每个 metric、每个表格的每一列都画出来，版式和 CloudWatch 上不完全一样 |
| `2_cloudwatch_dashboard/OXS-Infra.json`、`OXS-Strategy.json` | 生成 PDF 时读到的数字，去掉了 AWS 账号 ID、ARN、IBKR 账户号和邮箱 |

在仓库根目录用 `aws login` 登录后运行 `make dashboard-examples`：读 prod 上部署的 dashboard，按 dashboard 打开时的时间范围（`OXS-Infra` 最近 7 天、`OXS-Strategy` 最近 90 天）逐个运行表格的 Logs Insights 查询、读图的 metric，写进 `.json`，再从 `.json` 画 PDF。`make dashboard-examples FROM_JSON=1` 只重画 PDF，不读 AWS。

- **示例数字**：这段时间没有数据的 widget 用 `build.py` 里的示例值，页面上标「示例数字」；策略的累计收益、回撤和每日 PnL 用 [3_Task_report/live/strategy-pnl.csv](3_Task_report/live/strategy-pnl.csv) 的本机重放。
- **dashboard 改了**：表格多了列、少了列或者 metric 变了，`build.py` 和它的测试会报错，按报错补上或删掉示例值，deploy `oxs-ops` 后重新生成。
- **怎么看**：每个 section 后面那页写这一节回答什么问题、每个 widget 怎么看、异常时做什么，只在 PDF 里，不在 CloudWatch 上。文字在 [reading-guide.md](../../render/dashboard_example/reading-guide.md)，一个 `##` 对应一个 section、一个 `####` 对应一个 widget；改完运行 `make dashboard-examples FROM_JSON=1`。`OXS-Infra`、`OXS-Strategy` 都写了；dashboard 加减 section 或改 widget 标题时，`build.py` 和它的测试会报出 reading-guide.md 缺的或多的。
