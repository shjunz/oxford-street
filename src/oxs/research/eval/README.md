# oxs.research.eval：因子评价

横截面因子的标准评价指标，用于因子研究。

## C3 Component

本包是策略研究的一部分，见[策略研究的 C3 图](../README.md#c3-组件)。

## C4 Code

全部函数在 `cs/metrics.py`（cs = 横截面），见[策略研究的 C4 图](../README.md#c4-代码)。

## 运行

共享库，自己不运行。先用 [sample/returns.py](../sample/returns.py) 算出前向收益，再按要回答的问题选函数：

| 想知道什么 | 函数 |
| --- | --- |
| 因子能不能预测收益的排序 | `rank_ic`、`summary_rankic`、`nw_lag`、`nw_test` |
| 高分组是否跑赢低分组 | `bucket_returns`、`quantile_spread`、`summary_spread` |
| 方向是否反了、是否 U 形 | `reverse_check`、`u_shape_check` |
| 因子的收益溢价是否显著 | `fama_macbeth`、`summary_fama_macbeth` |
| 预测能力持续多久 | `ic_decay`、`ic_half_life` |
| 换手高不高 | `quantile_turnover`、`summary_turnover` |
| 风险有多大 | `quantile_cvar`、`quantile_equity`、`quantile_sharpe`、`quantile_max_drawdown`、`risk_profile` |

## 规则

没有。

## 计划中

- **共用指标**：让 [oxs.simulation](../../simulation/README.md) 和 [oxs.live](../../live/README.md) 的报告也用这里的指标。
