/*
 * Oxford Street - C4 model (Structurizr DSL)
 *
 * Source of every diagram in docs/architecture/System_architecture/. Edit this file, then run
 *     make diagrams
 * to regenerate the SVGs (Structurizr CLI -> PlantUML -> SVG).
 *
 * Views (file name = view key; C1-C4 = C4 model level). C1 / C2 SVGs sit in this folder; each container's
 * C3 and C4 SVGs sit together in a folder named after it (etl/C3-etl.svg + etl/C4-etl.svg, live/ also has
 * C3-live-rebalance.svg):
 *   C1-context            people, this system, external systems
 *   C2-containers         runnable parts, shared libraries, data stores; drawn as two views in one SVG (side-by-side.py):
 *                         C2-containers-write (every arrow except reads from the stores) above C2-containers-read
 *                         (the arrows that read from the two stores), one key table on the right
 *   Deployment-ibkr    same, paper.broker: ibkr (Docker containers: oxs-live task + always-on ib-gateway task kept running by an ECS service; the backtest runs on the Quant Developer's machine)
 *   Note: a C4 "container" (box inside a deployment node) is a Python package, not a Docker container;
 *   the Docker containers are the "ECS ..." deployment nodes, one container each.
 *   C3-<container>        one per container: one box = one code file (what it does, in what order), grouped by
 *                         responsibility, each group named after the steps it runs, in business order; fill = code
 *                         status, badge = deployment status (tags at the end of the model, legend in render/arrows.py)
 *   C3-live-rebalance     one `oxs.live rebalance` run, as a sequence diagram
 *   C4-<container>        not in this workspace: render/code-diagrams.py draws one per C3 from the .py files
 *                         (the same files, with their public functions and classes and the imports between them)
 *
 * Conventions:
 *   C1 / C2 boxes are named by what they do, never by file name. A C3 box is named by its file's path in the
 *   container's folder; function names are in C4 only.
 *   Tag "Library" = shared code, never run on its own (dashed border).
 *   Tag "Aside" = unnumbered link between containers, left out of C1 / C2 and the busier C3 views.
 *   Every box and arrow is the decided design; what the code does not do yet is listed in docs/next_update/src_update/.
 *   Only C3 marks the code status: no tag = implemented, "Partial" = in use, part of the design not done yet (yellow),
 *   "Planned" = decided, no code file yet (grey dashed), "TBD" = how to do it is not confirmed (orange dotted); and the
 *   deployment status: "Deployed" [prod·paper], "NotDeployed" [未部署], "LocalOnly" [只在本机].
 *   Steps: C1, C2 and C3 share one numbering (①-㉗) and one text per step, numbered in execution order
 *   (①-⑥ by hand before going live; rebalance ⑦-⑬, ⑯-㉔ before the close on rebalance days, performance ㉕-㉗
 *   after the close every trading day; backtest ⑭-⑮ is a command of its own, run by hand by the Quant Developer
 *   at any time, no account needed; its report is read before going live; Daily Sim ⑭-⑮ runs the same backtest every trading day from the
 *   go-live day on and saves that day only: live and simulation never call each other); ㉘ / ㉙ start
 *   and end of every ECS task, ㉚ local copies. The D diagrams use the same numbers with the same meaning
 *   (render/steps.py checks it, and docs/architecture/Data_architecture/registry.md R4 lists them). A C3 arrow reads
 *   "<C2 step text>｜<what happens inside the container>" and carries the same StepNN tag (same colour) as at C2.
 *   ⑭ and ⑮ belong to two requests: write "⑭[backtest] ..." or "⑭[daily_sim] ..." (⑩, ⑪ of the nightly task: "⑩[data_update] ..."); the arrow shows ⑭.
 *   The key table has one block for research and one per D4.1 task; a step or an unnumbered arrow of several tasks
 *   ("㉙[rebalance,performance] ...", "[data_update] ...") gets a row in each. Unnumbered arrows of C1 / C2 must name their tasks.
 *   One effect per item: separate effects with "；", in execution order; the key table numbers them (1), (2), ... on
 *   their own lines, the "｜<detail>" parts last.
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
        # QuantConnect: research and backtests of rule / factor strategies; IBKR TWS: trading, and the only data source so far (box dp)
        qc = softwareSystem "QuantConnect" "量化研究平台\n研究、回测策略（规则策略、因子策略）" "External"
        qcDp = softwareSystem "QuantConnect Data Provider API" "QuantConnect 的行情与基本面数据" "External"
        dp = softwareSystem "Oxford Street Data Provider" "(1) IBKR" "External"
        broker = softwareSystem "IBKR TWS" "盈透证券（IBKR）平台\n交易：经 TWS / IB Gateway 下单\npaper trading 和 live 账户" "External"

        # IBKR usernames: prod and dev are two IBKR accounts of two people, each with its own master username and its only
        # paper account (IBKR allows one each); one username per purpose; shown in C1 and C2 only
        group "prod 环境：Account Owner 的 IBKR 账户\n（同一用户名同时只能登录一处）" {
            masterUser = element "prod master 用户名" "IBKR 用户名" "主用户：出入金、创建其他用户名并分配权限、账户设置" "Username"
            apiUser = element "自动交易用户名" "IBKR 用户名" "IB Gateway 专用，策略自动下单" "Username"
            tradingUser = element "手动交易用户名" "IBKR 用户名" "TWS 手动调仓、撤单" "Username"
            readUser = element "只读用户名" "IBKR 用户名" "TWS 盯盘，不能下单" "Username"
        }

        # ----------------------------------------------------------- the system
        oxs = softwareSystem "Oxford Street" "数据ETL · 回测 · 实盘交易" {

            group "/src/oxs" {
            strategy = container "策略包" "每个策略一个文件夹\n1：策略配置\n2：原始数据ETL配置\n3：策略数据读取配置\n4：每日权重计算" "Python package"

            etl = container "数据ETL" "⑩ 从数据商下载原始数据\n⑪.1 原样保存（bronze）\n⑪.2 建证券主表\n⑪.3 标准化（不落盘）\n⑪.4 写公有 gold\n⑪.5 算共享特征（只在 data_update）\n②.1-②.2 下载 Fed 新闻（只在 data_update_fed）\n\noxs-live 调仓前增量\noxs-data-update 休市后增量（第一次即全量）" "Python package"

            simulation = container "仿真交易" "和实盘交易对标：只用历史数据，不需要账户，两边互不调用\n1：Backtest 回测（手动）\n写回测报告、每日回测收益\n2：Daily Sim 每日仿真（自动）\n只写当天的仿真盈亏、仿真持仓" "Python CLI"

            live = container "实盘交易" "命令行\n1：rebalance 实盘调仓（定时）\n2：performance 实盘表现评估（定时）" "Python CLI"

            preTradeRisk = container "Pre-trade 风控" "下单前检查，不通过就不下单\n1：算单前：核对上一轮订单（撤单、写账本），再查数据、权重、账户\n2：算出订单后：整数手订单" "Python library" "Library"

            postTradeRisk = container "Post-trade 风控" "每个交易日收盘后（实盘表现评估请求）\n1：成交质量：成交价 vs 收盘价、滑点\n2：策略每日盈亏、收益归因（实盘减仿真）\n3：写表现评估报告" "Python library" "Library"

            execution = container "订单生成与提交" "1：调仓权重 → 整数手订单\n2：去重后提交给券商" "Python library" "Library"

            research = container "策略研究" "研究阶段用的函数，实盘不调用" "Python library" "Library"

            }

            # Stores on S3, drawn outside the code; 策略数据 = strategy/{name}/ (records/, _meta/, config and code copies); market data is only in 共享数据
            group "AWS S3 · Oxford Street 云数据 · s3://oxs-s3-bucket-1213/" {
            records = container "策略数据" "1：records/ 运行记录\n调仓请求记录 JSON\n回测报告 PDF、每日回测收益\n仿真盈亏、仿真持仓\n表现评估报告 PDF\n策略每日盈亏、收益归因\nIBKR 订单、成交、净值账本\n持仓快照\n2：_meta/ 任务锁、运行审计\n3：策略配置和代码的副本\n4：deployments/{id}/ 每个 deployment 的\nrecords/、_meta/\n5：accounts/{账户}/_meta/ 账户锁、账户 fence" "Files" "Store"
            sharedData = container "共享数据" "1：providers/ 供应商数据\n原始数据 bronze、下载记录\n供应商目录、字段映射\n运行审计\n2：gold/ 公有 gold\n证券主表、代码有效期、日线\n清洗记录、写锁\n3：feature/ 共享特征\n特征值、特征记录\n4：research/ 新闻目录、新闻摘要\n经济假设、评审记录、运行审计" "Files" "Store"
            }
        }

        # ID padding, drawn in no view: 31 unused elements that keep the arrow order, and so the layout, of C1 / C2 as it
        # was when the C3 components were still declared above this line. Never change their number.
        idPad1 = element "ID 占位 1"
        idPad2 = element "ID 占位 2"
        idPad3 = element "ID 占位 3"
        idPad4 = element "ID 占位 4"
        idPad5 = element "ID 占位 5"
        idPad6 = element "ID 占位 6"
        idPad7 = element "ID 占位 7"
        idPad8 = element "ID 占位 8"
        idPad9 = element "ID 占位 9"
        idPad10 = element "ID 占位 10"
        idPad11 = element "ID 占位 11"
        idPad12 = element "ID 占位 12"
        idPad13 = element "ID 占位 13"
        idPad14 = element "ID 占位 14"
        idPad15 = element "ID 占位 15"
        idPad16 = element "ID 占位 16"
        idPad17 = element "ID 占位 17"
        idPad18 = element "ID 占位 18"
        idPad19 = element "ID 占位 19"
        idPad20 = element "ID 占位 20"
        idPad21 = element "ID 占位 21"
        idPad22 = element "ID 占位 22"
        idPad23 = element "ID 占位 23"
        idPad24 = element "ID 占位 24"
        idPad25 = element "ID 占位 25"
        idPad26 = element "ID 占位 26"
        idPad27 = element "ID 占位 27"
        idPad28 = element "ID 占位 28"
        idPad29 = element "ID 占位 29"
        idPad30 = element "ID 占位 30"
        idPad31 = element "ID 占位 31"

        # ------------------------------------------------- C1 relationships
        # Numbers = order of the steps, shared with the C2 container view. No file names at C1 / C2.
        # Arrows show data flow: GET points from the API to the reader, POST from the sender to the API.
        qr -> qc "②.8 研究和回测代码 >> 在 QuantConnect 研究、回测策略（规则策略、因子策略）" "" "Step02"
        # ③ and ⑤ start at the Quant Researcher, who ports the code by hand in the development phase (QuantConnect sends nothing)
        qr -> oxs "③ 策略通用函数 >> 移植到 src/oxs/research/" "" "Step03"
        qcDp -> qc "① 行情与基本面数据 >> 在 QuantConnect 上研究、回测" "" "Step01"
        qc -> dp "④ 表现好的策略需要的数据清单 >> 确定并购买这些数据" "" "Step04"
        qr -> oxs "⑤ 表现好的策略 >> 移植到 strategy/" "" "Step05"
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
        dp -> oxs "⑩ GET 期货合约信息和日线 >> 增量下载缺的原始数据 bronze；通过 ETL 管道生成清洗数据 gold / ⑩[data_update] GET 期货合约信息和日线 >> 按表增量下载，重下最近 3 天以补上供应商的修订；只把这次下载和还没写进 gold 的 bronze 合并进 gold（第一次运行即全量）" "TWS API socket（ib_async）" "Step10"
        broker -> oxs "⑧ GET 时钟和交易日历 >> 判断今天是不是调仓日，不是就结束 / ⑯.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交 / ⑯.2 撤单请求 >> 撤掉上一轮仍未成交的本策略订单；只撤 client_order_id 前缀是本策略的单，不动人工下的单 / ⑰ GET 账户、持仓、最新价、可借券 >> 取撤单之后的账户快照；交给 Pre-trade 检查账户；交给订单生成算订单 / ㉕.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交 / ㉕.2 撤单请求 >> 撤掉上一轮仍未成交的本策略订单；只撤 client_order_id 前缀是本策略的单，不动人工下的单 / ㉕.4 GET 账户净值和收盘价 >> 净值追加写进 IBKR 净值账本" "TWS API socket（ib_async）" "Step08"
        oxs -> broker "㉓ 整数手订单 >> 提交订单（只在 --submit 时，干跑跳过）；由 order_submit.py 经 brokers/ 发出" "TWS API socket（ib_async）" "Step23"

        # ------------------------------------------------- C2 relationships
        # Arrows show data flow, numbered in order.
        qr -> research "③ 策略通用函数 >> 移植到 src/oxs/research/" "" "Step03"
        qr -> strategy "⑤ 表现好的策略 >> 移植到 strategy/" "" "Step05"
        qd -> live "⑥ 上线 / 下线指令 >> 策略实盘交易上线 / 下线｜上线前先看 ⑮ 的回测报告" "" "Step06"
        sharedData -> etl "⑨ 已有数据、下载记录 >> 看下载记录；识别出本次交易策略缺失的数据 / ⑨[data_update] 已有数据、下载记录 >> 看下载记录；找出每张表上次下载到哪天，从那里接着下" "" "Step09"
        dp -> etl "⑩ GET 期货合约信息和日线 >> 增量下载缺的原始数据 bronze；通过 ETL 管道生成清洗数据 gold｜只下本策略缺的数据，日内调仓也可以 / ⑩[data_update] GET 期货合约信息和日线 >> 按表增量下载，重下最近 3 天以补上供应商的修订；只把这次下载和还没写进 gold 的 bronze 合并进 gold（第一次运行即全量）" "TWS API socket（ib_async）" "Step10"
        etl -> sharedData "⑪.1 原始数据（bronze）、下载记录 >> 原样保存｜写进 providers/{provider}/bronze/ / ⑪.2 期货合约信息 >> 建证券主表｜写进 gold/instrument、gold/instrument_identifier / ⑪.4 公有 gold >> 先加写锁；按主键合并，值变了加新版本｜供策略读取 / ⑪.5 共享特征 >> 由公有 gold 按时点算出，多个策略共用｜只在 data_update 里算；写进 feature/" "" "Step11"
        sharedData -> strategy "⑫.2 公有 gold（价格表）、共享特征 >> 直接读公有 gold；按品种池和 data_as_of 过滤；作为策略包算每日权重的输入" "" "Step12"
        strategy -> live "⑬ 每日权重 >> 交给实盘交易，用来调仓" "" "Step13"
        broker -> live "⑧ GET 时钟和交易日历 >> 判断今天是不是调仓日，不是就结束｜连接后把上一交易日的收盘净值追加写进 IBKR 净值账本 / ⑰ GET 账户、持仓、最新价、可借券 >> 取撤单之后的账户快照；交给 Pre-trade 检查账户；交给订单生成算订单｜下单前的持仓和价格追加写进持仓快照 / ㉕.4 GET 账户净值和收盘价 >> 净值追加写进 IBKR 净值账本｜同时 GET 收盘后的持仓，和收盘价一起追加写进持仓快照" "TWS API socket（ib_async）" "Step08"
        # ⑰ the account snapshot live fetched, handed on to the pre-trade weight check
        live -> preTradeRisk "⑰ GET 账户、持仓、最新价、可借券 >> 取撤单之后的账户快照；交给 Pre-trade 检查账户；交给订单生成算订单" "" "Step17"
        strategy -> simulation "⑭[backtest] 全部历史价格（gold）、每日权重（策略包） >> 加载策略包，校验策略配置；用策略包的取数代码只读公有 gold，算每日权重；跑全部历史（从 backtest_start 到最近一个已收盘交易日）；算每日回测收益 / ⑭[daily_sim] 更新到当天的历史价格（gold）、用当天代码算的每日权重（策略包） >> 从策略上线日起，用当天代码只读公有 gold，算每日权重；和 Backtest 同一个引擎跑一遍；只取当天的结果" "" "Step14"
        sharedData -> simulation "⑭[backtest] 全部历史价格（gold）、每日权重（策略包） >> 加载策略包，校验策略配置；用策略包的取数代码只读公有 gold，算每日权重；跑全部历史（从 backtest_start 到最近一个已收盘交易日）；算每日回测收益 / ⑭[daily_sim] 更新到当天的历史价格（gold）、用当天代码算的每日权重（策略包） >> 从策略上线日起，用当天代码只读公有 gold，算每日权重；和 Backtest 同一个引擎跑一遍；只取当天的结果" "" "Step14"
        simulation -> records "⑮[backtest] 回测报告 PDF、每日回测收益 >> 存进运行记录｜写在本机的 records/，不上传 S3；上线前必须看过回测报告 / ⑮[daily_sim] 当天的仿真盈亏、仿真持仓 >> 追加进运行记录，已有就不改；给 performance 做收益归因｜列和策略每日盈亏、持仓快照相同" "" "Step15"
        live -> preTradeRisk "⑱ 数据、信号日调仓权重、账户、上一轮核对结果（未成交订单已撤） >> 检查，任何一项不通过就整次停下" "" "Step18"
        preTradeRisk -> execution "⑲ 通过检查的调仓权重 >> 算整数手订单" "" "Step19"
        execution -> preTradeRisk "⑳ 整数手订单 >> 检查订单数、单笔金额、换手不超上限" "" "Step20"
        preTradeRisk -> execution "㉑ 通过检查的整数手订单 >> 判断能否提交（enabled、开盘、下单截止前）" "" "Step21"
        execution -> broker "㉓ 整数手订单 >> 提交订单（只在 --submit 时，干跑跳过）；由 order_submit.py 经 brokers/ 发出" "TWS API socket（ib_async）" "Step23"
        live -> records "㉔ 调仓请求记录 JSON >> 存进运行记录；performance 从中找策略上线第一天" "" "Step24"
        # ㉔ as 订单生成与提交 -> 运行记录 is only shown in Deployment-ibkr (in code runner.py writes the JSON);
        # deployment views cannot draw instance -> instance arrows, so it is defined here and excluded from the other views
        execution -> records "㉔ 调仓请求记录 JSON >> 存进运行记录；performance 从中找策略上线第一天" "" "Step24"
        broker -> preTradeRisk "⑯.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交 / ⑯.2 撤单请求 >> 撤掉上一轮仍未成交的本策略订单；只撤 client_order_id 前缀是本策略的单，不动人工下的单 / ⑯.3 上一轮订单的最新状态、成交 >> 追加写进 IBKR 订单账本、成交账本 / ㉕.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交 / ㉕.2 撤单请求 >> 撤掉上一轮仍未成交的本策略订单；只撤 client_order_id 前缀是本策略的单，不动人工下的单 / ㉕.3 上一轮订单的最新状态、成交 >> 追加写进 IBKR 订单账本、成交账本" "TWS API socket（ib_async）" "Step16"
        # ㉖.4 is shown in C2-containers and Deployment-ibkr (ledger history reaches post-trade through the live runner);
        # deployment views cannot draw instance -> instance arrows, so it is defined here
        live -> postTradeRisk "㉖.4 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 >> 从运行记录读持仓快照；Post-trade 风控核对成交质量；按持仓和成交算策略每日盈亏；做收益归因（实盘减仿真）" "" "Step26"
        postTradeRisk -> records "㉖.2 IBKR 订单账本、成交账本 >> 得到上线以来的订单成交和手续费｜算出策略每日盈亏；存进运行记录，每次重算覆盖 / ㉖.4 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 >> 从运行记录读持仓快照；Post-trade 风控核对成交质量；按持仓和成交算策略每日盈亏；做收益归因（实盘减仿真）｜收益归因存进运行记录，每次重算覆盖 / ㉗ 表现评估报告 PDF >> 存进运行记录" "" "Step27"
        records -> execution "㉒ IBKR 订单账本 + IBKR 当前订单 >> 下单前去重：已在其中的 client_order_id 跳过不发" "" "Step22"
        records -> live "㉖.1 调仓请求记录 JSON >> 找策略上线第一天（最早一次真正下单的 exec_session）；成交核对、每日仿真、收益归因都从这天开始 / ㉖.2 IBKR 订单账本、成交账本 >> 得到上线以来的订单成交和手续费 / ㉖.3 仿真盈亏、仿真持仓 >> 和同一天的实盘对比；做收益归因（当天的仿真一般下一个交易日才有）；performance 自己不跑回测和仿真 / ㉖.4 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 >> 从运行记录读持仓快照；Post-trade 风控核对成交质量；按持仓和成交算策略每日盈亏；做收益归因（实盘减仿真）" "" "Step26"
        # calls, not data flows (tag "Call", dark grey dotted, unnumbered): 实盘交易 drives the three libraries;
        # Pre-trade 风控 and 订单生成与提交 never call each other (the numbered ⑲-㉑ arrows are data handed over by live)
        live -> preTradeRisk "[rebalance] 调用 >> 算单前检查、算出订单后检查" "Python 调用" "Call"
        live -> execution "[rebalance] 调用 >> 算整数手订单、去重后提交" "Python 调用" "Call"
        live -> postTradeRisk "[performance] 调用 >> 算成交质量、策略每日盈亏、收益归因，写表现评估报告" "Python 调用" "Call"
        # planned, no code yet (src/oxs/simulation/README.md 05. Current Status & Roadmap): grey dashed
        simulation -> preTradeRisk "权重调整规则 >> 回测和 Pre-trade 用同一套（计划，还没有代码）" "" "Aside,Planned"
        research -> simulation "评价指标 >> 回测复用研究的评价指标（计划，还没有代码）" "" "Aside,Planned"

        # ------------------------------------------------- C3 files
        # One component = one code file: its name is the file's path inside the container's folder, its text one
        # sentence on what the file does. Groups are the parts of the container; C4 draws the same groups and files with
        # their functions (render/code-diagrams.py reads them from here and stops if a file is missing or gone).
        # Tag "Planned" = decided but not written yet: grey dashed box, named by what it will do.
        # Written after the C1 / C2 relationships: Structurizr numbers everything in file order and C1 / C2 are laid
        # out in that order, so adding or removing a file here leaves them unchanged.
        !element strategy {
            group "⑦ 策略配置" {
                config = component "config.yaml" "资产集、调仓频率、回看长度、样本划分、参数、风控上限；\n可选：回撤降仓、成本假设、收益归因、共享特征\n（不填就不启用）" "YAML"
            }
            group "⑫.1-⑫.2 数据获取" {
                dataPy = component "data.py" "调用数据ETL 补齐缺失数据，\n再从公有 gold 读本策略品种池的价格表\n（按 data_as_of 过滤，不落盘）" "Python"
            }
            group "⑬ 权重计算" {
                weightsPy = component "weights.py" "用价格表和策略参数算每个交易日的目标权重；\n限价单还给出限价" "Python"
            }
        }
        !element etl {
            group "⑨-⑪.1 原始数据下载" {
                download = component "provider/ibkr/extract.py" "⑩ 从 IBKR 下载合约信息和日线；\n⑪.1 原样存成 bronze，附下载记录；\n也负责读回已下载的文件" "Python, ib_async"
            }
            group "⑪.2-⑪.4 数据清洗" {
                pipeline = component "provider/ibkr/pipeline.py" "串起 ⑨-⑪.5：\n看下载记录找出缺的数据、下载、清洗、写 gold，\ndata_update 里再算共享特征；\noxs-data-update 的入口" "Python"
                instruments = component "provider/ibkr/instruments.py" "⑪.2 用合约信息建证券主表和代码有效期；\n连续合约的 instrument_id、品种池的交易所日历" "Python"
                unify = component "unify.py" "⑪.3 字段改成标准名，日期换成收盘时间戳（UTC）" "Python, CSV"
                gold = component "gold.py" "⑪.4 先加写锁；按主键合并，\n值变了加新版本（known_from），写 Parquet 和同名 .json；\n也负责按 data_as_of 读" "Python"
            }
            group "⑪.5 共享特征" {
                features = component "feature.py" "⑪.5 只在 data_update 里，写完公有 gold 之后：\n按各策略 config.yaml 的定义算共享特征，\n相同的定义只算一次，写进 feature/；\n也负责给 data.py 读" "Python"
            }
            group "文件布局" {
                layout = component "paths.py" "bronze、gold、feature 的目录和文件名规则" "Python"
            }
        }
        !element simulation {
            group "⑭-⑮ Backtest 运行流程" {
                simCli = component "__main__.py" "命令行入口：python -m oxs.simulation backtest / daily-sim {name}" "Python"
                backtestRun = component "backtest_run.py" "一次回测的步骤：\n读到最近一个已收盘交易日的公有 gold（不下载、不连 IBKR），\n算每日权重，交给仿真引擎，写报告和每日回测收益" "Python"
                simReturns = component "backtest_returns.py" "把每日回测收益写成 backtest-returns.csv" "Python"
            }
            group "⑭-⑮ Daily Sim 运行流程" {
                dailySimRun = component "daily_sim.py" "每个交易日自动运行，从策略上线日起：\n和 Backtest 同样的步骤、同一个引擎；\n只保存当天的仿真盈亏、仿真持仓，已有就不改" "Python"
            }
            group "⑭ 仿真引擎" {
                engine = component "simulation_engine.py" "Backtest 和 Daily Sim 共用：t 日信号，t+1 按策略的订单类型成交\n（市价 = 开盘价，moc = 收盘价，限价 = 碰到限价才成交）；\n算每日收益，按 config.yaml 的 costs 扣手续费和滑点；\n和实盘用同一个调仓日历" "Python"
            }
            group "⑮ 仿真报告" {
                backtestReport = component "simulation_report.py" "把回测收益画成 PDF：\n回测曲线、回撤、IS / Embargo / OOS 指标；\n上线前由人看" "Python, matplotlib"
                sampleSplit = component "sample_split.py" "把回测区间分成 IS / Embargo / OOS" "Python"
                simMetrics = component "performance_metrics.py" "年化收益、波动、Sharpe、最大回撤" "Python"
                simTable = component "report_table.py" "在 PDF 里画表格" "Python, matplotlib"
            }
        }
        !element live {
            group "⑥ 命令行入口" {
                cli = component "__main__.py" "解析命令和参数，交给对应的运行流程" "Python"
            }
            group "运行流程" {
                runner = component "runner.py" "每个命令的步骤：\nrebalance 按顺序调用 pre-trade 风控（先核对上一轮订单）、\n订单生成与提交；\nperformance 调用上一轮订单核对、post-trade，\n另读已保存的仿真盈亏、仿真持仓；\n都不跑回测和仿真" "Python"
                liveReturns = component "backtest_returns.py" "读回测保存的每日收益（backtest-returns.csv），\n给 performance 对比；每日仿真做好后删掉" "Python"
                simResults = component "simulation_results.py" "读每日仿真保存的仿真盈亏、仿真持仓\n（sim-pnl.csv、sim-positions.csv），给收益归因" "Python"
            }
            group "⑥ deployment 登记" {
                deploymentsPy = component "deployments.py" "⑥ deployment 登记 strategy/deployments.yaml：\n创建、激活、暂停、恢复、停止、关闭；\n一个账户同一时间一个 deployment；\n每次任务开始核对状态和账户 fence" "Python"
            }
            group "⑧、⑯.1-⑯.3、⑰、㉓、㉕.1-㉕.4 券商接口" {
                brokerInit = component "brokers/__init__.py" "按 paper.broker 选券商并连接；支持的券商和订单类型" "Python"
                brokerPy = component "brokers/ibkr.py" "唯一连接 IBKR 的地方（经 IB Gateway）：\n账户、持仓、价格、下单、撤单；\n同时读写 IBKR 订单账本、成交账本、净值账本、持仓快照" "Python, ib_async"
            }
        }
        !element preTradeRisk {
            group "⑯.1-⑯.3 上一轮订单核对" {
                prevOrders = component "previous_round.py" "rebalance 算出每日权重之后、performance 开头都运行：\n查上一轮本策略订单，撤掉仍未成交的\n（只撤 client_order_id 前缀是本策略的单）；\n撤单后仍有挂单就不让调仓，未成交比例只写进记录" "Python"
            }
            group "⑱ 调仓权重检查" {
                dataFresh = component "data_freshness.py" "数据不为空，且包含信号日" "Python"
                weightCheck = component "weight_limits.py" "权重不超过 gross / net / 单个品种 / 做空上限" "Python"
                accountCheck = component "account_status.py" "账户正常，策略资金不超过账户净值" "Python"
            }
            group "⑳ 整数手订单检查" {
                orderCheck = component "order_limits.py" "订单数、单笔金额、换手率不超上限" "Python"
                marginCheck = component "margin_limits.py" "下单后的初始保证金不超上限\n（IBKR what-if 估算，不会真的下单）" "Python"
            }
        }
        !element postTradeRisk {
            group "㉖.2、㉖.4 成交核对" {
                fills = component "fills.py" "每笔订单的成交数量、成交价 vs 收盘价、滑点" "Python"
                strategyPnl = component "strategy_pnl.py" "按持仓和成交算策略每日盈亏（不用账户净值）" "Python"
            }
            group "㉖.4 收益归因" {
                attribution = component "attribution.py" "同一天的实盘收益减仿真收益，差额拆成：\n成交价差、手续费、未成交、整数手取整、换月、剩余项；\n拆哪几项、滚动天数和阈值由 config.yaml 的 attribution 定" "Python"
            }
            group "㉗ 表现评估报告" {
                liveReport = component "live_report.py" "写 PDF：实盘收益、成交质量、收益归因" "Python, matplotlib"
                postMetrics = component "performance_metrics.py" "年化收益、波动、Sharpe、最大回撤" "Python"
                postTable = component "report_table.py" "在 PDF 里画表格" "Python, matplotlib"
            }
            group "回撤降仓（rebalance 调用）" {
                drawdown = component "drawdown.py" "rebalance 调用：按实盘每日盈亏算回撤，\n达到阈值后全部目标权重按比例缩小；\n阈值、比例、恢复线由 config.yaml 的 drawdown 定，\n不填就不启用" "Python"
            }
        }
        !element execution {
            group "调仓日历" {
                rebalanceSessions = component "rebalance_sessions.py" "按 rebalance.days（D / W / M）判断哪天调仓，\n实盘和回测共用" "Python"
                rebalanceTimes = component "rebalance_schedule.py" "一天里的调仓时间点：这次运行属于哪个时间点；\n生成 EventBridge 定时表达式" "Python"
            }
            group "⑲ 订单生成" {
                futures = component "futures_contracts.py" "每个品种当前该交易哪个到期月合约；快到期就换月" "Python"
                tradable = component "tradable_assets.py" "去掉不能交易或不能做空的品种" "Python"
                orderPlan = component "order_plan.py" "目标权重 → 整数手订单（含换月的平仓和开仓），算换手；\n限价单按最小价格变动取整" "Python"
            }
            group "成本估算" {
                costEstimate = component "cost_estimate.py" "下单前估算每笔订单的手续费和滑点，\n写进调仓请求记录，不拦单；\n假设由 config.yaml 的 costs 定，不填就不估算" "Python"
            }
            group "㉒-㉓ 订单提交" {
                orderSubmit = component "order_submit.py" "能否提交（enabled、开盘、下单截止前）；\n按 client_order_id 去重后逐笔提交，临时错误重试" "Python"
            }
        }
        !element research {
            group "③ 因子算子" {
                factorOps = component "factor/operators.py" "构造因子用的时间序列和截面算子：\n滞后、滚动最小 / 最大 / 均值、滚动相关、条件选择等，\n输入输出都是 日期 × 品种 的宽表" "Python, numba"
            }
            group "③ 样本收益" {
                sampleReturns = component "sample/returns.py" "从收盘价算前向收益和按目标波动率调整后的收益，\n作为评价因子的标签" "Python"
            }
            group "③ 因子评价" {
                factorEval = component "eval/cs/metrics.py" "Rank IC、分组收益、Fama-MacBeth、IC 衰减、换手、尾部风险" "Python"
            }
            group "因子组合" {
                factorCombo = component "combination_factor/combine.py" "每个因子先按截面排名或 z-score 标准化，\n再加权平均成一个信号" "Python"
            }
        }

        # ------------------------------------------------- C3 relationships
        # Same data flow, step numbers, step text and colours (Step tags) as C1 / C2, one level down:
        # "<C2 step text>｜<what happens inside>". Unnumbered arrows are flows inside a container (A, B, ... in the key).

        # strategy package: ⑦ load, ⑨-⑫ data, ⑬ weights
        # C2 arrow, declared before the component arrows so they add no implied strategy -> etl:
        # strategy_example/data.py imports oxs.etl.provider.ibkr.pipeline.update and opens its own IBKR connection
        strategy -> etl "[rebalance] 本策略要用的数据（品种池、数据字段）、IBKR 连接 >> data.py 调用数据ETL 的 update()，调仓前增量更新" "Python 调用"
        config -> dataPy "资产集、数据字段 >> 决定取哪些数据"
        config -> weightsPy "策略参数 >> 算每日权重"
        config -> features "共享特征的定义 >> 决定算哪些特征"
        # the strategy package asks the ETL for its data; drawn in the C3 views only
        dataPy -> pipeline "本策略要用的数据（资产集、数据字段） >> 调用数据ETL 取数"
        sharedData -> download "⑨ 已有数据、下载记录 >> 看下载记录；识别出本次交易策略缺失的数据 / ⑨[data_update] 已有数据、下载记录 >> 看下载记录；找出每张表上次下载到哪天，从那里接着下" "" "Step09"
        gold -> dataPy "按品种池、日期和 data_as_of 过滤的日线 >> data.py 调用它读公有 gold"
        features -> dataPy "已经算好的共享特征 >> data.py 调用它读 feature/"
        download -> sharedData "⑪.1 原始数据（bronze）、下载记录 >> 原样保存｜写进 providers/{provider}/bronze/" "" "Step11"
        sharedData -> dataPy "⑫.2 公有 gold（价格表）、共享特征 >> 直接读公有 gold；按品种池和 data_as_of 过滤；作为策略包算每日权重的输入" "" "Step12"
        dataPy -> weightsPy "价格表 >> 算每日权重"
        # declared before weightsPy -> runner, so C3-strategy shows ⑬ as its own weights.py -> 实盘交易 arrow
        weightsPy -> live "⑬ 每日权重 >> 交给实盘交易，用来调仓" "" "Step13"
        weightsPy -> runner "⑬ 每日权重 >> 交给实盘交易，用来调仓" "" "Step13"

        # etl: ⑩ download, then ⑪.1-⑪.4 save, clean, write gold, ⑪.5 shared features (data_update only)
        dp -> download "⑩ GET 期货合约信息和日线 >> 增量下载缺的原始数据 bronze；通过 ETL 管道生成清洗数据 gold｜按表和过滤条件下载 / ⑩[data_update] GET 期货合约信息和日线 >> 按表增量下载，重下最近 3 天以补上供应商的修订；只把这次下载和还没写进 gold 的 bronze 合并进 gold（第一次运行即全量）" "TWS API socket（ib_async）" "Step10"
        download -> pipeline "⑪.3 原始数据（bronze） >> 标准化，按字段映射改列名；时间换成 UTC；代码换成 instrument_id（silver，不落盘）" "" "Step11"
        pipeline -> unify "⑪.3 原始数据（bronze） >> 标准化，按字段映射改列名；时间换成 UTC；代码换成 instrument_id（silver，不落盘）" "" "Step11"
        pipeline -> instruments "⑪.2 期货合约信息 >> 建证券主表" "" "Step11"
        instruments -> unify "合约信息 >> 字段改成标准名"
        # ⑪.2 and ⑪.4 are two arrows: sub-steps that share one arrow would show as ⑪.2/4
        pipeline -> gold "⑪.2 期货合约信息 >> 建证券主表" "" "Step11"
        pipeline -> gold "⑪.4 公有 gold >> 先加写锁；按主键合并，值变了加新版本" "" "Step11"
        gold -> sharedData "⑪.2 期货合约信息 >> 建证券主表｜写进 gold/instrument、gold/instrument_identifier" "" "Step11"
        gold -> sharedData "⑪.4 公有 gold >> 先加写锁；按主键合并，值变了加新版本｜只重写有变化的年分区" "" "Step11"
        gold -> features "公有 gold 的日线 >> 算共享特征"
        features -> sharedData "⑪.5 共享特征 >> 由公有 gold 按时点算出，多个策略共用｜写进 feature/" "" "Step11"
        layout -> download "bronze 的目录和文件名规则 >> 决定写到哪里"
        layout -> features "feature 的目录和文件名规则 >> 决定写到哪里、从哪里读"
        layout -> gold "gold 的目录和文件名规则 >> 决定写到哪里、从哪里读"

        # live: ⑥ command, ⑦ load, ⑧ / ⑯ / ⑰ / ㉕ broker data, ⑱ checks, ㉔ / ㉖.1 run records, ⑯.3 / ㉕ / ㉖.2 IBKR ledgers
        # (the two ledgers in records/ are read and written by the broker adapter)
        qd -> cli "⑥ 上线 / 下线指令 >> 策略实盘交易上线 / 下线｜启用 / 停用定时任务；rebalance 由 EventBridge 按调仓频率定时触发；performance 每个交易日收盘后运行" "" "Step06"
        cli -> runner "⑥ 上线 / 下线指令 >> 策略实盘交易上线 / 下线｜命令交给对应的运行流程" "" "Step06"
        cli -> deploymentsPy "⑥ 上线 / 下线指令 >> 策略实盘交易上线 / 下线｜deployment create / activate / pause / resume / stop / close" "" "Step06"
        deploymentsPy -> runner "⑥ 上线 / 下线指令 >> 策略实盘交易上线 / 下线｜任务开始时绑定 deployment 的账户、资金和文件夹；不是 active 不下单，账户 fence 不是自己不撤单、不下单" "" "Step06"
        broker -> brokerPy "⑧ GET 时钟和交易日历 >> 判断今天是不是调仓日，不是就结束｜经 IB Gateway；连接后同时 GET 上一交易日的收盘净值 / ⑯.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交 / ⑯.2 撤单请求 >> 撤掉上一轮仍未成交的本策略订单；只撤 client_order_id 前缀是本策略的单，不动人工下的单 / ⑰ GET 账户、持仓、最新价、可借券 >> 取撤单之后的账户快照；交给 Pre-trade 检查账户；交给订单生成算订单 / ㉕.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交 / ㉕.2 撤单请求 >> 撤掉上一轮仍未成交的本策略订单；只撤 client_order_id 前缀是本策略的单，不动人工下的单 / ㉕.4 GET 账户净值和收盘价 >> 净值追加写进 IBKR 净值账本" "TWS API socket（ib_async）" "Step08"
        brokerPy -> runner "⑧ GET 时钟和交易日历 >> 判断今天是不是调仓日，不是就结束｜时钟和交易日历 → 信号日和执行日" "" "Step08"
        brokerPy -> records "⑧ GET 时钟和交易日历 >> 判断今天是不是调仓日，不是就结束｜连接后把上一交易日的收盘净值追加写进 IBKR 净值账本 / ⑯.3 上一轮订单的最新状态、成交 >> 追加写进 IBKR 订单账本、成交账本 / ㉕.3 上一轮订单的最新状态、成交 >> 追加写进 IBKR 订单账本、成交账本 / ㉕.4 GET 账户净值和收盘价 >> 净值追加写进 IBKR 净值账本" "" "Step16"
        records -> brokerPy "㉖.2 IBKR 订单账本、成交账本 >> 得到上线以来的订单成交和手续费" "" "Step26"
        rebalanceSessions -> runner "调仓日历 >> 今天不是调仓日就结束"
        rebalanceTimes -> runner "当天的调仓时间点 >> 现在不在任何时间点内就结束"
        runner -> brokerInit "券商名、账户名 >> 连接券商"
        brokerInit -> brokerPy "账户名 >> 建立 IBKR 连接"
        records -> liveReturns "每日回测收益 >> 读回上次回测的结果"
        liveReturns -> runner "每日回测收益 >> performance 和实盘收益对比"
        simResults -> runner "仿真盈亏、仿真持仓 >> 交给收益归因"
        runner -> dataFresh "⑱ 数据、信号日调仓权重、账户、上一轮核对结果（未成交订单已撤） >> 检查，任何一项不通过就整次停下｜检查数据" "" "Step18,HeadLabel"
        runner -> weightCheck "⑱ 数据、信号日调仓权重、账户、上一轮核对结果（未成交订单已撤） >> 检查，任何一项不通过就整次停下｜检查信号日调仓权重" "" "Step18,HeadLabel"
        runner -> records "㉔ 调仓请求记录 JSON >> 存进运行记录；performance 从中找策略上线第一天｜每次实盘调仓请求一个文件" "" "Step24"
        records -> runner "㉖.1 调仓请求记录 JSON >> 找策略上线第一天（最早一次真正下单的 exec_session）；成交核对、每日仿真、收益归因都从这天开始" "" "Step26,HeadLabel"
        records -> simResults "㉖.3 仿真盈亏、仿真持仓 >> 和同一天的实盘对比；做收益归因（当天的仿真一般下一个交易日才有）；performance 自己不跑回测和仿真" "" "Step26"
        brokerPy -> broker "㉓ 整数手订单 >> 提交订单（只在 --submit 时，干跑跳过）；由 order_submit.py 经 brokers/ 发出｜先写进 IBKR 订单账本再发" "TWS API socket（ib_async）" "Step23"

        # simulation: Backtest started by hand, Daily Sim every trading day; ⑭ gold and weights in, ⑮ report and daily returns out
        qd -> simCli "手动触发 >> 手动运行回测命令，随时可跑"
        simCli -> backtestRun "策略名 >> 运行回测"
        simCli -> dailySimRun "策略名 >> 运行每日仿真"
        weightsPy -> backtestRun "⑭[backtest] 全部历史价格（gold）、每日权重（策略包） >> 加载策略包，校验策略配置；用策略包的取数代码只读公有 gold，算每日权重；跑全部历史（从 backtest_start 到最近一个已收盘交易日）；算每日回测收益" "" "Step14"
        weightsPy -> dailySimRun "⑭[daily_sim] 更新到当天的历史价格（gold）、用当天代码算的每日权重（策略包） >> 从策略上线日起，用当天代码只读公有 gold，算每日权重；和 Backtest 同一个引擎跑一遍；只取当天的结果" "" "Step14"
        sharedData -> backtestRun "⑭[backtest] 全部历史价格（gold）、每日权重（策略包） >> 加载策略包，校验策略配置；用策略包的取数代码只读公有 gold，算每日权重；跑全部历史（从 backtest_start 到最近一个已收盘交易日）；算每日回测收益" "" "Step14"
        sharedData -> dailySimRun "⑭[daily_sim] 更新到当天的历史价格（gold）、用当天代码算的每日权重（策略包） >> 从策略上线日起，用当天代码只读公有 gold，算每日权重；和 Backtest 同一个引擎跑一遍；只取当天的结果" "" "Step14"
        backtestRun -> engine "历史价格、每日权重 >> 算每日回测收益"
        dailySimRun -> engine "历史价格、每日权重 >> 算每日仿真收益，只取当天"
        backtestRun -> simReturns "每日回测收益 >> 写成 CSV"
        simReturns -> records "⑮[backtest] 回测报告 PDF、每日回测收益 >> 存进运行记录｜每日回测收益，每次覆盖" "" "Step15"
        dailySimRun -> records "⑮[daily_sim] 当天的仿真盈亏、仿真持仓 >> 追加进运行记录，已有就不改；给 performance 做收益归因｜列和策略每日盈亏、持仓快照相同" "" "Step15"
        engine -> backtestReport "回测收益 >> 分段算指标、画图"
        backtestReport -> records "⑮[backtest] 回测报告 PDF、每日回测收益 >> 存进运行记录｜回测报告 PDF：回测曲线、回撤、IS / OOS 指标" "" "Step15"
        sampleSplit -> backtestReport "IS / Embargo / OOS 区间 >> 分段列指标"
        simMetrics -> backtestReport "年化收益、波动、Sharpe、最大回撤 >> 写进回测报告"
        simTable -> backtestReport "表格 >> 画进回测报告"
        rebalanceSessions -> engine "调仓日历 >> 按同一个调仓日历决定哪天换仓"

        # pre-trade: ⑱ data / weights / account, ⑲ approved weights, ⑳ orders back for the order check, ㉑ approved orders
        brokerPy -> accountCheck "⑰ GET 账户、持仓、最新价、可借券 >> 取撤单之后的账户快照；交给 Pre-trade 检查账户；交给订单生成算订单｜Pre-trade 用到账户状态" "" "Step17"
        brokerPy -> marginCheck "what-if 订单估算的保证金 >> 检查保证金上限"
        weightCheck -> tradable "⑲ 通过检查的调仓权重 >> 算整数手订单｜⑱ 的检查全部通过才继续" "" "Step19"
        tradable -> orderPlan "能交易的品种的权重 >> 算整数手"
        runner -> futures "品种池、证券主表、执行日 >> 选当前交易的到期月合约"
        futures -> orderPlan "要交易的合约、合约乘数 >> 算整数手，判断换月"
        orderPlan -> orderCheck "⑳ 整数手订单 >> 检查订单数、单笔金额、换手不超上限" "" "Step20"
        orderPlan -> marginCheck "⑳ 整数手订单 >> 检查订单数、单笔金额、换手不超上限｜检查整数手订单的保证金" "" "Step20"
        orderCheck -> orderSubmit "㉑ 通过检查的整数手订单 >> 判断能否提交（enabled、开盘、下单截止前）" "" "Step21"
        marginCheck -> orderSubmit "㉑ 通过检查的整数手订单 >> 判断能否提交（enabled、开盘、下单截止前）" "" "Step21"

        # execution: ⑰ broker data, ㉒ already-sent ids in, ㉓ orders out
        brokerPy -> tradable "⑰ GET 账户、持仓、最新价、可借券 >> 取撤单之后的账户快照；交给 Pre-trade 检查账户；交给订单生成算订单｜订单生成用到可交易、可做空" "" "Step17"
        brokerPy -> orderPlan "⑰ GET 账户、持仓、最新价、可借券 >> 取撤单之后的账户快照；交给 Pre-trade 检查账户；交给订单生成算订单｜订单生成用到持仓、最新价、购买力" "" "Step17"
        records -> orderSubmit "㉒ IBKR 订单账本 + IBKR 当前订单 >> 下单前去重：已在其中的 client_order_id 跳过不发" "" "Step22"
        orderSubmit -> brokerPy "㉓ 整数手订单 >> 提交订单（只在 --submit 时，干跑跳过）；由 order_submit.py 经 brokers/ 发出｜逐笔提交" "" "Step23"
        orderPlan -> costEstimate "整数手订单 >> 下单前估算成本，写进调仓请求记录"

        # drawdown.py is the one post-trade file rebalance calls: between ⑬ and ⑱, on the P&L ㉖.2 saved
        runner -> drawdown "实盘每日盈亏（strategy-pnl.csv） >> rebalance 算实盘回撤；先缩小目标权重，再做风控检查和下单；\n文件没更新到信号日时，--submit 先跑一次 performance 再读" "" "Aside"
        drawdown -> runner "回撤和缩放比例 >> rebalance 缩小目标权重，并写进调仓请求记录 JSON；drawdown.py 自己不写文件" "" "Aside"

        # post-trade (performance, every trading day after the close): ㉖.4 in from the live runner, ㉗ live report out
        runner -> fills "㉖.4 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 >> 从运行记录读持仓快照；Post-trade 风控核对成交质量；按持仓和成交算策略每日盈亏；做收益归因（实盘减仿真）｜订单和收盘价 → 成交核对" "" "Step26"
        runner -> strategyPnl "㉖.4 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 >> 从运行记录读持仓快照；Post-trade 风控核对成交质量；按持仓和成交算策略每日盈亏；做收益归因（实盘减仿真）｜订单、手续费和收盘价 → 策略每日盈亏" "" "Step26"
        runner -> liveReport "㉖.4 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 >> 从运行记录读持仓快照；Post-trade 风控核对成交质量；按持仓和成交算策略每日盈亏；做收益归因（实盘减仿真）｜策略每日盈亏 → 表现评估报告" "" "Step26"
        runner -> attribution "㉖.4 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 >> 从运行记录读持仓快照；Post-trade 风控核对成交质量；按持仓和成交算策略每日盈亏；做收益归因（实盘减仿真）｜订单、成交、持仓快照、仿真盈亏、仿真持仓 → 收益归因" "" "Step26"
        strategyPnl -> attribution "策略每日盈亏 >> 实盘收益，减去同一天的仿真收益"
        attribution -> liveReport "收益归因 >> 写进表现评估报告"
        strategyPnl -> records "㉖.2 IBKR 订单账本、成交账本 >> 得到上线以来的订单成交和手续费｜算出策略每日盈亏；存进运行记录，每次重算覆盖" "" "Step26"
        attribution -> records "㉖.4 上线以来的订单成交、手续费、收盘价、持仓快照、仿真盈亏、仿真持仓 >> 从运行记录读持仓快照；Post-trade 风控核对成交质量；按持仓和成交算策略每日盈亏；做收益归因（实盘减仿真）｜收益归因存进运行记录，每次重算覆盖" "" "Step26"
        fills -> liveReport "每笔成交和滑点 >> 写进表现评估报告"
        postMetrics -> liveReport "年化收益、波动、Sharpe、最大回撤 >> 写进表现评估报告"
        postTable -> liveReport "表格 >> 画进表现评估报告"
        liveReport -> records "㉗ 表现评估报告 PDF >> 存进运行记录" "" "Step27"

        # research: ③ port from QuantConnect; operators build factors, sample returns are the labels, eval scores them
        qr -> factorOps "③ 策略通用函数 >> 移植到 src/oxs/research/｜构造因子的算子" "" "Step03"
        qr -> sampleReturns "③ 策略通用函数 >> 移植到 src/oxs/research/｜前向收益" "" "Step03"
        qr -> factorEval "③ 策略通用函数 >> 移植到 src/oxs/research/｜因子评价指标" "" "Step03"
        factorOps -> factorEval "因子值 >> 评价因子"
        sampleReturns -> factorEval "前向收益（标签） >> 评价因子"
        qr -> factorCombo "多个因子 >> combination_factor 组合成一个信号" "Python" "Aside"


        # ------------------------------------------------- local copies ㉚, universe ⑫.1 (added 2026-12-05)
        # Written after every other relationship so the existing ones keep their numbers (C1 stays byte-identical).
        # The nightly oxs-data-update task runs ⑨-⑪ too (incremental; the first run loads everything): the deployment view writes them "⑩[data_update]", "⑪.1[data_update]", ...
        # and the key table lists them in a block of their own.
        sharedData -> qr "㉚ gold、bronze >> 取到本机研究、排查" "" "Step30"
        sharedData -> qd "㉚ gold、bronze >> 取到本机研究、排查" "" "Step30"
        # C3: strategy package
        config -> dataPy "⑫.1 品种池有效期 >> 按日期选出当时的品种池｜universe 每个成员带 valid_from / valid_to；按日期换成 instrument_id" "" "Step12"

        # ------------------------------------------------- previous-round order check ⑯ / ㉕ (added 2026-12-08)
        # Rebalance runs it after the weights, performance at its start; same component, same ledger
        brokerPy -> prevOrders "⑯.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交 / ㉕.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交" "" "Step16"
        prevOrders -> brokerPy "⑯.2 撤单请求 >> 撤掉上一轮仍未成交的本策略订单；只撤 client_order_id 前缀是本策略的单，不动人工下的单 / ⑯.3 上一轮订单的最新状态、成交 >> 追加写进 IBKR 订单账本、成交账本 / ㉕.2 撤单请求 >> 撤掉上一轮仍未成交的本策略订单；只撤 client_order_id 前缀是本策略的单，不动人工下的单 / ㉕.3 上一轮订单的最新状态、成交 >> 追加写进 IBKR 订单账本、成交账本" "" "Step16"

        # ------------------------------------------------- task run and storage (added 2026-12-20)
        # Declared after every other container and relationship, so the existing ones keep their numbers.
        # Tag "Runtime" = the C2 arrows of this container; Deployment-ibkr draws ㉘.5 / ㉙ between the node boxes instead.
        !element oxs {
            group "/src/oxs" {
                runtime = container "任务运行与存储" "每个任务都经过它\n1：任务开始取回文件、任务结束保存文件\n2：读写本机或 S3 的文件，管理写锁\n3：写运行审计" "Python library" "Library"
            }
        }
        !element runtime {
            group "㉘.5、㉙ 任务开始和结束" {
                taskPy = component "task.py" "㉘.5 拿任务锁（deployment 拿账户锁），取回 records/；运行命令；\n㉙ 保存有变化的文件、写运行审计、删除锁，\n出错或被停止时也执行；\n只读命令不拿锁、不上传" "Python"
            }
            group "文件读写和写锁" {
                storagePy = component "storage.py" "所有文件读写的入口：\n有 OXS_S3_BUCKET 就用 S3，没有就用本机；\n只覆盖自己读过的版本；建锁、接管过期的锁" "Python, boto3"
            }
        }
        records -> runtime "㉘.5[rebalance,performance,daily_sim] 本策略上次保存的文件 >> 任务开始时取回" "" "Step28,Runtime"
        runtime -> records "㉙[rebalance,performance,daily_sim] 本策略的文件、运行审计 >> 任务结束时保存" "" "Step29,Runtime"
        runtime -> sharedData "㉙[data_update] 本策略的文件、运行审计 >> 任务结束时保存｜供应商目录有变化时写进 providers/{provider}/metadata/；运行审计写进 providers/{provider}/_meta/audit/" "" "Step29,Runtime"
        records -> storagePy "㉘.5[rebalance,performance,daily_sim] 本策略上次保存的文件 >> 任务开始时取回｜只取 records/" "" "Step28,Runtime"
        storagePy -> taskPy "㉘.5[rebalance,performance,daily_sim] 本策略上次保存的文件 >> 任务开始时取回｜先拿任务锁" "" "Step28,Runtime"
        taskPy -> storagePy "㉙ 本策略的文件、运行审计 >> 任务结束时保存｜只上传有变化的文件" "" "Step29,Runtime"
        storagePy -> records "㉙[rebalance,performance,daily_sim] 本策略的文件、运行审计 >> 任务结束时保存" "" "Step29,Runtime"
        storagePy -> sharedData "㉙[data_update] 本策略的文件、运行审计 >> 任务结束时保存｜供应商目录有变化时写进 providers/{provider}/metadata/；运行审计写进 providers/{provider}/_meta/audit/" "" "Step29,Runtime"
        live -> taskPy "要运行的命令 >> 放在任务开始和任务结束之间运行" "" "Aside"
        simulation -> taskPy "要运行的命令 >> 放在任务开始和任务结束之间运行" "" "Aside"
        etl -> taskPy "要运行的命令 >> 放在任务开始和任务结束之间运行" "" "Aside"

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
            # oxs-research (PR 9) has a group of its own, so it gets none of the arrows of the other tasks; a group is
            # not an element, so declaring it here leaves the element IDs as they were
            ibkrResearchGroup = deploymentGroup "research"

            ibkrAws = deploymentNode "Amazon Web Services" "" "AWS" {
                ibkrScheduler = infrastructureNode "EventBridge Scheduler" "每个策略的 schedule：\nrebalance 每个调仓时间点一条；\nperformance 一条，每个交易日收盘后\n（回测没有 schedule，在本机手动运行）\n上线、下线步骤见 基础设施 README 5.6" "Amazon EventBridge"
                ibkrParams = infrastructureNode "SSM Parameter Store" "standard parameter（免费）：IBKR 账户 ID、\nGateway 地址和端口、client ID（String）；\nGateway 登录的 IBKR 用户名、密码（SecureString，\nIBKR 没有 API key）" "AWS Systems Manager Parameter Store"

                # The tasks run in the public subnets of VPC oxs (no private subnet, no NAT Gateway, I1);
                # S3 and the AWS services stay outside the VPC, reached through the gateway endpoint / IGW
                ibkrVpc = deploymentNode "VPC oxs" "一个 VPC，两个 AZ 各一个 public subnet；没有 private subnet 和 NAT Gateway｜网络见 I1" "Amazon VPC" {
                    ibkrSubnet = deploymentNode "public subnet: subnet-public-a / subnet-public-b" "每个 task 每次只落在其中一个 subnet，有 public IP；inbound 由 security group 挡住｜见 I1" "public subnet（2 个 AZ）" {
                        ibkrLiveTask = deploymentNode "ECS task: oxs-live" "临时任务，EventBridge 的每个请求启动一次，每次独立运行。下面 8 个方框是同一个 Python 进程里的包，不是 8 个 container｜规格、生命周期见 I2" "Fargate ARM64, image: oxs" {
                            instances 1
                            ibkrLive = containerInstance live ibkrLiveGroup
                            containerInstance strategy ibkrLiveGroup
                            containerInstance etl ibkrLiveGroup
                            containerInstance preTradeRisk ibkrLiveGroup
                            containerInstance postTradeRisk ibkrLiveGroup
                            ibkrExecution = containerInstance execution ibkrLiveGroup
                            containerInstance runtime ibkrLiveGroup
                        }

                        # The service keeps one task running (restarts it when it stops); the task is what runs the Gateway.
                        # Drawn without its box ("Unwrapped"): the only ECS service, its facts are in the task's text
                        deploymentNode "ECS service: ib-gateway" "desired count 最多 1：task 停了就自动起一个新的｜paper 阶段只在时间窗口内为 1｜每天收盘后重启，时间见 I2" "ECS service" "Unwrapped" {
                            deploymentNode "ECS task: ib-gateway" "常驻 task，由 ECS service ib-gateway 维持：desired count 最多 1，task 停了就自动起一个新的（其他 task 都由 schedule 临时启动，没有 service）｜运行时一直保持登录（live 全天，paper 阶段时间窗口内）；每天收盘后重启｜规格、时间见 I2" "Fargate x86_64, IB Gateway" {
                                instances 1
                                gateway = infrastructureNode "IB Gateway" "IBKR 的无界面登录程序，IBC 自动登录\nprivate DNS name ib-gateway.oxs.local（见 I1）\nsecurity group sg-ib-gateway：inbound 只允许 sg-oxs-task 的 oxs task 连 4003 / 4004" "IB Gateway, IBC"
                            }
                        }

                        # The nightly incremental update (⑨ → ⑩ → ⑪.1 → ... → ⑪.5), one task per data provider: same image and 数据ETL code as oxs-live, another command;
                        # oxs-live runs the same steps incrementally before ⑫ (⑨-⑪)
                        ibkrDataTask = deploymentNode "ECS task: oxs-data-update" "image oxs，命令 data_update_{provider}；每个数据供应商一条 EventBridge schedule，每个交易日休市后增量更新｜规格、生命周期见 I2" "Fargate ARM64, image: oxs｜每日休市执行" {
                            dataUpdate = containerInstance etl ibkrDataGroup
                            containerInstance runtime ibkrDataGroup
                        }
                    }
                }

                ibkrS3 = deploymentNode "Amazon S3" "策略数据和共享数据的长期副本；IBKR 账本只存在这里｜桶的配置、恢复见 I4" "s3://oxs-s3-bucket-1213/" {
                    containerInstance records ibkrLiveGroup,ibkrSimulationGroup
                    ibkrShared = containerInstance sharedData ibkrLiveGroup,ibkrBacktestGroup,ibkrSimulationGroup
                }

                # The daily Daily Sim: what is decided is when it runs and what it writes; trigger and task definition are open (registry.md R8)
                ibkrSimulationTask = deploymentNode "daily_sim_{strategy}" "每日仿真：用当天的代码和公有 gold 跑一遍回测，只追加当天的行；不连 IBKR｜触发方式、ECS task：未定义" "ECS task：未定义｜每个交易日自动运行" "Planned" {
                    instances 1
                    containerInstance strategy ibkrSimulationGroup
                    containerInstance simulation ibkrSimulationGroup
                    containerInstance runtime ibkrSimulationGroup
                }

            }
            deploymentNode "Interactive Brokers" "" "外部服务" {
                ibkrServers = infrastructureNode "IBKR 交易服务器" "账户、持仓、行情、订单\n真钱账户每周要在 IBKR Mobile 批准一次登录（2FA，见 基础设施 README 5.6）" "IBKR"
            }
            # The backtest runs on the Quant Developer's machine, outside AWS: no ECS task, no IBKR connection, no secrets
            ibkrBacktestLocal = deploymentNode "Quant Developer 本机" "运行 python -m oxs.simulation backtest {name}；只读 S3 上的公有 gold，不连 IBKR；结果写在本机，不上传 S3" "本机 Python（uv）｜手动运行" {
                containerInstance strategy ibkrBacktestGroup
                containerInstance simulation ibkrBacktestGroup
                containerInstance runtime ibkrBacktestGroup
            }
            # The person who runs the backtest: deployment views cannot draw people, so a box without a node box
            ibkrQdNode = deploymentNode "Quant Developer" "" "人" "Unwrapped" {
                ibkrQd = infrastructureNode "Quant Developer" "手动运行回测" "Person"
            }
            # Drawn without its node box: the data provider is one box on its own (compact-labels.py, "Unwrapped")
            ibkrDpNode = deploymentNode "Oxford Street Data Provider" "" "外部服务" "Unwrapped" {
                ibkrDp = softwareSystemInstance dp ibkrLiveGroup
            }

            # ⑨-⑪[data_update] in the data update task, ㉘ / ㉙ around every oxs-live run
            # ⑨-⑪[data_update] run between the node boxes: instances in different deployment groups cannot be linked directly
            ibkrScheduler -> ibkrDataTask "㉘.1.3[data_update] 启动请求 >> EventBridge 每日休市后启动；每个数据供应商一条 schedule" "" "Infra"
            ibkrParams -> ibkrDataTask "㉘.2[data_update] 连接设置（账户 ID、Gateway 地址） >> 作为环境变量注入数据更新任务；变量名见 provider.yaml 的 connection_env；IBKR 没有 API key" "" "Infra"
            ibkrDpNode -> gateway "⑩[data_update] GET 期货合约信息和日线 >> 按表增量下载，重下最近 3 天以补上供应商的修订；只把这次下载和还没写进 gold 的 bronze 合并进 gold（第一次运行即全量）" "TWS API socket（VPC local，ib_async）" "Step10"
            # IBKR data comes through the Gateway: ⑩[data_update] here, ⑩ on the ibkrLive -> gateway line
            ibkrDataTask -> gateway "⑩[data_update] GET 期货合约信息和日线 >> 按表增量下载，重下最近 3 天以补上供应商的修订；只把这次下载和还没写进 gold 的 bronze 合并进 gold（第一次运行即全量）｜经 IB Gateway 获取" "TWS API socket（VPC local，ib_async）" "Step10,Undirected"
            ibkrS3 -> ibkrDataTask "⑨[data_update] 已有数据、下载记录 >> 看下载记录；找出每张表上次下载到哪天，从那里接着下" "" "Step09"
            ibkrDataTask -> ibkrS3 "㉙[data_update] 本策略的文件、运行审计 >> 任务结束时保存｜供应商目录有变化时写进 providers/{provider}/metadata/；运行审计写进 providers/{provider}/_meta/audit/" "" "Step29"
            ibkrS3 -> ibkrLiveTask "㉘.5[rebalance,performance] 本策略上次保存的文件 >> 任务开始时取回｜取回前先建 _meta/lock；只取 strategy/{name}/records/（含账本）；config 用 image 里的" "" "Step28"
            ibkrLiveTask -> ibkrS3 "㉙[rebalance,performance] 本策略的文件、运行审计 >> 任务结束时保存｜保存 strategy/{name}/（成功和失败都保存）；写 strategy/{name}/_meta/audit/；删除 _meta/lock" "" "Step29"

            ibkrDataTask -> ibkrSimulationTask "㉘.1.4[daily_sim] 启动请求 >> data_update 成功后启动；怎么触发：未定义" "" "Infra"
            ibkrS3 -> ibkrSimulationTask "㉘.5[daily_sim] 本策略上次保存的文件 >> 任务开始时取回" "" "Step28"
            ibkrSimulationTask -> ibkrS3 "㉙[daily_sim] 本策略的文件、运行审计 >> 任务结束时保存" "" "Step29"

            ibkrScheduler -> ibkrLive "㉘.1.1[rebalance] 启动请求 >> EventBridge 按调仓频率定时启动 / ㉘.1.2[performance] 启动请求 >> EventBridge 每个交易日收盘后启动" "" "Infra"
            ibkrQd -> ibkrBacktestLocal "㉘.1.5[backtest] 启动请求 >> Quant Developer 在本机手动运行" "" "Infra"
            ibkrParams -> ibkrLive "㉘.2[rebalance,performance] 连接设置（账户 ID、Gateway 地址） >> 作为环境变量 IBKR_*_ACCOUNT_ID / _HOST / _PORT 注入 oxs-live 任务；下单和下载数据共用；变量名见 provider.yaml 的 connection_env；IBKR 没有 API key" "" "Infra"
            ibkrParams -> gateway "㉘.3[rebalance,performance,data_update] IBKR 用户名、密码 >> 注入 ib-gateway；IBC 自动登录" "" "Infra"
            # one undirected line: ⑧ / ⑩ / ⑯ / ⑰ / ㉕ flow Gateway -> oxs through brokers/ in the live runner
            ibkrExecution -> gateway "㉓ 整数手订单 >> 提交订单（只在 --submit 时，干跑跳过）；由 order_submit.py 经 brokers/ 发出" "TWS API socket（VPC local，ib_async）" "Step23"
            ibkrLive -> gateway "⑧ GET 时钟和交易日历 >> 判断今天是不是调仓日，不是就结束｜连接后把上一交易日的收盘净值追加写进 IBKR 净值账本 / ⑩ GET 期货合约信息和日线 >> 增量下载缺的原始数据 bronze；通过 ETL 管道生成清洗数据 gold｜经 IB Gateway 获取 / ⑯.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交 / ⑯.2 撤单请求 >> 撤掉上一轮仍未成交的本策略订单；只撤 client_order_id 前缀是本策略的单，不动人工下的单 / ⑰ GET 账户、持仓、最新价、可借券 >> 取撤单之后的账户快照；交给 Pre-trade 检查账户；交给订单生成算订单｜下单前的持仓和价格追加写进持仓快照 / ㉕.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交 / ㉕.2 撤单请求 >> 撤掉上一轮仍未成交的本策略订单；只撤 client_order_id 前缀是本策略的单，不动人工下的单 / ㉕.4 GET 账户净值和收盘价 >> 净值追加写进 IBKR 净值账本｜同时 GET 收盘后的持仓，和收盘价一起追加写进持仓快照" "TWS API socket（VPC local，ib_async）" "Step08,Undirected"
            gateway -> ibkrServers "㉘.4[rebalance,performance,data_update] 登录信息、请求、订单 >> 登录 IBKR，一直保持登录；转发请求和订单；取回账户、行情、成交" "IBKR 专有协议，outbound TLS" "Infra,Undirected"
        }

        # The paper username of the prod account, and the dev IBKR account. Declared last: an element or arrow added earlier shifts the
        # IDs after it, and so the layout of C2 and C3.
        group "prod 环境：Account Owner 的 IBKR 账户\n（同一用户名同时只能登录一处）" {
            prodPaperUser = element "prod paper 用户名" "IBKR 用户名" "测试用：登录 prod 的 paper 账户，\n用真实资金前试运行，不动真实资金" "Username"
        }
        group "dev 环境：Quant Developer 的 IBKR 账户" {
            devMasterUser = element "dev master 用户名" "IBKR 用户名" "主用户：账户设置、申请 paper 账户" "Username"
            devUser = element "dev paper 用户名" "IBKR 用户名" "测试用：登录 dev 的 paper 账户，\n开发时测试下单，不动真实资金" "Username"
        }
        masterUser -> prodPaperUser "" "" "NoKey"
        qd -> prodPaperUser "" "" "NoKey"
        prodPaperUser -> broker "" "" "NoKey"
        qd -> devMasterUser "" "" "NoKey"
        devMasterUser -> devUser "" "" "NoKey"
        devMasterUser -> broker "" "" "NoKey"
        qd -> devUser "" "" "NoKey"
        devUser -> broker "" "" "NoKey"

        # C1 without the IBKR usernames (drawn in I3): Account Owner and Trader work in IBKR directly. Declared last, so the IDs above stay
        owner -> broker "" "" "NoKey"
        trader -> broker "" "" "NoKey"

        # ------------------------------------------------- C3 status (added 2026-12-25)
        # Declared last, so every element and arrow above keeps its ID and C1 / C2 keep their layout.
        # Code status (fill): no tag = implemented, "Partial" = in use but part of the design not done yet
        # (docs/next_update/src_update/), "Planned" = decided, not written, "TBD" = how to do it is not confirmed yet.
        # Deployment status (badge drawn by render/compact-labels.py): "Deployed" = AWS prod, paper account, on a
        # schedule; "NotDeployed" = runs by hand only; "LocalOnly" = on a person's machine, never deployed.
        !element config {
            tags "Deployed" "Partial"
        }
        !element dataPy {
            tags "Deployed" "Partial"
        }
        !element weightsPy {
            tags "Deployed"
        }
        !element download {
            tags "Deployed"
        }
        !element pipeline {
            tags "Deployed" "Partial"
        }
        !element instruments {
            tags "Deployed"
        }
        !element unify {
            tags "Deployed"
        }
        !element gold {
            tags "Deployed"
        }
        !element features {
            tags "Deployed" "Partial"
        }
        !element layout {
            tags "Deployed"
        }
        !element cli {
            tags "Deployed"
        }
        !element runner {
            tags "Deployed" "Partial"
        }
        !element liveReturns {
            tags "Deployed"
        }
        !element simResults {
            tags "Deployed"
        }
        !element deploymentsPy {
            tags "Deployed"
        }
        !element brokerInit {
            tags "Deployed"
        }
        !element brokerPy {
            tags "Deployed"
        }
        !element prevOrders {
            tags "Deployed"
        }
        !element dataFresh {
            tags "Deployed"
        }
        !element weightCheck {
            tags "Deployed"
        }
        !element accountCheck {
            tags "Deployed"
        }
        !element orderCheck {
            tags "Deployed"
        }
        !element marginCheck {
            tags "Deployed"
        }
        !element fills {
            tags "Deployed"
        }
        !element strategyPnl {
            tags "Deployed"
        }
        !element attribution {
            tags "Deployed" "TBD"
        }
        !element liveReport {
            tags "Deployed"
        }
        !element postMetrics {
            tags "Deployed"
        }
        !element postTable {
            tags "Deployed"
        }
        !element drawdown {
            tags "Deployed"
        }
        !element rebalanceSessions {
            tags "Deployed"
        }
        !element rebalanceTimes {
            tags "Deployed"
        }
        !element futures {
            tags "Deployed"
        }
        !element tradable {
            tags "Deployed"
        }
        !element orderPlan {
            tags "Deployed"
        }
        !element costEstimate {
            tags "Deployed"
        }
        !element orderSubmit {
            tags "Deployed"
        }
        !element taskPy {
            tags "Deployed"
        }
        !element storagePy {
            tags "Deployed"
        }
        !element simCli {
            tags "LocalOnly"
        }
        !element backtestRun {
            tags "LocalOnly"
        }
        !element simReturns {
            tags "LocalOnly"
        }
        !element engine {
            tags "LocalOnly" "Partial"
        }
        !element backtestReport {
            tags "LocalOnly"
        }
        !element sampleSplit {
            tags "LocalOnly"
        }
        !element simMetrics {
            tags "LocalOnly" "Partial"
        }
        !element simTable {
            tags "LocalOnly"
        }
        !element factorOps {
            tags "LocalOnly"
        }
        !element sampleReturns {
            tags "LocalOnly"
        }
        !element factorEval {
            tags "LocalOnly"
        }
        !element factorCombo {
            tags "LocalOnly"
        }
        !element dailySimRun {
            tags "NotDeployed"
        }

        # Decided in docs/next_update/src_update/2026_12_25_futures_onboarding_plan.md; arrows stay inside their container,
        # so C2 gets no new implied arrow
        !element etl {
            group "⑪.2-⑪.4 数据清洗" {
                tradingCalendar = component "交易日历、换月日历" "⑪.2 由合约信息的交易时段和到期日算出：\n每个品种的交易日、开收盘时间、换月日；\n给调仓日历和换月判断用" "Python" "Planned"
            }
        }
        !element live {
            group "⑧、⑯.1-⑯.3、⑰、㉓、㉕.1-㉕.4 券商接口" {
                orderTypes = component "订单类型扩展" "Stop、Stop Limit、Trailing、MIT、LIT、TIF、改单；\nBracket、OCA、Combo 只到接口和测试；\n现有策略的订单类型不变" "Python" "Planned"
            }
        }
        !element postTradeRisk {
            group "㉖.2、㉖.4 成交核对" {
                flexRecon = component "IBKR Flex 结单对账" "下载 IBKR Flex 结单（成交、手续费、持仓、净值），\n和订单账本、成交账本、净值账本逐项核对，\n差异写进对账记录" "Python" "Planned"
            }
        }
        !element execution {
            group "⑲ 订单生成" {
                protectiveOrders = component "跨轮保护性订单管理" "Stop、Bracket、OCA 等挂单跨调仓轮保留；\n和 ⑯.2 撤掉上一轮挂单的规则怎么并存，\n等设计草案确认" "Python" "TBD"
                comboRoll = component "Combo 换月" "用交易所的日历价差一单完成换月；\n现在是旧合约平仓、新合约开仓两笔，\n是否启用等设计草案确认" "Python" "TBD"
            }
        }
        instruments -> tradingCalendar "合约信息（交易时段、到期日） >> 算交易日历、换月日历"
        fills -> flexRecon "本系统的成交、手续费 >> 和 IBKR 结单核对"
        orderPlan -> protectiveOrders "整数手订单 >> 决定哪些挂单跨调仓轮保留"
        futures -> comboRoll "要换月的合约 >> 组成日历价差"

        # ------------------------------------------------- C3 business owners (added 2026-12-25)
        # "Owner-<role>" = the one role that signs off the component's business rules (drawn on the C3 box);
        # "Collab-<role>" = roles that use its results. Roles are listed in render/owners.py ROLES, which also
        # writes the table of each module README; "Owner-TBD" = owner not confirmed yet.
        !element config {
            tags "Owner-Strategy" "Collab-Risk"
        }
        !element dataPy {
            tags "Owner-ETL" "Collab-Strategy"
        }
        !element weightsPy {
            tags "Owner-Strategy" "Collab-ETL"
        }
        !element pipeline {
            tags "Owner-ETL" "Collab-Ops"
        }
        !element download {
            tags "Owner-ETL" "Collab-Ops"
        }
        !element instruments {
            tags "Owner-ETL" "Collab-Trader"
        }
        !element unify {
            tags "Owner-ETL"
        }
        !element gold {
            tags "Owner-ETL" "Collab-Sim"
        }
        !element features {
            tags "Owner-ETL" "Collab-Strategy"
        }
        !element layout {
            tags "Owner-ETL" "Collab-Ops"
        }
        !element tradingCalendar {
            tags "Owner-ETL" "Collab-Trader"
        }
        !element simCli {
            tags "Owner-Sim" "Collab-Ops"
        }
        !element backtestRun {
            tags "Owner-Sim" "Collab-Strategy"
        }
        !element simReturns {
            tags "Owner-Sim" "Collab-Strategy"
        }
        !element dailySimRun {
            tags "Owner-Sim" "Collab-Risk"
        }
        !element engine {
            tags "Owner-Sim" "Collab-Strategy"
        }
        !element backtestReport {
            tags "Owner-Sim" "Collab-Strategy"
        }
        !element sampleSplit {
            tags "Owner-Sim" "Collab-ETL"
        }
        !element simMetrics {
            tags "Owner-Sim" "Collab-Risk"
        }
        !element simTable {
            tags "Owner-Sim"
        }
        !element cli {
            tags "Owner-Ops" "Collab-Trader"
        }
        !element runner {
            tags "Owner-Ops" "Collab-Trader"
        }
        !element deploymentsPy {
            tags "Owner-Ops" "Collab-Strategy"
        }
        !element liveReturns {
            tags "Owner-Sim" "Collab-Strategy"
        }
        !element simResults {
            tags "Owner-Sim" "Collab-Risk"
        }
        !element brokerInit {
            tags "Owner-Ops" "Collab-Trader"
        }
        !element brokerPy {
            tags "Owner-Trader" "Collab-Ops"
        }
        !element orderTypes {
            tags "Owner-Trader" "Collab-Risk"
        }
        !element prevOrders {
            tags "Owner-Trader" "Collab-Risk"
        }
        !element dataFresh {
            tags "Owner-Risk" "Collab-ETL"
        }
        !element weightCheck {
            tags "Owner-Risk" "Collab-Strategy"
        }
        !element accountCheck {
            tags "Owner-Risk" "Collab-Trader"
        }
        !element orderCheck {
            tags "Owner-Risk" "Collab-Trader"
        }
        !element marginCheck {
            tags "Owner-Risk" "Collab-Trader"
        }
        !element fills {
            tags "Owner-Trader" "Collab-Risk"
        }
        !element strategyPnl {
            tags "Owner-Sim" "Collab-Risk"
        }
        !element attribution {
            tags "Owner-Sim" "Collab-Strategy"
        }
        !element liveReport {
            tags "Owner-Strategy" "Collab-Risk"
        }
        !element postMetrics {
            tags "Owner-Sim" "Collab-Risk"
        }
        !element postTable {
            tags "Owner-Sim"
        }
        !element drawdown {
            tags "Owner-Risk" "Collab-Strategy"
        }
        !element flexRecon {
            tags "Owner-Risk" "Collab-Ops"
        }
        !element rebalanceSessions {
            tags "Owner-Strategy" "Collab-Trader"
        }
        !element rebalanceTimes {
            tags "Owner-Ops" "Collab-Trader"
        }
        !element futures {
            tags "Owner-Trader" "Collab-ETL"
        }
        !element tradable {
            tags "Owner-Trader" "Collab-Risk"
        }
        !element orderPlan {
            tags "Owner-Trader" "Collab-Risk"
        }
        !element protectiveOrders {
            tags "Owner-Trader" "Collab-Risk"
        }
        !element comboRoll {
            tags "Owner-Trader" "Collab-Risk"
        }
        !element costEstimate {
            tags "Owner-Trader" "Collab-Sim"
        }
        !element orderSubmit {
            tags "Owner-Trader" "Collab-Ops"
        }
        !element factorOps {
            tags "Owner-ETL"
        }
        !element sampleReturns {
            tags "Owner-ETL"
        }
        !element factorEval {
            tags "Owner-ETL" "Collab-Strategy"
        }
        !element factorCombo {
            tags "Owner-ETL" "Collab-Strategy"
        }
        !element taskPy {
            tags "Owner-Ops" "Collab-Trader"
        }
        !element storagePy {
            tags "Owner-Ops" "Collab-ETL"
        }

        # ------------------------------------------------- news and economic hypotheses ②.1-②.7 (added 2026-12-27)
        # Declared last, so every element and arrow above keeps its ID and C1 / C2 keep their layout.
        fed = softwareSystem "Federal Reserve Board" "美联储\n新闻稿、FOMC 声明、讲话的 RSS 和网页\n公有领域，注明来源是 Board" "External"
        bedrock = softwareSystem "Amazon Bedrock" "AWS 托管的 LLM 服务\nAmazon Nova Micro\n过滤新闻、写摘要、提出经济假设" "External"
        !element oxs {
            group "/src/oxs" {
                hypothesis = container "经济假设" "命令行，ECS task oxs-research\n1：读当天新闻，过滤、写摘要\n2：提出经济假设，交给 Quant Researcher\n3：review 记下假设的状态和否决原因\n不写数学公式、不写策略包、不下单" "Python CLI"
            }
        }
        !element etl {
            group "②.1-②.2 新闻下载" {
                fedNews = component "provider/fed/news.py" "②.1 读 Fed RSS，下载新闻网页、取出正文；\n用新闻目录去重，当天正文到 1 MB 就停；\n②.2 全文写 bronze 附下载记录，目录另存；\noxs-data-update-fed 的入口" "Python"
            }
        }
        !element fedNews {
            tags "Deployed" "Owner-ETL" "Collab-Strategy"
        }
        fed -> oxs "②.1 GET 新闻目录和正文 >> 读 RSS 得到新闻目录；下载每篇新闻的网页，取出正文；当天的正文到 1 MB 就停止下载" "HTTPS（RSS、网页）" "Step02"
        oxs -> bedrock "②.4 过滤、写摘要、提出经济假设的请求 >> 经 Converse API 调用 Amazon Nova Micro；每次输入不超过 10 万 token；回答按 JSON schema 校验" "HTTPS（Bedrock Converse API）" "Step02"
        qr -> oxs "②.7 假设的状态和否决原因 >> review 命令追加写进共享数据，以前的不改" "" "Step02"
        fed -> fedNews "②.1 GET 新闻目录和正文 >> 读 RSS 得到新闻目录；下载每篇新闻的网页，取出正文；当天的正文到 1 MB 就停止下载｜只在 data_update_fed 里" "HTTPS（RSS、网页）" "Step02"
        fedNews -> sharedData "②.2 新闻全文（bronze）、新闻目录 >> 全文原样保存，15 天后删掉；标题、链接、发布时间另存成新闻目录，长期保存｜写进 providers/fed/bronze/news/、research/news/" "" "Step02"
        sharedData -> hypothesis "②.3 当天的新闻、以前提出过的假设和状态 >> 作为过滤、写摘要、提出假设的输入；用以前提出过的假设去重" "" "Step02"
        hypothesis -> bedrock "②.4 过滤、写摘要、提出经济假设的请求 >> 经 Converse API 调用 Amazon Nova Micro；每次输入不超过 10 万 token；回答按 JSON schema 校验" "HTTPS（Bedrock Converse API）" "Step02"
        hypothesis -> sharedData "②.5 新闻摘要、经济假设 >> 追加写进共享数据，以前的不改｜写进 research/news/、research/hypothesis/" "" "Step02"
        sharedData -> qr "②.6 待看的经济假设 >> Quant Researcher 用 review 命令查看" "" "Step02"
        qr -> hypothesis "②.7 假设的状态和否决原因 >> review 命令追加写进共享数据，以前的不改" "" "Step02"

        # C3 of the hypothesis workflow (added 2026-12-27, PR 8)
        !element hypothesis {
            group "入口和配置" {
                hypMain = component "__main__.py" "命令行：run（②.3-②.5，经 run_task 运行）、\nlist（②.6）、review（②.7）；\noxs-research 的入口" "Python CLI"
                hypConfig = component "config.yaml" "模型 ID、单价、月预算、每次调用的 token 上限、\n能涉及的品种、每次最多几条假设、去重读几天、\nagent 的轮数和工具的上限" "YAML"
            }
            group "②.3-②.5 workflow" {
                hypWorkflow = component "workflow.py" "②.3 读当天新闻、已有摘要、当天以前的运行和最近的假设；\n②.4 分批过滤、写摘要（每批 10 篇，由代码固定），\n再把新的有关摘要交给 agent.py 提出经济假设；\n②.5 按 D3 schema 校验后写出摘要和这次运行的结果" "Python"
            }
            group "②.4 Bedrock 调用" {
                hypLlm = component "llm.py" "Converse API，每次发一段对话和几个工具，\ntoolChoice 让模型只用工具回答（摘要和最后一轮指定一个）；\n按 token 数 × 单价算费用，当天累计到上限就不再发；\n每次调用写进运行审计（只记新增的消息）和日志" "Python, boto3"
            }
            group "②.6-②.7 评审" {
                hypReview = component "review.py" "②.7 追加一条评审：待看、采纳或否决（要写原因）；\n以前的不改，最新的一条是当前状态" "Python"
            }
        }
        !element hypMain {
            tags "Deployed" "Owner-Ops" "Collab-ETL"
        }
        !element hypConfig {
            tags "Deployed" "Owner-ETL" "Collab-Ops"
        }
        !element hypWorkflow {
            tags "Deployed" "Owner-ETL" "Collab-Strategy"
        }
        !element hypLlm {
            tags "Deployed" "Owner-Ops" "Collab-ETL"
        }
        !element hypReview {
            tags "LocalOnly" "Owner-ETL"
        }
        hypMain -> hypWorkflow "run 命令 >> 运行 research_hypothesis"
        hypConfig -> hypLlm "模型、单价、上限 >> 每次调用前读取"
        sharedData -> hypWorkflow "②.3 当天的新闻、以前提出过的假设和状态 >> 作为过滤、写摘要、提出假设的输入；用以前提出过的假设去重｜读新闻目录和各供应商 bronze 的正文、当天以前的运行、最近 30 天的假设和最新评审" "" "Step02"
        hypWorkflow -> hypLlm "过滤、写摘要的请求 >> 每批一个请求，指定工具 record_summaries，带回答的 JSON schema"
        hypLlm -> bedrock "②.4 过滤、写摘要、提出经济假设的请求 >> 经 Converse API 调用 Amazon Nova Micro；每次输入不超过 10 万 token；回答按 JSON schema 校验｜toolConfig 指定一个工具，回答就是工具的输入；当天的费用累计到 $3 ÷ 22 就不再发" "HTTPS（Bedrock Converse API）" "Step02"
        hypWorkflow -> sharedData "②.5 新闻摘要、经济假设 >> 追加写进共享数据，以前的不改｜写进 research/news/date=…/summary.jsonl、research/hypothesis/date=…/{run_id}.json；运行出错也写出这次的费用" "" "Step02"
        sharedData -> hypMain "②.6 待看的经济假设 >> Quant Researcher 用 review 命令查看｜list 命令打印最近的假设和最新状态" "" "Step02"
        qr -> hypMain "②.7 假设的状态和否决原因 >> review 命令追加写进共享数据，以前的不改｜review 命令" "" "Step02"
        hypMain -> hypReview "review 命令 >> 校验后追加一条评审"
        hypReview -> sharedData "②.7 假设的状态和否决原因 >> review 命令追加写进共享数据，以前的不改｜写进 research/hypothesis_review/{hypothesis_id}/" "" "Step02"

        # oxs-research in Deployment-ibkr (added 2026-12-27, PR 9): declared last, so the IDs above and the layout stay
        !element ibkrSubnet {
            ibkrResearchTask = deploymentNode "ECS task: oxs-research" "image oxs，命令 python -m oxs.agent_hypothesis run；schedule group oxs-research-sg 里的一条 schedule，每个交易日 17:15（芝加哥时间），在新闻下载之后；不连 ib-gateway｜规格、权限见 I2、I3" "Fargate ARM64, image: oxs｜每个交易日" {
                containerInstance hypothesis ibkrResearchGroup
                containerInstance runtime ibkrResearchGroup
            }
        }
        # Bedrock is an AWS regional service, outside the VPC (reached through the IGW, I1)
        !element ibkrAws {
            ibkrBedrock = infrastructureNode "Amazon Bedrock" "Amazon Nova Micro（amazon.nova-micro-v1:0）\neu-west-2，Converse API；凭证来自 task role oxs-research" "Amazon Bedrock"
        }
        ibkrScheduler -> ibkrResearchTask "㉘.1.6[research_hypothesis] 启动请求 >> EventBridge 每个交易日 17:15 启动；Amazon Bedrock 当月到 $3 时 oxs-research-stop 停用这条 schedule" "" "Infra"
        ibkrS3 -> ibkrResearchTask "②.3[research_hypothesis] 当天的新闻、以前提出过的假设和状态 >> 作为过滤、写摘要、提出假设的输入；用以前提出过的假设去重｜读 providers/fed/bronze/news/、research/、gold/（agent 的 price_history 读日线）" "" "Step02"
        ibkrResearchTask -> ibkrBedrock "②.4[research_hypothesis] 过滤、写摘要、提出经济假设的请求 >> 经 Converse API 调用 Amazon Nova Micro；每次输入不超过 10 万 token；回答按 JSON schema 校验｜凭证来自 task role oxs-research" "HTTPS（Bedrock Converse API）" "Step02"
        ibkrResearchTask -> ibkrS3 "㉙[research_hypothesis] 本策略的文件、运行审计 >> 任务结束时保存｜只写运行审计 research/_meta/audit/，带每次 LLM 调用" "" "Step29"

        # C3 of the hypothesis agent (added 2026-12-27, PR 11): declared last, so the IDs above and the layout stay
        !element hypothesis {
            group "②.4 提出假设的 agent" {
                hypAgent = component "agent.py" "②.4 从当天新的有关摘要开始，最多 10 轮：\n模型自己选只读工具（read_articles、search_news、\npast_hypotheses、price_history），最后 record_hypotheses；\n假设只能引用当天的有关新闻、配置里的品种" "Python"
            }
        }
        !element hypAgent {
            tags "NotDeployed" "Owner-Strategy" "Collab-ETL"
        }
        hypWorkflow -> hypAgent "当天新的有关摘要、最近的假设和状态 >> 交给 agent 提出假设，拿回校验过的假设和轮数"
        hypAgent -> hypLlm "agent 每一轮的请求 >> 对话加 5 个工具；最后一轮只能调用 record_hypotheses"
        sharedData -> hypAgent "②.3 当天的新闻、以前提出过的假设和状态 >> 作为过滤、写摘要、提出假设的输入；用以前提出过的假设去重｜工具读：当天有关新闻的正文、以前几天的有关摘要（research/news/）、公有 gold 里连续合约的日线收盘价（gold/）" "" "Step02"

        # Network links to the Gateway in Deployment-ibkr (added 2026-12-28): the numbered ⑧ / ⑩ / ⑯ / ⑰ / ㉓ / ㉕
        # arrows to the Gateway are left out of the deployment view (its exclude "relationship.tag==StepNN"), so without
        # these the view showed no task connecting to it. Unnumbered (tag Network); ports from infra/deploy_config.py
        # GATEWAY_PORTS; the same link is Ⓖ in I1. Declared last, so every element and arrow above keeps its ID.
        ibkrLiveTask -> gateway "[rebalance,performance] TWS API 连接 >> 读时钟、账户、订单，提交和撤销订单｜live 4003 / paper 4004 · ib-gateway.oxs.local" "TCP（VPC 内，ib_async）" "Network"
        ibkrDataTask -> gateway "[data_update] TWS API 连接 >> 下载期货合约信息和日线｜live 4003 / paper 4004 · ib-gateway.oxs.local" "TCP（VPC 内，ib_async）" "Network"

        # ------------------------------------------------- strategy loading (added 2026-12-28)
        # One loader for oxs.live and oxs.simulation: src/oxs/strategy_loader/loader.py replaces the two identical copies
        # live/loader.py and simulation/loader.py. Declared last, so the elements above keep their IDs; the C2 arrows are
        # declared before the component arrows, so Structurizr adds no implied arrow between the same containers.
        !element oxs {
            group "/src/oxs" {
                strategyLoader = container "策略加载" "读取并校验策略配置（config.yaml），\n导入取数和算权重的代码（data.py、weights.py）；\n实盘交易和仿真交易共用一份" "Python library" "Library"
            }
        }
        !element strategyLoader {
            group "⑦ 策略加载" {
                strategyLoad = component "loader.py" "读取并校验策略配置，导入取数和算权重的代码；\n实盘交易、仿真交易都经它加载策略" "Python"
            }
        }
        !element strategyLoad {
            tags "Deployed" "Owner-Ops" "Collab-Sim"
        }
        strategy -> strategyLoader "⑦ 策略配置、取数和算权重的代码 >> 加载并校验这个策略｜读取并校验策略配置，导入取数和算权重的代码" "" "Step07"
        strategyLoader -> live "⑦ 策略配置、取数和算权重的代码 >> 加载并校验这个策略｜校验过的策略交给实盘交易" "" "Step07"
        strategyLoader -> simulation "[backtest,daily_sim] 校验过的策略配置、取数和算权重的代码 >> 回测和每日仿真用同一份加载代码，和实盘交易一样"
        config -> strategyLoad "⑦ 策略配置、取数和算权重的代码 >> 加载并校验这个策略｜读取并校验策略配置" "" "Step07"
        dataPy -> strategyLoad "⑦ 策略配置、取数和算权重的代码 >> 加载并校验这个策略｜导入取数代码" "" "Step07"
        weightsPy -> strategyLoad "⑦ 策略配置、取数和算权重的代码 >> 加载并校验这个策略｜导入算权重代码" "" "Step07"
        strategyLoad -> runner "⑦ 策略配置、取数和算权重的代码 >> 加载并校验这个策略｜校验过的策略交给运行流程" "" "Step07"
        config -> strategyLoad "⑭[backtest] 全部历史价格（gold）、每日权重（策略包） >> 加载策略包，校验策略配置；用策略包的取数代码只读公有 gold，算每日权重；跑全部历史（从 backtest_start 到最近一个已收盘交易日）；算每日回测收益" "" "Step14"
        strategyLoad -> backtestRun "校验过的策略配置、取数和算权重的代码 >> 取数、算每日权重"
        strategyLoad -> dailySimRun "校验过的策略配置、取数和算权重的代码 >> 取数、算每日权重"
        !element ibkrLiveTask {
            containerInstance strategyLoader ibkrLiveGroup
        }
        !element ibkrSimulationTask {
            containerInstance strategyLoader ibkrSimulationGroup
        }
        !element ibkrBacktestLocal {
            containerInstance strategyLoader ibkrBacktestGroup
        }

        # Broker interface (2026-12-28): live/brokers/base.py moved to src/oxs/broker_interface/, so the libraries read the
        # record types, order-id rules and trading calendar without importing oxs.live. Declared last, like 策略加载;
        # the C2 arrows (tag "Definition", unnumbered) are declared before the component arrows, so none is implied twice.
        !element oxs {
            group "/src/oxs" {
                brokerInterface = container "券商接口定义" "券商接口和它交换的数据结构；订单号规则、交易日历" "Python library" "Library"
            }
        }
        !element brokerInterface {
            group "券商接口定义" {
                brokerBase = component "base.py" "券商接口的定义和数据结构（账户、订单、成交）；\n订单号规则、交易日历和时钟；\n实盘交易、订单生成、风控、策略加载共用" "Python"
            }
        }
        !element brokerBase {
            tags "Deployed" "Owner-Trader" "Collab-Ops"
        }
        brokerInterface -> live "[rebalance,performance] 券商接口、数据结构 >> 按它实现 IBKR；认出本策略的订单，判断是否收盘" "Python import" "Definition"
        brokerInterface -> execution "[rebalance] 订单数据结构、订单状态 >> 算整数手订单，判断订单是否还在途" "Python import" "Definition"
        brokerInterface -> preTradeRisk "[rebalance,performance] 订单号规则、交易日历 >> 核对上一轮订单" "Python import" "Definition"
        brokerInterface -> postTradeRisk "[performance] 订单号规则、交易日历 >> 按订单号把成交归到每一轮" "Python import" "Definition"
        brokerInterface -> strategyLoader "[rebalance,performance,backtest,daily_sim] 支持的券商、订单类型 >> 校验策略配置" "Python import" "Definition"
        brokerBase -> brokerPy "接口定义、数据结构 >> 按它实现 IBKR"
        brokerBase -> runner "订单号规则、交易时段 >> 认出本策略的订单，判断是否收盘"
        brokerBase -> orderTypes "订单接口定义、数据结构 >> 扩展订单类型"
        brokerBase -> strategyLoad "支持的券商、订单类型 >> 校验策略配置"
        brokerBase -> orderPlan "订单数据结构 >> 算整数手订单"
        brokerBase -> orderSubmit "订单状态 >> 判断订单是否还在途、是否失败"
        brokerBase -> prevOrders "订单号规则、交易日历 >> 认出本策略上一轮的订单"
        brokerBase -> fills "订单号规则 >> 从订单号读出交易日和调仓原因"
        brokerBase -> strategyPnl "订单号规则 >> 从订单号读出交易日"
        brokerBase -> attribution "订单号规则、交易日历 >> 按调仓轮次排序"
        !element ibkrLiveTask {
            containerInstance brokerInterface ibkrLiveGroup
        }
        !element ibkrSimulationTask {
            containerInstance brokerInterface ibkrSimulationGroup
        }
        !element ibkrBacktestLocal {
            containerInstance brokerInterface ibkrBacktestGroup
        }
    }

    views {

        systemContext oxs "C1-context" "C1 System Context｜{steps}｜②.2、②.3、②.5、⑦、⑨、⑪-⑮、⑱-㉒、㉔、㉖-㉗ 在系统内部，见 C2-containers" {
            include *
            # QuantConnect has no arrow to Oxford Street since ③ ⑤ start at the Quant Researcher
            include qc qcDp
            # the IBKR usernames are drawn in I3 (Infra_architecture), not here
            include owner trader
            exclude "relationship.tag==Aside"
            # ㉚ (共享数据 -> Quant Researcher / Developer) would add an implied arrow; C1 does not draw it
            exclude "oxs -> qr"
            exclude "oxs -> qd"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        container oxs "C2-containers-write" "C2 Container｜{steps}｜上图：写数据和调用的箭头，下图：从「策略数据」「共享数据」读的箭头，右边的表格两张图共用，读写列写明编号在哪张图｜箭头起点 = 数据源，终点 = 代码位置（写进存储、提交给外部系统时代码在起点），编号 = 先后顺序；每个 container 的内部见 C3-*" {
            include *
            exclude "preTradeRisk -> live"
            exclude "execution -> records"
            exclude "relationship.tag==Aside"
            # implied by component-level calls; C2 shows the numbered data flow instead
            # (live -> execution is kept: it is the explicit "Call" line, declared before the component arrows)
            exclude "execution -> live"
            exclude "simulation -> execution"
            exclude "execution -> simulation"
            exclude "postTradeRisk -> simulation"
            exclude "simulation -> postTradeRisk"
            exclude "live -> broker"
            exclude "strategy -> sharedData"
            exclude "etl -> strategy"
            # who starts the backtest / the Daily Sim is in the key heading of ⑭-⑮
            exclude "qd -> simulation"
            exclude "live -> strategyLoader"
            # reads from the two stores are drawn in C2-containers-read, under this view in the same SVG, so their arrows do not loop around it
            exclude "relationship.source==records"
            exclude "relationship.source==sharedData"
            include qcDp
            autoLayout tb
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        container oxs "C2-containers-read" "C2 Container 下图：读｜只画从「策略数据」「共享数据」读的箭头：起点 = 存储，终点 = 读它的代码或人；编号见右边的表格" {
            include records-> sharedData->
            exclude "relationship.tag==Aside"
            # including the readers also brings in the arrows between them (and their implied container arrows): keep only the arrows that start at a store
            exclude "relationship.source==qr"
            exclude "relationship.source==qd"
            exclude "relationship.source==owner"
            exclude "relationship.source==trader"
            exclude "relationship.source==qc"
            exclude "relationship.source==qcDp"
            exclude "relationship.source==dp"
            exclude "relationship.source==broker"
            exclude "relationship.source==strategy"
            exclude "relationship.source==etl"
            exclude "relationship.source==simulation"
            exclude "relationship.source==live"
            exclude "relationship.source==preTradeRisk"
            exclude "relationship.source==postTradeRisk"
            exclude "relationship.source==execution"
            exclude "relationship.source==research"
            exclude "relationship.source==strategyLoader"
            exclude "relationship.source==brokerInterface"
            autoLayout tb
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component live "C3-live" "C3 Component：实盘交易 /src/oxs/live｜{steps}｜rebalance（⑥-⑬、⑯-㉔）EventBridge 按调仓频率定时触发，performance（㉕-㉗）收盘后；⑨-⑫ 见 C3-strategy、C3-etl；⑯ 上一轮订单核对见 C3-risk-pre-trade" {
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
            # the "Definition" container arrows are drawn in C2-containers; C3 shows the file-level ones
            exclude "relationship.tag==Definition"
            autoLayout tb
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component preTradeRisk "C3-risk-pre-trade" "C3 Component：Pre-trade 风控 /src/oxs/risk/pre_trade｜{steps}｜rebalance 实盘调仓请求里，算出每日权重之后、下单之前；上一轮订单核对 performance（㉕）也调用" {
            include *
            exclude "execution -> records"
            exclude "live -> execution"
            exclude "simulation -> execution"
            exclude "execution -> simulation"
            exclude "execution -> live"
            # the "Definition" container arrows are drawn in C2-containers; C3 shows the file-level ones
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component postTradeRisk "C3-risk-post-trade" "C3 Component：Post-trade 风控 /src/oxs/risk/post_trade｜{steps}｜performance 请求，每个交易日收盘后；㉕ 上一轮订单核对见 C3-risk-pre-trade，券商数据和 IBKR 账本读写见 C3-live" {
            include *
            exclude "preTradeRisk -> live"
            exclude "execution -> records"
            exclude "simulation -> records"
            exclude "live -> records"
            exclude "postTradeRisk -> simulation"
            exclude "simulation -> postTradeRisk"
            # the "Definition" container arrows are drawn in C2-containers; C3 shows the file-level ones
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component execution "C3-execution" "C3 Component：订单生成与提交 /src/oxs/execution｜{steps}｜rebalance 实盘调仓请求的最后一段" {
            include *
            exclude "preTradeRisk -> live"
            exclude "execution -> records"
            exclude "relationship.tag==Aside"
            exclude "simulation -> records"
            exclude "live -> records"
            exclude "records -> live"
            # call lines (tag "Call") are drawn in C2-containers only
            exclude "relationship.tag==Call"
            # the "Definition" container arrows are drawn in C2-containers; C3 shows the file-level ones
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component simulation "C3-simulation" "C3 Component：仿真交易 /src/oxs/simulation｜{steps}｜backtest 由 Quant Developer 手动运行，随时可跑，不需要账户；Daily Sim 每个交易日自动运行，实盘交易都不调用；输入是策略包算出的原始每日权重，不经过风控和整数手取整" {
            include *
            exclude postTradeRisk
            exclude "sharedData -> qd"
            # reading gold is ⑭ here; ⑫ belongs to rebalance
            exclude "sharedData -> strategy"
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
            # the "Definition" container arrows are drawn in C2-containers; C3 shows the file-level ones
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component etl "C3-etl" "C3 Component：数据ETL /src/oxs/etl｜{steps}｜oxs-live 调仓前增量运行，oxs-data-update 每日休市后增量更新（第一次即全量），⑨-⑪.4 相同，⑪.5 只在 data_update 里" {
            include *
            # the "Definition" container arrows are drawn in C2-containers; C3 shows the file-level ones
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component strategy "C3-strategy" "C3 Component：策略包 /strategy/{name}｜{steps}｜⑩-⑪ 见 C3-etl" {
            include *
            exclude "etl -> sharedData"
            # the "Definition" container arrows are drawn in C2-containers; C3 shows the file-level ones
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component research "C3-research" "C3 Component：策略研究 /src/oxs/research｜{steps}｜① 数据、④ 购买数据、⑤ 移植策略见 C1-context、C2-containers" {
            include *
            # the "Definition" container arrows are drawn in C2-containers; C3 shows the file-level ones
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component hypothesis "C3-agent_hypothesis" "C3 Component：经济假设 /src/oxs/agent_hypothesis｜{steps}｜②.1、②.2 新闻下载见 C3-etl" {
            include *
            # the "Definition" container arrows are drawn in C2-containers; C3 shows the file-level ones
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component strategyLoader "C3-strategy-loader" "C3 Component：策略加载 /src/oxs/strategy_loader｜{steps}｜rebalance、performance 由实盘交易调用，backtest、daily_sim 由仿真交易调用，用的是同一个文件" {
            include *
            exclude "live -> strategyLoader"
            # the "Definition" container arrows are drawn in C2-containers; C3 shows the file-level ones
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component brokerInterface "C3-broker-interface" "C3 Component：券商接口定义 /src/oxs/broker_interface｜{steps}｜实盘交易、订单生成与提交、Pre-trade 风控、Post-trade 风控、策略加载都 import 这一个文件，不 import 实盘交易" {
            include *
            # the "Definition" container arrows are drawn in C2-containers; C3 shows the file-level ones
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component runtime "C3-runtime" "C3 Component：任务运行与存储 /src/oxs/runtime｜{steps}｜每个任务开始和结束时运行；各 container 读写文件也经过 storage.py，写在各自的 C3 图里" {
            include *
            exclude "live -> records"
            exclude "records -> live"
            exclude "simulation -> records"
            exclude "etl -> sharedData"
            exclude "sharedData -> etl"
            exclude "sharedData -> simulation"
            # the "Definition" container arrows are drawn in C2-containers; C3 shows the file-level ones
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        dynamic live "C3-live-rebalance" "C3 Dynamic：一次 python -m oxs.live rebalance {name} --submit｜{steps}｜收盘后单独运行的 performance（㉕-㉗）见 C3-risk-post-trade" {
            qd -> cli "⑥ 上线 / 下线指令 >> 策略实盘交易上线 / 下线｜定时任务启动 rebalance {name} --submit"
            cli -> runner "⑥ 上线 / 下线指令 >> 策略实盘交易上线 / 下线｜交给调仓流程"
            strategyLoader -> runner "⑦ 策略配置、取数和算权重的代码 >> 加载并校验这个策略｜加载策略配置、取数和算权重的代码"
            broker -> brokerPy "⑧ GET 时钟和交易日历 >> 判断今天是不是调仓日，不是就结束｜经 IB Gateway"
            brokerPy -> runner "⑧ GET 时钟和交易日历 >> 判断今天是不是调仓日，不是就结束｜信号日 t、执行日 t+1"
            execution -> runner "调仓日历 >> 今天不是调仓日就结束"
            strategy -> runner "⑨-⑬ 取数请求、公有 gold、每日权重 >> 数据缺失时增量更新；读取公有 gold；返回每日权重"
            broker -> brokerPy "⑯.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交"
            brokerPy -> preTradeRisk "⑯.1 GET 上一轮本策略订单的最新状态 >> 核对上一轮：哪些已成交、哪些仍未成交｜交给上一轮订单核对"
            preTradeRisk -> brokerPy "⑯.2 撤单请求 >> 撤掉上一轮仍未成交的本策略订单；只撤 client_order_id 前缀是本策略的单，不动人工下的单 / ⑯.3 上一轮订单的最新状态、成交 >> 追加写进 IBKR 订单账本、成交账本"
            brokerPy -> broker "⑯.2 撤单请求 >> 撤掉上一轮仍未成交的本策略订单；只撤 client_order_id 前缀是本策略的单，不动人工下的单"
            brokerPy -> records "⑯.3 上一轮订单的最新状态、成交 >> 追加写进 IBKR 订单账本、成交账本"
            broker -> brokerPy "⑰ GET 账户、持仓、最新价、可借券 >> 取撤单之后的账户快照；交给 Pre-trade 检查账户；交给订单生成算订单"
            brokerPy -> preTradeRisk "⑰ GET 账户、持仓、最新价、可借券 >> 取撤单之后的账户快照；交给 Pre-trade 检查账户；交给订单生成算订单｜Pre-trade 用到账户状态"
            runner -> preTradeRisk "⑱ 数据、信号日调仓权重、账户、上一轮核对结果（未成交订单已撤） >> 检查，任何一项不通过就整次停下"
            preTradeRisk -> execution "⑲ 通过检查的调仓权重 >> 算整数手订单"
            execution -> preTradeRisk "⑳ 整数手订单 >> 检查订单数、单笔金额、换手不超上限｜订单超限就停"
            preTradeRisk -> execution "㉑ 通过检查的整数手订单 >> 判断能否提交（enabled、开盘、下单截止前）｜干跑到此为止"
            records -> execution "㉒ IBKR 订单账本 + IBKR 当前订单 >> 下单前去重：已在其中的 client_order_id 跳过不发"
            execution -> brokerPy "㉓ 整数手订单 >> 提交订单（只在 --submit 时，干跑跳过）；由 order_submit.py 经 brokers/ 发出｜逐笔提交"
            brokerPy -> broker "㉓ 整数手订单 >> 提交订单（只在 --submit 时，干跑跳过）；由 order_submit.py 经 brokers/ 发出｜先写进 IBKR 订单账本再发"
            runner -> records "㉔ 调仓请求记录 JSON >> 存进运行记录；performance 从中找策略上线第一天｜每次实盘调仓请求一个文件"
            properties {
                "plantuml.sequenceDiagram" "true"
            }
        }

        deployment oxs "AWS-IBKR" "Deployment-ibkr" "Deployment：AWS 定时运行，券商 IBKR（Docker container：schedule 临时启动的 task + 常驻的 ib-gateway task，只有它由 ECS service 维持）｜{steps}｜箭头只画每个 task 怎么启动（㉘）、怎么结束保存（㉙），另加 ②.4 oxs-research 调用 Amazon Bedrock，和 task 到 ib-gateway 的网络连接（虚线，无编号）；其他业务步骤的箭头见 C2-containers 和各 C3｜各 task 里跑的步骤：rebalance ⑦-⑬、⑯-㉔ EventBridge 按调仓频率定时触发，performance ㉕-㉗ 每个交易日收盘后，backtest ⑭-⑮ 在 Quant Developer 本机手动运行，Daily Sim ⑭-⑮ 每个交易日自动（部署未定义），data_update ⑨-⑪ 每日休市后，research_hypothesis ②.3-②.5 每个交易日 17:15；①-⑥ 见 C2-containers" {
            include *
            exclude "preTradeRisk -> live"
            exclude "relationship.tag==Aside"
            # ㉘.5 / ㉙ are drawn between the node boxes
            exclude "relationship.tag==Runtime"
            # ⑰ reaches this view through the Gateway line; ⑱ stays
            exclude "relationship.tag==Step17"
            exclude "live -> execution"
            exclude "live -> records"
            exclude "execution -> live"
            exclude "simulation -> execution"
            exclude "execution -> simulation"
            exclude "postTradeRisk -> simulation"
            exclude "simulation -> postTradeRisk"
            exclude "live -> strategyLoader"
            # ⑩ reaches this view through the Gateway line
            exclude "dp -> etl"
            exclude "live -> broker"
            exclude "strategy -> sharedData"
            exclude "etl -> strategy"
            exclude "strategy -> etl"
            # Only ㉘ (tags Infra, Step28) and ㉙ (Step29): the business steps are in C2-containers and the C3 views;
            # two exceptions: ②.4 oxs-research -> Amazon Bedrock, so the Bedrock box shows which task calls it, and the
            # unnumbered Network links task -> ib-gateway (no StepNN tag, so nothing below excludes them)
            exclude "ibkrS3 -> ibkrResearchTask"
            exclude "relationship.tag==Step07"
            exclude "relationship.tag==Step08"
            exclude "relationship.tag==Step09"
            exclude "relationship.tag==Step10"
            exclude "relationship.tag==Step11"
            exclude "relationship.tag==Step12"
            exclude "relationship.tag==Step13"
            exclude "relationship.tag==Step14"
            exclude "relationship.tag==Step15"
            exclude "relationship.tag==Step16"
            exclude "relationship.tag==Step17"
            exclude "relationship.tag==Step18"
            exclude "relationship.tag==Step19"
            exclude "relationship.tag==Step20"
            exclude "relationship.tag==Step21"
            exclude "relationship.tag==Step22"
            exclude "relationship.tag==Step23"
            exclude "relationship.tag==Step24"
            exclude "relationship.tag==Step25"
            exclude "relationship.tag==Step26"
            exclude "relationship.tag==Step27"
            # call lines (tag "Call") are drawn in C2-containers only
            exclude "relationship.tag==Call"
            # the "Definition" container arrows are drawn in C2-containers; C3 shows the file-level ones
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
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
            # in use, part of the design not done yet
            element "Partial" {
                background #fff2b3
                color #000000
                stroke #b38f00
            }
            # how to do it is not confirmed yet (orange dotted, as "未定义" in the D diagrams)
            element "TBD" {
                background #fff3e0
                color #000000
                stroke #e65100
                border dotted
            }
            # deployment status: no look of their own; compact-labels.py draws the badge from the tag
            element "Deployed" {
                opacity 100
            }
            element "NotDeployed" {
                opacity 100
            }
            element "LocalOnly" {
                opacity 100
            }
            # business owner: no look of its own; the exporter keeps only styled tags, compact-labels.py draws the role
            element "Owner-ETL" {
                opacity 100
            }
            element "Owner-Strategy" {
                opacity 100
            }
            element "Owner-Risk" {
                opacity 100
            }
            element "Owner-Trader" {
                opacity 100
            }
            element "Owner-Sim" {
                opacity 100
            }
            element "Owner-Ops" {
                opacity 100
            }
            element "Owner-TBD" {
                opacity 100
            }
            # decided but not written yet
            element "Planned" {
                background #f2f2f2
                color #666666
                stroke #999999
                border dashed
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
            # shared definitions a container imports (arrows.py TAGGED)
            relationship "Definition" {
                color #9e9e9e
                style dashed
                thickness 1
            }
            # a call, not a data flow (arrows.py CALLS)
            relationship "Call" {
                color #424242
                style dotted
            }
            # decided, no code yet: grey dashed, like the "Planned" boxes
            relationship "Planned" {
                color #999999
                style dashed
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
            relationship "Infra" {
                color #7f7f7f
            }
            # task -> ib-gateway network link in the deployment view: no number, dashed
            relationship "Network" {
                color #7f7f7f
                style dashed
            }
            # drawn without an arrowhead by compact-labels.py; the style only makes the tag show up in the .puml
            relationship "Undirected" {
                style solid
            }
            # number drawn at the arrow's end by compact-labels.py; the style only makes the tag show up in the .puml
            relationship "HeadLabel" {
                style solid
            }
            # ㉘-㉚: one colour each, like ①-㉗
            relationship "Step28" {
                color #3182bd
            }
            relationship "Step29" {
                color #e6550d
            }
            relationship "Step30" {
                color #bcbd22
            }
        }
    }
}
