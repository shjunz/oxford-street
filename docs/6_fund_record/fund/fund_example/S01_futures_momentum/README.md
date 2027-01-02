# S01 期货动量（futures_momentum）

本文讲这个策略为什么可能赚钱、现在持有什么、报告去哪里看。本文分为 5 部分：

1. 基本理念
2. 持仓明细
3. 三种任务报告
4. AWS dashboard
5. 样例怎么来的

**这是演示系统流程的策略，不是研究结论**；它在 IBKR paper 账户（模拟账户）运行。代码、S3 路径和定时里仍叫 `strategy_example`，下载报告时用这个名字。

## 1. 基本理念

基本理念是动量：过去半年涨得多的期货品种，接下来一段时间往往继续跑赢。

- **信号**：每个品种从 126 个交易日前到 21 个交易日前的涨幅。跳过最近一个月，避开短期反转。
- **买什么**：涨幅最大的 3 个品种，每个占资金的 30%，合计 90%；只做多，不做空。
- **什么时候调仓**：每个交易日芝加哥时间 08:30–15:00，每 30 分钟检查一次；目标没变就不下单。
- **怎么控制风险**：实盘回撤达到 10% 时仓位减半，回到 5% 以内恢复；单个品种最多 35%，保证金最多占资金的 25%。
- **什么时候会亏**：涨跌趋势突然反转时，信号要等一段时间才会换品种。

参数以 [config.yaml](../../../../../strategy/strategy_example/config.yaml) 为准，策略卡片见[策略文件夹](../../../../../strategy/strategy_example/README.md)。

## 2. 持仓明细

持仓明细指策略可以交易哪些品种、某一天收盘时实际拿着什么。下表是样例 2026-12-11 收盘时的持仓，资金按 300,000 美元算：

| 品种 | 代码 | 交易所 | 合约乘数 | 手数 | 价格 | 名义市值（美元） | 占资金 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 微型道指 | MYM | CBOT | 0.5 | 4 | 49,032.0 | 98,064.0 | 32.7% |
| 微型 WTI 原油 | MCL | NYMEX | 100 | 10 | 77.2 | 77,200.0 | 25.7% |
| 微型标普 500 | MES | CME | 5 | 2 | 7,068.75 | 70,687.5 | 23.6% |
| 微型纳指 100 | MNQ | CME | 2 | 0 | 26,322.5 | 0 | 0% |
| 微型罗素 2000 | M2K | CME | 5 | 0 | 2,646.4 | 0 | 0% |
| 微型黄金 | MGC | COMEX | 10 | 0 | 3,743.7 | 0 | 0% |
| 合计 | | | | | | 245,951.5 | 82.0% |

- **为什么不是正好 30%**：期货只能买整数手，调仓以后价格也在变。
- **样例的每天持仓**：[ibkr-positions.csv](live_report/ibkr-positions.csv)，每个交易日每个合约一行。
- **现在的真实持仓**：S3 `strategy/strategy_example/records/ibkr-positions.csv`，每次调仓前和收盘后各记一次，看最后一个 `taken_at`。下载：

```bash
aws s3 cp s3://oxs-s3-bucket-1213/strategy/strategy_example/records/ibkr-positions.csv . --region eu-west-2
```

## 3. 三种任务报告

任务报告指回测、每日仿真、实盘三种任务写出的文件，回答三个不同的问题。

| 报告 | 回答什么问题 | 样例 | S3 位置 | 现在有没有 |
| --- | --- | --- | --- | --- |
| 回测 backtest | 上线前，这个策略过去表现怎样 | [backtest_report/](backtest_report/) | `strategy/strategy_example/records/` | 手动运行并上传后才有 |
| 每日仿真 daily_sim | 上线后，按同样规则理想成交应该赚多少 | [daily_sim_report/](daily_sim_report/) | `strategy/strategy_example/records/` | 还没有，2027-01-02 已部署，第一次运行在 2027-01-04 |
| 实盘 live | 账户实际赚了多少，和仿真差在哪里 | [live_report/](live_report/) | `strategy/strategy_example/records/` | 每个交易日收盘后更新 |

