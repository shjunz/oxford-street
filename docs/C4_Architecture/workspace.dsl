/*
 * Oxford Street - C4 model (Structurizr DSL)
 *
 * Source of every diagram in docs/C4_Architecture/. Edit this file, then run
 *     make diagrams
 * to regenerate the SVGs (Structurizr CLI -> PlantUML -> SVG).
 *
 * Views (file name = view key; C1-C4 = C4 model level). C1 / C2 SVGs sit in this folder; each container's
 * C3 and C4 SVGs sit together in a folder named after it (etl/C3-etl.svg + etl/C4-etl.svg, live/ also has
 * C3-live-rebalance.svg):
 *   C1-context            people, this system, external systems
 *   C2-containers         runnable parts, shared libraries, data stores
 *   C2-deployment-ibkr    same, paper.broker: ibkr (Docker containers: oxs-live task + always-on ib-gateway service; the backtest runs on the Quant Developer's machine)
 *   Note: a C4 "container" (box inside a deployment node) is a Python package, not a Docker container;
 *   the Docker containers are the "ECS ..." deployment nodes, one container each.
 *   C3-<container>        one per container, components grouped by responsibility (what each part does,
 *                         in what order); which .py files make up each component is in C4
 *   C3-live-rebalance     one `oxs.live rebalance` run, as a sequence diagram
 *   C4-<container>        not in this workspace: render/code-diagrams.py draws one per C3 from the .py files
 *                         (public functions and classes per file, imports between files)
 *
 * Conventions:
 *   Boxes are named by what they do, never by file name. C3 boxes and arrows carry no file or function
 *   names either: those are in C4.
 *   Tag "Library" = shared code, never run on its own (dashed border).
 *   Tag "Aside" = unnumbered link between containers, left out of C1 / C2 and the busier C3 views.
 *   Every box and arrow is the decided design; what the code does not do yet is listed in docs/src_next_update/.
 *   Steps: C1, C2 and C3 share one numbering (①-㉗) and one text per step, numbered in execution order
 *   (①-⑥ by hand before going live; rebalance ⑦-⑬, ⑯-㉔ before the close on rebalance days, performance ㉕-㉗
 *   after the close every trading day; backtest ⑭-⑮ is a command of its own, run by hand by the Quant Developer
 *   at any time, no account needed; its report is read before going live; Daily Sim ⑭-⑮ runs the same backtest every trading day from the
 *   go-live day on and saves that day only: live and simulation never call each other); data platform
 *   steps Ⅰ-Ⅸ are numbered in their own execution order (docs/D4_architecture/common/steps.iuml). A C3 arrow reads
 *   "<C2 step text>｜<what happens inside the container>" and carries the same StepNN tag (same colour) as at C2.
 *   ⑭ and ⑮ belong to two requests: write "⑭[Backtest] ..." or "⑭[Daily Sim] ..."; the key table lists them in two
 *   blocks, the arrow shows ⑭.
 *   View titles: "<level> <name>｜{steps}｜<note>"; make diagrams fills {steps} with the steps the view draws.
 */
