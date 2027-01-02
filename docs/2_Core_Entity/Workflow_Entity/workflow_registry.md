# 步骤和任务登记表 Workflow Registry

本文件给出全系统的步骤编号、每一步做什么，以及每个任务按什么顺序跑哪些步骤。所有图、文档和代码注释里的步骤编号都以这里为准；改名或改编号时先改这里，再改图。

本文件分为 2 部分，编号接着 [data_registry.md](../Data_Entity/data_registry.md) 用同一套（R1–R3、R6–R8 在那里）：

| 部分 | 内容 | 对应的图 |
|---|---|---|
| R4 | 步骤：编号、转移数据、作用、逻辑转换、任务、代码位置 | C2 任务流程图、C4、D4.1、D4.2、D4.3、I 图 |
| R5 | 任务和基础设施 | D4.1、D4.3 |

## R4 步骤

步骤编号是 D4.2 的线、D4.1 的步骤、D4.3 的每一步共用的 ID。编号只有一套，全表就是下面这张，C4 的任务流程图（C2_Container/9_Workflows/）、I2 计算与调度图和 D 图直接用，同一个编号在各处是同一步。编号由场景前缀和序号组成，场景前缀如下：LC 策略生命周期、TK 任务启动和文件存取、RB rebalance、PF performance、MD data_update、FN data_update_fed、HY research_hypothesis、BT backtest、DS daily_sim、FS flow / scorecard / statement 基金报告。带小数点的是子步骤；只写 RB7 时指 RB7.1–RB7.3 全部。

各列的含义如下：

- **转移数据、作用**：这一步传什么、做什么，任务流程图的步骤表直接取这两列的文字。
- **代码位置**：实现这一步的 C3 图。
- **C4 视图**：画了这一步的 C4 图（Workflow_* 在 `C2_Container/9_Workflows/` 的各任务文件夹，I2 画 TK 步骤）。
- **D4**：用到这一步的 D4 图，空白表示没有；`make diagrams`、`make data-diagrams` 会检查，和图不一致就报错。

脚本 `docs/3_architecture/System_architecture/render/steps.py` 直接读这张表，所以单元格里不能写竖线，列名不能改。数据平台步骤的详细说明在 [common/steps.iuml](../../3_architecture/Data_architecture/common/steps.iuml)。

