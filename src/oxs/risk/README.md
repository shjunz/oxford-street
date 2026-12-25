# oxs.risk：风控

风控按订单是否已经提交分成两个子包，各有自己的 C3、C4 图和说明：

| 子包 | 回答什么问题 | 说明 |
| --- | --- | --- |
| `pre_trade/` | 下单前：这次调仓能不能下单 | [pre_trade/README.md](pre_trade/README.md) |
| `post_trade/` | 收盘后：成交得怎么样，策略赚了多少 | [post_trade/README.md](post_trade/README.md) |

两个子包都不改目标权重，也不提交订单。检查函数可以直接 `from oxs.risk import ...`。

两份说明都按 01. Business Overview 到 05. Current Status & Roadmap 的顺序写，技术索引附在文末。Risk Analyst 先读 `pre_trade/`，再读 `post_trade/`；Simulation / Performance 从 `post_trade/` 的收益归因读起。按岗位的阅读顺序见 [新员工阅读导航](../../../README.md)。
