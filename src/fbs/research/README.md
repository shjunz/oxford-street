# fbs.research：策略研究（C3）

策略研究会用到的函数，只在研究阶段使用，实盘交易不调用。上级架构图（C1、C2）见 [根目录 README](../../../README.md#架构c4)。

![C3 策略研究](../../../docs/C4_Architecture/research/C3-research.svg)

C4 代码（`make diagrams` 从 .py 文件自动生成：每个文件的公开函数和类，虚线箭头 = import）：

![C4-research](../../../docs/C4_Architecture/research/C4-research.svg)

| 文件夹 | 内容 | 函数表（C4） |
| --- | --- | --- |
| [eval/](eval/) | 因子评价：Rank IC、分组收益、Fama-MacBeth、IC 衰减、换手、尾部风险 | [eval/README.md](eval/README.md) |
| [combination_factor/](combination_factor/) | 因子组合，暂时是空的 | — |