| 编号 | 转移数据 | 作用 | 逻辑转换（D4.2） | 任务 · 请求（D4.1） | 代码位置 | C4 视图 | D4 |
|---|---|---|---|---|---|---|---|
| LC1 | 行情与基本面数据 | 在 QuantConnect 上研究、回测 | 不涉及数据集 | 人工 | 外部系统（暂无代码） | Workflow_LC |  |
| LC2 | 研究和回测代码 | 在 QuantConnect 研究、回测策略（规则策略、因子策略） | 不涉及数据集 | 人工 | 外部系统（暂无代码） | Workflow_LC |  |
| LC3 | 策略通用函数 | 移植到 src/oxs/research/ | 不涉及数据集 | 人工 | C3-research | Workflow_LC |  |
| LC4 | 表现好的策略需要的数据清单 | 确定并购买这些数据 | 不涉及数据集 | 人工 | 外部系统（暂无代码） | Workflow_LC |  |
| LC5 | 表现好的策略 | 移植到 strategy/ | 移植策略 → src.strategy_config | 人工 | C3-strategy | Workflow_LC |  |
| LC6 | 回测报告 PDF | 本机跑回测，上线前看回测报告；展开见 BT1–BT2 | LC6.1–LC6.2 的合称：读回测报告，不写数据集 | 人工 | C3-simulation | 不单独画，写成子步骤 |  |
| LC6.1 | backtest 命令 | Ops 在本机运行 python -m oxs.simulation backtest {name} | Ops 在本机运行 python -m oxs.simulation backtest {name} | 人工 | C3-simulation | Workflow_LC |  |
| LC6.2 | 回测报告 PDF | 写在本机的 records/，不上传 S3；上线前看回测报告 | 写在本机的 records/，不上传 S3；上线前看回测报告 | 人工 | C3-simulation | Workflow_LC |  |
| LC7 | 上线 / 下线指令 | 策略实盘交易上线 / 下线 | 启用 / 停用策略的 EventBridge schedule（不是每轮的定时触发，定时触发是 TK1） | 人工 | C3-live | Workflow_LC |  |
| TK1 | 启动请求 | 启动任务；每个任务一条，箭头上写明任务 | 不涉及数据集；每个任务一条，箭头上写明任务 | (1) rebalance：EventBridge 按调仓频率定时<br>(2) performance：EventBridge 每个交易日收盘后<br>(3) data_update（含 data_update_fed）：EventBridge 每日休市后，每个数据供应商一条 schedule<br>(4) daily_sim：EventBridge 每个工作日 17:15，每个 deployment 一条 schedule<br>(5) backtest：Ops 在本机手动<br>(6) research_hypothesis：EventBridge 每个交易日 17:15 | 部署配置 | I2 | D4-1、D4-3 |
| TK2 | 连接设置（账户 ID、Gateway 地址） | 作为环境变量注入 task；IBKR 没有 API key | 不涉及数据集 | (1) rebalance<br>(2) performance<br>(3) data_update | 部署配置 | I2 |  |
| TK3 | IBKR 用户名、密码 | 注入 ib-gateway；IBC 自动登录 | 不涉及数据集 | (1) rebalance<br>(2) performance<br>(3) data_update | 部署配置 | I2 |  |
| TK4 | 登录信息、请求、订单 | 登录 IBKR，一直保持登录；转发请求和订单；取回账户、行情、成交 | 不涉及数据集 | (1) rebalance<br>(2) performance<br>(3) data_update | 部署配置 | I2 |  |
| TK5 | 本策略上次保存的文件 | 任务开始时取回 | 取回策略文件 | (1) trading_round 两个请求<br>(2) daily_sim | C3-runtime | I2 | D4-1、D4-3 |
| TK6 | 本策略的文件、运行审计 | 任务结束时保存 | 任务结束保存策略文件（data_update：有变化的供应商目录）、写 AuditLog | (1) trading_round 两个请求<br>(2) data_update<br>(3) daily_sim | C3-runtime | I2 | D4-1、D4-3 |
| RB1 | 策略配置、取数和算权重的代码 | 加载并校验这个策略 | RB1.1–RB1.2 的合称：读 src.strategy_config | rebalance | C3-strategy-loader | 不单独画，写成子步骤 | D4-1、D4-3 |
| RB1.1 | 策略配置、取数和算权重的代码 | 策略加载读取并校验策略配置，导入策略代码 | 策略加载读取并校验策略配置，导入策略代码 | rebalance | C3-strategy-loader | Workflow_RB | D4-1 |
| RB1.2 | 校验过的策略 | 交给实盘交易运行这个策略 | 交给实盘交易运行这个策略 | rebalance | C3-live | Workflow_RB | D4-1 |
| RB2 | GET 时钟和交易日历 | 判断今天是不是调仓日，不是就结束 | RB2.1–RB2.2 的合称：(1) 读 src.ibkr 的时钟、交易日历<br>(2) src.ibkr → equity_snapshot（上一交易日的收盘净值） | rebalance | C3-live | 不单独画，写成子步骤 | D4-1、D4-2、D4-3 |
| RB2.1 | GET 时钟 | 经 IB Gateway 取 IBKR 的当前时间，定信号日 t、执行日 t+1 | 经 IB Gateway 取 IBKR 的当前时间，定信号日 t、执行日 t+1 | rebalance | C3-live | Workflow_RB |  |
| RB2.2 | 调仓日历 | 判断今天是不是调仓日，不是就结束 | 判断今天是不是调仓日，不是就结束 | rebalance | C3-execution | Workflow_RB |  |
| RB3 | 本策略要用的数据（品种池、数据字段） | 只补本策略缺的行情数据，日内调仓也可以；展开见 MD1–MD6 | RB3.1–RB3.4 的合称：MD1–MD6 的子集：只补本策略缺的数据（读 bronze 文件名 → src.provider_api → bronze → gold） | rebalance | C3-etl | 不单独画，写成子步骤 | D4-1、D4-3 |
| RB3.1 | 本策略要用的数据（品种池、数据字段） | 策略包的 data.py 调用数据ETL 的 update() | 策略包的 data.py 调用数据ETL 的 update() | rebalance | C3-strategy | Workflow_RB |  |
| RB3.2 | 已有数据、下载记录 | 看下载记录，找出本策略缺哪些数据 | 看下载记录，找出本策略缺哪些数据 | rebalance | C3-etl | Workflow_RB |  |
| RB3.3 | GET 本策略缺的期货合约信息和日线 | 只下本策略缺的数据，日内调仓也可以 | 只下本策略缺的数据，日内调仓也可以 | rebalance | C3-etl | Workflow_RB |  |
| RB3.4 | 原始数据（bronze）、公有 gold | 写进共享数据 | 写进共享数据 | rebalance | C3-etl | Workflow_RB |  |
| RB4 | 公有 gold（价格表）、共享特征 | 选出品种池；按时点取数 | RB4.1–RB4.2 的合称 | rebalance | C3-strategy | 不单独画，写成子步骤 | D4-1 |
| RB4.1 | 品种池有效期 | 按日期选出当时的品种池 | src.strategy_config → universe_membership | rebalance（策略包的数据获取） | C3-strategy | Workflow_RB | D4-1、D4-2、D4-3 |
| RB4.2 | 公有 gold（价格表）、共享特征 | 直接读公有 gold；按品种池和 data_as_of 过滤；作为策略包算每日权重的输入 | gold、feature → signal_panel（按时点取数） | rebalance | C3-strategy | Workflow_RB | D4-1、D4-2、D4-3 |
| RB5 | 每日权重 | 交给实盘交易，用来调仓 | signal_panel → target_weight | rebalance | C3-strategy | Workflow_RB | D4-1、D4-2、D4-3 |
| RB6 | 实盘每日盈亏（strategy-pnl.csv） | 算实盘回撤，到阈值就按比例缩小全部目标权重；比例写进调仓请求记录 | RB6.1–RB6.3 的合称：读 strategy_pnl；缩小 target_weight（缩小比例写进 run） | rebalance | C3-risk-post-trade | 不单独画，写成子步骤 | D4-1、D4-2、D4-3 |
| RB6.1 | 实盘每日盈亏（strategy-pnl.csv） | 从运行记录读；文件没更新到信号日时，--submit 先跑一次 performance 再读 | 从运行记录读；文件没更新到信号日时，--submit 先跑一次 performance 再读 | rebalance | C3-live | Workflow_RB |  |
| RB6.2 | 实盘每日盈亏 | 交给 Post-trade 风控算实盘回撤 | 交给 Post-trade 风控算实盘回撤 | rebalance | C3-risk-post-trade | Workflow_RB |  |
| RB6.3 | 回撤和缩放比例 | 到阈值就按比例缩小全部目标权重；比例写进调仓请求记录 | 到阈值就按比例缩小全部目标权重；比例写进调仓请求记录 | rebalance | C3-live | Workflow_RB |  |
| RB7 | 上一轮本策略订单 | 核对上一轮 | RB7.1–RB7.3 的合称 | rebalance | C3-risk-pre-trade | 不单独画，写成子步骤 | D4-1、D4-2 |
| RB7.1 | GET 上一轮本策略订单的最新状态 | 核对上一轮：哪些已成交、哪些仍未成交 | RB7.1.1–RB7.1.2 的合称：读 src.ibkr 的订单状态、成交 | rebalance | C3-risk-pre-trade | 不单独画，写成子步骤 | D4-1、D4-2、D4-3 |
| RB7.1.1 | GET 上一轮本策略订单的最新状态 | 经券商接口取回 | 经券商接口取回 | rebalance | C3-live | Workflow_RB | D4-1 |
| RB7.1.2 | 上一轮订单的最新状态 | 交给上一轮订单核对：哪些已成交、哪些仍未成交 | 交给上一轮订单核对：哪些已成交、哪些仍未成交 | rebalance | C3-risk-pre-trade | Workflow_RB | D4-1 |
| RB7.2 | 撤单请求 | 撤掉上一轮仍未成交的本策略订单；只撤 client_order_id 前缀是本策略的单，不动人工下的单 | RB7.2.1–RB7.2.2 的合称：撤单，不写数据集 | rebalance | C3-risk-pre-trade | 不单独画，写成子步骤 | D4-1、D4-2、D4-3 |
| RB7.2.1 | 要撤的订单 | 选出上一轮仍未成交的本策略订单（client_order_id 前缀是本策略），交给实盘交易 | 选出上一轮仍未成交的本策略订单（client_order_id 前缀是本策略），交给实盘交易 | rebalance | C3-risk-pre-trade | Workflow_RB | D4-1 |
| RB7.2.2 | 撤单请求 | 经券商接口发给 IBKR；不动人工下的单 | 经券商接口发给 IBKR；不动人工下的单 | rebalance | C3-live | Workflow_RB | D4-1 |
| RB7.3 | 上一轮订单的最新状态、成交 | 追加写进 IBKR 订单账本、成交账本 | src.ibkr → order、fill、order_event | rebalance | C3-live | Workflow_RB | D4-1、D4-2、D4-3 |
| RB8 | GET 账户、持仓、最新价、可借券 | 取撤单之后的账户快照；交给 Pre-trade 检查账户；交给订单生成算订单 | RB8.1–RB8.3 的合称：(1) 读账户、持仓、最新价<br>(2) src.ibkr → position_snapshot、margin_snapshot（下单前） | rebalance | C3-live | 不单独画，写成子步骤 | D4-1、D4-2、D4-3 |
| RB8.1 | GET 账户、持仓、最新价、可借券 | 取撤单之后的账户快照 | 取撤单之后的账户快照 | rebalance | C3-live | Workflow_RB |  |
| RB8.2 | 账户快照 | 交给 Pre-trade 检查账户 | 交给 Pre-trade 检查账户 | rebalance | C3-risk-pre-trade | Workflow_RB |  |
| RB8.3 | 持仓、最新价、购买力 | 交给订单生成算订单 | 交给订单生成算订单 | rebalance | C3-execution | Workflow_RB |  |
| RB9 | 数据、信号日调仓权重、账户、上一轮核对结果（未成交订单已撤） | 检查，任何一项不通过就整次停下 | 风控，不写数据集 | rebalance | C3-risk-pre-trade | Workflow_RB | D4-1、D4-2、D4-3 |
| RB10 | 通过检查的调仓权重 | 算整数手订单 | target_weight → 整数手订单（内存） | rebalance | C3-execution | Workflow_RB | D4-1、D4-2、D4-3 |
| RB11 | 整数手订单 | 检查订单数、单笔金额、换手不超上限 | 风控，不写数据集 | rebalance | C3-risk-pre-trade | Workflow_RB | D4-1、D4-2、D4-3 |
| RB12 | 通过检查的整数手订单 | 判断能否提交（enabled、开盘、下单截止前） | 风控，不写数据集 | rebalance | C3-execution | Workflow_RB | D4-1、D4-2、D4-3 |
| RB13 | IBKR 订单账本 + IBKR 当前订单 | 下单前去重：已在其中的 client_order_id 跳过不发 | 读 order，去重 | rebalance | C3-execution | Workflow_RB | D4-1、D4-2、D4-3 |
| RB14 | 整数手订单 | 提交订单（只在 --submit 时，干跑跳过）；由 order_submit.py 经 brokers/ 发出 | RB14.1–RB14.2 的合称：run → order、order_event（先记再发） | rebalance | C3-execution | 不单独画，写成子步骤 | D4-1、D4-2、D4-3 |
| RB14.1 | 整数手订单 | 逐笔交给券商接口提交（只在 --submit 时，干跑跳过） | 逐笔交给券商接口提交（只在 --submit 时，干跑跳过） | rebalance | C3-execution | Workflow_RB | D4-1 |
| RB14.2 | 订单 | 先写进 IBKR 订单账本，再经 IB Gateway 发给 IBKR | 先写进 IBKR 订单账本，再经 IB Gateway 发给 IBKR | rebalance | C3-live | Workflow_RB | D4-1 |
| RB15 | 调仓请求记录 JSON | 存进运行记录；performance 从中找策略上线第一天 | 写 run、target_weight | rebalance | C3-live | Workflow_RB | D4-1、D4-2、D4-3 |
| PF1 | GET 上一轮本策略订单的最新状态 | 核对上一轮：哪些已成交、哪些仍未成交 | PF1.1–PF1.2 的合称：读 src.ibkr 的订单状态、成交 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C3-risk-pre-trade | 不单独画，写成子步骤 | D4-1、D4-2、D4-3 |
| PF1.1 | GET 上一轮本策略订单的最新状态 | 经券商接口取回 | 经券商接口取回 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C3-live | Workflow_PF | D4-1、D4-2、D4-3 |
| PF1.2 | 上一轮订单的最新状态 | 交给上一轮订单核对：哪些已成交、哪些仍未成交 | 交给上一轮订单核对：哪些已成交、哪些仍未成交 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C3-risk-pre-trade | Workflow_PF | D4-1、D4-2、D4-3 |
| PF2 | 撤单请求 | 撤掉上一轮仍未成交的本策略订单；只撤 client_order_id 前缀是本策略的单，不动人工下的单 | PF2.1–PF2.2 的合称：撤单，不写数据集 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C3-risk-pre-trade | 不单独画，写成子步骤 | D4-1、D4-2、D4-3 |
| PF2.1 | 要撤的订单 | 选出上一轮仍未成交的本策略订单（client_order_id 前缀是本策略），交给实盘交易 | 选出上一轮仍未成交的本策略订单（client_order_id 前缀是本策略），交给实盘交易 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C3-risk-pre-trade | Workflow_PF | D4-1、D4-2、D4-3 |
| PF2.2 | 撤单请求 | 经券商接口发给 IBKR；不动人工下的单 | 经券商接口发给 IBKR；不动人工下的单 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C3-live | Workflow_PF | D4-1、D4-2、D4-3 |
| PF3 | 上一轮订单的最新状态、成交 | 追加写进 IBKR 订单账本、成交账本 | src.ibkr → order、fill、order_event | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C3-live | Workflow_PF | D4-1、D4-2、D4-3 |
| PF4 | GET 账户净值和收盘价 | 净值追加写进 IBKR 净值账本 | PF4.1–PF4.2 的合称：src.ibkr → equity_snapshot、position_snapshot、margin_snapshot（收盘后） | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C3-live | 不单独画，写成子步骤 | D4-1、D4-2、D4-3 |
| PF4.1 | GET 账户净值、收盘价、收盘后的持仓 | 经券商接口取回 | 经券商接口取回 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C3-live | Workflow_PF | D4-1、D4-3 |
| PF4.2 | 账户净值、收盘后的持仓和收盘价 | 净值追加写进 IBKR 净值账本；持仓和收盘价追加写进持仓快照 | 净值追加写进 IBKR 净值账本；持仓和收盘价追加写进持仓快照 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C3-live | Workflow_PF | D4-1、D4-3 |
| PF5 | 调仓请求记录 JSON | 找策略上线第一天（最早一次真正下单的 exec_session）；成交核对、每日仿真、收益归因都从这天开始 | 读 run，找上线日 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C3-live | Workflow_PF | D4-1、D4-3 |
| PF6 | IBKR 订单账本、成交账本 | 得到上线以来的订单成交和手续费 | order、fill、close_price → strategy_pnl | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C3-risk-post-trade | Workflow_PF | D4-1、D4-2、D4-3 |
| PF7 | 仿真盈亏、仿真持仓 | 和同一天的实盘对比；做收益归因（当天的仿真一般下一个交易日才有）；performance 自己不跑回测和仿真 | 读 sim_pnl、sim_position | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C3-live | Workflow_PF | D4-1、D4-2、D4-3 |
| PF8 | 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 | 从运行记录读持仓快照；Post-trade 风控核对成交质量；按持仓和成交算策略每日盈亏；做收益归因（实盘减仿真） | PF8.1–PF8.2 的合称：strategy_pnl、sim_pnl、sim_position、position_snapshot、order、fill → performance_attribution | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C3-risk-post-trade | 不单独画，写成子步骤 | D4-1、D4-2、D4-3 |
| PF8.1 | 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 | 交给 Post-trade 风控：核对成交质量；按持仓和成交算策略每日盈亏；做收益归因（实盘减仿真） | 交给 Post-trade 风控：核对成交质量；按持仓和成交算策略每日盈亏；做收益归因（实盘减仿真） | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C3-risk-post-trade | Workflow_PF | D4-1、D4-3 |
| PF8.2 | 策略每日盈亏、收益归因 | 存进运行记录，每次重算覆盖 | 存进运行记录，每次重算覆盖 | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C3-risk-post-trade | Workflow_PF | D4-1、D4-3 |
| PF9 | 表现评估报告 PDF | 存进运行记录 | order、fill、strategy_pnl、performance_attribution → report | (1) performance<br>(2) rebalance：`strategy-pnl.csv` 没更新到信号日时先跑一次（只限 `--submit`） | C3-risk-post-trade | Workflow_PF | D4-1、D4-2、D4-3 |
| MD1 | 已有数据、下载记录 | 看下载记录；找出每张表上次下载到哪天，从那里接着下 | 读 bronze 的文件名（有同名 `.json` 的才算下载完，不读文件内容）：rebalance 找出本策略缺的数据，data_update 找出每张表上次下载到哪天 | (1) rebalance<br>(2) data_update | C3-etl | Workflow_MD | D4-1、D4-3 |
| MD2 | GET 期货合约信息和日线 | 按表增量下载，重下最近 3 天以补上供应商的修订；只把这次下载和还没写进 gold 的 bronze 合并进 gold（第一次运行即全量） | src.provider_api → 内存 | (1) rebalance 增量<br>(2) data_update 增量，另合并还没写进 gold 的 bronze；第一次即全量 | C3-etl | Workflow_MD | D4-1、D4-2、D4-3 |
| MD3 | 原始数据（bronze）、下载记录 | 原样保存 | src.provider_api → bronze | (1) rebalance<br>(2) data_update | C3-etl | Workflow_MD | D4-1、D4-2、D4-3 |
| MD4 | 期货合约信息 | 建证券主表 | MD4.1–MD4.3 的合称：bronze 合约信息 → gold.instrument、gold.instrument_identifier、gold.trading_session、gold.roll_schedule | (1) rebalance 只补新出现、有变化的证券<br>(2) data_update 同上；`--rebuild` 全量重建 | C3-etl | 不单独画，写成子步骤 | D4-1、D4-2、D4-3 |
| MD4.1 | 期货合约信息 | 交给 instruments.py 建证券主表和代码有效期，交给 calendars.py 建交易日历和换月日历 | 交给 instruments.py 建证券主表和代码有效期，交给 calendars.py 建交易日历和换月日历 | (1) rebalance 只补新出现、有变化的证券<br>(2) data_update 同上；`--rebuild` 全量重建 | C3-etl | Workflow_MD | D4-3 |
| MD4.2 | 证券主表 | 交给 gold.py 合并 | 交给 gold.py 合并 | (1) rebalance 只补新出现、有变化的证券<br>(2) data_update 同上；`--rebuild` 全量重建 | C3-etl | Workflow_MD | D4-3 |
| MD4.3 | 证券主表 | 写进 gold/instrument、gold/instrument_identifier、gold/trading_session、gold/roll_schedule | 写进 gold/instrument、gold/instrument_identifier、gold/trading_session、gold/roll_schedule | (1) rebalance 只补新出现、有变化的证券<br>(2) data_update 同上；`--rebuild` 全量重建 | C3-etl | Workflow_MD | D4-3 |
| MD5 | 原始数据（bronze） | 标准化，按字段映射改列名；时间换成 UTC；代码换成 instrument_id（silver，不落盘） | MD5.1–MD5.2 的合称：bronze → silver | (1) rebalance<br>(2) data_update | C3-etl | 不单独画，写成子步骤 | D4-1、D4-2、D4-3 |
| MD5.1 | 原始数据（bronze） | 从 bronze 读回，交给 transform_ibkr.py 清洗 | 从 bronze 读回，交给 transform_ibkr.py 清洗 | (1) rebalance<br>(2) data_update | C3-etl | Workflow_MD | D4-3 |
| MD5.2 | 原始数据（bronze） | unify.py 按字段映射改列名；时间换成 UTC；代码换成 instrument_id（silver，不落盘） | unify.py 按字段映射改列名；时间换成 UTC；代码换成 instrument_id（silver，不落盘） | (1) rebalance<br>(2) data_update | C3-etl | Workflow_MD | D4-3 |
| MD6 | 公有 gold | 先加写锁；按主键合并，值变了加新版本 | MD6.1–MD6.2 的合称：silver → gold 事实（先加写锁，按主键合并、加版本） | (1) rebalance<br>(2) data_update | C3-etl | 不单独画，写成子步骤 | D4-1、D4-2、D4-3 |
| MD6.1 | 标准化后的日线（silver） | 交给 gold.py：先加写锁；按主键合并，值变了加新版本 | 交给 gold.py：先加写锁；按主键合并，值变了加新版本 | (1) rebalance<br>(2) data_update | C3-etl | Workflow_MD |  |
| MD6.2 | 公有 gold | 写进 gold/，只重写有变化的年分区 | 写进 gold/，只重写有变化的年分区 | (1) rebalance<br>(2) data_update | C3-etl | Workflow_MD |  |
| MD7 | 共享特征 | 由公有 gold 按时点算出，多个策略共用 | MD7.1–MD7.2 的合称：gold 事实 → feature（按时点算共享特征） | data_update（MD6 之后），只从 gold 变了的年份起重算 | C3-etl | 不单独画，写成子步骤 | D4-1、D4-2 |
| MD7.1 | 公有 gold 的日线 | feature.py 按时点算共享特征，多个策略共用 | feature.py 按时点算共享特征，多个策略共用 | data_update（MD6 之后），只从 gold 变了的年份起重算 | C3-etl | Workflow_MD |  |
| MD7.2 | 共享特征 | 写进 feature/；只在 data_update 里算 | 写进 feature/；只在 data_update 里算 | data_update（MD6 之后），只从 gold 变了的年份起重算 | C3-etl | Workflow_MD |  |
| FN1 | GET 新闻目录和正文 | 读 RSS 得到新闻目录；下载每篇新闻的网页，取出正文；当天的正文到 1 MB 就停止下载 | src.news_feed → 内存 | data_update_fed | C3-etl | Workflow_FN | D4-1、D4-2 |
| FN2 | 新闻全文（bronze）、新闻目录 | 全文原样保存，15 天后删掉；标题、链接、发布时间另存成新闻目录，长期保存 | src.news_feed → bronze.fed.news、research.news_index | data_update_fed | C3-etl | Workflow_FN | D4-1、D4-2 |
| HY1 | 当天的新闻、以前提出过的假设和状态 | 作为过滤、写摘要、提出假设的输入；用以前提出过的假设去重 | HY1.1–HY1.3 的合称：读 bronze.fed.news、research.news_index、research.hypothesis、research.hypothesis_review | research_hypothesis | C3-agent_hypothesis | 不单独画，写成子步骤 | D4-1、D4-2 |
| HY1.1 | run 命令 | __main__.py 经 run_task 运行 workflow_hy.py | __main__.py 经 run_task 运行 workflow_hy.py | research_hypothesis | C3-agent_hypothesis | Workflow_HY | D4-2 |
| HY1.2 | 新闻目录和正文、当天以前的运行、最近 30 天的假设和最新评审 | 作为过滤、写摘要的输入；用以前提出过的假设去重 | 作为过滤、写摘要的输入；用以前提出过的假设去重 | research_hypothesis | C3-agent_hypothesis | Workflow_HY | D4-2 |
| HY1.3 | 当天有关新闻的正文、以前几天的摘要、连续合约的日线收盘价 | agent 的只读工具按需读取 | agent 的只读工具按需读取 | research_hypothesis | C3-agent_hypothesis | Workflow_HY | D4-2 |
| HY2 | 过滤、写摘要、提出经济假设的请求 | 经 Converse API 调用 Amazon Nova Micro；每次输入不超过 10 万 token；回答按 JSON schema 校验 | HY2.1–HY2.4 的合称：经 Amazon Bedrock 的 Converse API，不写数据集 | research_hypothesis | C3-agent_hypothesis | 不单独画，写成子步骤 | D4-1、D4-2 |
| HY2.1 | 一批新闻（每批 10 篇） | 交给 llm.py 过滤、写摘要，指定工具 record_summaries | 交给 llm.py 过滤、写摘要，指定工具 record_summaries | research_hypothesis | C3-agent_hypothesis | Workflow_HY | D4-2 |
| HY2.2 | 当天新的有关摘要 | supervisor、hypothesis、critic 三个 agent 轮流：提出、批评、修改，到 supervisor 选结束为止 | HY2.2.1–HY2.2.4 的合称：三个 agent 轮流提出经济假设 | research_hypothesis | C3-agent_hypothesis | 不单独画，写成子步骤 | D4-2 |
| HY2.2.1 | 当天新的有关摘要、最近的假设 | workflow_hy.py 交给 graph.py，由它按顺序运行三个 agent | workflow_hy.py 交给 graph.py，由它按顺序运行三个 agent | research_hypothesis | C3-agent_hypothesis | Workflow_HY | D4-2 |
| HY2.2.2 | 现在的假设、批评、剩余修改次数 | supervisor 选下一步：提出、批评、修改或结束；代码保证先批评再结束、最多修改 2 次 | supervisor 选下一步：提出、批评、修改或结束；代码保证先批评再结束、最多修改 2 次 | research_hypothesis | C3-agent_hypothesis | Workflow_HY | D4-2 |
| HY2.2.3 | 有关摘要；修改时加上要改的假设和批评 | hypothesis agent 提出最多 3 条假设，或重写被退回的假设；最多 10 轮 | hypothesis agent 提出最多 3 条假设，或重写被退回的假设；最多 10 轮 | research_hypothesis | C3-agent_hypothesis | Workflow_HY | D4-2 |
| HY2.2.4 | 还没有批评的假设 | critic agent 对每条假设给出 accept、revise 或 reject 和理由；最多 6 轮 | critic agent 对每条假设给出 accept、revise 或 reject 和理由；最多 6 轮 | research_hypothesis | C3-agent_hypothesis | Workflow_HY | D4-2 |
| HY2.3 | 提示词、对话和工具：4 个只读工具，加每个 agent 自己的记录工具 | 每个 agent 都经 chat_agent.py 运行：每一轮由模型选工具，最后一轮只能调用记录工具；每次调用前查当天的费用上限 | 每个 agent 都经 chat_agent.py 运行：每一轮由模型选工具，最后一轮只能调用记录工具；每次调用前查当天的费用上限 | research_hypothesis | C3-agent_hypothesis | Workflow_HY | D4-2 |
| HY2.4 | 过滤、写摘要、提出经济假设的请求 | 经 Converse API 调用 Amazon Nova Micro；模型只能用工具回答，回答就是工具的输入，按 JSON schema 校验；每次输入不超过 10 万 token；当天的费用累计到 $3 ÷ 22 就不再发 | 经 Converse API 调用 Amazon Nova Micro；模型只能用工具回答，回答就是工具的输入，按 JSON schema 校验；每次输入不超过 10 万 token；当天的费用累计到 $3 ÷ 22 就不再发 | research_hypothesis | C3-agent_hypothesis | Workflow_HY、I2 | D4-2 |
| HY3 | 新闻摘要、经济假设 | 追加写进共享数据，以前的不改 | → research.news_summary、research.hypothesis | research_hypothesis | C3-agent_hypothesis | Workflow_HY | D4-1、D4-2 |
| HY4 | 待看的经济假设 | Researcher & PM 用 review 命令查看 | 读 research.hypothesis、research.hypothesis_review | 人工（review 命令） | C3-agent_hypothesis | Workflow_HY | D4-2 |
| HY5 | 假设的状态和否决原因 | review 命令追加写进共享数据，以前的不改 | HY5.1–HY5.3 的合称：→ research.hypothesis_review | 人工（review 命令） | C3-agent_hypothesis | 不单独画，写成子步骤 | D4-2 |
| HY5.1 | review 命令：假设的状态和否决原因 | Researcher & PM 运行 review 命令 | Researcher & PM 运行 review 命令 | 人工（review 命令） | C3-agent_hypothesis | Workflow_HY |  |
| HY5.2 | 一条评审 | __main__.py 校验后交给 review.py | __main__.py 校验后交给 review.py | 人工（review 命令） | C3-agent_hypothesis | Workflow_HY |  |
| HY5.3 | 一条评审 | 追加写进 research/hypothesis_review/{hypothesis_id}/，以前的不改 | 追加写进 research/hypothesis_review/{hypothesis_id}/，以前的不改 | 人工（review 命令） | C3-agent_hypothesis | Workflow_HY |  |
| BT1 | 全部历史价格（gold）、每日权重（策略包） | 加载策略包，校验策略配置；用策略包的取数代码只读公有 gold，算每日权重；跑全部历史（从 backtest_start 到最近一个已收盘交易日）；算每日回测收益 | BT1.1–BT1.7 的合称：读 gold、算权重、回测 | backtest（独立命令，手动） | C3-simulation | 不单独画，写成子步骤 | D4-1、D4-2 |
| BT1.1 | backtest 命令 | Ops 在本机运行 python -m oxs.simulation backtest {name}，不需要账户 | Ops 在本机运行 python -m oxs.simulation backtest {name}，不需要账户 | backtest（独立命令，手动） | C3-simulation | Workflow_BT | D4-2 |
| BT1.2 | 策略名 | __main__.py 交给 workflow/workflow_bt.py | __main__.py 交给 workflow/workflow_bt.py | backtest（独立命令，手动） | C3-simulation | Workflow_BT | D4-2 |
| BT1.3 | 校验过的策略 | loader.py 加载策略包、校验策略配置 | loader.py 加载策略包、校验策略配置 | backtest（独立命令，手动） | C3-strategy-loader | Workflow_BT | D4-2 |
| BT1.4 | 全部历史价格（公有 gold） | 读到最近一个已收盘交易日，不下载、不连 IBKR | 读到最近一个已收盘交易日，不下载、不连 IBKR | backtest（独立命令，手动） | C3-simulation | Workflow_BT | D4-2 |
| BT1.5 | 每日权重 | 策略包的 weights.py 算每个交易日的目标权重 | 策略包的 weights.py 算每个交易日的目标权重 | backtest（独立命令，手动） | C3-strategy | Workflow_BT | D4-2 |
| BT1.6 | 每日权重、价格 | 交给仿真引擎，从 backtest_start 跑到最近一个已收盘交易日：t 日信号，t+1 成交 | 交给仿真引擎，从 backtest_start 跑到最近一个已收盘交易日：t 日信号，t+1 成交 | backtest（独立命令，手动） | C3-simulation | Workflow_BT | D4-2 |
| BT1.7 | 调仓日历 | 和实盘同一个调仓日历 | 和实盘同一个调仓日历 | backtest（独立命令，手动） | C3-execution | Workflow_BT | D4-2 |
| BT2 | 回测报告 PDF、每日回测收益 | 存进运行记录 | BT2.1–BT2.4 的合称：signal_panel → report（回测报告、每日回测收益） | backtest | C3-simulation | 不单独画，写成子步骤 | D4-1、D4-2 |
| BT2.1 | 每日回测收益 | 交给 backtest_returns.py | 交给 backtest_returns.py | backtest | C3-simulation | Workflow_BT |  |
| BT2.2 | 每日回测收益（backtest-returns.csv） | 存进运行记录，每次覆盖 | 存进运行记录，每次覆盖 | backtest | C3-simulation | Workflow_BT |  |
| BT2.3 | 仿真结果 | 交给 simulation_report.py 分段算指标、画图 | 交给 simulation_report.py 分段算指标、画图 | backtest | C3-simulation | Workflow_BT |  |
| BT2.4 | 回测报告 PDF | 回测曲线、回撤、IS / OOS 指标存进运行记录；写在本机，不上传 S3 | 回测曲线、回撤、IS / OOS 指标存进运行记录；写在本机，不上传 S3 | backtest | C3-simulation | Workflow_BT |  |
| DS1 | 更新到当天的历史价格（gold）、用当天代码算的每日权重（策略包） | 从策略上线日起，用当天代码只读公有 gold，算每日权重；和 Backtest 同一个引擎跑一遍；只取当天的结果 | DS1.1–DS1.5 的合称：读 gold、算权重、回测，只取当天 | daily_sim（每个交易日自动） | C3-simulation | 不单独画，写成子步骤 | D4-1、D4-2 |
| DS1.1 | daily-sim 命令 | python -m oxs.simulation daily-sim {name} --deployment {id} --account {account} --mode paper / live；每个工作日 17:15，在 data_update 之后 | python -m oxs.simulation daily-sim {name} --deployment {id} --account {account} --mode paper / live；每个工作日 17:15，在 data_update 之后 | daily_sim（每个交易日自动） | C3-simulation | Workflow_DS | D4-2 |
| DS1.2 | 校验过的策略 | loader.py 加载策略包、校验策略配置 | loader.py 加载策略包、校验策略配置 | daily_sim（每个交易日自动） | C3-strategy-loader | Workflow_DS | D4-2 |
| DS1.3 | 更新到当天的历史价格（公有 gold） | 从策略上线日起只读公有 gold | 从策略上线日起只读公有 gold | daily_sim（每个交易日自动） | C3-simulation | Workflow_DS | D4-2 |
| DS1.4 | 每日权重 | 用当天的代码算 | 用当天的代码算 | daily_sim（每个交易日自动） | C3-strategy | Workflow_DS | D4-2 |
| DS1.5 | 每日权重、价格 | 和 Backtest 同一个引擎跑一遍，只取当天的结果 | 和 Backtest 同一个引擎跑一遍，只取当天的结果 | daily_sim（每个交易日自动） | C3-simulation | Workflow_DS | D4-2 |
| DS2 | 当天的仿真盈亏、仿真持仓 | 追加进运行记录，已有就不改；给 performance 做收益归因 | signal_panel → sim_pnl、sim_position（只写当天） | daily_sim | C3-simulation | Workflow_DS | D4-1、D4-2 |
| FS1 | 入金、赎回、更正 | 只追加进 flows.csv，以前的不改；当天收盘后生效 | FS1.1–FS1.3 的合称：→ fund.capital_flow | 人工（flow 命令） | C3-fund | 不单独画，写成子步骤 | D4-2 |
| FS1.1 | flow 命令：日期、投资人、类型、金额，或要撤掉的编号 | Account Owner 运行 python -m oxs.fund flow {fund} | Account Owner 运行 python -m oxs.fund flow {fund} | 人工（flow 命令） | C3-fund | Workflow_FS |  |
| FS1.2 | 一笔入金、赎回或更正 | 检查命令，交给 fund_files.py | 检查命令，交给 fund_files.py | 人工（flow 命令） | C3-fund | Workflow_FS |  |
| FS1.3 | flows.csv 的新一行 | 核对投资人、类型、金额后追加，以前的行不改 | 核对投资人、类型、金额后追加，以前的行不改 | 人工（flow 命令） | C3-fund | Workflow_FS |  |
| FS2 | 基金的设置、投资人、资金进出，策略的盈亏，基准价格 | 作为计算的输入；live、paper、backtest 三种盈亏不混在一起 | FS2.1–FS2.6 的合称：读 fund.fund、fund.investor、fund.capital_flow、run_output.strategy_pnl 或 run_output.report、gold.daily_bar | 人工（scorecard、statement 命令） | C3-fund | 不单独画，写成子步骤 | D4-2 |
| FS2.1 | scorecard、statement 命令 | python -m oxs.fund scorecard {fund} 或 statement {fund} {投资人}；--asof 选过去任何一天 | python -m oxs.fund scorecard {fund} 或 statement {fund} {投资人}；--asof 选过去任何一天 | 人工（scorecard、statement 命令） | C3-fund | Workflow_FS | D4-2 |
| FS2.2 | fund.yaml、investors.csv、flows.csv | 读基金自己的文件 | 读基金自己的文件 | 人工（scorecard、statement 命令） | C3-fund | Workflow_FS | D4-2 |
| FS2.3 | 基金设置、投资人、有效的资金进出 | 核对费率和投资人；去掉被更正的行 | 核对费率和投资人；去掉被更正的行 | 人工（scorecard、statement 命令） | C3-fund | Workflow_FS | D4-2 |
| FS2.4 | strategy-pnl.csv；示例基金是 backtest-returns.csv | 按 fund.yaml 的 mode 只读一种盈亏 | 按 fund.yaml 的 mode 只读一种盈亏 | 人工（scorecard、statement 命令） | C3-fund | Workflow_FS | D4-2 |
| FS2.5 | 每个策略的每日盈亏和资金 | 各策略按日期合并成基金的盈亏 | 各策略按日期合并成基金的盈亏 | 人工（scorecard、statement 命令） | C3-fund | Workflow_FS | D4-2 |
| FS2.6 | 基准的日线收盘价（公有 gold） | 对齐到基金的交易日 | 对齐到基金的交易日 | 人工（scorecard、statement 命令） | C3-fund | Workflow_FS | D4-2 |
| FS3 | 每日净值、每笔入金的份额和费用、资金配比 | 从第一天重算；和上次保存的不同时打印从哪天起不同 | → fund.fund_daily、fund.investor_lot、fund.allocation | 人工（scorecard、statement 命令） | C3-fund | 不单独画，写成子步骤 | D4-2 |
| FS3.1 | 基金盈亏、资金进出、费率 | 算每份价格；每笔入金单独算管理费、高水位、业绩报酬 | 算每份价格；每笔入金单独算管理费、高水位、业绩报酬 | 人工（scorecard、statement 命令） | C3-fund | Workflow_FS |  |
| FS3.2 | 每日净值、每笔入金的份额和费用 | 策略的资金除以净值得到资金配比，剩下的是现金 | 策略的资金除以净值得到资金配比，剩下的是现金 | 人工（scorecard、statement 命令） | C3-fund | Workflow_FS |  |
| FS3.3 | 三张结果表 | 交给 fund_files.py 保存；带 --asof 时不保存 | 交给 fund_files.py 保存；带 --asof 时不保存 | 人工（scorecard、statement 命令） | C3-fund | Workflow_FS |  |
| FS3.4 | fund-daily.csv、investor-lots.csv、allocation.csv | 覆盖上次的结果 | 覆盖上次的结果 | 人工（scorecard、statement 命令） | C3-fund | Workflow_FS |  |
| FS4 | 基金 Scorecard PDF | 给还没投资的人看，说明钱怎么运作、为什么、业绩、风险和费用，不出现任何投资人的信息；--issue 时另存一份不再覆盖的 | fund.fund、fund_daily、allocation、position_snapshot（回测基金是 sim_position）、gold.daily_bar → fund.issued_report | 人工（scorecard、statement 命令） | C3-fund | 不单独画，写成子步骤 | D4-2 |
| FS4.1 | 每日净值、资金配比、基准、收盘持仓、策略说明、投入 100,000 美元的例子 | 按 100,000 美元说明钱投在哪里、付多少费用；回测分 IS、OOS 两段，写成 PDF | 按 100,000 美元说明钱投在哪里、付多少费用；回测分 IS、OOS 两段，写成 PDF | 人工（scorecard、statement 命令） | C3-fund | Workflow_FS |  |
| FS4.2 | 收益和风险指标 | 不满一年不年化；没有的数据写“没有数据”，不当作 0 | 不满一年不年化；没有的数据写“没有数据”，不当作 0 | 人工（scorecard、statement 命令） | C3-fund | Workflow_FS |  |
| FS4.3 | {最后交易日}-scorecard.pdf | 存进 fund_record/{fund}/records/ | 存进 fund_record/{fund}/records/ | 人工（scorecard、statement 命令） | C3-fund | Workflow_FS |  |
| FS5 | 投资人对账单 PDF | 给已投资的人看，只有他自己的数字，并说明钱在哪个策略、买了什么、为什么；--issue 时另存一份不再覆盖的 | fund.fund、fund_daily、investor_lot、allocation、position_snapshot（回测基金是 sim_position）、gold.daily_bar → fund.issued_report | 人工（scorecard、statement 命令） | C3-fund | 不单独画，写成子步骤 | D4-2 |
| FS5.1 | 这个投资人的每笔入金、市值、费用；各策略的配比、收盘持仓、换仓前的涨幅排名、策略说明 | 核对期初 + 变动 = 期末；按配比算出他的钱在每个策略、每个品种有多少，写成 PDF | 核对期初 + 变动 = 期末；按配比算出他的钱在每个策略、每个品种有多少，写成 PDF | 人工（scorecard、statement 命令） | C3-fund | Workflow_FS |  |
| FS5.2 | 时间加权收益、资金加权收益 | 和基金、基准比较 | 和基金、基准比较 | 人工（scorecard、statement 命令） | C3-fund | Workflow_FS |  |
| FS5.3 | {最后交易日}-statement-{投资人}.pdf | 存进 fund_record/{fund}/records/ | 存进 fund_record/{fund}/records/ | 人工（scorecard、statement 命令） | C3-fund | Workflow_FS |  |

