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
 *   C2-deployment-alpaca  paused (live trading uses IBKR); view commented out, last render in legacy/
 *   C2-deployment-ibkr    same, paper.broker: ibkr (2 Docker containers: fbs-live task + always-on ib-gateway service)
 *   Note: a C4 "container" (box inside a deployment node) is a Python package, not a Docker container;
 *   the Docker containers are the "ECS ..." deployment nodes, one container each.
 *   C3-<container>        one per container, components grouped by responsibility (what each part does,
 *                         in what order); which .py files make up each component is in C4
 *   C3-live-rebalance     one `fbs.live rebalance` run, as a sequence diagram
 *   C4-<container>        not in this workspace: render/code-diagrams.py draws one per C3 from the .py files
 *                         (public functions and classes per file, imports between files)
 *
 * Conventions:
 *   Boxes are named by what they do, never by file name. C3 boxes and arrows carry no file or function
 *   names either: those are in C4.
 *   Tag "Library" = shared code, never run on its own (dashed border).
 *   Tag "Planned" = designed in architecture_new.md §5.15, not built yet (grey, dashed).
 *   Steps: C1, C2 and C3 share one numbering (①-㉗) and one text per step; a C3 arrow reads
 *   "<C2 step text>｜<what happens inside the container>" and carries the same StepNN tag (same colour) as at C2.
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
        dp = softwareSystem "Oxford Street Data Provider API" "行情与基本面数据\n例：Nasdaq Data Link（Sharadar）" "External"
        qcData = softwareSystem "IBKR Market Data" "IBKR 的实时行情（交易用）" "External"
        broker = softwareSystem "IBKR TWS" "盈透证券（IBKR）平台\n交易：经 TWS / IB Gateway 下单\n现在 paper trading，之后 live" "External"

        # IBKR usernames: one IBKR account (money and positions), one username per purpose; shown in C1 and C2 only
        group "IBKR 账户的用户名（1 个账户，同一用户名同时只能登录一处）" {
            masterUser = element "master 用户名" "IBKR 用户名" "主用户：出入金、创建其他用户名并分配权限、账户设置" "Username"
            apiUser = element "API 用户名" "IBKR 用户名" "IB Gateway 专用，策略自动下单" "Username"
            tradingUser = element "交易用户名" "IBKR 用户名" "TWS 手动调仓、撤单" "Username"
            readUser = element "只读用户名" "IBKR 用户名" "TWS 盯盘，不能下单" "Username"
        }

        # ----------------------------------------------------------- the system
        fbs = softwareSystem "Oxford Street" "数据ETL · 回测 · 实盘交易" {

            strategy = container "策略包" "每个策略一个文件夹\n1：策略配置\n2：原始数据ETL配置\n3：策略数据读取配置\n4：每日权重计算" "Python package" {
                config = component "策略配置" "资产集、调仓频率、回看长度、样本划分、参数、风控上限" "YAML"
                dataPy = component "数据获取" "数据缺失时调用数据ETL增量下载，返回策略要用的价格表" "Python"
                weightsPy = component "权重计算" "用价格表和策略参数算每个交易日的目标权重" "Python"
            }

            etl = container "数据ETL" "1：从数据商下载原始数据（bronze）\n2：统一格式，存成清洗数据（gold）" "Python package" {
                download = component "原始数据下载" "按数据商、表和过滤条件下载原始数据（bronze）并写下载记录；也负责读回已下载的文件。每个数据商一套（现在只有 Sharadar），API 代码和 key 的变量名在数据商配置里" "Python, YAML"
                clean = component "数据清洗" "原始数据 → 清洗数据（gold）：加 instrument_id、字段改成标准名、日期换成收盘时间戳，检查主键唯一后写 Parquet 和同名 .json" "Python, CSV"
                layout = component "文件布局" "bronze、gold 的目录和文件名规则，下载、清洗和策略取数都按它找文件" "Python"
            }

            backtesting = container "回测" "调仓的第一步，算不出来就整次停下\n1：回测每日权重\n2：写回测报告" "Python package" {
                engine = component "回测引擎" "用每日权重和历史价格算回测收益：t 日信号、t+1 收盘成交、t+2 起计收益；和实盘用同一个调仓日历" "Python"
                backtestReport = component "回测报告" "回测收益分成 IS / Embargo / OOS，算年化收益、波动、Sharpe、最大回撤，画成 PDF；这些指标和表格样式也给表现评估报告用" "Python, matplotlib"
            }

            live = container "实盘交易" "命令行\n1：rebalance 调仓（定时）\n2：performance 表现评估（定时）" "Python CLI" {
                cli = component "命令行入口" "解析命令和参数，交给对应的运行流程" "Python"
                runner = component "运行流程" "每个命令的步骤：rebalance 按顺序调用回测、pre-trade 风控、订单生成与提交；performance 调用 post-trade" "Python"
                loader = component "策略加载" "读取并校验策略配置，导入取数和算权重的代码" "Python"
                brokerPy = component "券商接口" "唯一连接券商的地方（账户、持仓、价格、下单），按策略配置选券商：现用 IBKR（经 IB Gateway，同时读写 IBKR 订单账本、净值账本），Alpaca 暂停" "Python, ib_async / alpaca-py"
            }

            preTradeRisk = container "Pre-trade 风控" "下单前检查，不通过就不下单\n1：回测后：数据、权重、账户\n2：算出订单后：整股订单" "Python library" "Library" {
                weightCheck = component "调仓权重检查" "回测之后：数据不为空且包含信号日；权重不超过 gross / net / 单票 / 做空上限；账户正常、资金不超过净值。任何一项不通过就整次停下" "Python"
                orderCheck = component "整股订单检查" "算出订单之后：订单数、单笔金额、换手率不超上限，不通过就不下单" "Python"
            }

            postTradeRisk = container "Post-trade 风控" "每轮调仓前（表现评估请求）\n1：核对上一轮订单的成交\n2：写表现评估报告" "Python library" "Library" {
                fills = component "成交核对" "每笔订单的成交股数、成交价 vs 收盘价、滑点" "Python"
                liveReport = component "表现评估报告" "PDF：实盘 vs 同期回测、跟踪误差、成交质量" "Python, matplotlib"
                drawdown = component "回撤降仓" "实盘回撤超过阈值后按比例降低仓位" "Python" "Planned"
            }

            execution = container "订单生成与提交" "1：调仓权重 → 整股订单\n2：去重后提交给券商" "Python library" "Library" {
                rebalanceSessions = component "调仓日历" "按调仓频率（D / W / M）判断哪天调仓，实盘和回测共用" "Python"
                orderPlan = component "订单生成" "去掉不能交易或不能做空的标的，目标权重 → 整股订单（先卖后买，购买力不够就缩小买单），并算换手" "Python"
                orderSubmit = component "订单提交" "能否提交（enabled、开盘、下单截止前）；按 client_order_id 去重后逐笔提交。计划：订单类型从 config 读、临时错误重试" "Python"
                costEstimate = component "成本估算" "下单前估算每笔订单的成本" "Python" "Planned"
            }

            research = container "策略研究" "研究阶段用的函数，实盘不调用" "Python library" "Library" {
                factorOps = component "因子算子" "构造因子用的时间序列和截面算子：滞后、滚动最小 / 最大 / 均值、滚动相关、条件选择等，输入输出都是 日期 × 股票 的宽表" "Python, numba"
                sampleReturns = component "样本收益" "从收盘价算前向收益和按目标波动率调整后的收益，作为评价因子的标签" "Python"
                factorEval = component "因子评价" "Rank IC、分组收益、Fama-MacBeth、IC 衰减、换手、尾部风险" "Python"
                factorCombo = component "因子组合" "多个因子组合成一个信号" "Python" "Planned"
            }

            strategyData = container "策略数据" "1：原始数据 bronze（+ 下载记录）\n2：清洗数据 gold（+ 代码映射）\n3：下载进度 sync_state\n具体字段见 docs/Data_architecture" "Files" "Store"
            records = container "运行记录" "1：调仓请求记录 JSON\n2：回测报告 PDF\n3：表现评估报告 PDF\n4：IBKR 订单账本\n5：IBKR 净值账本\n具体字段见 docs/Data_architecture" "Files" "Store"
        }

        # ID padding, drawn in no view. C1 / C2 are frozen: their SVGs must not change. Structurizr numbers
        # elements and relationships in the order they are written, and the PlantUML export sorts arrows by
        # that number as text, which changes the Graphviz layout. C3 components were merged from 32 to 25;
        # these 7 placeholders keep every C1 / C2 arrow's number, so C1 / C2 render byte-identical.
        # Adding or removing a C3 component: remove or add one placeholder (C3 components + placeholders = 32,
        # Planned ones included; `make diagrams` stops with an error if they do not add up, see ID_SLOTS in the Makefile).
        # When C1 / C2 are unfrozen, delete them and accept one re-layout of C2-containers.
        idPad1 = element "ID 占位 1"
        idPad2 = element "ID 占位 2"
        idPad3 = element "ID 占位 3"
        idPad4 = element "ID 占位 4"
        idPad5 = element "ID 占位 5"
        idPad6 = element "ID 占位 6"
        idPad7 = element "ID 占位 7"

        # ------------------------------------------------- C1 relationships
        # Numbers = order of the steps, shared with the C2 container view. No file names at C1 / C2.
        # Arrows show data flow: GET points from the API to the reader, POST from the sender to the API.
        qr -> qc "① 研究、回测策略（规则策略、因子策略）" "" "Step01"
        qc -> fbs "② 从 QuantConnect 移植策略通用函数到 src/fbs/research/" "" "Step02"
        qcDp -> qc "③ 提供行情与基本面数据" "" "Step03"
        qcData -> broker "④ 实时行情（IBKR 市场数据订阅）" "" "Step04"
        qc -> dp "⑤ 表现好的策略：确定并购买它需要的数据" "" "Step05"
        qc -> fbs "⑥ 移植策略到 strategy/" "" "Step06"
        qd -> fbs "⑦ 策略实盘交易上线 / 下线" "" "Step07"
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
        dp -> fbs "⑩ GET 行情与基本面数据" "HTTPS / REST" "Step10"
        broker -> fbs "⑭ GET 账户、持仓、最新价、可借券、时钟和交易日历 / ㉕.1 核对上一轮：GET 上一轮订单最新状态、最新价、账户净值 / ㉕.2 上一轮仍未成交的本策略订单撤单（只撤 client_order_id 前缀是本策略的单，不动人工下的单） / ㉕.3 订单状态追加写进 IBKR 订单账本，账户净值追加写进 IBKR 净值账本" "TWS API socket（ib_async）" "Step14"
        fbs -> broker "㉒ 提交订单（--submit；干跑跳过；order_submit.py 经 brokers/）" "TWS API socket（ib_async）" "Step22"

        # ------------------------------------------------- C2 relationships
        # Arrows show data flow, numbered in order.
        qc -> research "② 从 QuantConnect 移植策略通用函数到 src/fbs/research/" "" "Step02"
        qc -> strategy "⑥ 移植策略到 strategy/" "" "Step06"
        qd -> live "⑦ 策略实盘交易上线 / 下线" "" "Step07"
        live -> strategy "⑧ 启动策略包" "" "Step08"
        strategy -> etl "⑨ 数据缺失：调用数据ETL增量更新策略数据" "" "Step09"
        dp -> etl "⑩ GET 行情与基本面数据" "HTTPS / REST" "Step10,HeadLabel"
        etl -> strategyData "⑪ 读取、清洗、写入策略数据" "" "Step11"
        strategyData -> strategy "⑫ 读取策略数据" "" "Step12"
        strategy -> live "⑬ 返回每日权重" "" "Step13"
        broker -> live "⑭ GET 账户、持仓、最新价、可借券、时钟和交易日历" "TWS API socket（ib_async）" "Step14"
        live -> backtesting "⑮ 回测：历史价格与每日权重（调仓的第一步）" "" "Step15"
        backtesting -> records "⑯ 写回测报告 PDF（回测算不出来就整次停下）" "" "Step16"
        backtesting -> preTradeRisk "⑰ 检查数据、信号日调仓权重、账户、上一轮核对结果（未成交订单已撤、未成交比例）" "" "Step17"
        preTradeRisk -> execution "⑱ 通过检查的调仓权重" "" "Step18"
        execution -> preTradeRisk "⑲ 整股订单：检查订单数、金额、换手" "" "Step19"
        preTradeRisk -> execution "⑳ 通过检查的整股订单：能否提交（enabled、开盘、下单截止前）" "" "Step20"
        execution -> broker "㉒ 提交订单（--submit；干跑跳过；order_submit.py 经 brokers/）" "TWS API socket（ib_async）" "Step22"
        live -> records "㉓ 写调仓请求记录 JSON" "" "Step23"
        # ㉓ as 订单生成与提交 -> 运行记录 is only shown in C2-deployment-ibkr (in code runner.py writes the JSON);
        # deployment views cannot draw instance -> instance arrows, so it is defined here and excluded from the other views
        execution -> records "㉓ 写调仓请求记录 JSON" "" "Step23"
        broker -> postTradeRisk "㉕.1 核对上一轮：GET 上一轮订单最新状态、最新价、账户净值 / ㉕.2 上一轮仍未成交的本策略订单撤单（只撤 client_order_id 前缀是本策略的单，不动人工下的单） / ㉕.3 订单状态追加写进 IBKR 订单账本，账户净值追加写进 IBKR 净值账本" "TWS API socket（ib_async）" "Step25"
        # ㉖.3 is shown in C2-containers and C2-deployment-ibkr (ledger history reaches post-trade through the live runner);
        # deployment views cannot draw instance -> instance arrows, so it is defined here
        live -> postTradeRisk "㉖.3 上线以来的订单成交、收盘价、每日净值交给 Post-trade 风控" "" "Step26"
        postTradeRisk -> records "㉗ 写表现评估报告 PDF" "" "Step27"
        records -> execution "㉑ 下单前去重：读 IBKR 订单账本（本地 JSON，每笔发过的订单一条：client_order_id、股票、方向、股数、成交、状态）+ IBKR 当前订单（IBKR 上还查得到的订单，client_order_id 在 orderRef 字段）；已在其中的 client_order_id 跳过不发" "" "Step21,HeadLabel"
        records -> live "㉔ 读调仓请求记录 JSON → 找策略上线第一天（最早一次真正下单的 exec_session，实盘和回测的对比从这天开始） / ㉖.1 读 IBKR 订单账本 → 上线以来的订单成交 / ㉖.2 读 IBKR 净值账本 → 上线以来的每日净值" "" "Step26"
        backtesting -> preTradeRisk "同一套权重调整（计划）" "" "Planned"
        backtesting -> research "评价指标（计划）" "" "Planned"

        # ------------------------------------------------- C3 relationships
        # Same data flow, step numbers, step text and colours (Step tags) as C1 / C2, one level down:
        # "<C2 step text>｜<what happens inside>". Unnumbered arrows are flows inside a container (A, B, ... in the key).

        # strategy package: ⑧ load, ⑨-⑫ data, ⑬ weights
        loader -> config "⑧ 启动策略包｜读取并校验策略配置" "" "Step08"
        loader -> dataPy "⑧ 启动策略包｜导入取数代码" "" "Step08"
        loader -> weightsPy "⑧ 启动策略包｜导入算权重代码" "" "Step08"
        dataPy -> config "读资产集和数据字段"
        weightsPy -> config "读策略参数"
        dataPy -> download "⑨ 数据缺失：调用数据ETL增量更新策略数据｜下载缺的原始数据，读回已下载的文件" "" "Step09"
        dataPy -> clean "价格表改成标准字段名"
        dataPy -> layout "找原始数据文件的位置"
        download -> strategyData "⑪ 读取、清洗、写入策略数据｜原始数据写进 data/bronze/，附下载记录" "" "Step11"
        dataPy -> strategyData "⑪ 读取、清洗、写入策略数据｜调仓时由策略包自己把原始数据整理成价格表，写进 data/gold/" "" "Step11"
        strategyData -> dataPy "⑫ 读取策略数据｜读 data/ 下的价格表" "" "Step12"
        dataPy -> weightsPy "价格表"
        weightsPy -> runner "⑬ 返回每日权重" "" "Step13"

        # etl: ⑩ download, then clean (data flow: bronze -> clean -> gold)
        dp -> download "⑩ GET 行情与基本面数据｜按表和过滤条件下载" "HTTPS / REST" "Step10"
        download -> clean "原始数据（bronze）"
        clean -> strategyData "⑪ 读取、清洗、写入策略数据｜清洗数据写进 data/gold/（现在要单独运行，调仓时不调用）" "" "Step11"
        clean -> layout "清洗数据的存放位置"

        # live: ⑦ command, ⑧ load, ⑭ / ㉕ broker data, ⑮ start the backtest, ㉓ / ㉔ run records, ㉕.3 / ㉖ IBKR ledgers
        # (the two ledgers in records/ are read and written by the broker adapter)
        qd -> cli "⑦ 策略实盘交易上线 / 下线｜启用 / 停用定时任务，它按时运行 performance、rebalance 命令" "" "Step07"
        cli -> runner "⑦ 策略实盘交易上线 / 下线｜命令交给对应的运行流程" "" "Step07"
        runner -> loader "⑧ 启动策略包｜加载这个策略" "" "Step08"
        broker -> brokerPy "⑭ GET 账户、持仓、最新价、可借券、时钟和交易日历｜经 IB Gateway / ㉕.1 核对上一轮：GET 上一轮订单最新状态、最新价、账户净值 / ㉕.2 上一轮仍未成交的本策略订单撤单（只撤 client_order_id 前缀是本策略的单，不动人工下的单）" "TWS API socket（ib_async）" "Step14"
        brokerPy -> runner "⑭ GET 账户、持仓、最新价、可借券、时钟和交易日历｜时钟和交易日历 → 信号日和执行日 / ㉕.1 核对上一轮：GET 上一轮订单最新状态、最新价、账户净值｜上一轮订单、收盘价、净值历史" "" "Step14"
        brokerPy -> records "㉕.3 订单状态追加写进 IBKR 订单账本，账户净值追加写进 IBKR 净值账本" "" "Step25"
        records -> brokerPy "㉖.1 读 IBKR 订单账本 → 上线以来的订单成交 / ㉖.2 读 IBKR 净值账本 → 上线以来的每日净值" "" "Step26"
        runner -> rebalanceSessions "今天不是调仓日就结束"
        runner -> engine "⑮ 回测：历史价格与每日权重（调仓的第一步）" "" "Step15"
        runner -> records "㉓ 写调仓请求记录 JSON｜每次调仓请求一个文件" "" "Step23"
        records -> runner "㉔ 读调仓请求记录 JSON → 找策略上线第一天（最早一次真正下单的 exec_session，实盘和回测的对比从这天开始）" "" "Step24"
        brokerPy -> broker "㉒ 提交订单（--submit；干跑跳过；order_submit.py 经 brokers/）｜先写进 IBKR 订单账本再发" "TWS API socket（ib_async）" "Step22"

        # backtesting: ⑯ report, ⑰ gate passed
        engine -> backtestReport "回测收益 → 分段算指标、画图"
        backtestReport -> records "⑯ 写回测报告 PDF（回测算不出来就整次停下）｜回测曲线、回撤、IS / OOS 指标" "" "Step16"
        engine -> weightCheck "⑰ 检查数据、信号日调仓权重、账户、上一轮核对结果（未成交订单已撤、未成交比例）" "" "Step17"
        engine -> rebalanceSessions "按同一个调仓日历决定哪天换仓"
        engine -> drawdown "逐日降仓（计划）" "" "Planned"

        # pre-trade: ⑰ data / weights / account, ⑱ approved weights, ⑲ orders back for the order check, ⑳ approved orders
        brokerPy -> weightCheck "⑭ GET 账户、持仓、最新价、可借券、时钟和交易日历｜账户状态" "" "Step14"
        weightCheck -> orderPlan "⑱ 通过检查的调仓权重" "" "Step18"
        orderPlan -> orderCheck "⑲ 整股订单：检查订单数、金额、换手" "" "Step19"
        orderCheck -> orderSubmit "⑳ 通过检查的整股订单：能否提交（enabled、开盘、下单截止前）" "" "Step20"

        # execution: ⑭ broker data, ㉑ already-sent ids in, ㉒ orders out
        brokerPy -> orderPlan "⑭ GET 账户、持仓、最新价、可借券、时钟和交易日历｜可交易、可做空、持仓、最新价、购买力" "" "Step14"
        records -> orderSubmit "㉑ 下单前去重：读 IBKR 订单账本（本地 JSON，每笔发过的订单一条：client_order_id、股票、方向、股数、成交、状态）+ IBKR 当前订单（IBKR 上还查得到的订单，client_order_id 在 orderRef 字段）；已在其中的 client_order_id 跳过不发" "" "Step21"
        orderSubmit -> brokerPy "㉒ 提交订单（--submit；干跑跳过；order_submit.py 经 brokers/）｜逐笔提交" "" "Step22"
        orderPlan -> costEstimate "成本估算（计划）" "" "Planned"

        # post-trade (performance, run first in every round): ㉖.3 in from the live runner, ㉗ live report out
        runner -> fills "㉖.3 上线以来的订单成交、收盘价、每日净值交给 Post-trade 风控｜订单和收盘价 → 成交核对" "" "Step26"
        runner -> liveReport "㉖.3 上线以来的订单成交、收盘价、每日净值交给 Post-trade 风控｜每日净值和同期回测收益 → 表现评估报告" "" "Step26"
        fills -> liveReport "每笔成交和滑点"
        liveReport -> backtestReport "复用绩效指标和 PDF 表格样式"
        liveReport -> records "㉗ 写表现评估报告 PDF" "" "Step27"

        # research: ② port from QuantConnect; operators build factors, sample returns are the labels, eval scores them
        qc -> factorOps "② 从 QuantConnect 移植策略通用函数到 src/fbs/research/｜构造因子的算子" "" "Step02"
        qc -> sampleReturns "② 从 QuantConnect 移植策略通用函数到 src/fbs/research/｜前向收益" "" "Step02"
        qc -> factorEval "② 从 QuantConnect 移植策略通用函数到 src/fbs/research/｜因子评价指标" "" "Step02"
        factorOps -> factorEval "因子值"
        sampleReturns -> factorEval "前向收益（标签）"
        qr -> factorCombo "combination_factor：组合因子（计划）" "Python" "Planned"


        # ------------------------------------------- deployment (AWS, paper.broker: alpaca)
        # Alpaca = REST + API key: one short-lived task, nothing else runs between trading days.
        deploymentEnvironment "AWS-Alpaca" {
            deploymentNode "Amazon Web Services" "" "AWS" {
                alpacaScheduler = infrastructureNode "EventBridge Scheduler" "请求 1：调仓请求（rebalance）\n每个交易日可以多次\n\n请求 2：表现评估请求（performance）\n每个交易日一次，收盘后" "Amazon EventBridge"
                alpacaSecrets = infrastructureNode "Secrets Manager" "Alpaca 和 Nasdaq 的密钥" "AWS Secrets Manager"

                deploymentNode "ECS task: fbs-live" "唯一的 Docker 容器（共 1 个）：1 个 task definition、1 个容器、无 sidecar，镜像 fbs；EventBridge 的每个请求启动一次（同一 task definition，每次独立运行、互不重叠）。开始时从 S3 下载数据，结束时（失败也一样）上传数据和运行记录，然后磁盘清空。下面 7 个方框是同一个 Python 进程里的包，不是 7 个容器" "Fargate, 1 container, image: fbs" {
                    instances 1
                    alpacaLive = containerInstance live
                    containerInstance strategy
                    containerInstance etl
                    containerInstance preTradeRisk
                    containerInstance postTradeRisk
                    containerInstance execution
                    containerInstance backtesting
                }

                deploymentNode "Amazon S3" "策略数据和运行记录的长期副本；订单去重和净值历史都在 Alpaca 服务器上，不靠这里" "Amazon S3" {
                    containerInstance strategyData
                    containerInstance records
                }
            }
            deploymentNode "Alpaca" "" "外部服务" {
                softwareSystemInstance broker
            }
            deploymentNode "Nasdaq Data Link" "" "外部服务" {
                softwareSystemInstance dp
            }

            alpacaScheduler -> alpacaLive "调仓请求（rebalance）：python -m fbs.live rebalance {name} --submit。每个交易日可以发多次（例如失败后重试），但同一天只下一次单：已发过的 client_order_id 在 ㉑ 跳过；必须在当天下单截止时间之前" "" "RunRebalance"
            alpacaScheduler -> alpacaLive "表现评估请求（performance）：python -m fbs.live performance {name}。每个交易日一次，放在收盘之后：要用收盘价、订单成交和当天净值" "" "RunPerformance"
            alpacaSecrets -> alpacaLive "注入环境变量 ALPACA_*、NASDAQ_DATA_LINK_API_KEY" "" "Infra"
        }

        # --------------------------------------------- deployment (AWS, paper.broker: ibkr)
        # IBKR = TWS API socket to a logged-in IB Gateway: the Gateway is a second, always-on service,
        # and the order / equity ledgers in records/ must round-trip through S3 on every run.
        deploymentEnvironment "AWS-IBKR" {
            deploymentNode "Amazon Web Services" "" "AWS" {
                ibkrScheduler = infrastructureNode "EventBridge Scheduler" "（1）策略上线\nQuant Developer 启用 EventBridge，\n不同的策略按不同频率定时调度；\n每次触发先提交 performance 请求，\n再提交 rebalance 请求\n----\n（2）策略下线\n1：Quant Developer 停用 EventBridge\n2：Quant Developer 停掉 ECS live task\n3：Trader 在 TWS 撤单、平仓" "Amazon EventBridge"
                ibkrSecrets = infrastructureNode "Secrets Manager" "1：IBKR API 用户名、密码（Gateway 登录）\n2：IBKR 账户 ID、Gateway 地址\n3：Nasdaq Data Link API key" "AWS Secrets Manager"

                deploymentNode "ECS task: fbs-live" "Docker 容器 1/2，临时任务：1 个 task definition、1 个容器、无 sidecar，镜像 fbs；EventBridge 的每个请求启动一次（同一 task definition，每次独立运行、互不重叠）。开始时从 S3 下载 strategy/{name}/（data/ 和 records/，含 IBKR 两个账本），结束时（失败也一样）全部上传，然后磁盘清空。下面 7 个方框是同一个 Python 进程里的包，不是 7 个容器" "Fargate, 1 container, image: fbs" {
                    instances 1
                    ibkrLive = containerInstance live
                    containerInstance strategy
                    containerInstance etl
                    containerInstance preTradeRisk
                    containerInstance postTradeRisk
                    ibkrExecution = containerInstance execution
                    containerInstance backtesting
                }

                deploymentNode "ECS service: ib-gateway" "Docker 容器 2/2，常驻服务：1 个 task definition、1 个容器，desired count = 1（同一 IBKR 账号同时只能有一个会话），一直保持登录；每天自动重启，时间设在收盘后、远离调仓请求" "Fargate, 1 container, IB Gateway" {
                    instances 1
                    gateway = infrastructureNode "IB Gateway" "1：IB Gateway：IBKR 的无界面登录程序\n2：IBC：自动填用户名、密码\n3：Xvfb：虚拟显示\n只接受 VPC 内网的 API 连接" "IB Gateway, IBC"
                }

                deploymentNode "Amazon S3" "策略数据和运行记录的长期副本；ibkr-orders.json（订单去重）和 ibkr-equity.csv（每日净值）只存在这里，丢了就会重复下单 / 缺净值" "Amazon S3" {
                    containerInstance strategyData
                    containerInstance records
                }
            }
            deploymentNode "Interactive Brokers" "" "外部服务" {
                ibkrServers = infrastructureNode "IBKR 交易服务器" "账户、持仓、行情、订单\n真钱账户每周要在 IBKR Mobile 批准一次登录（2FA）\nGateway 用 API 用户名登录；交易、只读用户名在 TWS 同时登录，不会挤掉 Gateway" "IBKR"
            }
            deploymentNode "Nasdaq Data Link" "" "外部服务" {
                softwareSystemInstance dp
            }

            ibkrScheduler -> ibkrLive "启动一轮实盘交易\n第一步：performance 表现评估请求（㉔-㉗）\n第二步：rebalance 调仓请求（⑧-㉓）" "" "RunRebalance"
            ibkrSecrets -> ibkrLive "注入环境变量 IBKR_*_ACCOUNT_ID / _HOST / _PORT、NASDAQ_DATA_LINK_API_KEY" "" "Infra"
            ibkrSecrets -> gateway "注入 IBKR 用户名、密码（IBC 自动登录）" "" "Infra"
            # one undirected line: ⑭ / ㉕ flow Gateway -> fbs through brokers/ in the live runner
            ibkrExecution -> gateway "㉒ 提交订单（--submit；干跑跳过；order_submit.py 经 brokers/）" "TWS API socket（VPC 内网，ib_async）" "Step22"
            ibkrLive -> gateway "⑭ GET 账户、持仓、最新价、可借券、时钟和交易日历 / ㉕.1 核对上一轮：GET 上一轮订单最新状态、最新价、账户净值 / ㉕.2 上一轮仍未成交的本策略订单撤单（只撤 client_order_id 前缀是本策略的单，不动人工下的单） / ㉕.3 订单状态追加写进 IBKR 订单账本，账户净值追加写进 IBKR 净值账本" "TWS API socket（VPC 内网，ib_async）" "Step14,Undirected"
            gateway -> ibkrServers "登录；转发请求和订单，取回账户、行情、成交" "IBKR 专有协议，出站 TLS" "Infra,Undirected"
        }
    }

    views {

        systemContext fbs "C1-context" "C1 系统上下文｜{steps}｜⑧-⑨、⑪-⑬、⑮-㉑、㉓-㉔、㉖-㉗ 在系统内部，见 C2-containers" {
            include *
            include qcData qcDp
            include owner trader masterUser apiUser tradingUser readUser
            exclude "relationship.tag==Planned"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/C4_Architecture/render/layout-elk.puml"
            }
        }

        container fbs "C2-containers" "C2 容器｜{steps}｜箭头 = 数据流向，编号 = 先后顺序；每个容器的内部见 C3-*" {
            include *
            exclude "execution -> records"
            exclude "relationship.tag==Planned"
            # implied by component-level calls; C2 shows the numbered data flow instead
            exclude "live -> preTradeRisk"
            exclude "live -> execution"
            exclude "execution -> live"
            exclude "backtesting -> execution"
            exclude "postTradeRisk -> backtesting"
            exclude "live -> broker"
            exclude "strategy -> strategyData"
            include qcData qcDp
            autoLayout tb
        }

        component live "C3-live" "C3 组件：实盘交易 /src/fbs/live｜{steps}｜每轮先 performance（㉔-㉗）再 rebalance（⑦-㉓）；⑨-⑫ 见 C3-strategy、C3-etl" {
            include *
            exclude "execution -> records"
            exclude "relationship.tag==Planned"
            # C3 shows ㉒ / ㉕ through 券商接口, so drop the C2 shortcuts; and code-only dependencies
            exclude "execution -> broker"
            exclude "broker -> postTradeRisk"
            exclude "backtesting -> execution"
            exclude "postTradeRisk -> backtesting"
            autoLayout tb
        }

        component preTradeRisk "C3-risk-pre-trade" "C3 组件：Pre-trade 风控 /src/fbs/risk/pre_trade｜{steps}｜rebalance 调仓请求里，回测之后、下单之前" {
            include *
            exclude "execution -> records"
            exclude "live -> execution"
            exclude "backtesting -> execution"
            exclude "execution -> live"
            autoLayout lr
        }

        component postTradeRisk "C3-risk-post-trade" "C3 组件：Post-trade 风控 /src/fbs/risk/post_trade｜{steps}｜performance 请求，每轮调仓前；㉕ 券商数据和 IBKR 账本读写在券商接口里，见 C3-live" {
            include *
            exclude "execution -> records"
            exclude "live -> backtesting"
            exclude "backtesting -> records"
            exclude "live -> records"
            exclude "postTradeRisk -> backtesting"
            autoLayout lr
        }

        component execution "C3-execution" "C3 组件：订单生成与提交 /src/fbs/execution｜{steps}｜rebalance 调仓请求的最后一段" {
            include *
            exclude "execution -> records"
            exclude "relationship.tag==Planned"
            exclude "live -> backtesting"
            exclude "backtesting -> records"
            exclude "live -> records"
            exclude "records -> live"
            autoLayout lr
        }

        component backtesting "C3-backtesting" "C3 组件：回测 /src/fbs/backtesting｜{steps}｜输入是策略包算出的原始每日权重，不经过风控和整股取整" {
            include *
            exclude "execution -> records"
            exclude "relationship.tag==Planned"
            exclude "live -> execution"
            exclude "live -> preTradeRisk"
            exclude "live -> postTradeRisk"
            exclude "execution -> live"
            exclude "preTradeRisk -> execution"
            exclude "execution -> preTradeRisk"
            exclude "postTradeRisk -> backtesting"
            exclude "live -> records"
            exclude "postTradeRisk -> records"
            exclude "records -> live"
            exclude "records -> execution"
            autoLayout lr
        }

        component etl "C3-etl" "C3 组件：数据ETL /src/fbs/etl｜{steps}｜只在策略数据缺失时由策略包调用" {
            include *
            autoLayout lr
        }

        component strategy "C3-strategy" "C3 组件：策略包 /strategy/{name}｜{steps}｜⑩ 见 C3-etl" {
            include *
            autoLayout lr
        }

        component research "C3-research" "C3 组件：策略研究 /src/fbs/research｜{steps}｜③ 数据、⑤ 购买数据、⑥ 移植策略见 C1-context、C2-containers" {
            include *
            autoLayout lr
        }

        dynamic live "C3-live-rebalance" "C3 动态图：一次 python -m fbs.live rebalance {name} --submit｜{steps}｜同一轮里先运行的 performance（㉔-㉗）见 C3-risk-post-trade" {
            qd -> cli "⑦ 策略实盘交易上线 / 下线｜定时任务启动 rebalance {name} --submit"
            cli -> runner "⑦ 策略实盘交易上线 / 下线｜交给调仓流程"
            runner -> loader "⑧ 启动策略包｜加载策略配置、取数和算权重的代码"
            broker -> brokerPy "⑭ GET 账户、持仓、最新价、可借券、时钟和交易日历｜只取时钟、交易日历"
            brokerPy -> runner "⑭ GET 账户、持仓、最新价、可借券、时钟和交易日历｜信号日 t、执行日 t+1"
            runner -> execution "今天不是调仓日就结束"
            strategy -> runner "⑨-⑬ 数据缺失时调用数据ETL增量更新、读取策略数据、返回每日权重｜取数、算每日权重"
            runner -> backtesting "⑮ 回测：历史价格与每日权重（调仓的第一步）"
            backtesting -> records "⑯ 写回测报告 PDF（回测算不出来就整次停下）｜算不出来就跳到 ㉓ 写 JSON"
            backtesting -> preTradeRisk "⑰ 检查数据、信号日调仓权重、账户、上一轮核对结果（未成交订单已撤、未成交比例）｜数据、权重不通过就停"
            broker -> brokerPy "⑭ GET 账户、持仓、最新价、可借券、时钟和交易日历｜账户、持仓、可交易性、最新价"
            brokerPy -> preTradeRisk "⑭ GET 账户、持仓、最新价、可借券、时钟和交易日历｜账户不正常就停"
            preTradeRisk -> execution "⑱ 通过检查的调仓权重｜生成整股订单"
            execution -> preTradeRisk "⑲ 整股订单：检查订单数、金额、换手｜订单超限就停"
            preTradeRisk -> execution "⑳ 通过检查的整股订单：能否提交（enabled、开盘、下单截止前）｜干跑到此为止"
            records -> execution "㉑ 下单前去重：读 IBKR 订单账本（本地 JSON，每笔发过的订单一条：client_order_id、股票、方向、股数、成交、状态）+ IBKR 当前订单（IBKR 上还查得到的订单，client_order_id 在 orderRef 字段）；已在其中的 client_order_id 跳过不发｜跳过已发过的订单"
            execution -> brokerPy "㉒ 提交订单（--submit；干跑跳过；order_submit.py 经 brokers/）｜逐笔提交"
            brokerPy -> broker "㉒ 提交订单（--submit；干跑跳过；order_submit.py 经 brokers/）｜先写进 IBKR 订单账本再发"
            runner -> records "㉓ 写调仓请求记录 JSON｜每次调仓请求一个文件"
            properties {
                "plantuml.sequenceDiagram" "true"
            }
        }

        # Paused: live trading uses IBKR for now; the last render is in legacy/C2-deployment-alpaca.svg.
        # To bring it back, uncomment this view and move the SVG out of legacy/.
        # deployment fbs "AWS-Alpaca" "C2-deployment-alpaca" "C2 部署图：AWS 定时运行，券商 Alpaca（共 1 个 Docker 容器：临时的 fbs-live task）｜本图步骤：⑧-㉗（①-⑦ 见 C2-containers）" {
        #     include *
        #     exclude "relationship.tag==Planned"
        #     exclude "live -> preTradeRisk"
        #     exclude "live -> postTradeRisk"
        #     exclude "live -> execution"
        #     exclude "execution -> live"
        #     exclude "backtesting -> execution"
        #     exclude "postTradeRisk -> backtesting"
        #     exclude "live -> broker"
        #     exclude "strategy -> strategyData"
        #     autoLayout lr
        #     properties {
        #         # path is relative to build/diagrams/, where the .puml files are rendered
        #         "plantuml.includes" "../../docs/C4_Architecture/render/layout-elk.puml"
        #     }
        # }

        deployment fbs "AWS-IBKR" "C2-deployment-ibkr" "C2 部署图：AWS 定时运行，券商 IBKR（共 2 个 Docker 容器：临时的 fbs-live task + 常驻的 ib-gateway service）｜{steps}｜每轮先 ㉔-㉗ 核对上一轮，再 ⑧-㉓ 本轮调仓（设计，尚未实现；现在 performance 收盘后单独运行）；①-⑦ 见 C2-containers" {
            include *
            exclude "relationship.tag==Planned"
            exclude "live -> preTradeRisk"
            exclude "live -> execution"
            exclude "live -> records"
            exclude "execution -> live"
            exclude "backtesting -> execution"
            exclude "postTradeRisk -> backtesting"
            exclude "live -> broker"
            exclude "strategy -> strategyData"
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
            element "Planned" {
                border dashed
                background #e6e6e6
                color #555555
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
                color #637939
            }
            relationship "Step02" {
                color #843c39
            }
            relationship "Step03" {
                color #3182bd
            }
            relationship "Step04" {
                color #7b4173
            }
            relationship "Step05" {
                color #d6616b
            }
            relationship "Step06" {
                color #31a354
            }
            relationship "Step07" {
                color #e6550d
            }
            relationship "Step08" {
                color #1f77b4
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
                color #0e8fa0
            }
            relationship "Step15" {
                color #8c8c00
            }
            relationship "Step16" {
                color #1f77b4
            }
            relationship "Step17" {
                color #2ca02c
            }
            relationship "Step18" {
                color #e06c00
            }
            relationship "Step19" {
                color #9467bd
            }
            relationship "Step20" {
                color #8c564b
            }
            relationship "Step21" {
                color #d62728
            }
            relationship "Step22" {
                color #c2489f
            }
            relationship "Step23" {
                color #b8860b
            }
            relationship "Step24" {
                color #8c8c00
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
            relationship "Planned" {
                style dashed
                color #999999
            }
        }
    }
}
