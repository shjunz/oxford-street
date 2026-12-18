# Oxford Street

## 架构（C4）

### C1 系统上下文

![C1 系统上下文](docs/C4_Architecture/C1-context.svg)

Quant Researcher 在 QuantConnect 上用 QuantConnect Data Provider API 的数据研究、回测策略（规则策略、因子策略），把策略通用函数移植到本系统的 `src/oxs/research/`；表现好的策略确定并购买它需要的数据（Oxford Street Data Provider API，例如 Nasdaq Data Link（Sharadar）、IBKR Market Data），再移植到 `strategy/`。Quant Developer 负责手动运行本系统的回测（仅 IBKR paper 账户阶段）和实盘交易上线 / 下线。IBKR TWS 只用于交易：本系统经 TWS API 读账户、下单；IBKR Market Data 归入 Oxford Street Data Provider API，和 Nasdaq Data Link（Sharadar）一样是本系统的数据来源；同一个 IBKR 账户按用途分四个用户名：Account Owner 用 master 用户名，Quant Developer 部署的 IB Gateway 用 API 用户名，Trader 用交易用户名手动调仓、撤单，Quant Researcher 用只读用户名盯盘。

### C2 容器

![C2 容器](docs/C4_Architecture/C2-containers.svg)

Oxford Street 框里分两块："/src/oxs" 是代码容器；"AWS S3 · Oxford Street 云数据" 是存储，放共享数据（原始数据 bronze 和所有策略共用的公有 gold）和运行记录。箭头表示数据流向，编号是先后顺序，分四段：

- **研究、策略移植与上线（①–⑥，人工）**：① QuantConnect Data Provider API 给 QuantConnect 提供行情与基本面数据 → ② Quant Researcher 在 QuantConnect 研究、回测策略（规则策略、因子策略）→ ③ 从 QuantConnect 移植策略通用函数到 `src/oxs/research/` → ④ 表现好的策略：确定并购买它需要的数据（Oxford Street Data Provider API）→ ⑤ 移植策略到 `strategy/` → ⑥ Quant Developer 让策略实盘交易上线 / 下线。
- **rebalance 调仓请求（⑦–⑬、⑯–㉔，EventBridge 按调仓频率定时触发，`python -m oxs.live rebalance {name}`）**：⑦ 启动策略包 → ⑧ GET 时钟和交易日历（不是调仓日就结束）→ ⑨–⑫ 缺数据时增量下载、写入、读取 → ⑬ 返回每日权重 → ⑯.1 Pre-trade 核对上一轮：GET 上一轮本策略订单的最新状态 → ⑯.2 上一轮仍未成交的本策略订单撤单 → ⑯.3 订单状态追加写进 IBKR 订单账本 → ⑰ GET 撤单之后的账户、持仓、最新价、可借券 → ⑱ Pre-trade 风控检查数据、调仓权重、账户、上一轮核对结果 → ⑲ 通过检查的调仓权重进入订单生成与提交 → ⑳ 整股订单回到 Pre-trade 检查订单数、金额、换手 → ㉑ 通过检查的订单进入订单提交 → ㉒ 下单前读 IBKR 订单账本，已发过的 client_order_id 跳过 → ㉓ 提交订单（干跑跳过）→ ㉔ 写运行记录 JSON。
- **performance 表现评估请求（㉕–㉘，每个交易日收盘后，`python -m oxs.live performance {name}`）**：㉕ 读调仓请求记录 JSON，找策略上线第一天（最早一次真正下单的执行日，成交核对从这天开始；paper 账户和回测的对比也从这天开始）→ ㉖.1 和 ⑯.1 一样 GET 上一轮本策略订单的最新状态 → ㉖.2 上一轮仍未成交的本策略订单撤单 → ㉖.3 订单状态追加写进 IBKR 订单账本 → ㉖.4 GET 账户净值和收盘价，净值追加写进 IBKR 净值账本 → ㉗.1 读 IBKR 订单账本，得到上线以来的订单成交 → ㉗.2 读 IBKR 净值账本，得到上线以来的每日净值；paper 账户另读回测存好的每日回测收益 → ㉗.3 把成交、收盘价、每日净值（paper 账户加每日回测收益）交给 Post-trade 风控 → ㉘ Post-trade 风控核对成交质量，paper 账户再对比同期回测，表现评估报告 PDF 写入运行记录。performance 不跑回测，只能对比到最近一次手动回测的最后一个交易日。
- **backtest 回测请求（⑭–⑮，独立命令，`python -m oxs.backtesting {name}`）**：仅 IBKR paper 账户阶段，由 Quant Developer 手动触发；实盘交易和回测互不调用，真实账户不接入回测。⑭ 直接从策略包和共享数据取每日权重、历史价格（只读 gold，不下载、不连 IBKR）→ ⑮ 回测报告 PDF、每日回测收益写入运行记录。策略上真实账户（⑥）前先看回测报告。图上用虚线框、虚线箭头表示。

