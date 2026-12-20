# Oxford Street

## 架构（C4）

### C1 系统上下文

![C1 系统上下文](docs/C4_Architecture/C1-context.svg)

Quant Researcher 在 QuantConnect 上用 QuantConnect Data Provider API 的数据研究、回测策略（规则策略、因子策略），把策略通用函数移植到本系统的 `src/oxs/research/`；表现好的策略确定并购买它需要的数据（Oxford Street Data Provider API，例如 Nasdaq Data Link（Sharadar）、IBKR Market Data），再移植到 `strategy/`。Quant Developer 负责手动运行本系统的回测（只用历史数据，不需要账户）和实盘交易上线 / 下线。IBKR TWS 只用于交易：本系统经 TWS API 读账户、下单；IBKR Market Data 归入 Oxford Street Data Provider API，和 Nasdaq Data Link（Sharadar）一样是本系统的数据来源；同一个 IBKR 账户按用途分四个用户名：Account Owner 用 master 用户名，Quant Developer 部署的 IB Gateway 用 API 用户名，Trader 用交易用户名手动调仓、撤单，Quant Researcher 用只读用户名盯盘。

### C2 容器

![C2 容器](docs/C4_Architecture/C2-containers.svg)

Oxford Street 框里分两块："/src/oxs" 是代码容器；"AWS S3 · Oxford Street 云数据" 是存储，放共享数据（原始数据 bronze 和所有策略共用的公有 gold）和运行记录。箭头表示数据流向，编号是先后顺序，分五段：

- **研究、策略移植与上线（①–⑥，人工）**：① QuantConnect Data Provider API 给 QuantConnect 提供行情与基本面数据 → ② Quant Researcher 在 QuantConnect 研究、回测策略（规则策略、因子策略）→ ③ 从 QuantConnect 移植策略通用函数到 `src/oxs/research/` → ④ 表现好的策略：确定并购买它需要的数据（Oxford Street Data Provider API）→ ⑤ 移植策略到 `strategy/` → ⑥ Quant Developer 让策略实盘交易上线 / 下线。
- **rebalance 实盘调仓请求（⑦–⑬、⑯–㉔，EventBridge 按调仓频率定时触发，`python -m oxs.live rebalance {name}`）**：⑦ 启动策略包 → ⑧ GET 时钟和交易日历（不是调仓日就结束）→ ⑨–⑫ 缺数据时增量下载、写入、读取 → ⑬ 返回每日权重 → ⑯.1 Pre-trade 核对上一轮：GET 上一轮本策略订单的最新状态 → ⑯.2 上一轮仍未成交的本策略订单撤单 → ⑯.3 订单状态和成交追加写进 IBKR 订单账本、成交账本 → ⑰ GET 撤单之后的账户、持仓、最新价、可借券，下单前的持仓和价格追加写进持仓快照 → ⑱ Pre-trade 风控检查数据、调仓权重、账户、上一轮核对结果 → ⑲ 通过检查的调仓权重进入订单生成与提交 → ⑳ 整股订单回到 Pre-trade 检查订单数、金额、换手 → ㉑ 通过检查的订单进入订单提交 → ㉒ 下单前读 IBKR 订单账本，已发过的 client_order_id 跳过 → ㉓ 提交订单（干跑跳过）→ ㉔ 写运行记录 JSON。
- **performance 实盘表现评估请求（㉕–㉗，每个交易日收盘后，`python -m oxs.live performance {name}`）**：㉕.1 和 ⑯.1 一样 GET 上一轮本策略订单的最新状态 → ㉕.2 上一轮仍未成交的本策略订单撤单 → ㉕.3 订单状态和成交追加写进 IBKR 订单账本、成交账本 → ㉕.4 GET 账户净值和收盘价，净值追加写进 IBKR 净值账本，收盘后的持仓和价格追加写进持仓快照 → ㉖.1 读调仓请求记录 JSON，找策略上线第一天（最早一次真正下单的执行日，成交核对从这天开始；每日仿真和收益归因也从这天开始）→ ㉖.2 读 IBKR 订单账本、成交账本，得到上线以来的订单成交和手续费，算出的策略每日盈亏存进运行记录 → ㉖.3 读已保存的仿真盈亏、仿真持仓 → ㉖.4 把成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓交给 Post-trade 风控，收益归因（同一天的实盘减仿真）存进运行记录 → ㉗ Post-trade 风控核对成交质量，按持仓和成交算策略每日盈亏（不用账户净值），表现评估报告 PDF（含收益归因） 写入运行记录。performance 不跑回测和仿真；当天的仿真一般还没算，当天的收益归因在下一个交易日补上。
- **backtest 历史数据回测请求（⑭–⑮，独立命令，`python -m oxs.simulation backtest {name}`）**：由 Quant Developer 在本机手动运行（不是 ECS 任务），随时可跑，只用历史数据，不需要 paper 或真实账户；实盘交易和仿真交易互不调用。⑭ 直接从策略包和共享数据取每日权重、历史价格（只读 gold，不下载、不连 IBKR）→ ⑮ 回测报告 PDF、每日回测收益写入本机的运行记录，不上传 S3。策略上线（⑥，先 paper 账户，再真实账户）前必须看过回测报告。
- **Daily Sim 每日仿真请求（⑭–⑮，`daily_sim_{strategy}`，代码还没有）**：从策略上线日起，每个交易日数据更新成功后自动运行，paper 和真实账户都跑，不连 IBKR。⑭ 用当天的代码和公有 gold 跑一遍同样的回测 → ⑮ 只追加当天的仿真盈亏、仿真持仓，已有就不改；列和实盘的策略每日盈亏、持仓快照相同，可以直接相减。触发方式和 ECS 任务未定义，见 [registry.md](docs/D4_architecture/registry.md) R8。

