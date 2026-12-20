# strategy_template

用 IBKR 期货数据的策略模板：品种池是 IBKR 连续合约，行情来自 IBKR 日线，下单用到期月合约。

策略卡片：一句话说明这个策略做什么。只写策略本身的设定（研究问题到样本划分），和 config.yaml、weights.py 保持一致；干跑和 paper trading 的结果只看 records/ 里的报告，不写进这里。

| 项目 | 内容 |
| --- | --- |
| 研究问题 | 待填写 |
| 假设 | 待填写：背后的经济逻辑 |
| 资产集 | 待填写：config.yaml 的 universe 是哪些期货品种（连续合约 `CONTFUT:{代码}:{交易所}`） |
| 数据 | 公有 gold 里 IBKR 连续合约 `CONTFUT` 的日线；待填写：weights.py 用哪种价格（如 `data["close"]`） |
| 信号 | 待填写：公式和窗口 |
| 选股与权重 | 待填写：选几个品种、怎么分配权重、是否做空 |
| 调仓 | 待填写：rebalance.days（D、W、M）、rebalance.times（当天几点，可多个）、订单类型 |
| Paper trading | 待填写：账户名、资金、enabled |
| 样本划分 | 待填写：config.yaml split 的 IS 区间、Embargo 长度、OOS 区间 |