## R5 任务和基础设施

任务指一次被调度、作为整体成功或失败的执行单元。

**任务**（D4.1）

| 任务 | 每个 | 步骤 | 触发 |
|---|---|---|---|
| `data_update_{provider}` | 数据供应商 | TK1–TK4、MD1–MD7、TK6 | EventBridge，每个交易日 16:45（芝加哥时间），增量更新，第一次即全量；`--rebuild` 手动全量重建；`--no-download` 手动从已有 bronze 重放，不连 IBKR |
| `data_update_fed` | 新闻供应商 Fed | TK1、FN1、FN2、TK6 | EventBridge（`oxs-live-sg`），每个交易日 16:45（芝加哥时间）；不连 ib-gateway；当天的正文到 1 MB 就停止下载，任务仍正常结束 |
| `research_hypothesis` | — | TK1、HY1–HY3、TK6 | EventBridge（`oxs-research-sg`），每个交易日 17:15（芝加哥时间），在新闻下载之后；当天的 token 到上限时标出触顶，任务仍正常结束 |
| `trading_round_{strategy}` · 请求 `rebalance` | 策略 | TK1–TK5、RB1–RB15、TK6 | EventBridge，按调仓频率定时触发 |
| `trading_round_{strategy}` · 请求 `performance` | 策略 | TK1–TK5、PF1–PF9、TK6 | EventBridge，每个交易日 16:15（芝加哥时间） |
| `backtest_{strategy}` | 策略 | TK1、BT1、BT2 | Ops 在本机手动运行（不是 ECS task，结果写在本机），随时可跑，不需要账户；上线前必须看过报告 |
| `daily_sim_{strategy}` | 策略 | TK1、TK5、DS1、DS2（只写当天的 SimPnl、SimPosition）、TK6 | EventBridge（`oxs-live-sg` 的 `oxs-daily-sim-{deployment}`），每个工作日 17:15（芝加哥时间），在 data_update 之后，不等它成功；用 `oxs-live` 的 task，不连 ib-gateway；从 deployment 上线日起。2027-01-02 已部署，第一次运行在 2027-01-04 |