workspace "Oxford Street" "因子策略研究与实盘平台" {

    model {

        # ---------------------------------------------------------------- people
        qr = person "Quant Researcher" "1：策略研究\n2：策略移植"
        qd = person "Quant Developer" "1：架构设计\n2：平台部署\n3：平台运维\n4：策略上线 / 下线"
        owner = person "Account Owner" "资金账户持有人\n1：出入金\n2：管理用户名和权限"
        trader = person "Trader" "交易员\n1：盯盘\n2：手动调仓、撤单"

        # ------------------------------------------------------ external systems
        # QuantConnect: research and backtests of rule / factor strategies; IBKR TWS: trading only
        qc = softwareSystem "QuantConnect" "量化研究平台\n研究、回测策略（规则策略、因子策略）" "External"
        qcDp = softwareSystem "QuantConnect Data Provider API" "QuantConnect 的行情与基本面数据" "External"
        dp = softwareSystem "Oxford Street Data Provider API" "行情与基本面数据\n例：Nasdaq Data Link（Sharadar）、IBKR Market Data" "External"
        broker = softwareSystem "IBKR TWS" "盈透证券（IBKR）平台\n交易：经 TWS / IB Gateway 下单\npaper trading 和 live 账户" "External"

        # IBKR usernames: one IBKR account (money and positions), one username per purpose; shown in C1 and C2 only
        group "IBKR 账户的用户名（1 个账户，同一用户名同时只能登录一处）" {
            masterUser = element "master 用户名" "IBKR 用户名" "主用户：出入金、创建其他用户名并分配权限、账户设置" "Username"
            apiUser = element "API 用户名" "IBKR 用户名" "IB Gateway 专用，策略自动下单" "Username"
            tradingUser = element "交易用户名" "IBKR 用户名" "TWS 手动调仓、撤单" "Username"
            readUser = element "只读用户名" "IBKR 用户名" "TWS 盯盘，不能下单" "Username"
        }

        # ----------------------------------------------------------- the system
        oxs = softwareSystem "Oxford Street" "数据ETL · 回测 · 实盘交易" {

            group "/src/oxs" {
            strategy = container "策略包" "每个策略一个文件夹\n1：策略配置\n2：原始数据ETL配置\n3：策略数据读取配置\n4：每日权重计算" "Python package" {
                config = component "策略配置" "资产集、调仓频率、回看长度、样本划分、参数、风控上限" "YAML"
                dataPy = component "数据获取" "调用数据ETL 补齐缺失数据，再从公有 gold 读本策略品种池的价格表（按 data_as_of 过滤，不落盘）" "Python"
                weightsPy = component "权重计算" "用价格表和策略参数算每个交易日的目标权重" "Python"
            }

            etl = container "数据ETL" "Ⅰ 从数据商下载原始数据（bronze）\nⅡ 建证券主表\nⅢ 标准化\nⅣ 写公有 gold\n\noxs-live 调仓前增量\noxs-data-update 休市后全量对账" "Python package" {
                download = component "原始数据下载" "按数据商、表和过滤条件下载原始数据（bronze）并写下载记录；也负责读回已下载的文件。每个数据商一套，API 代码和 key 的变量名在数据商配置里" "Python, YAML"
                clean = component "数据清洗" "原始数据 → 公有 gold：Ⅱ 建证券主表（oxs-live 只补新出现、有变化的证券）；Ⅲ 标准化：加 instrument_id、字段改成标准名、日期换成收盘时间戳；Ⅳ 先加写锁，按主键合并，值变了加新版本（known_from），写 Parquet 和同名 .json" "Python, CSV"
                layout = component "文件布局" "bronze、gold 的目录和文件名规则，下载、清洗和策略取数都按它找文件" "Python"
            }

            simulation = container "仿真交易" "和实盘交易对标：只用历史数据，不需要账户，两边互不调用\n1：Backtest 回测（手动）\n写回测报告、每日回测收益\n2：Daily Sim 每日仿真（自动）\n只写当天的仿真盈亏、仿真持仓" "Python CLI" {
                backtestRun = component "Backtest 运行流程" "Quant Developer 手动运行，随时可跑：加载并校验策略包，读到最近一个已收盘交易日的公有 gold（不下载、不连 IBKR），算每日权重，交给仿真引擎；写回测报告和每日回测收益" "Python"
                dailySimRun = component "Daily Sim 运行流程" "每个交易日自动运行，从策略上线日起：和 Backtest 同样的步骤、同一个引擎；只保存当天的仿真盈亏、仿真持仓，已有就不改" "Python"
                engine = component "仿真引擎" "Backtest 和 Daily Sim 共用：用每日权重和历史价格算每日收益：t 日信号，t+1 按策略的订单类型成交（市价 = 开盘价，moc = 收盘价，限价 = 碰到限价才成交）；和实盘用同一个调仓日历" "Python"
                backtestReport = component "仿真报告" "目前只有 Backtest 用：回测收益分成 IS / Embargo / OOS，算年化收益、波动、Sharpe、最大回撤，画成 PDF；上线前由人看" "Python, matplotlib"
            }

            live = container "实盘交易" "命令行\n1：rebalance 实盘调仓（定时）\n2：performance 实盘表现评估（定时）" "Python CLI" {
                cli = component "命令行入口" "解析命令和参数，交给对应的运行流程" "Python"
                runner = component "运行流程" "每个命令的步骤：rebalance 按顺序调用 pre-trade 风控（先核对上一轮订单）、订单生成与提交；performance 调用上一轮订单核对、post-trade，另读已保存的仿真盈亏、仿真持仓；都不跑回测和仿真" "Python"
                loader = component "策略加载" "读取并校验策略配置，导入取数和算权重的代码" "Python"
                brokerPy = component "券商接口" "唯一连接券商的地方（账户、持仓、价格、下单），券商为 IBKR（经 IB Gateway，同时读写 IBKR 订单账本、成交账本、净值账本）" "Python, ib_async"
            }

            preTradeRisk = container "Pre-trade 风控" "下单前检查，不通过就不下单\n1：算单前：核对上一轮订单（撤单、写账本），再查数据、权重、账户\n2：算出订单后：整股订单" "Python library" "Library" {
                prevOrders = component "上一轮订单核对" "rebalance 算出每日权重之后、performance 开头都运行：GET 上一轮本策略订单的最新状态，撤掉仍未成交的（只撤 client_order_id 前缀是本策略的单），订单状态和成交追加写进 IBKR 订单账本、成交账本；核对结果（未成交单是否已撤）交给调仓权重检查，未成交比例只写进记录" "Python"
                weightCheck = component "调仓权重检查" "算订单之前：上一轮未成交单已撤；数据不为空且包含信号日；权重不超过 gross / net / 单票 / 做空上限；账户正常、资金不超过净值。任何一项不通过就整次停下" "Python"
                orderCheck = component "整股订单检查" "算出订单之后：订单数、单笔金额、换手率不超上限，不通过就不下单" "Python"
            }

            postTradeRisk = container "Post-trade 风控" "每个交易日收盘后（实盘表现评估请求）\n1：成交质量：成交价 vs 收盘价、滑点\n2：策略每日盈亏、收益归因（实盘减仿真）\n3：写表现评估报告" "Python library" "Library" {
                fills = component "成交核对" "每笔订单的成交股数、成交价 vs 收盘价、滑点；按持仓和成交算策略每日盈亏" "Python"
                liveReport = component "表现评估报告" "PDF：实盘收益、成交质量、收益归因" "Python, matplotlib"
                attribution = component "收益归因" "同一天的实盘收益减仿真收益，差额拆成：成交价差、手续费、未成交、整数手取整、换月、剩余项" "Python"
                drawdown = component "回撤降仓" "实盘回撤超过阈值后按比例降低仓位" "Python"
            }

            execution = container "订单生成与提交" "1：调仓权重 → 整股订单\n2：去重后提交给券商" "Python library" "Library" {
                rebalanceSessions = component "调仓日历" "按调仓频率（D / W / M）判断哪天调仓，实盘和回测共用" "Python"
                orderPlan = component "订单生成" "去掉不能交易或不能做空的标的，目标权重 → 整股订单（先卖后买，购买力不够就缩小买单），并算换手" "Python"
                orderSubmit = component "订单提交" "能否提交（enabled、开盘、下单截止前）；按 client_order_id 去重后逐笔提交；订单类型从 config 读，临时错误重试" "Python"
                costEstimate = component "成本估算" "下单前估算每笔订单的成本" "Python"
            }

            research = container "策略研究" "研究阶段用的函数，实盘不调用" "Python library" "Library" {
                factorOps = component "因子算子" "构造因子用的时间序列和截面算子：滞后、滚动最小 / 最大 / 均值、滚动相关、条件选择等，输入输出都是 日期 × 品种 的宽表" "Python, numba"
                sampleReturns = component "样本收益" "从收盘价算前向收益和按目标波动率调整后的收益，作为评价因子的标签" "Python"
                factorEval = component "因子评价" "Rank IC、分组收益、Fama-MacBeth、IC 衰减、换手、尾部风险" "Python"
                factorCombo = component "因子组合" "多个因子组合成一个信号" "Python"
            }

            }

            # Stores on S3, drawn outside the code; 策略数据 = strategy/{name}/ (records/, _meta/, config and code copies); market data is only in 共享数据
            group "AWS S3 · Oxford Street 云数据 · s3://oxs-s3-bucket-1213/" {
            records = container "策略数据" "1：records/ 运行记录\n调仓请求记录 JSON\n回测报告 PDF、每日回测收益\n仿真盈亏、仿真持仓\n表现评估报告 PDF\n策略每日盈亏、收益归因\nIBKR 订单、成交、净值账本\n持仓快照\n2：_meta/ 任务锁、运行审计\n3：策略配置和代码的副本" "Files" "Store"
            sharedData = container "共享数据" "1：providers/ 供应商数据\n原始数据 bronze、下载记录\n供应商目录、字段映射\n运行审计\n2：gold/ 公有 gold\n证券主表、代码有效期、日线\n清洗记录、写锁\n3：feature/ 共享特征\n特征值、特征记录" "Files" "Store"
            }
        }

        # ID padding, drawn in no view. C1 / C2 are frozen: their SVGs must not change. Structurizr numbers
        # elements and relationships in the order they are written, and the PlantUML export sorts arrows by
        # that number as text, which changes the Graphviz layout. C3 components were merged from 32 to 28;
        # these placeholders keep every C1 arrow's number, so the C1 layout stays the same. C2 was unfrozen on
        # 2026-12-05 to add the data platform steps (共享数据 took idPad7's slot); on 2026-12-08 all steps were
        # renumbered in execution order, which changed the C1 / C2 labels but not their arrows.
        # Adding or removing a C3 component (or a container after 共享数据): remove or add one placeholder
        # (C3 components + 共享数据 + placeholders = 32,
        # `make diagrams` stops with an error if they do not add up, see ID_SLOTS in the Makefile).
        # When C1 / C2 are unfrozen, delete them and accept one re-layout of C2-containers.
        idPad1 = element "ID 占位 1"
        idPad2 = element "ID 占位 2"

        # ------------------------------------------------- C1 relationships
        # Numbers = order of the steps, shared with the C2 container view. No file names at C1 / C2.
        # Arrows show data flow: GET points from the API to the reader, POST from the sender to the API.
        qr -> qc "② 研究和回测代码 >> 在 QuantConnect 研究、回测策略（规则策略、因子策略）" "" "Step02"
        qc -> oxs "③ 策略通用函数 >> 移植到 src/oxs/research/" "" "Step03"
        qcDp -> qc "① 行情与基本面数据 >> 在 QuantConnect 上研究、回测" "" "Step01"
        qc -> dp "④ 表现好的策略需要的数据清单 >> 确定并购买这些数据" "" "Step04"
        qc -> oxs "⑤ 表现好的策略 >> 移植到 strategy/" "" "Step05"
        qd -> oxs "⑥ 上线 / 下线指令 >> 策略实盘交易上线 / 下线" "" "Step06"
        # usernames: unlabelled lines (NoKey), role -> username -> IBKR TWS; master creates the other usernames
        owner -> masterUser "" "" "NoKey"
        masterUser -> apiUser "" "" "NoKey"
        masterUser -> readUser "" "" "NoKey"
        masterUser -> tradingUser "" "" "NoKey"
        qd -> apiUser "" "" "NoKey"
        trader -> tradingUser "" "" "NoKey"
        qr -> readUser "" "" "NoKey"
        masterUser -> broker "" "" "NoKey"
        apiUser -> broker "" "" "NoKey"
        tradingUser -> broker "" "" "NoKey"
        readUser -> broker "" "" "NoKey"
        dp -> oxs "⑩ GET 行情与基本面数据 >> 增量下载缺的原始数据 bronze，并通过 ETL 管道生成清洗数据 gold" "HTTPS / REST" "Step10"
        broker -> oxs "⑧ GET 时钟和交易日历 >> 判断今天是不是调仓日，不是就结束 / ⑯.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交 / ⑯.2 撤单请求 >> 上一轮仍未成交的本策略订单撤单（只撤 client_order_id 前缀是本策略的单，不动人工下的单） / ⑰ GET 账户、持仓、最新价、可借券 >> 撤单之后的账户快照，交给 Pre-trade 检查账户、交给订单生成算订单 / ㉕.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交 / ㉕.2 撤单请求 >> 上一轮仍未成交的本策略订单撤单（只撤 client_order_id 前缀是本策略的单，不动人工下的单） / ㉕.4 GET 账户净值和收盘价 >> 净值追加写进 IBKR 净值账本" "TWS API socket（ib_async）" "Step08"
        oxs -> broker "㉓ 整股订单 >> 提交订单（--submit；干跑跳过；order_submit.py 经 brokers/）" "TWS API socket（ib_async）" "Step23"

        # ------------------------------------------------- C2 relationships
        # Arrows show data flow, numbered in order.
        qc -> research "③ 策略通用函数 >> 移植到 src/oxs/research/" "" "Step03"
        qc -> strategy "⑤ 表现好的策略 >> 移植到 strategy/" "" "Step05"
        qd -> live "⑥ 上线 / 下线指令 >> 策略实盘交易上线 / 下线｜上线前先看 ⑮ 的回测报告" "" "Step06"
        strategy -> live "⑦ 策略配置、取数和算权重的代码 >> 加载并校验这个策略" "" "Step07"
        sharedData -> etl "⑨ 已有数据、下载记录 >> 看下载记录，识别出本次交易策略缺失的数据" "" "Step09"
        dp -> etl "⑩ GET 行情与基本面数据 >> 增量下载缺的原始数据 bronze，并通过 ETL 管道生成清洗数据 gold｜按 Ⅰ 只下本策略缺的数据，日内调仓也可以" "HTTPS / REST" "Step10"
        etl -> sharedData "⑪ 原始数据（bronze）、清洗数据（gold） >> 存进共享数据，供策略读取｜按 Ⅱ-Ⅳ 写进公有 gold，先加写锁，按主键合并、值变了加新版本" "" "Step11"
        sharedData -> strategy "⑫ 公有 gold（价格表） >> 策略包算每日权重的输入｜直接读公有 gold，按股票池和 data_as_of 过滤" "" "Step12"
        strategy -> live "⑬ 每日权重 >> 交给实盘交易，用来调仓" "" "Step13"
        broker -> live "⑧ GET 时钟和交易日历 >> 判断今天是不是调仓日，不是就结束 / ⑰ GET 账户、持仓、最新价、可借券 >> 撤单之后的账户快照，交给 Pre-trade 检查账户、交给订单生成算订单｜下单前的持仓和价格追加写进持仓快照 / ㉕.4 GET 账户净值和收盘价 >> 净值追加写进 IBKR 净值账本｜同时 GET 收盘后的持仓，和收盘价一起追加写进持仓快照" "TWS API socket（ib_async）" "Step08"
        # ⑰ the account snapshot live fetched, handed on to the pre-trade weight check
        live -> preTradeRisk "⑰ GET 账户、持仓、最新价、可借券 >> 撤单之后的账户快照，交给 Pre-trade 检查账户、交给订单生成算订单｜账户状态" "" "Step17"
        strategy -> simulation "⑭[Backtest] 全部历史价格（gold）、每日权重（策略包） >> 跑全部历史，算每日回测收益｜从 backtest_start 到最近一个已收盘交易日 / ⑭[Daily Sim] 更新到当天的历史价格（gold）、用当天代码算的每日权重（策略包） >> 和 Backtest 同一个引擎跑一遍，只取当天的结果｜从策略上线日起" "" "Step14"
        sharedData -> simulation "⑭[Backtest] 全部历史价格（gold）、每日权重（策略包） >> 跑全部历史，算每日回测收益｜从 backtest_start 到最近一个已收盘交易日 / ⑭[Daily Sim] 更新到当天的历史价格（gold）、用当天代码算的每日权重（策略包） >> 和 Backtest 同一个引擎跑一遍，只取当天的结果｜从策略上线日起" "" "Step14"
        simulation -> records "⑮[Backtest] 回测报告 PDF、每日回测收益 >> 存进运行记录｜写在本机的 records/，不上传 S3；上线前必须看过回测报告 / ⑮[Daily Sim] 当天的仿真盈亏、仿真持仓 >> 追加进运行记录，给 ㉖.3 做收益归因｜已有就不改；列和策略每日盈亏、持仓快照相同" "" "Step15"
        live -> preTradeRisk "⑱ 数据、信号日调仓权重、账户、上一轮核对结果（未成交订单已撤） >> 检查，任何一项不通过就整次停下" "" "Step18"
        preTradeRisk -> execution "⑲ 通过检查的调仓权重 >> 算整股订单" "" "Step19"
        execution -> preTradeRisk "⑳ 整股订单 >> 检查订单数、单笔金额、换手不超上限" "" "Step20"
        preTradeRisk -> execution "㉑ 通过检查的整股订单 >> 判断能否提交（enabled、开盘、下单截止前）" "" "Step21"
        execution -> broker "㉓ 整股订单 >> 提交订单（--submit；干跑跳过；order_submit.py 经 brokers/）" "TWS API socket（ib_async）" "Step23"
        live -> records "㉔ 调仓请求记录 JSON >> 存进运行记录，performance 从中找策略上线第一天" "" "Step24"
        # ㉔ as 订单生成与提交 -> 运行记录 is only shown in C2-deployment-ibkr (in code runner.py writes the JSON);
        # deployment views cannot draw instance -> instance arrows, so it is defined here and excluded from the other views
        execution -> records "㉔ 调仓请求记录 JSON >> 存进运行记录，performance 从中找策略上线第一天" "" "Step24"
        broker -> preTradeRisk "⑯.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交 / ⑯.2 撤单请求 >> 上一轮仍未成交的本策略订单撤单（只撤 client_order_id 前缀是本策略的单，不动人工下的单） / ⑯.3 上一轮订单的最新状态、成交 >> 追加写进 IBKR 订单账本、成交账本 / ㉕.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交 / ㉕.2 撤单请求 >> 上一轮仍未成交的本策略订单撤单（只撤 client_order_id 前缀是本策略的单，不动人工下的单） / ㉕.3 上一轮订单的最新状态、成交 >> 追加写进 IBKR 订单账本、成交账本" "TWS API socket（ib_async）" "Step16"
        # ㉖.4 is shown in C2-containers and C2-deployment-ibkr (ledger history reaches post-trade through the live runner);
        # deployment views cannot draw instance -> instance arrows, so it is defined here
        live -> postTradeRisk "㉖.4 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 >> Post-trade 风控核对成交质量，按持仓和成交算策略每日盈亏，再做收益归因（实盘减仿真）" "" "Step26"
        postTradeRisk -> records "㉖.2 IBKR 订单账本、成交账本 >> 得到上线以来的订单成交和手续费｜算出的策略每日盈亏存进运行记录，每次重算覆盖 / ㉖.4 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 >> Post-trade 风控核对成交质量，按持仓和成交算策略每日盈亏，再做收益归因（实盘减仿真）｜收益归因存进运行记录，每次重算覆盖 / ㉗ 表现评估报告 PDF >> 存进运行记录" "" "Step27"
        records -> execution "㉒ IBKR 订单账本 + IBKR 当前订单 >> 下单前去重：已在其中的 client_order_id 跳过不发" "" "Step22"
        records -> live "㉖.1 调仓请求记录 JSON >> 找策略上线第一天（最早一次真正下单的 exec_session，成交核对从这天开始；每日仿真和收益归因也从这天开始） / ㉖.2 IBKR 订单账本、成交账本 >> 得到上线以来的订单成交和手续费 / ㉖.3 仿真盈亏、仿真持仓 >> 和同一天的实盘对比，做收益归因（当天的仿真一般下一个交易日才有）；performance 自己不跑回测和仿真 / ㉖.4 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 >> Post-trade 风控核对成交质量，按持仓和成交算策略每日盈亏，再做收益归因（实盘减仿真）｜从运行记录读持仓快照" "" "Step26"
        simulation -> preTradeRisk "权重调整规则 >> 回测和 Pre-trade 用同一套" "" "Aside"
        research -> simulation "评价指标 >> 回测复用研究的评价指标" "" "Aside"

        # ------------------------------------------------- C3 relationships
        # Same data flow, step numbers, step text and colours (Step tags) as C1 / C2, one level down:
        # "<C2 step text>｜<what happens inside>". Unnumbered arrows are flows inside a container (A, B, ... in the key).

        # strategy package: ⑦ load, ⑨-⑫ data, ⑬ weights
        config -> loader "⑦ 策略配置、取数和算权重的代码 >> 加载并校验这个策略｜读取并校验策略配置" "" "Step07"
        dataPy -> loader "⑦ 策略配置、取数和算权重的代码 >> 加载并校验这个策略｜导入取数代码" "" "Step07"
        weightsPy -> loader "⑦ 策略配置、取数和算权重的代码 >> 加载并校验这个策略｜导入算权重代码" "" "Step07"
        config -> dataPy "资产集、数据字段 >> 决定取哪些数据"
        config -> weightsPy "策略参数 >> 算每日权重"
        # the strategy package asks the ETL for its data; drawn in the C3 views only
        dataPy -> download "本策略要用的数据（资产集、数据字段） >> 调用数据ETL 取数"
        sharedData -> download "⑨ 已有数据、下载记录 >> 看下载记录，识别出本次交易策略缺失的数据｜读回下载记录" "" "Step09"
        layout -> dataPy "公有 gold 的文件位置 >> 找到要读的文件"
        download -> sharedData "⑪ 原始数据（bronze）、清洗数据（gold） >> 存进共享数据，供策略读取｜原始数据写进 providers/{provider}/bronze/，附下载记录" "" "Step11"
        sharedData -> dataPy "⑫ 公有 gold（价格表） >> 策略包算每日权重的输入｜直接读公有 gold，按品种池和 data_as_of 过滤，不落盘" "" "Step12"
        dataPy -> weightsPy "价格表 >> 算每日权重"
        weightsPy -> runner "⑬ 每日权重 >> 交给实盘交易，用来调仓" "" "Step13"

        # etl: ⑩ download, then clean (data flow: bronze -> clean -> gold)
        dp -> download "⑩ GET 行情与基本面数据 >> 增量下载缺的原始数据 bronze，并通过 ETL 管道生成清洗数据 gold｜按表和过滤条件下载" "HTTPS / REST" "Step10"
        download -> clean "Ⅲ 原始数据（bronze） >> 标准化：按字段映射改列名、时间换 UTC、代码换 instrument_id（silver，不落盘）｜读回原始数据（bronze）" "" "StepR3"
        clean -> sharedData "⑪ 原始数据（bronze）、清洗数据（gold） >> 存进共享数据，供策略读取｜先加写锁，按主键合并写进公有 gold，值变了加新版本" "" "Step11"
        layout -> clean "清洗数据的存放位置 >> 决定写到哪里"

        # live: ⑥ command, ⑦ load, ⑧ / ⑯ / ⑰ / ㉕ broker data, ⑱ checks, ㉔ / ㉖.1 run records, ⑯.3 / ㉕ / ㉖.2 IBKR ledgers
        # (the two ledgers in records/ are read and written by the broker adapter)
        qd -> cli "⑥ 上线 / 下线指令 >> 策略实盘交易上线 / 下线｜启用 / 停用定时任务：rebalance 由 EventBridge 按调仓频率定时触发，performance 每个交易日收盘后运行" "" "Step06"
        cli -> runner "⑥ 上线 / 下线指令 >> 策略实盘交易上线 / 下线｜命令交给对应的运行流程" "" "Step06"
        runner -> loader "⑦ 策略配置、取数和算权重的代码 >> 加载并校验这个策略｜加载这个策略" "" "Step07"
        broker -> brokerPy "⑧ GET 时钟和交易日历 >> 判断今天是不是调仓日，不是就结束｜经 IB Gateway / ⑯.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交 / ⑯.2 撤单请求 >> 上一轮仍未成交的本策略订单撤单（只撤 client_order_id 前缀是本策略的单，不动人工下的单） / ⑰ GET 账户、持仓、最新价、可借券 >> 撤单之后的账户快照，交给 Pre-trade 检查账户、交给订单生成算订单 / ㉕.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交 / ㉕.2 撤单请求 >> 上一轮仍未成交的本策略订单撤单（只撤 client_order_id 前缀是本策略的单，不动人工下的单） / ㉕.4 GET 账户净值和收盘价 >> 净值追加写进 IBKR 净值账本" "TWS API socket（ib_async）" "Step08"
        brokerPy -> runner "⑧ GET 时钟和交易日历 >> 判断今天是不是调仓日，不是就结束｜时钟和交易日历 → 信号日和执行日" "" "Step08"
        brokerPy -> records "⑯.3 上一轮订单的最新状态、成交 >> 追加写进 IBKR 订单账本、成交账本 / ㉕.3 上一轮订单的最新状态、成交 >> 追加写进 IBKR 订单账本、成交账本 / ㉕.4 GET 账户净值和收盘价 >> 净值追加写进 IBKR 净值账本" "" "Step16"
        records -> brokerPy "㉖.2 IBKR 订单账本、成交账本 >> 得到上线以来的订单成交和手续费" "" "Step26"
        rebalanceSessions -> runner "调仓日历 >> 今天不是调仓日就结束"
        runner -> weightCheck "⑱ 数据、信号日调仓权重、账户、上一轮核对结果（未成交订单已撤） >> 检查，任何一项不通过就整次停下｜数据、信号日调仓权重" "" "Step18,HeadLabel"
        runner -> records "㉔ 调仓请求记录 JSON >> 存进运行记录，performance 从中找策略上线第一天｜每次实盘调仓请求一个文件" "" "Step24"
        records -> runner "㉖.1 调仓请求记录 JSON >> 找策略上线第一天（最早一次真正下单的 exec_session，成交核对从这天开始；每日仿真和收益归因也从这天开始） / ㉖.3 仿真盈亏、仿真持仓 >> 和同一天的实盘对比，做收益归因（当天的仿真一般下一个交易日才有）；performance 自己不跑回测和仿真｜仿真盈亏、仿真持仓" "" "Step26,HeadLabel"
        brokerPy -> broker "㉓ 整股订单 >> 提交订单（--submit；干跑跳过；order_submit.py 经 brokers/）｜先写进 IBKR 订单账本再发" "TWS API socket（ib_async）" "Step23"

        # simulation: Backtest started by hand, Daily Sim every trading day; ⑭ gold and weights in, ⑮ report and daily returns out
        qd -> backtestRun "手动触发 >> 手动运行回测命令，随时可跑"
        weightsPy -> backtestRun "⑭[Backtest] 全部历史价格（gold）、每日权重（策略包） >> 跑全部历史，算每日回测收益｜加载策略包，用策略包的取数代码只读公有 gold，算每日权重" "" "Step14"
        weightsPy -> dailySimRun "⑭[Daily Sim] 更新到当天的历史价格（gold）、用当天代码算的每日权重（策略包） >> 和 Backtest 同一个引擎跑一遍，只取当天的结果｜加载策略包，用策略包的取数代码只读公有 gold，算每日权重" "" "Step14"
        sharedData -> backtestRun "⑭[Backtest] 全部历史价格（gold）、每日权重（策略包） >> 跑全部历史，算每日回测收益｜从 backtest_start 到最近一个已收盘交易日" "" "Step14"
        sharedData -> dailySimRun "⑭[Daily Sim] 更新到当天的历史价格（gold）、用当天代码算的每日权重（策略包） >> 和 Backtest 同一个引擎跑一遍，只取当天的结果｜从策略上线日起" "" "Step14"
        backtestRun -> engine "历史价格、每日权重 >> 算每日回测收益"
        dailySimRun -> engine "历史价格、每日权重 >> 算每日仿真收益，只取当天"
        backtestRun -> records "⑮[Backtest] 回测报告 PDF、每日回测收益 >> 存进运行记录｜每日回测收益，每次覆盖" "" "Step15"
        dailySimRun -> records "⑮[Daily Sim] 当天的仿真盈亏、仿真持仓 >> 追加进运行记录，给 ㉖.3 做收益归因｜已有就不改；列和策略每日盈亏、持仓快照相同" "" "Step15"
        engine -> backtestReport "回测收益 >> 分段算指标、画图"
        backtestReport -> records "⑮[Backtest] 回测报告 PDF、每日回测收益 >> 存进运行记录｜回测报告 PDF：回测曲线、回撤、IS / OOS 指标" "" "Step15"
        rebalanceSessions -> engine "调仓日历 >> 按同一个调仓日历决定哪天换仓"
        engine -> drawdown "每日净值 >> 逐日降仓" "" "Aside"

        # pre-trade: ⑱ data / weights / account, ⑲ approved weights, ⑳ orders back for the order check, ㉑ approved orders
        brokerPy -> weightCheck "⑰ GET 账户、持仓、最新价、可借券 >> 撤单之后的账户快照，交给 Pre-trade 检查账户、交给订单生成算订单｜账户状态" "" "Step17"
        weightCheck -> orderPlan "⑲ 通过检查的调仓权重 >> 算整股订单" "" "Step19"
        orderPlan -> orderCheck "⑳ 整股订单 >> 检查订单数、单笔金额、换手不超上限" "" "Step20"
        orderCheck -> orderSubmit "㉑ 通过检查的整股订单 >> 判断能否提交（enabled、开盘、下单截止前）" "" "Step21"

        # execution: ⑰ broker data, ㉒ already-sent ids in, ㉓ orders out
        brokerPy -> orderPlan "⑰ GET 账户、持仓、最新价、可借券 >> 撤单之后的账户快照，交给 Pre-trade 检查账户、交给订单生成算订单｜可交易、可做空、持仓、最新价、购买力" "" "Step17"
        records -> orderSubmit "㉒ IBKR 订单账本 + IBKR 当前订单 >> 下单前去重：已在其中的 client_order_id 跳过不发" "" "Step22"
        orderSubmit -> brokerPy "㉓ 整股订单 >> 提交订单（--submit；干跑跳过；order_submit.py 经 brokers/）｜逐笔提交" "" "Step23"
        orderPlan -> costEstimate "整股订单 >> 下单前估算成本" "" "Aside"

        # post-trade (performance, every trading day after the close): ㉖.4 in from the live runner, ㉗ live report out
        runner -> fills "㉖.4 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 >> Post-trade 风控核对成交质量，按持仓和成交算策略每日盈亏，再做收益归因（实盘减仿真）｜订单、手续费和收盘价 → 成交核对" "" "Step26"
        runner -> liveReport "㉖.4 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 >> Post-trade 风控核对成交质量，按持仓和成交算策略每日盈亏，再做收益归因（实盘减仿真）｜策略每日盈亏 → 表现评估报告" "" "Step26"
        runner -> attribution "㉖.4 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 >> Post-trade 风控核对成交质量，按持仓和成交算策略每日盈亏，再做收益归因（实盘减仿真）｜订单、成交、持仓快照、仿真盈亏、仿真持仓 → 收益归因" "" "Step26"
        fills -> attribution "策略每日盈亏 >> 实盘收益，减去同一天的仿真收益"
        attribution -> liveReport "收益归因 >> 写进表现评估报告"
        fills -> records "㉖.2 IBKR 订单账本、成交账本 >> 得到上线以来的订单成交和手续费｜算出的策略每日盈亏存进运行记录，每次重算覆盖" "" "Step26"
        attribution -> records "㉖.4 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 >> Post-trade 风控核对成交质量，按持仓和成交算策略每日盈亏，再做收益归因（实盘减仿真）｜收益归因存进运行记录，每次重算覆盖" "" "Step26"
        fills -> liveReport "每笔成交和滑点 >> 写进表现评估报告"
        liveReport -> records "㉗ 表现评估报告 PDF >> 存进运行记录" "" "Step27"

        # research: ③ port from QuantConnect; operators build factors, sample returns are the labels, eval scores them
        qc -> factorOps "③ 策略通用函数 >> 移植到 src/oxs/research/｜构造因子的算子" "" "Step03"
        qc -> sampleReturns "③ 策略通用函数 >> 移植到 src/oxs/research/｜前向收益" "" "Step03"
        qc -> factorEval "③ 策略通用函数 >> 移植到 src/oxs/research/｜因子评价指标" "" "Step03"
        factorOps -> factorEval "因子值 >> 评价因子"
        sampleReturns -> factorEval "前向收益（标签） >> 评价因子"
        qr -> factorCombo "多个因子 >> combination_factor 组合成一个信号" "Python" "Aside"


        # ------------------------------------------------- data platform steps Ⅰ-Ⅳ、Ⅵ-Ⅸ (added 2026-12-05)
        # Written after every other relationship so the existing ones keep their numbers (C1 stays byte-identical).
        # Ⅰ-Ⅳ、Ⅵ-Ⅸ are the data platform's own numbering (docs/D4_architecture/common/steps.iuml), next to ①-㉗.
        # DataPlatform = Ⅰ-Ⅳ in data_update: run by oxs-live before ⑫ (incremental, ⑨-⑪) and by the nightly oxs-data-update task (full reconcile);
        # the deployment view draws ⑨-⑪ on oxs-live and Ⅰ-Ⅳ on the oxs-data-update task instead.
        dp -> etl "Ⅰ 原始数据（bronze）、下载记录 >> 采集：按表增量下载，原样保存｜oxs-live 调仓前增量；oxs-data-update 每日休市后全量对账" "HTTPS / REST" "StepR1,DataPlatform"
        etl -> sharedData "Ⅰ 原始数据（bronze）、下载记录 >> 采集：按表增量下载，原样保存｜写进 providers/{provider}/bronze/ / Ⅱ 证券代码表（ticker 列表） >> 建证券主表 / Ⅳ 公有 gold >> 按主键合并，值变了加新版本" "" "StepR4,DataPlatform"
        sharedData -> qr "Ⅸ gold、bronze >> 取到本机研究、排查" "" "StepR9"
        sharedData -> qd "Ⅸ gold、bronze >> 取到本机研究、排查" "" "StepR9"
        # C3: etl
        dp -> download "Ⅰ 原始数据（bronze）、下载记录 >> 采集：按表增量下载，原样保存｜按表的 date_filter 增量，证券代码表全量" "HTTPS / REST" "StepR1,DataPlatform"
        download -> sharedData "Ⅰ 原始数据（bronze）、下载记录 >> 采集：按表增量下载，原样保存｜写进 providers/{provider}/bronze/，附下载记录" "" "StepR1,DataPlatform"
        clean -> sharedData "Ⅱ 证券代码表（ticker 列表） >> 建证券主表｜证券代码表 → gold/instrument、gold/instrument_identifier / Ⅳ 公有 gold >> 按主键合并，值变了加新版本｜只重写有变化的年分区" "" "StepR4,DataPlatform"
        # C3: strategy package
        config -> dataPy "Ⅶ 品种池有效期 >> 按日期选出当时的品种池｜universe 每个成员带 valid_from / valid_to，按日期换成 instrument_id" "" "StepR7"

        # ------------------------------------------------- previous-round order check ⑯ / ㉕ (added 2026-12-08)
        # Rebalance runs it after the weights, performance at its start; same component, same ledger
        brokerPy -> prevOrders "⑯.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交 / ㉕.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交" "" "Step16"
        prevOrders -> brokerPy "⑯.2 撤单请求 >> 上一轮仍未成交的本策略订单撤单（只撤 client_order_id 前缀是本策略的单，不动人工下的单） / ⑯.3 上一轮订单的最新状态、成交 >> 追加写进 IBKR 订单账本、成交账本 / ㉕.2 撤单请求 >> 上一轮仍未成交的本策略订单撤单（只撤 client_order_id 前缀是本策略的单，不动人工下的单） / ㉕.3 上一轮订单的最新状态、成交 >> 追加写进 IBKR 订单账本、成交账本" "" "Step16"
        prevOrders -> weightCheck "⑱ 数据、信号日调仓权重、账户、上一轮核对结果（未成交订单已撤） >> 检查，任何一项不通过就整次停下｜上一轮核对结果" "" "Step18"

        # --------------------------------------------- deployment (AWS, paper.broker: ibkr)
        # IBKR = TWS API socket to a logged-in IB Gateway: the Gateway is a second, always-on service,
        # and the order / equity ledgers in records/ must round-trip through S3 on every run.
        deploymentEnvironment "AWS-IBKR" {
            # Two groups so the nightly 数据ETL copy does not inherit the rebalance arrows (⑨-⑪) of the oxs-live one
            ibkrLiveGroup = deploymentGroup "live"
            ibkrDataGroup = deploymentGroup "data-update"
            # The backtest task has its own copy of the 策略包; the stores belong to both groups
            ibkrBacktestGroup = deploymentGroup "backtest"
            ibkrSimulationGroup = deploymentGroup "daily-sim"

            deploymentNode "Amazon Web Services" "" "AWS" {
                ibkrScheduler = infrastructureNode "EventBridge Scheduler" "（1）策略上线\nQuant Developer 启用 EventBridge，\n每个策略的规则：\nrebalance 每个调仓时间点一条；\nperformance 一条，每个交易日收盘后\n（回测没有规则，在本机手动运行）\n----\n（2）策略下线\n1：Quant Developer 停用 EventBridge\n2：Quant Developer 停掉 ECS live task\n3：Trader 在 TWS 撤单、平仓" "Amazon EventBridge"
                ibkrSecrets = infrastructureNode "Secrets Manager" "1：IBKR API 用户名、密码\n2：IBKR 账户 ID、Gateway 地址\n3：数据供应商的连接设置\n（IBKR 没有 API key）" "AWS Secrets Manager"

                ibkrLiveTask = deploymentNode "ECS task: oxs-live" "Docker 容器 1/2，临时任务：1 个 task definition、1 个容器、无 sidecar，镜像 oxs；EventBridge 的每个请求启动一次（同一 task definition，每次独立运行、互不重叠）。开始时建 _meta/lock，从 S3 取回 strategy/{name}/records/（含 IBKR 账本；config 用镜像里的），行情数据直接读写公有 gold；结束时（失败也一样）全部上传、删除 _meta/lock，然后磁盘清空。下面 6 个方框是同一个 Python 进程里的包，不是 7 个容器" "Fargate, 1 container, image: oxs" {
                    instances 1
                    ibkrLive = containerInstance live ibkrLiveGroup
                    containerInstance strategy ibkrLiveGroup
                    containerInstance etl ibkrLiveGroup
                    containerInstance preTradeRisk ibkrLiveGroup
                    containerInstance postTradeRisk ibkrLiveGroup
                    ibkrExecution = containerInstance execution ibkrLiveGroup
                }

                deploymentNode "ECS service: ib-gateway" "Docker 容器 2/2，常驻服务：1 个 task definition、1 个容器，desired count = 1（同一 IBKR 账号同时只能有一个会话），一直保持登录；每天自动重启，时间设在收盘后、远离实盘调仓请求" "Fargate, 1 container, IB Gateway" {
                    instances 1
                    gateway = infrastructureNode "IB Gateway" "1：IB Gateway：IBKR 的无界面登录程序\n2：IBC：自动填用户名、密码\n3：Xvfb：虚拟显示\n只接受 VPC 内网的 API 连接" "IB Gateway, IBC"
                }

                ibkrS3 = deploymentNode "Amazon S3" "策略数据和共享数据的长期副本；ibkr-orders.json（订单去重）、ibkr-equity.csv（每日净值）和 ibkr-positions.csv（持仓快照）只存在这里，丢了就会重复下单 / 缺净值 / 缺持仓" "s3://oxs-s3-bucket-1213/" {
                    containerInstance records ibkrLiveGroup,ibkrSimulationGroup
                    ibkrShared = containerInstance sharedData ibkrLiveGroup,ibkrBacktestGroup,ibkrSimulationGroup
                }

                # The daily Daily Sim: what is decided is when it runs and what it writes; trigger and task definition are open (registry.md R8)
                ibkrSimulationTask = deploymentNode "daily_sim_{strategy}" "每日仿真：从策略上线日起（paper 和真实账户都跑），用当天的代码和公有 gold 跑一遍回测，只追加当天的行到 sim-pnl.csv、sim-positions.csv，已有就不改；不连 IBKR，和 oxs-live 互不调用。代码放在 src/oxs/simulation（还没写）；触发方式、ECS 任务定义：未定义" "ECS 任务：未定义｜每个交易日自动运行" {
                    instances 1
                    containerInstance strategy ibkrSimulationGroup
                    containerInstance simulation ibkrSimulationGroup
                }

                # The nightly full reconcile (Ⅰ → Ⅱ → Ⅲ → Ⅳ), one task per data provider: same image and 数据ETL code as oxs-live, another command;
                # oxs-live runs the same steps incrementally before ⑫ (⑨-⑪)
                ibkrDataTask = deploymentNode "ECS task: oxs-data-update" "镜像 oxs（和 oxs-live 同一个），启动命令 data_update_{provider}；每个数据供应商一条 EventBridge 规则，每日休市后启动一次，全量对账：补上供应商的修订和补发，全量重建证券主表；oxs-live 调仓前只做增量；两边写公有 gold 共用一个写锁；失败整体重跑（每一步幂等）。task definition、CPU / 内存、具体时间：未定义" "Fargate, 1 container, image: oxs｜每日休市执行" {
                    dataUpdate = containerInstance etl ibkrDataGroup
                }
            }
            deploymentNode "Interactive Brokers" "" "外部服务" {
                ibkrServers = infrastructureNode "IBKR 交易服务器" "账户、持仓、行情、订单\n真钱账户每周要在 IBKR Mobile 批准一次登录（2FA）\nGateway 用 API 用户名登录；交易、只读用户名在 TWS 同时登录，不会挤掉 Gateway" "IBKR"
            }
            # The backtest runs on the Quant Developer's machine, outside AWS: no ECS task, no IBKR connection, no secrets
            ibkrBacktestLocal = deploymentNode "Quant Developer 本机" "在仓库里运行 python -m oxs.simulation backtest {name}，随时可跑；只读 S3 上的公有 gold（环境变量 OXS_S3_BUCKET），不连 IBKR、不下载行情。回测报告 PDF、每日回测收益（⑮）写在本机的 strategy/{name}/records/，不上传 S3" "本机 Python（uv）｜手动运行" {
                containerInstance strategy ibkrBacktestGroup
                containerInstance simulation ibkrBacktestGroup
            }
            # The person who runs the backtest: deployment views cannot draw people, so a box without a node box
            ibkrQdNode = deploymentNode "Quant Developer" "" "人" "Unwrapped" {
                ibkrQd = infrastructureNode "Quant Developer" "手动运行回测" "Person"
            }
            # Drawn without its node box: the data provider API is one box on its own (compact-labels.py, "Unwrapped")
            ibkrDpNode = deploymentNode "Oxford Street Data Provider API" "" "外部服务" "Unwrapped" {
                ibkrDp = softwareSystemInstance dp ibkrLiveGroup
            }

            # Data platform steps on the deployment: Ⅰ-Ⅳ in the data update task, Ⅵ / Ⅷ around every oxs-live run
            # Ⅰ-Ⅳ run between the node boxes: instances in different deployment groups cannot be linked directly
            ibkrScheduler -> ibkrDataTask "启动请求 >> 每个数据供应商一条规则，每日休市后启动全量对账" "" "Infra"
            ibkrSecrets -> ibkrDataTask "数据供应商的连接设置 >> 按 provider.yaml 的 connection_env 作为同名环境变量注入数据更新任务｜IBKR 没有 API key，只有账户 ID、Gateway 地址" "" "Infra"
            ibkrDpNode -> ibkrDataTask "Ⅰ 原始数据（bronze）、下载记录 >> 采集：按表增量下载，原样保存｜每个供应商，每日休市后全量对账" "HTTPS / REST" "StepR1"
            # IBKR data comes through the Gateway, not over HTTPS: Ⅰ here, ⑩ on the ibkrLive -> gateway line
            ibkrDataTask -> gateway "Ⅰ 原始数据（bronze）、下载记录 >> 采集：按表增量下载，原样保存｜IBKR 的数据经 IB Gateway 获取（TWS API socket，不走 HTTPS）" "TWS API socket（VPC 内网，ib_async）" "StepR1,Undirected"
            ibkrDataTask -> ibkrS3 "Ⅰ 原始数据（bronze）、下载记录 >> 采集：按表增量下载，原样保存｜写进 providers/{provider}/bronze/ / Ⅱ 证券代码表（ticker 列表） >> 建证券主表 / Ⅳ 公有 gold >> 按主键合并，值变了加新版本 / Ⅷ 本策略的文件、运行审计 >> 任务结束时保存｜写 providers/{provider}/_meta/audit/" "" "StepR4"
            ibkrS3 -> ibkrLiveTask "Ⅵ 本策略上次保存的文件 >> 任务开始时取回｜建 _meta/lock，取回 strategy/{name}/records/（含账本）；config 用镜像里的" "" "StepR6"
            ibkrLiveTask -> ibkrS3 "Ⅷ 本策略的文件、运行审计 >> 任务结束时保存｜保存 strategy/{name}/（成功和失败都保存），写 strategy/{name}/_meta/audit/，删除 _meta/lock" "" "StepR8"

            ibkrDataTask -> ibkrSimulationTask "data_update 成功 >> 每日仿真请求 Daily Sim（⑭-⑮）；怎么触发：未定义" "" "Infra"
            ibkrS3 -> ibkrSimulationTask "Ⅵ 本策略上次保存的文件 >> 任务开始时取回" "" "StepR6"
            ibkrSimulationTask -> ibkrS3 "Ⅷ 本策略的文件、运行审计 >> 任务结束时保存" "" "StepR8"

            ibkrScheduler -> ibkrLive "实盘调仓请求 rebalance（⑦-⑬、⑯-㉔） >> EventBridge 按调仓频率定时触发" "" "RunRebalance"
            ibkrScheduler -> ibkrLive "实盘表现评估请求 performance（㉕-㉗） >> 每个交易日收盘后启动" "" "RunPerformance"
            ibkrQd -> ibkrBacktestLocal "历史数据回测请求 backtest（⑭-⑮） >> Quant Developer 在本机手动运行" "" "Infra"
            ibkrSecrets -> ibkrLive "环境变量 IBKR_*_ACCOUNT_ID / _HOST / _PORT >> 注入 oxs-live 任务，下单和 ⑩ 增量下载共用｜变量名前缀见 provider.yaml 的 connection_env；IBKR 没有 API key" "" "Infra"
            ibkrSecrets -> gateway "IBKR 用户名、密码 >> 注入 ib-gateway，IBC 自动登录" "" "Infra"
            # one undirected line: ⑧ / ⑩ / ⑯ / ⑰ / ㉕ flow Gateway -> oxs through brokers/ in the live runner
            ibkrExecution -> gateway "㉓ 整股订单 >> 提交订单（--submit；干跑跳过；order_submit.py 经 brokers/）" "TWS API socket（VPC 内网，ib_async）" "Step23"
            ibkrLive -> gateway "⑧ GET 时钟和交易日历 >> 判断今天是不是调仓日，不是就结束 / ⑩ GET 行情与基本面数据 >> 增量下载缺的原始数据 bronze，并通过 ETL 管道生成清洗数据 gold｜IBKR 的数据经 IB Gateway 获取（TWS API socket，不走 HTTPS） / ⑯.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交 / ⑯.2 撤单请求 >> 上一轮仍未成交的本策略订单撤单（只撤 client_order_id 前缀是本策略的单，不动人工下的单） / ⑰ GET 账户、持仓、最新价、可借券 >> 撤单之后的账户快照，交给 Pre-trade 检查账户、交给订单生成算订单｜下单前的持仓和价格追加写进持仓快照 / ㉕.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交 / ㉕.2 撤单请求 >> 上一轮仍未成交的本策略订单撤单（只撤 client_order_id 前缀是本策略的单，不动人工下的单） / ㉕.4 GET 账户净值和收盘价 >> 净值追加写进 IBKR 净值账本｜同时 GET 收盘后的持仓，和收盘价一起追加写进持仓快照" "TWS API socket（VPC 内网，ib_async）" "Step08,Undirected"
            gateway -> ibkrServers "登录信息、请求、订单 >> 登录 IBKR，转发请求和订单，取回账户、行情、成交" "IBKR 专有协议，出站 TLS" "Infra,Undirected"
        }
    }

    views {

        systemContext oxs "C1-context" "C1 系统上下文｜{steps}｜⑦、⑨、⑪-⑮、⑱-㉒、㉔、㉖-㉗ 在系统内部，见 C2-containers" {
            include *
            include qcDp
            include owner trader masterUser apiUser tradingUser readUser
            exclude "relationship.tag==Aside"
            # Ⅸ (共享数据 -> Quant Researcher / Developer) would add an implied arrow; C1 does not draw it
            exclude "oxs -> qr"
            exclude "oxs -> qd"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/C4_Architecture/render/layout-elk.puml"
            }
        }

        container oxs "C2-containers" "C2 容器｜{steps}｜箭头起点 = 数据源，终点 = 代码位置（写进存储、提交给外部系统时代码在起点），编号 = 先后顺序；每个容器的内部见 C3-*" {
            include *
            exclude "preTradeRisk -> live"
            exclude "execution -> records"
            exclude "relationship.tag==Aside"
            # implied by component-level calls; C2 shows the numbered data flow instead
            exclude "live -> execution"
            exclude "execution -> live"
            exclude "simulation -> execution"
            exclude "execution -> simulation"
            exclude "postTradeRisk -> simulation"
            exclude "simulation -> postTradeRisk"
            exclude "live -> broker"
            exclude "strategy -> sharedData"
            exclude "etl -> strategy"
            exclude "strategy -> etl"
            # who starts the backtest / the Daily Sim is in the key heading of ⑭-⑮
            exclude "qd -> simulation"
            include qcDp
            autoLayout tb
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/C4_Architecture/render/layout-elk.puml"
            }
        }

        component live "C3-live" "C3 组件：实盘交易 /src/oxs/live｜{steps}｜rebalance（⑥-⑬、⑯-㉔）EventBridge 按调仓频率定时触发，performance（㉕-㉗）收盘后；⑨-⑫ 见 C3-strategy、C3-etl；⑯ 上一轮订单核对见 C3-risk-pre-trade" {
            include *
            exclude "execution -> records"
            exclude "relationship.tag==Aside"
            # C3 shows ㉓ / ⑯ / ㉕ through 券商接口, so drop the C2 shortcuts; and code-only dependencies
            exclude "execution -> broker"
            exclude "broker -> preTradeRisk"
            exclude "simulation -> execution"
            exclude "execution -> simulation"
            exclude "postTradeRisk -> simulation"
            exclude "simulation -> postTradeRisk"
            autoLayout tb
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/C4_Architecture/render/layout-elk.puml"
            }
        }

        component preTradeRisk "C3-risk-pre-trade" "C3 组件：Pre-trade 风控 /src/oxs/risk/pre_trade｜{steps}｜rebalance 实盘调仓请求里，算出每日权重之后、下单之前；上一轮订单核对 performance（㉕）也调用" {
            include *
            exclude "execution -> records"
            exclude "live -> execution"
            exclude "simulation -> execution"
            exclude "execution -> simulation"
            exclude "execution -> live"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/C4_Architecture/render/layout-elk.puml"
            }
        }

        component postTradeRisk "C3-risk-post-trade" "C3 组件：Post-trade 风控 /src/oxs/risk/post_trade｜{steps}｜performance 请求，每个交易日收盘后；㉕ 上一轮订单核对见 C3-risk-pre-trade，券商数据和 IBKR 账本读写见 C3-live" {
            include *
            exclude "preTradeRisk -> live"
            exclude "execution -> records"
            exclude "simulation -> records"
            exclude "live -> records"
            exclude "postTradeRisk -> simulation"
            exclude "simulation -> postTradeRisk"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/C4_Architecture/render/layout-elk.puml"
            }
        }

        component execution "C3-execution" "C3 组件：订单生成与提交 /src/oxs/execution｜{steps}｜rebalance 实盘调仓请求的最后一段" {
            include *
            exclude "preTradeRisk -> live"
            exclude "execution -> records"
            exclude "relationship.tag==Aside"
            exclude "simulation -> records"
            exclude "live -> records"
            exclude "records -> live"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/C4_Architecture/render/layout-elk.puml"
            }
        }

        component simulation "C3-simulation" "C3 组件：仿真交易 /src/oxs/simulation｜{steps}｜backtest 由 Quant Developer 手动运行，随时可跑，不需要账户；Daily Sim 每个交易日自动运行，实盘交易都不调用；输入是策略包算出的原始每日权重，不经过风控和整股取整" {
            include *
            exclude postTradeRisk
            exclude "sharedData -> qd"
            exclude "preTradeRisk -> live"
            exclude "execution -> records"
            exclude "relationship.tag==Aside"
            exclude "live -> execution"
            exclude "live -> preTradeRisk"
            exclude "live -> postTradeRisk"
            exclude "execution -> live"
            exclude "preTradeRisk -> execution"
            exclude "execution -> preTradeRisk"
            exclude "postTradeRisk -> simulation"
            exclude "simulation -> postTradeRisk"
            exclude "live -> records"
            exclude "postTradeRisk -> records"
            exclude "records -> live"
            exclude "records -> execution"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/C4_Architecture/render/layout-elk.puml"
            }
        }

        component etl "C3-etl" "C3 组件：数据ETL /src/oxs/etl｜{steps}｜oxs-live 调仓前增量运行 Ⅰ-Ⅳ，oxs-data-update 每日休市后全量对账" {
            include *
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/C4_Architecture/render/layout-elk.puml"
            }
        }

        component strategy "C3-strategy" "C3 组件：策略包 /strategy/{name}｜{steps}｜⑩、Ⅰ-Ⅳ 见 C3-etl" {
            include *
            exclude "etl -> sharedData"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/C4_Architecture/render/layout-elk.puml"
            }
        }

        component research "C3-research" "C3 组件：策略研究 /src/oxs/research｜{steps}｜① 数据、④ 购买数据、⑤ 移植策略见 C1-context、C2-containers" {
            include *
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/C4_Architecture/render/layout-elk.puml"
            }
        }

        dynamic live "C3-live-rebalance" "C3 动态图：一次 python -m oxs.live rebalance {name} --submit｜{steps}｜收盘后单独运行的 performance（㉕-㉗）见 C3-risk-post-trade" {
            qd -> cli "⑥ 上线 / 下线指令 >> 策略实盘交易上线 / 下线｜定时任务启动 rebalance {name} --submit"
            cli -> runner "⑥ 上线 / 下线指令 >> 策略实盘交易上线 / 下线｜交给调仓流程"
            runner -> loader "⑦ 策略配置、取数和算权重的代码 >> 加载并校验这个策略｜加载策略配置、取数和算权重的代码"
            broker -> brokerPy "⑧ GET 时钟和交易日历 >> 判断今天是不是调仓日，不是就结束｜经 IB Gateway"
            brokerPy -> runner "⑧ GET 时钟和交易日历 >> 判断今天是不是调仓日，不是就结束｜信号日 t、执行日 t+1"
            execution -> runner "调仓日历 >> 今天不是调仓日就结束"
            strategy -> runner "⑨-⑬ 取数请求、公有 gold、每日权重 >> 数据缺失时增量更新，读取公有 gold，返回每日权重｜取数、算每日权重"
            broker -> brokerPy "⑯ 上一轮本策略订单 >> 核对上一轮｜GET 上一轮本策略订单的最新状态"
            brokerPy -> preTradeRisk "⑯ 上一轮本策略订单 >> 核对上一轮｜交给上一轮订单核对"
            preTradeRisk -> brokerPy "⑯ 上一轮本策略订单 >> 核对上一轮｜撤掉仍未成交的本策略订单，订单状态追加写进订单账本"
            brokerPy -> broker "⑯ 上一轮本策略订单 >> 核对上一轮｜撤单"
            brokerPy -> records "⑯ 上一轮本策略订单 >> 核对上一轮｜订单状态和成交追加写进 IBKR 订单账本、成交账本"
            broker -> brokerPy "⑰ GET 账户、持仓、最新价、可借券 >> 撤单之后的账户快照，交给 Pre-trade 检查账户、交给订单生成算订单｜撤单之后的账户、持仓、可交易性、最新价"
            brokerPy -> preTradeRisk "⑰ GET 账户、持仓、最新价、可借券 >> 撤单之后的账户快照，交给 Pre-trade 检查账户、交给订单生成算订单｜账户状态"
            runner -> preTradeRisk "⑱ 数据、信号日调仓权重、账户、上一轮核对结果（未成交订单已撤） >> 检查，任何一项不通过就整次停下｜任何一项不通过就停"
            preTradeRisk -> execution "⑲ 通过检查的调仓权重 >> 算整股订单｜生成整股订单"
            execution -> preTradeRisk "⑳ 整股订单 >> 检查订单数、单笔金额、换手不超上限｜订单超限就停"
            preTradeRisk -> execution "㉑ 通过检查的整股订单 >> 判断能否提交（enabled、开盘、下单截止前）｜干跑到此为止"
            records -> execution "㉒ IBKR 订单账本 + IBKR 当前订单 >> 下单前去重：已在其中的 client_order_id 跳过不发｜跳过已发过的订单"
            execution -> brokerPy "㉓ 整股订单 >> 提交订单（--submit；干跑跳过；order_submit.py 经 brokers/）｜逐笔提交"
            brokerPy -> broker "㉓ 整股订单 >> 提交订单（--submit；干跑跳过；order_submit.py 经 brokers/）｜先写进 IBKR 订单账本再发"
            runner -> records "㉔ 调仓请求记录 JSON >> 存进运行记录，performance 从中找策略上线第一天｜每次实盘调仓请求一个文件"
            properties {
                "plantuml.sequenceDiagram" "true"
            }
        }

        deployment oxs "AWS-IBKR" "C2-deployment-ibkr" "C2 部署图：AWS 定时运行，券商 IBKR（Docker 容器：临时的 oxs-live task + 常驻的 ib-gateway service）｜{steps}｜rebalance ⑦-⑬、⑯-㉔ EventBridge 按调仓频率定时触发，performance ㉕-㉗ 每个交易日收盘后，backtest ⑭-⑮ 在 Quant Developer 本机手动运行，Daily Sim ⑭-⑮ 每个交易日自动（部署未定义）；①-⑥ 见 C2-containers" {
            include *
            exclude "preTradeRisk -> live"
            exclude "relationship.tag==Aside"
            exclude "relationship.tag==DataPlatform"
            # ⑰ reaches this view through the Gateway line; ⑱ stays
            exclude "relationship.tag==Step17"
            exclude "live -> execution"
            exclude "live -> records"
            exclude "execution -> live"
            exclude "simulation -> execution"
            exclude "execution -> simulation"
            exclude "postTradeRisk -> simulation"
            exclude "simulation -> postTradeRisk"
            exclude "live -> broker"
            exclude "strategy -> sharedData"
            exclude "etl -> strategy"
            exclude "strategy -> etl"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/C4_Architecture/render/layout-elk.puml"
            }
        }

        styles {
            element "Element" {
                color #ffffff
            }
            element "Person" {
                shape Person
                background #08427b
            }
            element "Software System" {
                background #1168bd
            }
            element "External" {
                background #999999
            }
            element "Container" {
                background #438dd5
                width 400
            }
            element "Component" {
                background #85bbf0
                color #000000
                width 400
            }
            element "Username" {
                background #cccccc
                color #000000
            }
            element "Library" {
                background #5a9bd8
            }
            element "Store" {
                shape Cylinder
            }
            # Exported only when a tag has a style; compact-labels.py drops this node's box
            element "Unwrapped" {
                opacity 100
            }
            element "Infrastructure Node" {
                background #ffffff
                color #000000
            }
            element "Deployment Node" {
                color #c00000
                stroke #c00000
                fontSize 32
            }
            relationship "Relationship" {
                style solid
                thickness 2
            }
            # Each numbered arrow gets its own colour (line + label), so a label can be matched to its line
            # where arrows run side by side. Colours repeat, but never between arrows that meet at the same box.
            relationship "Step01" {
                color #3182bd
            }
            relationship "Step02" {
                color #637939
            }
            relationship "Step03" {
                color #843c39
            }
            relationship "Step04" {
                color #d6616b
            }
            relationship "Step05" {
                color #31a354
            }
            relationship "Step06" {
                color #e6550d
            }
            relationship "Step07" {
                color #1f77b4
            }
            relationship "Step08" {
                color #0e8fa0
            }
            relationship "Step09" {
                color #2ca02c
            }
            relationship "Step10" {
                color #e06c00
            }
            relationship "Step11" {
                color #2f4f4f
            }
            relationship "Step12" {
                color #8c564b
            }
            relationship "Step13" {
                color #c2489f
            }
            relationship "Step14" {
                color #8c8c00
            }
            relationship "Step15" {
                color #1f77b4
            }
            relationship "Step16" {
                color #a55194
            }
            relationship "Step17" {
                color #7f3b08
            }
            relationship "Step18" {
                color #2ca02c
            }
            relationship "Step19" {
                color #e06c00
            }
            relationship "Step20" {
                color #9467bd
            }
            relationship "Step21" {
                color #8c564b
            }
            relationship "Step22" {
                color #d62728
            }
            relationship "Step23" {
                color #c2489f
            }
            relationship "Step24" {
                color #b8860b
            }
            relationship "Step25" {
                color #e06c00
            }
            relationship "Step26" {
                color #9467bd
            }
            relationship "Step27" {
                color #6b6ecf
            }
            relationship "NoKey" {
                color #707070
            }
            relationship "RunRebalance" {
                color #393b79
            }
            relationship "RunPerformance" {
                color #637939
            }
            relationship "Infra" {
                color #7f7f7f
            }
            # drawn without an arrowhead by compact-labels.py; the style only makes the tag show up in the .puml
            relationship "Undirected" {
                style solid
            }
            # number drawn at the arrow's end by compact-labels.py; the style only makes the tag show up in the .puml
            relationship "HeadLabel" {
                style solid
            }
            # Data platform steps Ⅰ-Ⅳ、Ⅵ-Ⅸ: one colour each, like ①-㉗
            relationship "StepR1" {
                color #17becf
            }
            relationship "StepR2" {
                color #8c6d31
            }
            relationship "StepR3" {
                color #2ca02c
            }
            relationship "StepR4" {
                color #d6616b
            }
            relationship "StepR6" {
                color #3182bd
            }
            relationship "StepR7" {
                color #ce6dbd
            }
            relationship "StepR8" {
                color #e6550d
            }
            relationship "StepR9" {
                color #bcbd22
            }
        }
    }
}
