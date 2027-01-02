# 已部署的定时运行

本文件写给 Researcher，讲已部署的策略和 agent 每个交易日几点运行、做哪些事，以及系统写出的报告长什么样。本文分为 5 部分：

1. 哪些策略和 agent 有图
2. 图怎么读
3. strategy_example 每天做什么
4. News agent 每天做什么
5. 报告样例

## 1. 哪些策略和 agent 有图

已部署策略指已经上线、每个交易日按固定时间自动运行的策略。上线分 paper（模拟账户）和 live（真钱账户）两种，同一个策略两种都上线时分开看：每个已部署策略在 `Strategy/` 里有一个同名文件夹，里面按上线方式分成 `Paper/` 和 `Live/`，上线了哪种才有哪个文件夹。strategy_example 现在只上线了 paper，所以只有 `Strategy/strategy_example/Paper/`。News agent 不分 paper 和 live，按 workflow 分：`Agent/News/` 里有 `FN_FedNews/` 和 `HY_Hypothesis/`。每个 `Paper/`、`Live/` 和定时的文件夹里的文件如下：

| 内容 | 文件 |
| --- | --- |
| 图 1：每天几点运行 | `1-daily-schedule.svg` |
| 图 2：每次运行的每个环节多长时间 | `2-run-duration.svg` |
| 两张图的数据 | `run-timeline.json` |

图上用 workflow 的名字，和 [9_Workflows](../3_architecture/System_architecture/C2_Container/README.md) 相同。要在 AWS 上找对应的定时，按下表查：

| workflow | AWS 上的 schedule |
| --- | --- |
| RB 调仓 | `oxs-rebalance-{deployment}-{时间}`，每个调仓时间点一条 |
| PF 表现评估 | `oxs-performance-{deployment}` |
| DS 每日仿真 | `oxs-daily-sim-{deployment}`（2027-01-02 已部署，第一次运行在 2027-01-04，图上还没有） |
| MD 行情数据更新 | `oxs-data-update-ibkr` |
| FN Fed 新闻下载 | `oxs-data-update-fed` |
| HY 经济假设 | `oxs-research` |

- **生成**：三个文件都由 `make strategy-diagrams` 生成，不手改。以后加新图，文件名按编号往后排（`3-….svg`）。
- **下线**：策略的 paper、live 或 agent 的定时下线后，对应的文件夹保留原样，由人决定删不删。
- **数据从哪里来**：生成方法和数据来源见 [I2 计算](../3_architecture/Infra_architecture/I2_Compute/README.md) 第 2 节，读这两张图不需要它。

## 2. 图怎么读

图的读法指两张图上每个元素的含义。图上的名字和环节编号（RB 调仓、PF 表现评估、MD 行情数据更新、FN Fed 新闻下载、HY 经济假设、TK 每次运行开始和结束时的准备）和 [System architecture](../3_architecture/System_architecture/README.md) 的步骤编号相同。

- **图 1 每个交易日几点运行**：横轴是英国时间的一天。策略按自己的时区定时（CME 策略是芝加哥时间），图按画图那天的时差换成英国时间，副标题写明换算。策略的图第一行灰条是 IBKR 连接开着的时段，浅灰底色延伸到下面所有行；下面每行是一种运行，每个蓝色竖条是一次运行开始的时间。右边写每天运行几次、每次约多长时间。策略在不是交易日时也按时启动，程序确认后直接结束。News agent 不连 IBKR，图上没有灰条，只有一行。
- **图 2 每次运行的耗时**：每种运行一张瀑布图，策略依次是调仓、调仓空跑、表现评估、数据更新，News agent 的每条定时只有一种。调仓空跑是不是调仓日、或者过了调仓时间窗口（`config.yaml` 的 `rebalance.window_minutes`）的调仓，程序只确认时间就结束，不下单。横轴是从计划时间起算的秒数。灰色是等待程序启动，是准备运行环境的时间，和策略代码无关；蓝色是程序里的环节。深色是最近 10 天的中位耗时，浅色是最长的一次。细条是在上一个粗条的环节里面运行的环节，例如 MD1–MD3 增量下载在 RB3–RB4 取数里面。最后一行是从计划时间到结束的总时间。