**基础设施组件**（只在 D3 出现；规格、权限、网络等配置以基础设施 [README](../../3_architecture/Infra_architecture/README.md) 和 I1–I7 各 domain 为准）

| 组件 | 用途 | 出处 |
|---|---|---|
| Git 仓库 | 策略配置、供应商目录的真相来源 | D3.1 |
| Amazon S3 bucket `oxs-s3-bucket-1213` | 全部数据 | D3.1、I3 |
| ECS Fargate | 运行 data_update、trading_round、research_hypothesis 的 task | I2 |
| ECS task（data_update） | 运行 data_update，task definition `oxs-data-update` | D4.1、I2 |
| ECS task（research_hypothesis） | 运行 research_hypothesis，task definition `oxs-research` | I2 |
| EventBridge | 定时触发任务 | D4.1、I2 |
| SSM Parameter Store | IBKR 用户名、密码（SecureString）和连接设置（String） | I5、I2 |
| IB Gateway | 连接 IBKR | I1、I2 |
| VPC | ECS task 的网络 | I1 |
| CloudWatch Logs | task 的标准输出、错误输出，只用来排查问题 | I6 |
| container 磁盘 `/tmp/` | 任务内的临时文件，任务结束清空 | D4.3 |
| AWS CDK（Python） | 定义上面的 AWS 资源；schedule 从 `strategy/deployments.yaml` 和 `strategy/*/config.yaml` 生成 | I2（环境与 stack） |