带小数点的是同一步的几个子步骤：⑯.1–⑯.3 和 ㉖.1–㉖.3 由 Pre-trade 风控的"上一轮订单核对"执行，两个请求共用；㉗.1、㉗.2 和 ㉕ 共用「运行记录 → 实盘交易」这根箭头（颜色按 ㉗），㉗.3 是「实盘交易 → Post-trade 风控」。

编号按实际执行顺序排（⑭、⑮ 除外：回测不在 rebalance 里，保留原来的编号）：rebalance（⑦–⑬、⑯–㉔）由 EventBridge 按调仓频率定时触发，performance（㉕–㉘）每个交易日收盘后再跑。两个请求各自核对上一轮订单（⑯、㉖），互不等待。C1 图上的编号和这里一致。

箭头起点是数据源，终点是处理这一步的代码所在的容器；写进存储（运行记录、共享数据）或提交给外部系统时，代码在起点。例如 ⑰ 的数据从 IBKR TWS 来，代码在实盘交易（券商接口，唯一连接 IBKR 的地方），⑰ 再把账户快照交给 Pre-trade 风控；⑯ 的核对代码在 Pre-trade 风控，箭头直接指向 Pre-trade 风控（代码里同样经过券商接口）。图上方的表格每步分两列：转移数据、作用；代码位置一列是代码所在的容器。

罗马数字 Ⅰ–Ⅸ 是数据平台步骤（Ⅴ 算共享特征不画在 C4 图上），和 [docs/D4_architecture/](docs/D4_architecture/README.md) 的数据图共用：

- **数据更新（Ⅰ–Ⅳ，每个数据供应商：oxs-live 调仓前增量，oxs-data-update 每日休市后全量对账）**：Ⅰ 按表增量下载，原样保存原始数据（bronze），记下载记录 → Ⅱ 建证券主表 → Ⅲ 按字段映射标准化（silver，不落盘）→ Ⅳ 先加写锁，再写公有 gold 到「共享数据」（按主键合并，值变了加新版本），所有策略读同一份；⑨–⑪ 是 oxs-live 调仓前对这几步的增量运行，⑫ 直接读公有 gold，按股票池和 data_as_of 过滤。
- **任务开始、股票池、任务结束、本机取数（Ⅵ–Ⅸ）**：Ⅵ 任务开始时取回本策略上次保存的文件 → Ⅶ 策略配置里 universe 每个成员带 valid_from / valid_to（在 C3-strategy 上）→ Ⅷ 任务结束时保存文件、写运行审计（Ⅵ、Ⅷ 只在 C2-deployment-ibkr 上）；Ⅸ Quant Researcher / Developer 把 gold、bronze 取到本机。API 箭头：GET 从 API 指向读取方，POST 从发送方指向 API。

### 各容器的 README

| 容器 | 类型 | 代码 | C3 / C4 在哪看 |
| --- | --- | --- | --- |
| 策略包 | 每个策略一个，被 live 和回测加载 | `strategy/{name}/` | [strategy/README.md](strategy/README.md) |
| 数据下载 | 由策略的 data.py 调用 | `src/oxs/etl/` | [src/oxs/etl/README.md](src/oxs/etl/README.md) |
| 回测 | 命令行，仅 paper 账户阶段手动运行，不被 live 调用 | `src/oxs/backtesting/` | [src/oxs/backtesting/README.md](src/oxs/backtesting/README.md) |
| 实盘交易 | 命令行，AWS 上定时运行 | `src/oxs/live/` | [src/oxs/live/README.md](src/oxs/live/README.md)（含一次 rebalance 的流程图和 AWS 部署图） |
| 风控 | 共享库 | `src/oxs/risk/` | [src/oxs/risk/README.md](src/oxs/risk/README.md) |
| 订单生成与提交 | 共享库 | `src/oxs/execution/` | [src/oxs/execution/README.md](src/oxs/execution/README.md) |
| 策略研究 | 研究用的函数库 | `src/oxs/research/` | [src/oxs/research/README.md](src/oxs/research/README.md) |

图上画的都是已经决定的设计；代码还没做到的地方列在 [docs/src_next_update/](docs/src_next_update/)。