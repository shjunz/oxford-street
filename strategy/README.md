# 策略包（strategy）

每个策略一个文件夹 `strategy/{name}/`，策略名就是文件夹名。实盘、回测和每日仿真用同一份策略代码。

本文按从业务到技术的顺序分为 5 部分，技术索引附在文末：01. Business Overview、02. Business Workflow、03. Available Resources、04. Daily Operations、05. Current Status & Roadmap。

## 01. Business Overview

Business Overview 指策略包替谁做什么、在整个系统的哪一步。

| 项目 | 内容 |
| --- | --- |
| 业务目标 | 把一个研究想法写成"每个调仓时间点、每个品种该持有多少权重"，并让回测、仿真、实盘用完全相同的规则 |
| 适用岗位 | Researcher & PM（主）、Ops |
| 职责 | RB1 策略配置（`config.yaml`）；RB4.1–RB4.2 从公有 gold 读数据（`data.py`）；RB5 算目标权重（`weights.py`） |
| 不做的事 | 不保存数据、不下单、不做风控、不取整成整数手：这些由 [数据ETL](../src/oxs/etl/README.md)、[实盘交易](../src/oxs/live/README.md)、[Pre-trade 风控](../src/oxs/risk/pre_trade/README.md)、[订单执行](../src/oxs/execution/README.md) 负责 |
| 什么时候运行 | 策略包自己不运行，由实盘的每次调仓、回测和每日仿真加载 |

### 谁负责哪个 component

下表列出本模块 C3 图上每个 component 由哪个岗位负责：负责的岗位可以直接改，别人要改先找它。改了计算规则、输出字段或函数接口，还要联系“改了找谁”里的岗位；只改内部写法不用。由 `make diagrams` 生成。

<!-- component-owners:start（make diagrams 从 workspace.dsl 生成，不要手改） -->
| C3 分组 | 状态 | 负责岗位 | 改了找谁 | component |
| --- | --- | --- | --- | --- |
| 策略配置 | 部分实现 | Researcher & PM | Risk & Trader | `config.yaml` |
| 数据获取 | 部分实现 | Researcher & PM | — | `data.py` |
| 权重计算 | 已实现 | Researcher & PM | — | `weights.py` |
<!-- component-owners:end -->

## 02. Business Workflow

Business Workflow 指一个策略从想法到上线经过哪几步，以及策略每次算权重的四步。

**场景和步骤**：本 container 的代码执行 [Workflow_LC](../docs/3_architecture/System_architecture/C2_Container/9_Workflows/1_Manual/LC_Lifecycle/Workflow_LC.svg) 的 LC5，[Workflow_RB](../docs/3_architecture/System_architecture/C2_Container/9_Workflows/3_AWS/RB_Rebalance/Workflow_RB.svg) 的 RB4–RB5；编号和每一步的转移数据见 [workflow_registry.md](../docs/2_Core_Entity/Workflow_Entity/workflow_registry.md)。

![C3 策略包](../docs/3_architecture/System_architecture/C3_Component/strategy/C3-strategy.svg)

**接口**：代码文件之间、和别的 container 之间调用哪些函数，见 [API-strategy](../docs/3_architecture/System_architecture/C3_Component/strategy/API-strategy.svg)；每个函数的输入、输出和出错见 [接口目录](../docs/3_architecture/System_architecture/render/api/interface-catalogue.md)。

### 策略的上线流程

```mermaid
flowchart LR
    A[策略卡片<br>研究问题、假设、样本划分] --> B[config.yaml + weights.py]
    B --> C[回测<br>读回测报告]
    C --> D[干跑<br>读运行记录 JSON]
    D -->|收紧 paper.limits<br>paper.enabled: true| E[deployment 登记<br>mode: paper]
    E --> F[paper trading<br>每天读表现评估报告]
    F -->|修订策略| B
```

