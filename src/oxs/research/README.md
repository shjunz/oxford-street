# 策略研究（oxs.research）

研究因子用的函数库：构造因子、算前向收益、评价因子、组合因子。实盘交易不调用。

经济假设是另一个 container，代码在 `src/oxs/agent_hypothesis/`，在 `oxs` image 里运行（ECS task `oxs-research`），见 [agent_hypothesis/README.md](../agent_hypothesis/README.md)。

本文按从业务到技术的顺序分为 5 部分，技术索引附在文末：01. Business Overview、02. Business Workflow、03. Available Resources、04. Daily Operations、05. Current Status & Roadmap。

## 01. Business Overview

Business Overview 指这个模块替谁做什么、在整个系统的哪一步。

| 项目 | 内容 |
| --- | --- |
| 业务目标 | 在写成策略之前，用统一的指标回答"这个因子有没有用、能用多久、风险多大" |
| 适用岗位 | Quant Researcher（主）、Strategy / Portfolio Manager |
| 职责 | LC3 从 QuantConnect 移植的策略通用函数：因子算子、前向收益、因子评价指标、因子组合 |
| 不做的事 | 不下载数据、不下单；不在 AWS 上运行；策略包和定时任务不能导入本模块 |
| 什么时候运行 | 自己不运行，研究员在本机的研究代码里导入使用 |

### 谁验收哪个 component

下表列出本模块 C3 图上每个 component 的负责岗位（别人改这个文件时要它批准）、验收岗位（审查它的业务规则、确认结果对不对）和协作岗位（用到它的结果），C3 图上每个框也标着验收岗位。各岗位的职责范围见 [根目录 README](../../../README.md) 第 3 部分。

<!-- component-owners:start（make diagrams 从 workspace.dsl 生成，不要手改） -->
| C3 分组 | 状态 | 负责岗位 | 验收岗位 | 协作岗位 | component |
| --- | --- | --- | --- | --- | --- |
| 因子算子 | 已实现 | Researcher | Researcher | — | `factor/operators.py` |
| 样本收益 | 已实现 | Researcher | Researcher | — | `sample/returns.py` |
| 因子评价 | 已实现 | Researcher | Researcher | Portfolio Manager | `eval/cs/metrics.py` |
| 因子组合 | 已实现 | Researcher | Researcher | Portfolio Manager | `combination_factor/combine.py` |
<!-- component-owners:end -->

## 02. Business Workflow

Business Workflow 指一个因子从公式到结论经过的四步。

**场景和步骤**：本 container 的代码执行 [Workflow_LC](../../../docs/3_architecture/System_architecture/C2_Container/LC_Lifecycle/Workflow_LC.svg) 的 LC3；编号和每一步的转移数据见 [workflow_registry.md](../../../docs/2_Core_Entity/Workflow_Entity/workflow_registry.md)。

![C3 策略研究](../../../docs/3_architecture/System_architecture/C3_Component/C3-research.svg)

```mermaid
flowchart LR
    G[公有 gold<br>日线] --> A[构造因子<br>factor/operators.py]
    G --> B[前向收益<br>sample/returns.py]
    A --> C[因子评价<br>eval/cs/metrics.py]
    B --> C
    C -->|多个有效因子| D[因子组合<br>combination_factor/combine.py]
    D --> W[写进策略的 weights.py]
```

### 按问题选评价指标

先用前向收益函数算出标签，再按要回答的问题选函数：

| 想知道什么 | 函数 |
| --- | --- |
| 因子能不能预测收益的排序 | `rank_ic`、`summary_rankic`、`nw_lag`、`nw_test` |
| 高分组是否跑赢低分组 | `bucket_returns`、`quantile_spread`、`summary_spread` |
| 方向是否反了、是否 U 形 | `reverse_check`、`u_shape_check` |
| 因子的收益溢价是否显著 | `fama_macbeth`、`summary_fama_macbeth` |
| 预测能力持续多久 | `ic_decay`、`ic_half_life` |
| 换手高不高 | `quantile_turnover`、`summary_turnover` |
| 风险有多大 | `quantile_cvar`、`quantile_equity`、`quantile_sharpe`、`quantile_max_drawdown`、`risk_profile` |

