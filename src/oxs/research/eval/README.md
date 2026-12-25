# 因子评价（oxs.research.eval）

横截面因子的标准评价指标，用于因子研究。全部函数在 `cs/metrics.py`（cs = 横截面）。

本包是 [策略研究](../README.md) 的一部分：业务说明、按问题选函数的表、C3 和 C4 图都在那里。

- **用法**：共享库，自己不运行。先用 [sample/returns.py](../sample/returns.py) 算出前向收益，再按 [策略研究](../README.md) 02 部分的表选函数。
- **规则**：没有。
- **计划**：让 [仿真交易](../../simulation/README.md) 和 [实盘交易](../../live/README.md) 的报告也用这里的指标。