带小数点的是同一步的几个子步骤：⑯.1–⑯.3 和 ㉕.1–㉕.3 由 Pre-trade 风控的"上一轮订单核对"执行，两个请求共用；㉖.1、㉖.2、㉖.3 共用「策略数据 → 实盘交易」这根箭头，㉖.4 是「实盘交易 → Post-trade 风控」；㉖.2 算出的策略每日盈亏、㉖.4 算出的收益归因和 ㉗ 共用「Post-trade 风控 → 策略数据」这根箭头。

编号按实际执行顺序排（⑭、⑮ 除外：回测和每日仿真不在 rebalance 里，保留原来的编号）：rebalance（⑦–⑬、⑯–㉔）由 EventBridge 按调仓频率定时触发，performance（㉕–㉗）每个交易日收盘后再跑。两个请求各自核对上一轮订单（⑯、㉕），互不等待。C1 图上的编号和这里一致。

箭头起点是数据源，终点是处理这一步的代码所在的容器；写进存储（运行记录、共享数据）或提交给外部系统时，代码在起点。例如 ⑰ 的数据从 IBKR TWS 来，代码在实盘交易（券商接口，唯一连接 IBKR 的地方），⑰ 再把账户快照交给 Pre-trade 风控；⑯ 的核对代码在 Pre-trade 风控，箭头直接指向 Pre-trade 风控（代码里同样经过券商接口）。图上方的表格每步分两列：转移数据、作用；代码位置一列是代码所在的容器。

罗马数字 Ⅰ–Ⅸ 是数据平台步骤（Ⅴ 算共享特征不画在 C4 图上），和 [docs/D4_architecture/](docs/D4_architecture/README.md) 的数据图共用：

- **数据更新（Ⅰ–Ⅳ，每个数据供应商：oxs-live 调仓前增量，oxs-data-update 每日休市后全量对账）**：Ⅰ 按表增量下载，原样保存原始数据（bronze），记下载记录 → Ⅱ 建证券主表 → Ⅲ 按字段映射标准化（silver，不落盘）→ Ⅳ 先加写锁，再写公有 gold 到「共享数据」（按主键合并，值变了加新版本），所有策略读同一份；⑨–⑪ 是 oxs-live 调仓前对这几步的增量运行，⑫ 直接读公有 gold，按股票池和 data_as_of 过滤。
- **任务开始、股票池、任务结束、本机取数（Ⅵ–Ⅸ）**：Ⅵ 任务开始时取回本策略上次保存的文件 → Ⅶ 策略配置里 universe 每个成员带 valid_from / valid_to（在 C3-strategy 上）→ Ⅷ 任务结束时保存文件、写运行审计（Ⅵ、Ⅷ 只在 C2-deployment-ibkr 上）；Ⅸ Quant Researcher / Developer 把 gold、bronze 取到本机。API 箭头：GET 从 API 指向读取方，POST 从发送方指向 API。

### 各容器的 README

每份 README 都按同样的顺序写：C3 组件、C4 代码、运行、规则、计划中。图上已经有的内容不再用文字重复。

| 容器 | 类型 | 代码 | C3 / C4 在哪看 |
| --- | --- | --- | --- |
| 策略包 | 每个策略一个，被 live 和回测加载 | `strategy/{name}/` | [strategy/README.md](strategy/README.md) |
| 数据下载 | 由策略的 data.py 调用 | `src/oxs/etl/` | [src/oxs/etl/README.md](src/oxs/etl/README.md) |
| 仿真交易 | 命令行，包含 Backtest（手动）和 Daily Sim（自动，代码还没有）；不需要账户，不被 live 调用 | `src/oxs/simulation/` | [src/oxs/simulation/README.md](src/oxs/simulation/README.md) |
| 实盘交易 | 命令行，AWS 上定时运行 | `src/oxs/live/` | [src/oxs/live/README.md](src/oxs/live/README.md)（含一次 rebalance 的流程图和 AWS 部署图） |
| 风控 | 共享库 | `src/oxs/risk/` | [pre_trade/README.md](src/oxs/risk/pre_trade/README.md)、[post_trade/README.md](src/oxs/risk/post_trade/README.md) |
| 订单生成与提交 | 共享库 | `src/oxs/execution/` | [src/oxs/execution/README.md](src/oxs/execution/README.md) |
| 策略研究 | 研究用的函数库 | `src/oxs/research/` | [src/oxs/research/README.md](src/oxs/research/README.md) |

C3 图上一个小蓝块 = 一个代码文件，C4 图画出同一个文件里的函数和类；C3 的灰色虚线框 = 还没写的部分。图上画的都是已经决定的设计；代码还没做到的地方列在 [docs/src_next_update/](docs/src_next_update/)。