**数值示例**（示例数字）：某天 5 个品种的因子值排名是 1、2、3、4、5，下一天收益的排名是 2、1、3、5、4。Rank IC 是这两组排名的 Spearman 相关系数：

```
排名差 d = −1, 1, 0, −1, 1，Σd² = 4
Rank IC = 1 − 6 × Σd² ÷ (n × (n² − 1)) = 1 − 6 × 4 ÷ (5 × 24) = 0.80
```

每天算一个 Rank IC，`summary_rankic` 再汇总成均值、t 值等，`nw_test` 用 Newey-West 调整自相关后检验均值是否显著不为 0。

### 因子组合

每个因子先在当天的截面上标准化（排名或 z-score），再按权重平均。权重可以是负的，表示值越小越好。只要有一个用到的因子缺值，这个格子就是空的。

## 03. Available Resources

Available Resources 指你能用的函数、数据和环境。

| 资源 | 内容 | 位置 |
| --- | --- | --- |
| 因子算子 | `delay`、`ts_min`、`ts_mean`、`ts_argmax`、`ts_argmin`、`ts_spearman`、`ts_step`、`log`、`max`、`where`、`and_` | `factor/operators.py` |
| 前向收益 | `forward_returns`（k = 0..H 的前向收益）、`vol_adjusted_returns`（按目标波动调整） | `sample/returns.py` |
| 因子评价 | 02 部分的评价指标 | `eval/cs/metrics.py` |
| 因子组合 | `standardize`、`combine_factors` | `combination_factor/combine.py` |
| 历史行情 | 公有 gold 的日线 | 见 [数据ETL](../etl/README.md) |
| dashboard `OXS-Strategy` 第 02 节 Research | 没有数据：研究在本机运行，结果在研究报告里，不进 CloudWatch | — |

## 04. Daily Operations

Daily Operations 指研究一个新因子时按什么顺序做。

1. 确认要用的品种在某个策略的 `universe` 里（不在就没有 gold 数据），读 gold 时写明 `data_as_of`。
2. 用因子算子写出因子，用 `forward_returns` 算标签。
3. 按 02 部分的表逐项评价；只按 IS 段的结果下结论。
4. 有效的因子写进策略卡片和 `weights.py`，然后按 [策略包](../../../strategy/README.md) 走回测、干跑。

**权限边界：** 研究代码只读 gold；本模块的依赖（scipy、statsmodels、numba）不在线上 image 里，所以研究函数不能直接用在策略里，要把需要的计算写进 `weights.py`。

## 05. Current Status & Roadmap

Current Status & Roadmap 指已经能用的功能、现在的限制和计划。

| 类别 | 内容 |
| --- | --- |
| 已实现 | 因子算子、前向收益、横截面因子评价、因子组合 |
| 现有限制 | 只有横截面（cs）评价；回测报告和表现评估报告还没有用这里的指标 |
| 计划 | 让 [仿真交易](../simulation/README.md) 和 [实盘交易](../live/README.md) 的报告也用这里的指标 |
| 待确认 | 没有 |

提出改进的方法见 [新员工阅读导航](../../../README.md) 第 4 部分。

## 技术索引

- **C4 代码图**：![C4 策略研究](../../../docs/3_architecture/System_architecture/C4_Code/C4-research.svg)
- **依赖**：scipy、statsmodels、numba 在 `research` extra 里（`make install` 会装），不装进 `oxs` image（AD-58），所以策略包和 task 的代码不能导入本模块。
- **因子评价**：全部函数在 `eval/cs/metrics.py`（cs = 横截面），见 [eval/README.md](eval/README.md)。
- **文件**：`factor/operators.py`、`sample/returns.py`、`eval/cs/metrics.py`、`combination_factor/combine.py`，都对应步骤 LC3。
