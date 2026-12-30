# 按调仓时间点运行策略和表现评估：设计草案

本文记下 2026-12-24 日内设计草案里已经做完的部分。本文 2026-12-27 关闭，只留做完的记录；还没做的目标、设计、已确认的决定、日内 PR 2–4 和要同步的文档现在在 [next_update.md](../next_update.md) 的“按调仓时间点运行”。

本文按做完的 PR 分为 1 部分：

1. 已经做完的 PR

## 1. 已经做完的 PR

已经做完的 PR 指已经合并的日内 PR。

| PR | 内容 | 状态 |
| --- | --- | --- |
| 1 | 日内数据：gold 表 `intraday_bar`（主键 `instrument_id`、`timestamp`，K 线结束时间 UTC，按交易日分区）、下载、`data.bar_minutes` 校验；`gold.intraday_bar` 的 registry、D1、D2、D3、数据字典、D4-1、D4-2 同步更新 | 已在 OXQ-66 合并 |

## 贡献

本文的贡献算在 [2026_12_30_baseline.md](../../../5_Ops/next_update/history/2026_12_30_baseline.md) 里，不重复计算。