## 3. strategy_example 每天做什么

strategy_example 每天做什么指它的 paper 上线在每个交易日按时间顺序做的事。时间是英国时间，周一至周五，具体时刻以图 1 为准。策略按芝加哥时间定时，平时英国比芝加哥早 6 小时；每年 3 月、10–11 月两地切换夏令时之间的几周只早 5 小时，下面每个时刻都提前 1 小时。

- **14:15 打开 IBKR 连接**：到 23:35 之间都可以读账户、下单，其他时间不连 IBKR。
- **14:30–21:00 每 30 分钟调仓一次，一天 14 次**（`config.yaml` 的 `rebalance` 写的是芝加哥时间 08:30–15:00）：每次先确认今天是交易日（RB1–RB2），补下载缺的日线和 30 分钟 K 线并取数（RB3–RB4），算目标权重（RB5），实盘回撤达到 10% 时把权重减半（RB6），核对并撤掉上一轮没成交的订单（RB7），读账户、持仓和最新价（RB8），生成整数手订单并做风控检查（RB9–RB12），用市价单下单（RB13–RB14），最后写运行记录（RB15）。计划时间后 10 分钟内没开始运行，这一次就不下单。
- **22:15 表现评估**：核对当天订单的成交（PF1–PF3），记下收盘净值和持仓（PF4），算策略每日盈亏，并和每日仿真比较做收益归因（PF5–PF8），写表现评估报告（PF9）。
- **22:45 数据更新**（所有策略共用）：下载当天的期货日线和 30 分钟 K 线（MD1–MD3），写进公有 gold（MD4–MD6），算共享特征 `price_basic`（MD7）。
- **23:35 关闭 IBKR 连接**。

![strategy_example Paper 图 1 每个交易日几点运行](Strategy/strategy_example/Paper/1-daily-schedule.svg)

![strategy_example Paper 图 2 每次运行的耗时](Strategy/strategy_example/Paper/2-run-duration.svg)

## 4. News agent 每天做什么

News agent 每天做什么指从美联储（Fed）新闻提出经济假设的两条定时，周一至周五运行，和策略下单无关。时间是英国时间，换算规则同第 3 节。

| 时间 | workflow | 做什么 | 调用 LLM |
| --- | --- | --- | --- |
| 22:45 | FN Fed 新闻下载 | 下载 Fed 新闻并保存（FN1–FN2） | 否 |
| 23:15 | HY 经济假设 | 读新闻（HY1），LLM 写摘要，再由 supervisor、hypothesis、critic 三个 agent 提出经济假设（HY2），保存结果（HY3） | 是 |

LLM 写摘要和多 agent 协作（agent orchestration）是 HY 同一次运行里的先后两步，没有各自的定时。图 2 里它们是 HY2 的两行；当天没有新的相关新闻时不提假设，所以“agent 提出经济假设”的次数可能比运行次数少。

![FN 图 1 每天几点运行](Agent/News/FN_FedNews/1-daily-schedule.svg)

![FN 图 2 每次运行的耗时](Agent/News/FN_FedNews/2-run-duration.svg)

![HY 图 1 每天几点运行](Agent/News/HY_Hypothesis/1-daily-schedule.svg)

![HY 图 2 每次运行的耗时](Agent/News/HY_Hypothesis/2-run-duration.svg)

## 5. 报告样例

报告样例指系统写出的回测报告、每日仿真、实盘报告和 dashboard 的样例，放在 [6_fund_record](../6_fund_record/README.md)，每个策略一个文件夹，系统 dashboard 在 `infra/`，全部用 strategy_example 的数据生成，数字只用来看格式，不代表真实业绩。每种报告是什么、什么时候写、怎么生成的写在那里的 README。
