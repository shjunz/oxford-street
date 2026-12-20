# oxs.research：策略研究

研究因子用的函数库，实盘交易不调用。

## C3 组件

![C3 策略研究](../../../docs/C4_Architecture/research/C3-research.svg)

## C4 代码

![C4 策略研究](../../../docs/C4_Architecture/research/C4-research.svg)

## 运行

共享库，自己不运行。在研究代码里导入使用，因子评价的用法见 [eval/README.md](eval/README.md)。

## 规则

没有。

## 计划中

- **因子组合**（`combination_factor/`）：把多个因子合成一个信号，现在是空文件夹。
