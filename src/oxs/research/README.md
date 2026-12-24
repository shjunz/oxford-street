# oxs.research：策略研究

研究因子用的函数库，实盘交易不调用。

## C3 Component

![C3 策略研究](../../../docs/C4_System_architecture/research/C3-research.svg)

## C4 Code

![C4 策略研究](../../../docs/C4_System_architecture/research/C4-research.svg)

## 运行

共享库，自己不运行。在研究代码里导入使用，因子评价的用法见 [eval/README.md](eval/README.md)。依赖 scipy、statsmodels、numba 在 `research` extra 里（`make install` 会装），不装进 `oxs` image（AD-58），所以策略包和 task 的代码不能导入本模块。

## 规则

**因子组合**（`combine_factors`）：每个因子先在当天的截面上标准化（排名或 z-score），再按权重平均。权重可以是负的，表示值越小越好。只要有一个用到的因子缺值，这个格子就是空的。

## 计划中

没有。