### 3.1 每个文件的内容

| 报告 | 文件 | 内容 |
| --- | --- | --- |
| 回测 | `{最后交易日}-backtest_IS-…_OOS-….pdf` | 回测曲线、回撤，以及 IS、Embargo、OOS 各段指标 |
| 回测 | `backtest-returns.csv` | 每日回测收益和等权基准收益，实盘报告拿它做对比 |
| 每日仿真 | `sim-pnl.csv` | 每个交易日的仿真盈亏、手续费、滑点 |
| 每日仿真 | `sim-positions.csv` | 每个交易日收盘时的仿真持仓 |
| 实盘 | `{最后交易日}-live-trading.pdf` | 第 1 页收益和回撤，第 2 页持仓和成本，第 3 页成交和滑点，第 4 页实盘减仿真的归因 |
| 实盘 | `strategy-pnl.csv` | 策略每日盈亏 |
| 实盘 | `performance-attribution.csv` | 每个交易日的实盘收益减仿真收益，以及拆出的各项 |
| 实盘 | `ibkr-positions.csv` | 每次记录的持仓 |

每日仿真没有 PDF，它和实盘的对比在实盘报告的第 4 页。各列的含义见[数据字典](../../../../2_Core_Entity/Data_Entity/data-dictionary.csv)，归因的算法见 [Post-trade 风控](../../../../../src/oxs/risk/post_trade/README.md)。

### 3.2 怎么从 S3 下载

先运行 `aws login`，再按需要复制一条命令，文件下载到当前文件夹：

```bash
B=s3://oxs-s3-bucket-1213/strategy/strategy_example/records/

# 回测
aws s3 cp $B . --region eu-west-2 --recursive --exclude "*" --include "*-backtest_*.pdf" --include "backtest-returns.csv"

# 每日仿真（部署以后才有）
aws s3 cp $B . --region eu-west-2 --recursive --exclude "*" --include "sim-*.csv"

# 实盘
aws s3 cp $B . --region eu-west-2 --recursive --exclude "*" --include "*-live-trading.pdf" --include "strategy-pnl.csv" --include "performance-attribution.csv" --include "ibkr-positions.csv"
```

## 4. AWS dashboard

AWS dashboard 指 CloudWatch 上的 `OXS-Strategy`，一页看完权重、订单、盈亏、风控和对账。每个下拉框包含哪些表，见 [OXS-Strategy 的 filter 图](../../OXS-Strategy-filters.svg)。样例是 [OXS-Strategy.pdf](aws_dashboard/OXS-Strategy.pdf)，第一页写明 filter 怎么选：`Fund` 选 `Oxford Street 示例基金`，`Strategy` 选 `S01 期货动量`，其他的保持默认（全部）。每一节后面有一页"怎么看"；生成它的数字在 [OXS-Strategy.json](aws_dashboard/OXS-Strategy.json)。标了"示例数字"的部分，prod 上当时还没有数据。

## 5. 样例怎么来的

任务报告的样例由 `make task-report-examples` 生成：用仓库里的代码，把策略从 2026-10-01 到 2026-12-11 逐日重放，不连 IBKR 和 AWS。和真实运行的差别只有这些：

- **行情**：用本机 gold 里真实的 IBKR 连续合约日线代替各到期月合约的价格，所以归因里的 `roll_basis` 是 0。
- **成交**：每笔订单按当天收盘价、再差 1 个最小价格变动全部成交，每手手续费 0.62 美元。
- **账户**：模拟账户，起始净值 350,000 美元。
- **调仓**：改成每月第一个交易日 14:30 一次，因为重放里一天只有一个价格。
- **缺的一天**：2026-11-26（感恩节）没有日线，所以没有仿真，第二天的归因会有一条 `WARNING`。
