# strategy：策略包

每个策略一个文件夹 `strategy/{name}/`，策略名就是文件夹名。实盘和回测用同一份策略代码。

## C3 Component

![C3 策略包](../docs/C4_System_architecture/strategy/C3-strategy.svg)

## C4 Code

![C4 策略包](../docs/C4_System_architecture/strategy/C4-strategy.svg)

## 运行

策略包自己不运行，由 [oxs.live](../src/oxs/live/README.md) 和 [oxs.simulation](../src/oxs/simulation/README.md) 加载。

### 新建一个策略

1. 复制 strategy_template 文件夹，改名为策略名（小写字母加下划线）；策略名就是文件夹名，命令行里也用它
2. data.py：已写好，一般不用改。数据都在仓库共享的公有 gold（`data/gold/`，AWS 上在 S3），策略文件夹里不保存数据：每次运行先通过 IB Gateway 补下载品种池缺的合约信息和连续合约日线，再读 gold；`data.download: false` 时不连 IBKR，只读 gold 里已有的数据。详见 [oxs.etl](../src/oxs/etl/README.md)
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

4. 写 weights.py：

   按四步写，每步写一行注释、一两行代码（完整示例见 strategy_example/weights.py）：

   1. 信号：每个品种每天一个分数，例如 `close = data["close"]`，`signal = close.shift(skip) / close.shift(lookback) - 1`
   2. 有效条件：去掉当天无价格或历史不够长的品种，例如 `eligible_signal = signal.where(close.notna())`
   3. 选品种：按分数排名选出要持有的品种，例如 `selected_asset = eligible_signal.rank(axis=1, ascending=False) <= top_n`
   4. 权重：给选中的品种分配权重，例如等权 `selected_asset_rebalance_weights = selected_asset.div(selected_asset.sum(axis=1), axis=0) * gross`，最后 `fillna(0.0)`

5. 干跑前按顺序修改 config.yaml 的 paper 块：

   | 顺序 | 参数 | 填什么 |
   | --- | --- | --- |
   | 1 | paper.account | IBKR paper 账户名，.env 中填 IBKR_账户名_ACCOUNT_ID（DU 开头） |
   | 2 | paper.capital | 策略资金，不超过账户净值 |
   | 3 | paper.limits | 风控上限；先按策略设计填一个初值，第 7 步再按回测报告收紧 |
   | 4 | paper.enabled | 保持 false，第 7 步再改 |

6. 回测和干跑（两个独立的命令，互不调用）：

   - 回测：`python -m oxs.simulation backtest 策略名`，由 Quant Developer 手动运行，仅 paper 账户阶段；只读公有 gold、不连 IBKR，gold 不够新或不够长会打印 WARNING，先更新数据再重跑。结果是 records/ 里的回测报告 PDF 和 `backtest-returns.csv`（每日回测收益）
   - 干跑：`python -m oxs.live rebalance 策略名 --asof YYYY-MM-DD`，结果看 records/ 里的运行记录 JSON（目标权重、检查结果、计划订单）

   策略卡片 README.md 只写策略设定（研究问题到样本划分），不写任何干跑或 paper trading 结果

   > 干跑和 paper trading 的区别：两者都走完 [一次 rebalance](../src/oxs/live/README.md#一次-rebalance) 里提交订单之前的步骤（读真实的 paper 账户、算出真实订单、做全部检查），区别在最后提不提交。
   > - 干跑（不加 `--submit`）：不下单，只写 records/ 里的运行记录 JSON，可用 `--asof` 指定任意信号日，随时可跑，用来在上线前检查策略和配置
   > - paper trading（加 `--submit`）：要求 `paper.enabled: true`、市场开盘（`paper.order_type: moc` 时还要离收盘超过 `moc_cutoff_minutes`），把订单按 `paper.order_type` 真正提交到 IBKR paper 账户（模拟资金，不涉及真钱），之后可用 `performance` 和最近一次回测保存的每日收益对比

7. 核对回测报告和干跑记录：按报告里的换手率、记录里的计划订单收紧 paper.limits 并留余量，再干跑一次确认全部检查通过；无误后把 paper.enabled 改为 true
8. 上线：用 `python -m oxs.live deployment create ID 策略名 账户 --mode paper` 在 [deployments.yaml](deployments.yaml) 登记一个 deployment，再 `deployment activate ID`（账户被别的 deployment 占着时要先按 [oxs.live](../src/oxs/live/README.md#deployment) 切换），然后 deploy `oxs-compute`：每个调仓时间点建一条 EventBridge Scheduler schedule（`python -m oxs.live schedule 策略名` 打印 cron 表达式，见 [AWS 定时运行](../src/oxs/live/README.md#aws-定时运行)），运行 `python -m oxs.live rebalance 策略名 --deployment ID --submit`，非调仓日或不在时间点窗口内自动跳过
9. 上线后每个交易日收盘后定时运行 `python -m oxs.live performance 策略名 --deployment ID`（post-trade），读实盘报告：实盘与回测的差距、滑点和成交率，据此修订策略。对比只到最近一次回测的最后一个交易日，要延长就先重跑第 6 步的回测

## 规则

- **策略卡片**：每个策略文件夹里有一份 `README.md`，写策略假设、参数含义和已知局限。
- **运行结果**：回测的 JSON 和 PDF 写在策略文件夹的 `records/`；实盘的写在 deployment 文件夹 `deployments/ID/records/`，这个文件出现之前的 deployment 仍写在策略文件夹的 `records/`。报告长什么样见 [docs/report_example](../docs/report_example/README.md)。
- **deployment 登记**：[deployments.yaml](deployments.yaml) 是哪个策略在哪个账户、哪段时间运行的唯一记录，用 `python -m oxs.live deployment …` 修改，规则见 [oxs.live](../src/oxs/live/README.md#deployment)。

## 计划中

没有。