| 阶段 | 用什么账户 | 下不下单 | 看什么结果 |
| --- | --- | --- | --- |
| 回测 | 不需要账户 | 不下单 | 回测报告 PDF、每日回测收益 |
| 干跑（不加 `--submit`） | 读 paper 账户 | 不下单 | 运行记录 JSON：目标权重、检查结果、计划订单 |
| paper trading（加 `--submit`） | IBKR paper 账户（模拟资金） | 下单 | 表现评估报告、dashboard |

干跑和 paper trading 都走完 [rebalance：一次调仓](../src/oxs/live/README.md#rebalance一次调仓) 里提交订单之前的全部步骤（读真实的 paper 账户、算出真实订单、做全部检查），区别只在最后提不提交。

### 算权重的四步

`weights.py` 按四步写，每步写一行注释、一两行代码：

| 步骤 | 做什么 | strategy_example 的写法 |
| --- | --- | --- |
| 1. 信号 | 每个品种每天一个分数 | t-21 日收盘价相对 t-126 日收盘价的涨幅 |
| 2. 有效条件 | 去掉当天无价格或历史不够长的品种 | 收盘价为空的品种不参与 |
| 3. 选品种 | 按分数排名选出要持有的品种 | 动量前 3 名（`top_n: 3`） |
| 4. 权重 | 给选中的品种分配权重 | 等权，合计 `gross: 0.90`，即每个 30% |

**数值示例**（示例数字）：某天 6 个品种的动量分数如下，选前 3 名等权：

| 品种 | 动量分数 | 排名 | 目标权重 |
| --- | --- | --- | --- |
| MNQ | 15% | 1 | 0.30 |
| MES | 12% | 2 | 0.30 |
| MGC | 8% | 3 | 0.30 |
| MYM | 5% | 4 | 0 |
| M2K | 2% | 5 | 0 |
| MCL | −3% | 6 | 0 |

权重 = 名义金额 ÷ 策略资金。资金 300,000 美元时，每个选中品种的目标名义金额是 90,000 美元；换成整数手、换到哪个到期月合约由订单执行负责。

## 03. Available Resources

Available Resources 指你能用的文件、报告和工具。报告长什么样见 [报告样例](../docs/6_fund_record/README.md)。

| 资源 | 内容 | 文件或位置 |
| --- | --- | --- |
| 策略卡片 | 研究问题、假设、资产集、信号、调仓、样本划分、已知局限；不写干跑或 paper trading 结果 | `strategy/{策略}/README.md` |
| 策略配置 | 品种池、调仓时间、参数、风控上限、可选功能；每项的含义见文件内注释 | `strategy/{策略}/config.yaml` |
| 空白模板 | 新策略从这里复制 | [strategy_template/](strategy_template/) |
| 填好的示例 | 期货动量 `futures_momentum`（代码名 strategy_example），演示格式，不是研究结论 | [strategy_example/](strategy_example/) |
| 回测报告 | 回测曲线、IS / Embargo / OOS 各段指标 | 见 [仿真交易](../src/oxs/simulation/README.md) |
| 表现评估报告 | 实盘与回测的差距、滑点、成交率、收益归因 | 见 [Post-trade 风控](../src/oxs/risk/post_trade/README.md) |
| deployment 登记 | 哪个策略在哪个账户、哪段时间运行 | [deployments.yaml](deployments.yaml) |
| dashboard `OXS-Strategy` 第 03 节 Strategy | 每次调仓的目标权重个数、总敞口、配置版本 | AWS console → CloudWatch → Dashboards |

## 04. Daily Operations

Daily Operations 指新建策略、上线、上线后每天各要做什么。命令由 Ops 运行，你负责填配置、读结果、做决定。

### 新建一个策略

1. 复制 strategy_template 文件夹，改名为策略名（小写字母加下划线）；策略名就是文件夹名，命令行里也用它。
2. data.py 已写好，一般不用改。数据都在仓库共享的公有 gold（`data/gold/`，AWS 上在 S3），策略文件夹里不保存数据：每次运行先通过 IB Gateway 补下载品种池缺的合约信息和连续合约日线，再读 gold；`data.download: false` 时不连 IBKR，只读 gold 里已有的数据。详见 [数据ETL](../src/oxs/etl/README.md)。
3. 按顺序修改 config.yaml 的研究部分（每项的含义见文件内注释；策略只有这一个配置文件）：

   | 顺序 | 参数 | 填什么 |
   | --- | --- | --- |
   | 1 | universe | 期货品种的连续合约，写成 `CONTFUT:{代码}:{交易所}`，例如 `CONTFUT:MES:CME` |
   | 2 | rebalance | `days`：D 每个交易日 / W 每周第一个交易日 / M 每月第一个交易日；`times`：当天几点调仓（可多个，日内调仓），或 `every_minutes` + `start` / `end`，两个时间点最短相隔 5 分钟；`timezone`、`window_minutes` |
   | 3 | lookback_sessions | 因子需要数据最长窗口 + 余量 |
   | 4 | backtest_start | 手动回测（第 6 步）的起始日 |
   | 5 | split | 样本划分：is_end 是 IS 最后一天，embargo_sessions 是 Embargo 的交易日数（不短于一个调仓周期：D 1 / W 5 / M 21），之后是 OOS |
   | 6 | params | weights.py 用到的全部参数，只按 IS 的结果选，不按 OOS 改 |
   | 7 | drawdown、costs、attribution、features | 可选，不填就不启用：回撤降仓、成本假设、收益归因拆哪几项、共享特征；取值见文件内注释 |

4. 按 02 部分的四步写 weights.py，完整示例见 strategy_example/weights.py：
   1. 信号：例如 `close = data["close"]`，`signal = close.shift(skip) / close.shift(lookback) - 1`
   2. 有效条件：例如 `eligible_signal = signal.where(close.notna())`
   3. 选品种：例如 `selected_asset = eligible_signal.rank(axis=1, ascending=False) <= top_n`
   4. 权重：例如等权 `selected_asset_rebalance_weights = selected_asset.div(selected_asset.sum(axis=1), axis=0) * gross`，最后 `fillna(0.0)`
5. 干跑前按顺序修改 config.yaml 的 paper 块：

   | 顺序 | 参数 | 填什么 |
   | --- | --- | --- |
   | 1 | paper.account | IBKR paper 账户名，.env 中填 IBKR_账户名_ACCOUNT_ID（DU 开头） |
   | 2 | paper.capital | 策略资金，不超过账户净值 |
   | 3 | paper.reinvest | 盈利是否再投资：false 每轮按 capital 下单，true 每轮按策略权益下单 |
   | 4 | paper.limits | 风控上限；先按策略设计填一个初值，第 7 步再按回测报告收紧 |
   | 5 | paper.enabled | 保持 false，第 7 步再改 |

6. 回测和干跑（两个独立的命令，互不调用）：
   - **回测**：`python -m oxs.simulation backtest 策略名`，由 Ops 手动运行，随时可跑，不需要账户；只读公有 gold、不连 IBKR，gold 不够新或不够长会打印 WARNING，先更新数据再重跑。结果是 records/ 里的回测报告 PDF 和 `backtest-returns.csv`（每日回测收益）。
   - **干跑**：`python -m oxs.live rebalance 策略名 --asof YYYY-MM-DD`，不下单，只写 records/ 里的运行记录 JSON（目标权重、检查结果、计划订单），可用 `--asof` 指定任意信号日，随时可跑。
7. 核对回测报告和干跑记录：按报告里的换手率、记录里的计划订单收紧 paper.limits 并留余量，再干跑一次确认全部检查通过；无误后把 paper.enabled 改为 true。
8. 上线：用 `python -m oxs.live deployment create ID 策略名 账户 --mode paper` 在 [deployments.yaml](deployments.yaml) 登记一个 deployment，再 `deployment activate ID`（账户被别的 deployment 占着时要先按 [deployment：策略在哪个账户上运行](../src/oxs/live/README.md#deployment策略在哪个账户上运行) 切换），然后 deploy `oxs-compute`：每个调仓时间点建一条 EventBridge Scheduler schedule（`python -m oxs.live schedule 策略名` 打印 cron 表达式，见 [AWS 定时运行](../src/oxs/live/README.md#aws-定时运行)），运行 `python -m oxs.live rebalance 策略名 --deployment ID --submit`，非调仓日或不在时间点窗口内自动跳过。paper trading 要求 `paper.enabled: true`、市场开盘（`paper.order_type: moc` 时还要离收盘超过 `moc_cutoff_minutes`），订单提交到 IBKR paper 账户（模拟资金，不涉及真钱）。

### 上线后每天

1. 收盘后 performance 自动运行（`python -m oxs.live performance 策略名 --deployment ID`），读表现评估报告：实盘与回测的差距、滑点和成交率。
2. 对比只到最近一次回测的最后一个交易日，要延长就先重跑回测。
3. 据此决定是否修订策略；改了参数要重新走回测、干跑。

**权限边界：** 策略文件夹里不保存数据；改 `paper.limits`、`paper.enabled` 属于生产交易配置，要经过评审。

## 05. Current Status & Roadmap

Current Status & Roadmap 指已经有的策略、现在的限制和计划。

| 类别 | 内容 |
| --- | --- |
| 已实现 | 策略模板、strategy_example（已上线 paper 账户 STRATEGY_EXAMPLE，每个交易日 08:30–15:00 每 30 分钟调仓）；回测、干跑、paper trading 用同一份代码 |
| 现有限制 | weights.py 只用日线（`data.bar_minutes` 下载的日内 K 线还没有用到）；strategy_example 没有用到共享特征，只演示写法；IBKR 免费数据历史很短，strategy_example 只是格式演示；`qullamaggie_breakout` 只有策略卡片，还没有配置和代码 |
| 计划 | 按调仓时间点用日内 K 线算权重（[草案](../docs/8_Project_Management/Draft/llx/rebalance_time_points.md)） |
| 待确认 | 没有 |

提出改进的方法见 [新员工阅读导航](../README.md) 第 4 部分。

## 技术索引

### C4 代码图

![C4 策略包](../docs/3_architecture/System_architecture/C4_Code/C4-strategy.svg)

### 规则

- **加载方式**：策略包自己不运行，由 [oxs.live](../src/oxs/live/README.md) 和 [oxs.simulation](../src/oxs/simulation/README.md) 加载。
- **策略卡片**：每个策略文件夹里有一份 `README.md`，写策略假设、参数含义和已知局限。
- **运行结果**：回测的 JSON 和 PDF 写在策略文件夹的 `records/`；实盘的写在 deployment 文件夹 `deployments/ID/records/`，这个文件出现之前的 deployment 仍写在策略文件夹的 `records/`。报告长什么样见 [docs/6_fund_record/README.md](../docs/6_fund_record/README.md)。
- **deployment 登记**：[deployments.yaml](deployments.yaml) 是哪个策略在哪个账户、哪段时间运行的唯一记录，用 `python -m oxs.live deployment …` 修改，规则见 [deployment：策略在哪个账户上运行](../src/oxs/live/README.md#deployment策略在哪个账户上运行)。

### 文件

| 文件 | 步骤 | 内容 |
| --- | --- | --- |
| `config.yaml` | RB1 | 策略的唯一配置文件 |
| `data.py` | RB3、RB4.1–RB4.2 | 补下载缺的数据，从公有 gold 读日线 |
| `weights.py` | RB5 | 算目标权重 |
| `README.md` | — | 策略卡片 |
