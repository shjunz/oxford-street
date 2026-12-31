# S02 突破进场（qullamaggie_breakout）

本文讲这个策略的想法和研究到了哪一步。本文分为 3 部分：

1. 基本理念
2. 持仓明细
3. 任务报告

## 1. 基本理念

基本理念是复现交易者 Qullamaggie 的突破进场：先把他看的图形背后的经济逻辑写成可以检验的假设，再用因子度量。

- **买什么**：美国普通股，价格不低于 5 美元，并且波动和成交额足够大。
- **样本划分**：IS 是 2016-01-01 至 2022-12-31，OOS 是 2023-02-01 至 2026-10-28。

研究方法和参数见[策略文件夹](../../../../../strategy/qullamaggie_breakout/README.md)。

## 2. 持仓明细

现在没有持仓：策略还在研究，没有配置和代码，也没有上线。

## 3. 任务报告

| 报告 | S3 位置 | 现在有没有 |
| --- | --- | --- |
| 回测 backtest | `strategy/qullamaggie_breakout/records/` | 没有 |
| 每日仿真 daily_sim | `strategy/qullamaggie_breakout/records/` | 没有 |
| 实盘 live | `strategy/qullamaggie_breakout/deployments/{id}/records/` | 没有 |

**还缺什么**：它要用美股数据（Sharadar），OXS 现在只下载 IBKR 期货行情和 Fed 新闻。要不要接入美股数据由需求 FR-DATA-011 决定。
