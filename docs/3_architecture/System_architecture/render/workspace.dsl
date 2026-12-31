/*
 * Oxford Street - C4 model (Structurizr DSL)
 *
 * Source of every diagram in docs/3_architecture/System_architecture/. Edit this file, then run
 *     make diagrams
 * to regenerate the SVGs (Structurizr CLI -> PlantUML -> SVG).
 *
 * Views (file name = view key), placed by render/place.py: C1 in System_architecture/, the full C2 in C2_Container/, each
 * task workflow next to its own C2 (C2_<scene>, cut from the full C2 by render/compact-labels.py) in
 * C2_Container/<scene folder>/, the C3s in C3_Component/, the C4s in C4_Code/. Where each task runs on AWS and how it
 * starts and ends (TK steps) is drawn in Infra_architecture/I2_Compute/I2-compute.puml, not here:
 *   C1-context            people, this system, external systems
 *   C2-containers         runnable parts, shared libraries, data stores
 *   Workflow_<scene>      one sequence diagram per scene (task workflow): LC, RB, PF, MD, FN, HY, BT, DS, FS (render/steps.py
 *                         SCENES); a step drawn by several arrows is split into sub-steps (LC6.1, LC6.2) in workflow_registry.md
 *   C2_<scene>            not a view here: the full C2 cut down to one workflow by render/compact-labels.py
 *   C3-<container>        one per container: one box = one code file, grouped by responsibility; fill = code status,
 *                         badge = deployment status (tags in the component declaration, legend in render/arrows.py)
 *   C4-<container>        not in this workspace: render/code-diagrams.py draws one per C3 from the .py files
 *   Note: a C4 "container" is a Python package, not a Docker container; the Docker containers are the ECS tasks of
 *   I2-compute, one container each.
 *
 * Conventions:
 *   Arrows are data flows: the start gives the data, the end receives it; one arrow per pair and direction.
 *   Static views (C1, C2, C3) write on each arrow what it carries, in a few words, and no step number; C1 and C2 also
 *   number every arrow 1, 2, 3… (compact-labels.py, valid in that view only).
 *   Steps: one number per step, a scene prefix and a number inside the scene (RB5, RB7.1). The numbers and their
 *   text are defined in workflow_registry.md only. A dynamic view writes "RB5" or "RB5｜<what happens on this arrow>" on
 *   each message, in step order; compact-labels.py takes the rest from its R4 table. The TK steps are drawn on the lines of
 *   I2-compute.puml. render/steps.py checks every file against that table.
 *   C1 / C2 boxes are named by what they do, never by file name. A C3 box is named by its file's path in the
 *   container's folder; function names are in C4 only.
 *   Tag "Library" = shared code, never run on its own (dashed border).
 *   Tag "Aside" = a link left out of C2 and the busier C3 views.
 *   Every box and arrow is the decided design; what the code does not do yet is listed in docs/5_CICD/<role>/next_update/next_update.md.
 *   Only C3 marks the code status: no tag = implemented, "Partial" = in use, part of the design not done yet (yellow),
 *   "Planned" = decided, no code file yet (grey dashed), "TBD" = how to do it is not confirmed (orange dotted); and the
 *   deployment status: "Deployed" [prod·paper], "NotDeployed" [未部署], "LocalOnly" [只在本机]; and the business
 *   owner: "Owner-<role>" (one, responsible for the file), "Accept-<role>" (signs it off, only if not the owner; the
 *   box shows who signs off) and "Collab-<role>" (roles in Core_Entity/Role_Entity/roles.csv; render/owners.py
 *   writes the owner table of each module README from them; "Owner-TBD" = owner not confirmed yet).
 *   Container arrows are declared before the component arrows, so Structurizr adds no implied arrow next to them.
 */
workspace "Oxford Street" "因子策略研究与实盘平台" {

    model {

        # ---------------------------------------------------------------- people
        qr = person "Researcher" "1：策略研究\n2：策略移植"
        qd = person "Developer" "1：架构设计\n2：平台部署\n3：平台运维\n4：策略上线 / 下线"
        owner = person "Account Owner" "资金账户持有人\n1：出入金\n2：管理用户名和权限\n3：记录投资人的入金、赎回\n4：给投资人看基金报告"
        trader = person "Trader" "交易员\n1：盯盘\n2：手动调仓、撤单"

        # ------------------------------------------------------ external systems
        # QuantConnect: research and backtests of rule / factor strategies; IBKR TWS: trading, and the only data source so far (box dp)
        qc = softwareSystem "QuantConnect" "量化研究平台\n研究、回测策略（规则策略、因子策略）" "External"
        qcDp = softwareSystem "QuantConnect Data Provider API" "QuantConnect 的行情与基本面数据" "External"
        dp = softwareSystem "Oxford Street Data Provider" "(1) IBKR" "External"
        broker = softwareSystem "IBKR TWS" "盈透证券（IBKR）平台\n交易：经 TWS / IB Gateway 下单\npaper trading 和 live 账户" "External"
        fed = softwareSystem "Federal Reserve Board" "美联储\n新闻稿、FOMC 声明、讲话的 RSS 和网页\n公有领域，注明来源是 Board" "External"
        bedrock = softwareSystem "Amazon Bedrock" "AWS 托管的 LLM 服务\nAmazon Nova Micro\n过滤新闻、写摘要、提出经济假设" "External"

        # ----------------------------------------------------------- the system
        oxs = softwareSystem "Oxford Street" "数据ETL · 回测 · 实盘交易" {

            group "/src/oxs" {
                strategy = container "策略包" "每个策略一个文件夹：\n配置、取数和算权重的代码" "Python package"
                etl = container "数据ETL" "下载行情和 Fed 新闻，\n写 bronze、gold 和共享特征" "Python package"
                simulation = container "仿真交易" "用历史数据跑回测和每日仿真，\n不需要账户" "Python CLI"
                live = container "实盘交易" "定时调仓、评估实盘表现" "Python CLI"
                strategyLoader = container "策略加载" "读取并校验策略配置，\n导入策略代码" "Python library" "Library"
                preTradeRisk = container "Pre-trade 风控" "下单前检查数据、权重、账户和订单" "Python library" "Library"
                execution = container "订单生成与提交" "把权重换成整数手订单，\n去重后提交" "Python library" "Library"
                postTradeRisk = container "Post-trade 风控" "收盘后算成交质量、每日盈亏和收益归因" "Python library" "Library"
                runtime = container "任务运行与存储" "任务开始取回、结束保存文件，\n管理锁和运行审计" "Python library" "Library"
                brokerInterface = container "券商接口定义" "券商接口和它交换的数据结构；\n订单号规则、交易日历" "Python library" "Library"
                research = container "策略研究" "研究阶段用的函数，实盘不调用" "Python library" "Library"
                hypothesis = container "经济假设" "用 LLM 读 Fed 新闻，\n提出经济假设" "Python CLI"
                fund = container "基金" "把策略的盈亏算成基金净值和\n每个投资人的市值，写两份报告" "Python CLI"
            }

            # Stores on S3, drawn outside the code; 策略数据 = strategy/{name}/ (records/, _meta/, config and code copies); market data is only in 共享数据
            group "AWS S3 · Oxford Street 云数据 · s3://oxs-s3-bucket-1213/" {
                records = container "策略数据" "每个策略的运行记录、报告、\n账本和锁" "Files" "Store"
                sharedData = container "共享数据" "供应商数据、公有 gold、\n共享特征和研究数据" "Files" "Store"
                fundData = container "基金数据" "每个基金的设置、投资人、\n资金进出、净值和报告" "Files" "Store"
            }
        }

        # ------------------------------------------------- C1 relationships
        # Declared first, so the container and component arrows below add no implied arrow next to them.
        qcDp -> qc "行情与基本面数据"
        qr -> qc "研究和回测代码"
        qc -> dp "要购买的数据清单"
        owner -> broker "出入金、用户名和权限"
        trader -> broker "盯盘、手动调仓和撤单"
        qr -> oxs "移植的函数和策略、假设评审"
        qd -> oxs "上线 / 下线指令、手动回测"
        dp -> oxs "期货合约信息和日线" "TWS API socket（ib_async）"
        fed -> oxs "Fed 新闻目录和正文" "HTTPS（RSS、网页）"
        broker -> oxs "时钟、账户、订单状态、净值" "TWS API socket（ib_async）"
        oxs -> broker "订单、撤单请求" "TWS API socket（ib_async）"
        oxs -> bedrock "过滤、写摘要、提假设的请求" "HTTPS（Bedrock Converse API）"
        oxs -> qr "待看的假设、本机数据副本"
        oxs -> qd "本机数据副本"
        owner -> oxs "投资人的入金、赎回"
        oxs -> owner "基金 Scorecard、投资人对账单"

        # ------------------------------------------------- C2 relationships
        qr -> research "策略通用函数"
        qr -> strategy "表现好的策略"
        qr -> hypothesis "假设的评审结果"
        qd -> live "上线 / 下线指令"
        qd -> simulation "手动运行回测"
        dp -> etl "期货合约信息和日线" "TWS API socket（ib_async）"
        fed -> etl "Fed 新闻目录和正文" "HTTPS（RSS、网页）"
        broker -> live "时钟、账户、订单状态、净值" "TWS API socket（ib_async）"
        live -> broker "订单、撤单请求" "TWS API socket（ib_async）"
        hypothesis -> bedrock "过滤、写摘要、提假设的请求" "HTTPS（Bedrock Converse API）"
        sharedData -> qr "待看的假设、本机数据副本"
        sharedData -> qd "本机数据副本"
        strategy -> strategyLoader "策略配置、取数和算权重的代码"
        strategyLoader -> live "校验过的策略"
        strategyLoader -> simulation "校验过的策略"
        strategy -> etl "要用的数据、共享特征的定义" "Python 调用"
        sharedData -> etl "已有数据、下载记录"
        etl -> sharedData "bronze、gold、共享特征、新闻"
        sharedData -> strategy "公有 gold、共享特征"
        strategy -> live "每日权重"
        strategy -> simulation "每日权重"
        sharedData -> simulation "历史价格（gold）"
        simulation -> records "回测报告、仿真盈亏和持仓"
        execution -> simulation "调仓日历"
        execution -> live "调仓日历、整数手订单"
        live -> preTradeRisk "账户快照、权重、上一轮订单"
        preTradeRisk -> live "撤单请求、订单和成交"
        live -> execution "账户快照、品种池"
        preTradeRisk -> execution "通过检查的权重和订单"
        execution -> preTradeRisk "整数手订单"
        records -> execution "IBKR 订单账本"
        live -> records "调仓请求记录、IBKR 账本"
        records -> live "运行记录、账本、仿真结果"
        live -> postTradeRisk "成交、持仓快照、仿真结果"
        postTradeRisk -> live "回撤和缩放比例"
        postTradeRisk -> records "每日盈亏、收益归因、报告"
        sharedData -> hypothesis "新闻、以前的假设"
        hypothesis -> sharedData "新闻摘要、经济假设、评审"
        owner -> fund "投资人的入金、赎回"
        records -> fund "策略的每日盈亏、回测收益、收盘持仓"
        sharedData -> fund "基准价格、品种涨幅（gold）"
        fund -> fundData "资金进出、净值、份额、报告"
        fundData -> fund "设置、投资人、资金进出"
        fundData -> owner "基金 Scorecard、投资人对账单"
        records -> runtime "上次保存的文件"
        runtime -> records "本策略的文件、运行审计"
        runtime -> sharedData "供应商目录、运行审计"
        # Calls, not data flows (tag "Call", dark grey dotted): 实盘交易 drives the three libraries; Pre-trade 风控 and
        # 订单生成与提交 never call each other. Declared after the data arrows, so the dynamic views pick the data arrow.
        live -> preTradeRisk "调用：算单前、算出订单后检查" "Python 调用" "Call"
        live -> execution "调用：算整数手订单、提交" "Python 调用" "Call"
        live -> postTradeRisk "调用：成交核对、盈亏、归因" "Python 调用" "Call"
        # Shared definitions (tag "Definition", light grey dashed): the libraries import them, not oxs.live
        brokerInterface -> live "券商接口、数据结构" "Python import" "Definition"
        brokerInterface -> execution "订单数据结构、订单状态" "Python import" "Definition"
        brokerInterface -> preTradeRisk "订单号规则、交易日历" "Python import" "Definition"
        brokerInterface -> postTradeRisk "订单号规则、交易日历" "Python import" "Definition"
        brokerInterface -> strategyLoader "支持的券商、订单类型" "Python import" "Definition"
        live -> fund "deployment 登记" "Python import" "Definition"
        simulation -> fund "回测的 IS、OOS 分段" "Python import" "Definition"
        strategyLoader -> fund "策略的 paper 资金、参数" "Python import" "Definition"
        postTradeRisk -> fund "日收益的算法" "Python import" "Definition"
        # Planned, no code yet (src/oxs/simulation/README.md 05. Current Status & Roadmap): grey dashed
        simulation -> preTradeRisk "权重调整规则（计划）" "" "Aside,Planned"
        research -> simulation "评价指标（计划）" "" "Aside,Planned"

        # ------------------------------------------------- C3 files
        # One component = one code file: its name is the file's path inside the container's folder, its text one
        # sentence on what the file does. Groups are the parts of the container; C4 draws the same groups and files with
        # their functions (render/code-diagrams.py reads them from the first "!element <container>" block and stops if
        # a file is missing). Tag "Planned" = decided but not written yet: grey dashed box, named by what it will do.
        !element strategy {
            group "策略配置" {
                config = component "config.yaml" "资产集、调仓频率、回看长度、样本划分、参数、风控上限；\n可选：回撤降仓、成本假设、收益归因、共享特征\n（不填就不启用）" "YAML" "Deployed,Partial,Owner-PM,Collab-Risk"
            }
            group "数据获取" {
                dataPy = component "data.py" "调用数据ETL 补齐缺失数据，\n再从公有 gold 读本策略品种池的价格表\n（按 data_as_of 过滤，不落盘）" "Python" "Deployed,Partial,Owner-Researcher,Collab-PM"
            }
            group "权重计算" {
                weightsPy = component "weights.py" "用价格表和策略参数算每个交易日的目标权重；\n限价单还给出限价" "Python" "Deployed,Owner-PM,Collab-Researcher"
            }
        }
        !element etl {
            group "行情下载" {
                extractMarket = component "extraction/market/extract_market.py" "MD1–MD3：看下载记录找出缺的数据，按增量规则下载；\n只依赖 MarketSource 接口；\n也列出各策略品种池的品种" "Python" "Deployed,Owner-Researcher,Collab-Developer"
                download = component "extraction/market/ibkr/extract_ibkr.py" "IBKRMarket（MarketSource 的 IBKR 实现）：\n从 IBKR 下载合约信息和 K 线；\n原样存成 bronze，附下载记录；也负责读回" "Python, ib_async" "Deployed,Owner-Researcher,Collab-Developer"
            }
            group "数据清洗" {
                transformMarket = component "transform/market/transform_market.py" "MD4–MD6：bronze 转成 gold 的行，\n加写锁合并进公有 gold；\n只依赖 MarketTransform 接口" "Python" "Deployed,Partial,Owner-Researcher,Collab-Developer"
                transformIbkr = component "transform/market/ibkr/transform_ibkr.py" "IBKRTransform（MarketTransform 的 IBKR 实现）：\nIBKR 的日线、日内 K 线和合约信息转成标准行" "Python" "Deployed,Owner-Researcher"
                instruments = component "transform/market/ibkr/instruments.py" "用合约信息建证券主表和代码有效期；\n连续合约的 instrument_id、品种池的交易所日历" "Python" "Deployed,Owner-Researcher,Collab-Trader"
                unify = component "unify.py" "字段改成标准名，日期换成收盘时间戳（UTC）" "Python, CSV" "Deployed,Owner-Researcher"
                gold = component "gold.py" "先加写锁；按主键合并，\n值变了加新版本（known_from），写 Parquet 和同名 .json；\n也负责按 data_as_of 读" "Python" "Deployed,Owner-Researcher"
                tradingCalendar = component "transform/market/ibkr/calendars.py" "交易日历、换月日历：由合约信息的交易时段和到期日算出\n每个品种的交易日、开收盘时间、换月日；\n换月规则也给订单生成选合约用" "Python" "Deployed,Owner-Researcher,Collab-Trader"
            }
            group "运行流程" {
                mdWorkflow = component "workflow/workflow_md.py" "Workflow_MD：按顺序跑 MD1–MD7\n（extract_market.py 下载，transform_market.py 清洗、写 gold，\nfeature.py 算共享特征）；\noxs-data-update 的入口；调仓前策略的 data.py 调用它的 update()" "Python" "Deployed,Owner-Researcher,Collab-Developer"
                fnWorkflow = component "workflow/workflow_fn.py" "Workflow_FN：按顺序跑 FN1、FN2（extract_news.py 和 FedNews）；\noxs-data-update-fed 的入口" "Python" "Deployed,Owner-Researcher,Collab-Developer"
            }
            group "共享特征" {
                features = component "feature.py" "只在 data_update 里，写完公有 gold 之后：\n按各策略 config.yaml 的定义算共享特征，\n相同的定义只算一次，写进 feature/；\n也负责给 data.py 读" "Python" "Deployed,Partial,Owner-Researcher,Collab-PM"
            }
            group "新闻下载" {
                extractNews = component "extraction/news/extract_news.py" "FN1–FN2：读 RSS，下载新闻网页；\n用新闻目录去重，当天正文到 1 MB 就停；\n全文写 bronze 附下载记录，目录另存；只依赖 NewsSource 接口" "Python" "Deployed,Owner-Researcher,Collab-PM"
                fedNews = component "extraction/news/fed/extract_fed.py" "FedNews（NewsSource 的 Fed 实现）：\nFed 的 RSS 地址，解析 RSS，\n取网页 id=\"article\" 一块的正文" "Python" "Deployed,Owner-Researcher,Collab-PM"
            }
            group "文件布局" {
                layout = component "paths.py" "bronze、gold、feature 的目录和文件名规则" "Python" "Deployed,Owner-Researcher,Collab-Developer"
            }
        }
        !element simulation {
            group "Backtest 运行流程" {
                simCli = component "__main__.py" "命令行入口：python -m oxs.simulation backtest / daily-sim {name}" "Python" "LocalOnly,Owner-Researcher,Collab-Developer"
                backtestRun = component "workflow/workflow_bt.py" "一次回测的步骤：\n读到最近一个已收盘交易日的公有 gold（不下载、不连 IBKR），\n算每日权重，交给仿真引擎，写报告和每日回测收益" "Python" "LocalOnly,Owner-Researcher,Collab-PM"
                simReturns = component "backtest_returns.py" "把每日回测收益写成 backtest-returns.csv" "Python" "LocalOnly,Owner-Researcher,Collab-PM"
            }
            group "Daily Sim 运行流程" {
                dailySimRun = component "workflow/workflow_ds.py" "每个交易日自动运行，从策略上线日起：\n和 Backtest 同样的步骤、同一个引擎；\n只保存当天的仿真盈亏、仿真持仓，已有就不改" "Python" "NotDeployed,Owner-Risk,Collab-Researcher"
            }
            group "仿真引擎" {
                engine = component "simulation_engine.py" "Backtest 和 Daily Sim 共用：t 日信号，t+1 按策略的订单类型成交\n（市价 = 开盘价，moc = 收盘价，限价 = 碰到限价才成交）；\n算每日收益，按 config.yaml 的 costs 扣手续费和滑点；\n和实盘用同一个调仓日历" "Python" "LocalOnly,Partial,Owner-Researcher,Collab-PM"
            }
            group "仿真报告" {
                backtestReport = component "simulation_report.py" "把回测收益画成 PDF：\n回测曲线、回撤、IS / Embargo / OOS 指标；\n上线前由人看" "Python, matplotlib" "LocalOnly,Owner-Researcher,Collab-PM"
                sampleSplit = component "sample_split.py" "把回测区间分成 IS / Embargo / OOS" "Python" "LocalOnly,Owner-Researcher"
                simMetrics = component "performance_metrics.py" "年化收益、波动、Sharpe、最大回撤" "Python" "LocalOnly,Partial,Owner-Researcher,Collab-Risk"
                simTable = component "report_table.py" "在 PDF 里画表格" "Python, matplotlib" "LocalOnly,Owner-Researcher"
            }
        }
        !element live {
            group "命令行入口" {
                cli = component "__main__.py" "解析命令和参数，交给对应的运行流程" "Python" "Deployed,Owner-Developer,Collab-Trader"
            }
            group "运行流程" {
                liveRb = component "workflow/workflow_rb.py" "Workflow_RB：rebalance 按顺序调用 pre-trade 风控\n（先核对上一轮订单）、订单生成与提交；\nstrategy-pnl.csv 没到信号日时先跑一次 performance；\nschedule 打印 EventBridge 的调仓时间" "Python" "Deployed,Partial,Owner-Developer,Collab-Trader"
                livePf = component "workflow/workflow_pf.py" "Workflow_PF：performance 调用上一轮订单核对、post-trade，\n另读已保存的仿真盈亏、仿真持仓；\n不跑回测和仿真" "Python" "Deployed,Partial,Owner-Developer,Collab-Trader"
                liveReturns = component "backtest_returns.py" "读回测保存的每日收益（backtest-returns.csv），\n给 performance 对比；每日仿真做好后删掉" "Python" "Deployed,Owner-Researcher,Collab-PM"
                simResults = component "simulation_results.py" "读每日仿真保存的仿真盈亏、仿真持仓\n（sim-pnl.csv、sim-positions.csv），给收益归因" "Python" "Deployed,Owner-Risk,Collab-Researcher"
            }
            group "deployment 登记" {
                deploymentsPy = component "deployments.py" "deployment 登记 strategy/deployments.yaml：\n创建、激活、暂停、恢复、停止、关闭；\n一个账户同一时间一个 deployment；\n每次任务开始核对状态和账户 fence" "Python" "Deployed,Owner-Developer,Collab-PM"
            }
            group "券商接口" {
                brokerInit = component "brokers/__init__.py" "按 paper.broker 选券商并连接；支持的券商和订单类型" "Python" "Deployed,Owner-Developer,Collab-Trader"
                brokerPy = component "brokers/ibkr.py" "唯一连接 IBKR 的地方（经 IB Gateway）：\n账户、持仓、价格、下单、撤单；\n同时读写 IBKR 订单账本、成交账本、净值账本、持仓快照" "Python, ib_async" "Deployed,Owner-Trader,Collab-Developer"
                orderTypes = component "订单类型扩展" "Stop、Stop Limit、Trailing、MIT、LIT、TIF、改单；\nBracket、OCA、Combo 只到接口和测试；\n现有策略的订单类型不变" "Python" "Planned,Owner-Trader,Collab-Risk"
            }
        }
        !element strategyLoader {
            group "策略加载" {
                strategyLoad = component "loader.py" "读取并校验策略配置，导入取数和算权重的代码；\n实盘交易、仿真交易都经它加载策略" "Python" "Deployed,Owner-Architect,Collab-Developer"
            }
        }
        !element preTradeRisk {
            group "上一轮订单核对" {
                prevOrders = component "previous_round.py" "rebalance 算出每日权重之后、performance 开头都运行：\n查上一轮本策略订单，撤掉仍未成交的\n（只撤 client_order_id 前缀是本策略的单）；\n撤单后仍有挂单就不让调仓，未成交比例只写进记录" "Python" "Deployed,Owner-Trader,Collab-Risk"
            }
            group "调仓权重检查" {
                dataFresh = component "data_freshness.py" "数据不为空，且包含信号日" "Python" "Deployed,Owner-Risk,Accept-Architect,Collab-Researcher"
                weightCheck = component "weight_limits.py" "权重不超过 gross / net / 单个品种 / 做空上限" "Python" "Deployed,Owner-Risk,Accept-Architect,Collab-PM"
                accountCheck = component "account_status.py" "账户正常，策略资金不超过账户净值" "Python" "Deployed,Owner-Risk,Accept-Architect,Collab-Trader"
            }
            group "整数手订单检查" {
                orderCheck = component "order_limits.py" "订单数、单笔金额、换手率不超上限" "Python" "Deployed,Owner-Risk,Accept-Architect,Collab-Trader"
                orderApproval = component "order_approval.py" "跑完订单和保证金检查，全部通过才生成 CheckedOrders；\n订单提交只接受这个类型，没检查过的订单发不出去" "Python" "Deployed,Owner-Risk,Accept-Architect,Collab-Trader"
                marginCheck = component "margin_limits.py" "下单后的初始保证金不超上限\n（IBKR what-if 估算，不会真的下单）" "Python" "Deployed,Owner-Risk,Accept-Architect,Collab-Trader"
            }
        }
        !element execution {
            group "调仓日历" {
                rebalanceSessions = component "rebalance_sessions.py" "按 rebalance.days（D / W / M）判断哪天调仓，\n实盘和回测共用" "Python" "Deployed,Owner-PM,Collab-Trader"
                rebalanceTimes = component "rebalance_schedule.py" "一天里的调仓时间点：这次运行属于哪个时间点；\n生成 EventBridge 定时表达式" "Python" "Deployed,Owner-Developer,Collab-Trader"
            }
            group "订单生成" {
                futures = component "futures_contracts.py" "每个品种当前该交易哪个到期月合约；快到期就换月" "Python" "Deployed,Owner-Trader,Collab-Researcher"
                tradable = component "tradable_assets.py" "去掉不能交易或不能做空的品种" "Python" "Deployed,Owner-Trader,Collab-Risk"
                orderPlan = component "order_plan.py" "目标权重 → 整数手订单（含换月的平仓和开仓），算换手；\n限价单按最小价格变动取整" "Python" "Deployed,Owner-Trader,Collab-Risk"
                protectiveOrders = component "跨轮保护性订单管理" "Stop、Bracket、OCA 等挂单跨调仓轮保留；\n和每轮撤掉上一轮挂单的规则怎么并存，\n等设计草案确认" "Python" "TBD,Owner-Trader,Collab-Risk"
                comboRoll = component "Combo 换月" "用交易所的日历价差一单完成换月；\n现在是旧合约平仓、新合约开仓两笔，\n是否启用等设计草案确认" "Python" "TBD,Owner-Trader,Collab-Risk"
            }
            group "成本估算" {
                costEstimate = component "cost_estimate.py" "下单前估算每笔订单的手续费和滑点，\n写进调仓请求记录，不拦单；\n假设由 config.yaml 的 costs 定，不填就不估算" "Python" "Deployed,Owner-Trader,Collab-Researcher"
            }
            group "订单提交" {
                orderSubmit = component "order_submit.py" "能否提交（enabled、开盘、下单截止前）；\n按 client_order_id 去重后逐笔提交，临时错误重试" "Python" "Deployed,Owner-Trader,Collab-Developer"
            }
        }
        !element postTradeRisk {
            group "成交核对" {
                fills = component "fills.py" "每笔订单的成交数量、成交价 vs 收盘价、滑点" "Python" "Deployed,Owner-Trader,Collab-Risk"
                strategyPnl = component "strategy_pnl.py" "按持仓和成交算策略每日盈亏（不用账户净值）" "Python" "Deployed,Owner-Risk,Accept-Architect,Collab-PM"
                flexRecon = component "IBKR Flex 结单对账" "下载 IBKR Flex 结单（成交、手续费、持仓、净值），\n和订单账本、成交账本、净值账本逐项核对，\n差异写进对账记录" "Python" "Planned,Owner-Risk,Accept-Architect,Collab-Developer"
            }
            group "收益归因" {
                attribution = component "attribution.py" "同一天的实盘收益减仿真收益，差额拆成：\n成交价差、手续费、未成交、整数手取整、换月、剩余项；\n拆哪几项、滚动天数和阈值由 config.yaml 的 attribution 定" "Python" "Deployed,TBD,Owner-Risk,Accept-Architect,Collab-PM"
            }
            group "表现评估报告" {
                liveReport = component "live_report.py" "写 PDF：实盘收益、成交质量、收益归因" "Python, matplotlib" "Deployed,Owner-PM,Collab-Risk"
                postMetrics = component "performance_metrics.py" "年化收益、波动、Sharpe、最大回撤" "Python" "Deployed,Owner-Risk,Accept-Architect"
                postTable = component "report_table.py" "在 PDF 里画表格" "Python, matplotlib" "Deployed,Owner-Risk,Accept-Architect"
            }
            group "回撤降仓（rebalance 调用）" {
                drawdown = component "drawdown.py" "rebalance 调用：按实盘每日盈亏算回撤，\n达到阈值后全部目标权重按比例缩小；\n阈值、比例、恢复线由 config.yaml 的 drawdown 定，\n不填就不启用" "Python" "Deployed,Owner-Risk,Accept-Architect,Collab-PM"
            }
        }
        !element runtime {
            group "任务开始和结束" {
                taskPy = component "task.py" "任务开始时拿任务锁（deployment 拿账户锁），取回 records/；运行命令；\n任务结束时保存有变化的文件、写运行审计、删除锁，\n出错或被停止时也执行；\n只读命令不拿锁、不上传" "Python" "Deployed,Owner-Architect,Collab-Developer"
            }
            group "文件读写和写锁" {
                storagePy = component "storage.py" "所有文件读写的入口：\n有 OXS_S3_BUCKET 就用 S3，没有就用本机；\n只覆盖自己读过的版本；建锁、接管过期的锁" "Python, boto3" "Deployed,Owner-Architect,Collab-Developer"
            }
        }
        !element brokerInterface {
            group "券商接口定义" {
                brokerBase = component "base.py" "券商接口的定义和数据结构（账户、订单、成交）；\n订单号规则、交易日历和时钟；\n实盘交易、订单生成、风控、策略加载共用" "Python" "Deployed,Owner-Trader,Collab-Architect"
            }
        }
        !element research {
            group "因子算子" {
                factorOps = component "factor/operators.py" "构造因子用的时间序列和截面算子：\n滞后、滚动最小 / 最大 / 均值、滚动相关、条件选择等，\n输入输出都是 日期 × 品种 的宽表" "Python, numba" "LocalOnly,Owner-Researcher"
            }
            group "样本收益" {
                sampleReturns = component "sample/returns.py" "从收盘价算前向收益和按目标波动率调整后的收益，\n作为评价因子的标签" "Python" "LocalOnly,Owner-Researcher"
            }
            group "因子评价" {
                factorEval = component "eval/cs/metrics.py" "Rank IC、分组收益、Fama-MacBeth、IC 衰减、换手、尾部风险" "Python" "LocalOnly,Owner-Researcher,Collab-PM"
            }
            group "因子组合" {
                factorCombo = component "combination_factor/combine.py" "每个因子先按截面排名或 z-score 标准化，\n再加权平均成一个信号" "Python" "LocalOnly,Owner-Researcher,Collab-PM"
            }
        }
        !element hypothesis {
            group "入口和配置" {
                hypMain = component "__main__.py" "命令行：run（经 run_task 运行）、list、review；\noxs-research 的入口" "Python CLI" "Deployed,Owner-Developer,Collab-Researcher"
                hypConfig = component "config.yaml" "模型 ID、单价、月预算、每次调用的 token 上限、\n能涉及的品种、每次最多几条假设、去重读几天、\nagent 的轮数和工具的上限、用哪个引擎" "YAML" "Deployed,Owner-Researcher,Collab-Developer"
            }
            group "运行流程" {
                hypRunner = component "workflow_hy.py" "读当天新闻、已有摘要、当天以前的运行和最近的假设；\n分批过滤、写摘要（每批 10 篇，漏答的再分小批问），\n再把新的有关摘要交给引擎提出经济假设；\n按 D3 schema 校验后写出摘要和这次运行的结果" "Python" "Deployed,Owner-Researcher,Collab-PM"
            }
            group "agents：三个 agent" {
                hypSupervisor = component "agents/supervisor.py" "supervisor：用 LLM 选下一步（提出、批评、修改、结束），\n代码保证先批评再结束、最多修改 2 次" "Python" "Deployed,Owner-PM,Collab-Researcher"
                hypProposer = component "agents/hypothesis.py" "hypothesis agent：提示词（两个引擎共用），\n提出假设，按批评重写假设" "Python" "Deployed,Owner-PM,Collab-Researcher"
                hypCritic = component "agents/critic.py" "critic agent：用只读工具核对每条假设，\n给出 accept、revise 或 reject 和理由" "Python" "Deployed,Owner-PM,Collab-Researcher"
            }
            group "engines：两个引擎" {
                hypNative = component "engines/native.py" "native 引擎：只有 hypothesis agent，最多 10 轮，\n模型自己选只读工具，最后 record_hypotheses" "Python" "Deployed,Owner-PM,Collab-Researcher"
                hypGraph = component "engines/graph.py" "langgraph 引擎：三个 agent 的先后顺序和共享状态；\n流程见 agent-graph.svg" "Python, LangGraph" "Deployed,Owner-PM,Collab-Researcher"
            }
            group "common：共用" {
                hypDesk = component "common/desk.py" "当天的有关新闻、4 个只读工具（read_articles、\nsearch_news、past_hypotheses、price_history）和假设的校验：\n只能引用当天的有关新闻、配置里的品种" "Python" "Deployed,Owner-PM,Collab-Researcher"
                hypChat = component "common/chat_agent.py" "用 LangChain 跑一个 agent；每次调用前查费用上限，\n调用后把费用和内容交给 llm.py 记录" "Python, LangChain" "Deployed,Owner-Developer,Collab-Researcher"
                hypLlm = component "common/llm.py" "Converse API，每次发一段对话和几个工具，\ntoolChoice 让模型只用工具回答（摘要和最后一轮指定一个）；\n按 token 数 × 单价算费用，当天累计到上限就不再发；\n每次调用写进运行审计（只记新增的消息）和日志" "Python, boto3" "Deployed,Owner-Developer,Collab-Researcher"
            }
            group "评审" {
                hypReview = component "review.py" "追加一条评审：待看、采纳或否决（要写原因）；\n以前的不改，最新的一条是当前状态" "Python" "LocalOnly,Owner-Researcher"
            }
        }
        !element fund {
            group "入口和流程" {
                fundMain = component "__main__.py" "命令行：flow 录入入金、赎回、更正，\nscorecard、statement 生成报告" "Python" "LocalOnly,Owner-Developer,Accept-Account"
                fundWorkflow = component "workflow_fs.py" "Workflow_FS：读输入、算净值和份额、写报告；\n每次从第一天重算，--asof 选过去任何一天，\n--issue 另存一份不再覆盖的" "Python" "LocalOnly,Owner-Developer,Accept-Account"
            }
            group "输入和保存" {
                fundFiles = component "fund_files.py" "基金的设置、投资人、资金进出（只追加）；\n保存结果表和发出去的报告" "Python" "LocalOnly,Owner-Developer,Accept-Account"
                fundResults = component "strategy_results.py" "每个策略的每日盈亏和资金：\nlive、paper 读 strategy-pnl.csv，backtest 读回测收益；\n算资金配比，剩下的是现金；读收盘持仓，找出换仓" "Python" "LocalOnly,Owner-Developer,Accept-Risk,Collab-PM"
            }
            group "净值和费用" {
                fundAccounting = component "accounting.py" "每份价格；每笔入金单独算份额、管理费、\n高水位和业绩报酬；赎回先赎最早的一笔" "Python" "LocalOnly,Owner-Developer,Accept-Risk"
                fundFigures = component "figures.py" "收益、波动、Sharpe、回撤、VaR、和基准的比较、\n资金加权收益；不满一年不年化" "Python" "LocalOnly,Owner-Developer,Accept-Risk"
            }
            group "报告" {
                fundScorecard = component "scorecard.py" "基金 Scorecard PDF：基金介绍、钱怎么运作、为什么、\n业绩、风险、费用例子；不出现投资人" "Python, matplotlib" "LocalOnly,Owner-Developer,Accept-Account,Collab-PM"
                fundStatement = component "statement.py" "投资人对账单 PDF：钱在哪个策略、买了什么、\n为什么；市值怎么变的、收益率、每笔入金" "Python, matplotlib" "LocalOnly,Owner-Developer,Accept-Account"
                fundPage = component "report_page.py" "两份 PDF 共用的页眉、模拟标记、图和表格" "Python, matplotlib" "LocalOnly,Owner-Developer,Accept-Account"
            }
        }

        # ------------------------------------------------- C3 relationships
        # Same data flow as C2, one level down; the label says what the arrow carries.

        # strategy package
        config -> dataPy "资产集、数据字段、品种池有效期"
        config -> weightsPy "策略参数"
        config -> features "共享特征的定义"
        config -> strategyLoad "策略配置"
        dataPy -> strategyLoad "取数代码"
        weightsPy -> strategyLoad "算权重代码"
        dataPy -> mdWorkflow "本策略要用的数据" "Python 调用"
        mdWorkflow -> extractMarket "要补的品种、数据集、开始日期"
        mdWorkflow -> transformMarket "这次下载的 bronze 文件"
        sharedData -> dataPy "公有 gold、共享特征"
        # data.py reads through gold.py and feature.py of the ETL (left out of C2, which shows the store directly)
        gold -> dataPy "按时点过滤的日线"
        features -> dataPy "算好的共享特征"
        dataPy -> weightsPy "价格表"
        weightsPy -> liveRb "每日权重"
        weightsPy -> backtestRun "每日权重"
        weightsPy -> dailySimRun "每日权重"

        # strategy loading
        strategyLoad -> liveRb "校验过的策略"
        strategyLoad -> livePf "校验过的策略"
        strategyLoad -> backtestRun "校验过的策略"
        strategyLoad -> dailySimRun "校验过的策略"

        # etl
        sharedData -> download "已有数据、下载记录"
        sharedData -> extractMarket "已有数据、下载记录"
        extractMarket -> download "要下载的合约、开始日期"
        dp -> download "期货合约信息和日线" "TWS API socket（ib_async）"
        download -> sharedData "bronze、下载记录"
        download -> transformIbkr "bronze"
        transformIbkr -> instruments "期货合约信息"
        transformIbkr -> tradingCalendar "期货合约信息"
        transformIbkr -> unify "bronze"
        transformIbkr -> transformMarket "证券主表、标准化的日线"
        instruments -> unify "合约信息"
        transformMarket -> gold "证券主表、标准化的日线"
        gold -> sharedData "公有 gold"
        gold -> features "公有 gold 的日线"
        features -> sharedData "共享特征"
        layout -> download "bronze 的目录和文件名"
        layout -> features "feature 的目录和文件名"
        layout -> gold "gold 的目录和文件名"
        instruments -> tradingCalendar "连续合约 ID、交易所日历"
        fed -> extractNews "新闻目录和正文" "HTTPS（RSS、网页）"
        fedNews -> extractNews "RSS 地址、解析后的新闻目录和正文"
        extractNews -> sharedData "新闻全文、新闻目录"
        fnWorkflow -> extractNews "下载日期"

        # live
        qd -> cli "上线 / 下线指令"
        cli -> liveRb "命令和参数"
        cli -> livePf "命令和参数"
        cli -> deploymentsPy "deployment 命令"
        deploymentsPy -> liveRb "账户、资金、文件夹"
        deploymentsPy -> livePf "账户、资金、文件夹"
        broker -> brokerPy "时钟、账户、订单状态、净值" "TWS API socket（ib_async）"
        brokerPy -> broker "订单、撤单请求" "TWS API socket（ib_async）"
        brokerPy -> liveRb "时钟和交易日历"
        brokerPy -> records "IBKR 账本、持仓快照"
        records -> brokerPy "IBKR 订单账本、成交账本"
        liveRb -> brokerInit "券商名、账户名"
        livePf -> brokerInit "券商名、账户名"
        brokerInit -> brokerPy "账户名"
        rebalanceSessions -> liveRb "调仓日历"
        rebalanceTimes -> liveRb "当天的调仓时间点"
        liveRb -> records "调仓请求记录 JSON"
        records -> liveRb "调仓请求记录、每日盈亏"
        records -> livePf "调仓请求记录"
        records -> liveReturns "每日回测收益"
        liveReturns -> livePf "每日回测收益"
        records -> simResults "仿真盈亏、仿真持仓"
        simResults -> livePf "仿真盈亏、仿真持仓"

        # simulation
        qd -> simCli "回测命令"
        simCli -> backtestRun "策略名"
        simCli -> dailySimRun "策略名"
        sharedData -> backtestRun "全部历史价格（gold）"
        sharedData -> dailySimRun "到当天的历史价格（gold）"
        backtestRun -> engine "历史价格、每日权重"
        dailySimRun -> engine "历史价格、每日权重"
        rebalanceSessions -> engine "调仓日历"
        backtestRun -> simReturns "每日回测收益"
        simReturns -> records "每日回测收益 CSV"
        engine -> backtestReport "回测收益"
        sampleSplit -> backtestReport "IS / Embargo / OOS 区间"
        simMetrics -> backtestReport "收益和风险指标"
        simTable -> backtestReport "表格"
        backtestReport -> records "回测报告 PDF"
        dailySimRun -> records "当天的仿真盈亏、仿真持仓"

        # pre-trade: previous round, weight checks, order checks
        brokerPy -> prevOrders "上一轮订单的最新状态"
        prevOrders -> brokerPy "撤单请求、订单和成交"
        brokerPy -> accountCheck "账户快照"
        brokerPy -> marginCheck "what-if 保证金估算"
        liveRb -> dataFresh "数据"
        liveRb -> weightCheck "信号日调仓权重"
        weightCheck -> tradable "通过检查的调仓权重"
        orderPlan -> orderCheck "整数手订单"
        orderPlan -> marginCheck "整数手订单"
        orderCheck -> orderApproval "订单检查的结果"
        marginCheck -> orderApproval "保证金检查的结果"
        orderApproval -> orderSubmit "通过检查的订单（CheckedOrders）"

        # execution
        brokerPy -> tradable "可交易、可做空"
        brokerPy -> orderPlan "持仓、最新价、购买力"
        liveRb -> futures "品种池、证券主表、执行日"
        tradable -> orderPlan "能交易的品种的权重"
        futures -> orderPlan "要交易的合约、合约乘数"
        orderPlan -> costEstimate "整数手订单"
        orderPlan -> protectiveOrders "整数手订单"
        futures -> comboRoll "要换月的合约"
        records -> orderSubmit "IBKR 订单账本"
        orderSubmit -> brokerPy "整数手订单"

        # post-trade: drawdown (rebalance), then the performance request after the close
        liveRb -> drawdown "实盘每日盈亏"
        drawdown -> liveRb "回撤和缩放比例"
        livePf -> fills "订单和收盘价"
        livePf -> strategyPnl "订单、手续费、收盘价"
        livePf -> attribution "成交、持仓快照、仿真结果"
        livePf -> liveReport "实盘收益"
        strategyPnl -> attribution "策略每日盈亏"
        strategyPnl -> records "策略每日盈亏"
        fills -> liveReport "每笔成交和滑点"
        fills -> flexRecon "本系统的成交、手续费"
        attribution -> liveReport "收益归因"
        attribution -> records "收益归因"
        postMetrics -> liveReport "收益和风险指标"
        postTable -> liveReport "表格"
        liveReport -> records "表现评估报告 PDF"

        # research
        qr -> factorOps "构造因子的算子"
        qr -> sampleReturns "前向收益"
        qr -> factorEval "因子评价指标"
        qr -> factorCombo "多个因子"
        factorOps -> factorEval "因子值"
        sampleReturns -> factorEval "前向收益（标签）"

        # task run and storage; the commands each task runs are left out of C2 (Aside)
        records -> storagePy "上次保存的 records/"
        storagePy -> taskPy "取回的文件"
        taskPy -> storagePy "有变化的文件、运行审计"
        storagePy -> records "本策略的文件、运行审计"
        storagePy -> sharedData "供应商目录、运行审计"
        live -> taskPy "要运行的命令" "" "Aside"
        simulation -> taskPy "要运行的命令" "" "Aside"
        etl -> taskPy "要运行的命令" "" "Aside"

        # economic hypotheses
        hypMain -> hypRunner "run 命令"
        hypConfig -> hypLlm "模型、单价、上限"
        sharedData -> hypRunner "新闻、以前的运行和假设"
        sharedData -> hypDesk "新闻正文、摘要、日线"
        hypRunner -> hypLlm "过滤、写摘要的请求"
        hypRunner -> hypNative "有关摘要、最近的假设"
        hypNative -> hypLlm "agent 每一轮的请求"
        hypRunner -> hypGraph "有关摘要、最近的假设"
        hypProposer -> hypNative "提示词"
        hypDesk -> hypNative "工具结果、校验过的假设"
        hypGraph -> hypSupervisor "假设、批评、剩余修改次数"
        hypGraph -> hypProposer "要改的假设和批评"
        hypGraph -> hypCritic "要批评的假设"
        hypSupervisor -> hypChat "提示词、工具"
        hypProposer -> hypChat "提示词、工具"
        hypCritic -> hypChat "提示词、工具"
        hypDesk -> hypChat "工具结果"
        hypChat -> hypLlm "费用上限的检查、调用记录"
        hypChat -> bedrock "Converse API 请求" "HTTPS（Bedrock Converse API）"
        hypLlm -> bedrock "Converse API 请求" "HTTPS（Bedrock Converse API）"
        hypRunner -> sharedData "新闻摘要、经济假设"
        sharedData -> hypMain "最近的假设和状态"
        qr -> hypMain "review 命令"
        hypMain -> hypReview "评审"
        hypReview -> sharedData "评审记录"

        # fund: contributions and redemptions, net value per contribution, the two reports
        owner -> fundMain "flow 命令"
        fundMain -> fundWorkflow "要做的命令"
        fundWorkflow -> fundFiles "三张结果表"
        fundMain -> fundFiles "一笔入金、赎回或更正"
        fundFiles -> fundData "资金进出、结果表、发出的报告"
        fundData -> fundFiles "设置、投资人、资金进出"
        fundFiles -> fundWorkflow "核对过的设置、投资人、资金进出"
        records -> fundResults "每日盈亏或回测收益"
        fundResults -> fundWorkflow "每个策略的盈亏和资金"
        sharedData -> fundWorkflow "基准的日线"
        fundWorkflow -> fundAccounting "基金盈亏、资金进出、费率"
        fundAccounting -> fundResults "基金净值"
        fundWorkflow -> fundScorecard "净值、资金配比、基准"
        fundWorkflow -> fundStatement "一个投资人的入金、市值、费用"
        fundFigures -> fundScorecard "收益和风险指标"
        fundFigures -> fundStatement "时间加权、资金加权收益"
        fundPage -> fundScorecard "页面、图、表格"
        fundPage -> fundStatement "页面、图、表格"
        fundScorecard -> fundData "基金 Scorecard PDF"
        fundStatement -> fundData "投资人对账单 PDF"

        # broker interface: what each file imports from base.py
        brokerBase -> brokerPy "接口定义、数据结构"
        brokerBase -> orderTypes "订单接口定义"
        brokerBase -> liveRb "订单号规则、交易时段"
        brokerBase -> livePf "订单号规则、交易时段"
        brokerBase -> strategyLoad "支持的券商、订单类型"
        brokerBase -> orderPlan "订单数据结构"
        brokerBase -> orderSubmit "订单状态、CheckedOrders"
        brokerBase -> orderApproval "CheckedOrders"
        brokerBase -> prevOrders "订单号规则、交易日历"
        brokerBase -> fills "订单号规则"
        brokerBase -> strategyPnl "订单号规则"
        brokerBase -> attribution "订单号规则、交易日历"

    }

    views {

        systemContext oxs "C1-context" "C1 System Context｜Oxford Street 和用它的人、外部系统；系统内部见 C2-containers，每个任务的先后顺序见 C2_Container/ 的各任务文件夹" {
            include *
            # QuantConnect has no arrow to Oxford Street: the Researcher ports the code by hand
            include qc qcDp
            include owner trader
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/3_architecture/System_architecture/render/layout-elk.puml"
            }
        }

        container oxs "C2-containers" "C2 Container｜箭头起点 = 数据源，终点 = 收到数据的代码或存储；每个 container 的内部见 C3-*，先后顺序见 C2_Container/ 的各任务文件夹 的任务流程图" {
            include *
            exclude "relationship.tag==Aside"
            # data.py reads the store through the ETL's gold.py and feature.py; C2 draws the store -> 策略包 arrow
            exclude "etl -> strategy"
            include qcDp
            autoLayout tb
            properties {
                "plantuml.includes" "../../docs/3_architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component live "C3-live" "C3 Component：实盘交易 /src/oxs/live｜rebalance 由 EventBridge 按调仓频率定时触发，performance 每个交易日收盘后；顺序见 Workflow_RB、Workflow_PF" {
            include *
            exclude "relationship.tag==Aside"
            # the "Definition" container arrows are drawn in C2-containers; C3 shows the file-level ones
            exclude "relationship.tag==Definition"
            autoLayout tb
            properties {
                "plantuml.includes" "../../docs/3_architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component preTradeRisk "C3-risk-pre-trade" "C3 Component：Pre-trade 风控 /src/oxs/risk/pre_trade｜rebalance 里算出每日权重之后、下单之前；上一轮订单核对 performance 也调用" {
            include *
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/3_architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component postTradeRisk "C3-risk-post-trade" "C3 Component：Post-trade 风控 /src/oxs/risk/post_trade｜performance 每个交易日收盘后；回撤降仓由 rebalance 调用；券商数据和 IBKR 账本读写见 C3-live" {
            include *
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/3_architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component execution "C3-execution" "C3 Component：订单生成与提交 /src/oxs/execution｜rebalance 实盘调仓请求的最后一段；调仓日历实盘和回测共用" {
            include *
            exclude "relationship.tag==Aside"
            # call lines (tag "Call") are drawn in C2-containers only
            exclude "relationship.tag==Call"
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/3_architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component simulation "C3-simulation" "C3 Component：仿真交易 /src/oxs/simulation｜backtest 由 Developer 手动运行，不需要账户；Daily Sim 每个交易日自动运行；实盘交易都不调用；输入是策略包算出的原始每日权重，不经过风控和整数手取整" {
            include *
            exclude "relationship.tag==Aside"
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/3_architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component etl "C3-etl" "C3 Component：数据ETL /src/oxs/etl｜oxs-live 调仓前只补本策略缺的数据，oxs-data-update 每日休市后增量更新（第一次即全量），共享特征只在 data_update 里算；新闻只在 data_update_fed 里下载" {
            include *
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/3_architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component strategy "C3-strategy" "C3 Component：策略包 /strategy/{name}｜下载和清洗见 C3-etl" {
            include *
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/3_architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component research "C3-research" "C3 Component：策略研究 /src/oxs/research｜研究、移植的顺序见 Workflow_LC" {
            include *
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/3_architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component hypothesis "C3-agent_hypothesis" "C3 Component：经济假设 /src/oxs/agent_hypothesis｜新闻下载见 C3-etl；顺序见 Workflow_HY" {
            include *
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/3_architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component fund "C3-fund" "C3 Component：基金 /src/oxs/fund｜只读策略的盈亏，不连 IBKR、不下单；顺序见 Workflow_FS" {
            include *
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/3_architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component strategyLoader "C3-strategy-loader" "C3 Component：策略加载 /src/oxs/strategy_loader｜rebalance、performance 由实盘交易调用，backtest、daily_sim 由仿真交易调用，用的是同一个文件" {
            include *
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/3_architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component brokerInterface "C3-broker-interface" "C3 Component：券商接口定义 /src/oxs/broker_interface｜实盘交易、订单生成与提交、Pre-trade 风控、Post-trade 风控、策略加载都 import 这一个文件，不 import 实盘交易" {
            include *
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/3_architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component runtime "C3-runtime" "C3 Component：任务运行与存储 /src/oxs/runtime｜每个任务开始和结束时运行；各 container 读写文件也经过 storage.py，写在各自的 C3 图里" {
            include *
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/3_architecture/System_architecture/render/layout-elk.puml"
            }
        }

        # ------------------------------------------------- scenes: one sequence diagram each, messages in step order
        dynamic oxs "Workflow_LC" "Workflow LC 策略生命周期｜{steps}｜人工完成：研究、移植、回测、上线；回测的内部见 Workflow_BT" {
            qcDp -> qc "LC1"
            qr -> qc "LC2"
            qr -> research "LC3"
            qc -> dp "LC4"
            qr -> strategy "LC5"
            qd -> simulation "LC6.1"
            simulation -> records "LC6.2"
            qd -> live "LC7｜启用 / 停用定时任务；deployment create / activate / pause / resume / stop / close"
            properties {
                "plantuml.sequenceDiagram" "true"
            }
        }

        dynamic live "Workflow_RB" "Workflow RB rebalance 实盘调仓｜{steps}｜EventBridge 按调仓频率定时触发；数据更新的内部见 Workflow_MD" {
            config -> strategyLoad "RB1.1"
            strategyLoad -> liveRb "RB1.2｜加载策略配置、取数和算权重的代码"
            broker -> brokerPy "RB2.1｜经 IB Gateway"
            brokerPy -> liveRb "RB2.1｜信号日 t、执行日 t+1"
            rebalanceSessions -> liveRb "RB2.2｜今天不是调仓日就结束"
            dataPy -> mdWorkflow "RB3.1｜data.py 调用数据ETL 的 update()"
            sharedData -> extractMarket "RB3.2"
            dp -> download "RB3.3"
            download -> sharedData "RB3.4｜写进 providers/ibkr/bronze/"
            gold -> sharedData "RB3.4｜写进 gold/"
            config -> dataPy "RB4.1｜universe 每个成员带 valid_from / valid_to；按日期换成 instrument_id"
            sharedData -> dataPy "RB4.2"
            weightsPy -> liveRb "RB5"
            records -> liveRb "RB6.1｜读 strategy-pnl.csv；文件没更新到信号日时，--submit 先跑一次 performance 再读"
            liveRb -> drawdown "RB6.2"
            drawdown -> liveRb "RB6.3｜drawdown.py 自己不写文件"
            broker -> brokerPy "RB7.1.1"
            brokerPy -> prevOrders "RB7.1.2｜交给上一轮订单核对"
            prevOrders -> brokerPy "RB7.2.1"
            brokerPy -> broker "RB7.2.2"
            brokerPy -> records "RB7.3"
            broker -> brokerPy "RB8.1"
            brokerPy -> accountCheck "RB8.2｜Pre-trade 用到账户状态"
            brokerPy -> orderPlan "RB8.3｜订单生成用到持仓、最新价、购买力"
            liveRb -> dataFresh "RB9｜检查数据"
            liveRb -> weightCheck "RB9｜检查信号日调仓权重"
            weightCheck -> tradable "RB10｜RB9 的检查全部通过才继续"
            orderPlan -> orderCheck "RB11｜订单超限就停"
            orderApproval -> orderSubmit "RB12｜干跑到此为止"
            records -> orderSubmit "RB13"
            orderSubmit -> brokerPy "RB14.1｜逐笔提交"
            brokerPy -> broker "RB14.2｜先写进 IBKR 订单账本再发"
            liveRb -> records "RB15｜每次实盘调仓请求一个文件"
            properties {
                "plantuml.sequenceDiagram" "true"
            }
        }

        dynamic live "Workflow_PF" "Workflow PF performance 实盘表现评估｜{steps}｜每个交易日收盘后；上一轮订单核对和 rebalance 用同一个文件（C3-risk-pre-trade）" {
            broker -> brokerPy "PF1.1"
            brokerPy -> prevOrders "PF1.2"
            prevOrders -> brokerPy "PF2.1"
            brokerPy -> broker "PF2.2"
            brokerPy -> records "PF3｜写进 IBKR 订单账本、成交账本"
            broker -> brokerPy "PF4.1"
            brokerPy -> records "PF4.2｜写进 IBKR 净值账本、持仓快照"
            records -> livePf "PF5｜读调仓请求记录"
            records -> brokerPy "PF6｜读 IBKR 订单账本、成交账本"
            records -> simResults "PF7｜读 sim-pnl.csv、sim-positions.csv"
            simResults -> livePf "PF7"
            livePf -> fills "PF8.1｜成交质量"
            livePf -> strategyPnl "PF8.1｜策略每日盈亏"
            livePf -> attribution "PF8.1｜收益归因"
            livePf -> liveReport "PF8.1｜实盘收益"
            strategyPnl -> records "PF8.2｜strategy-pnl.csv"
            attribution -> records "PF8.2｜performance-attribution.csv"
            liveReport -> records "PF9"
            properties {
                "plantuml.sequenceDiagram" "true"
            }
        }

        dynamic etl "Workflow_MD" "Workflow MD data_update 行情数据更新｜{steps}｜每日休市后增量更新（第一次即全量）；oxs-live 调仓前也跑 MD1–MD6，只补本策略缺的数据（RB3）" {
            sharedData -> extractMarket "MD1"
            dp -> download "MD2"
            download -> sharedData "MD3｜写进 providers/{provider}/bronze/"
            transformIbkr -> instruments "MD4.1"
            transformIbkr -> tradingCalendar "MD4.1"
            transformMarket -> gold "MD4.2"
            gold -> sharedData "MD4.3"
            download -> transformIbkr "MD5.1"
            transformIbkr -> unify "MD5.2"
            transformMarket -> gold "MD6.1"
            gold -> sharedData "MD6.2"
            gold -> features "MD7.1"
            features -> sharedData "MD7.2"
            properties {
                "plantuml.sequenceDiagram" "true"
            }
        }

        dynamic etl "Workflow_FN" "Workflow FN data_update_fed Fed 新闻下载｜{steps}｜每日休市后；新闻由 Workflow_HY 读" {
            fed -> extractNews "FN1"
            extractNews -> sharedData "FN2｜写进 providers/fed/bronze/news/、research/news/"
            properties {
                "plantuml.sequenceDiagram" "true"
            }
        }

        dynamic hypothesis "Workflow_HY" "Workflow HY research_hypothesis 经济假设｜{steps}｜每个交易日 17:15（芝加哥时间），在新闻下载之后；review 由 Researcher 手动运行" {
            hypMain -> hypRunner "HY1.1"
            sharedData -> hypRunner "HY1.2"
            sharedData -> hypDesk "HY1.3"
            hypRunner -> hypLlm "HY2.1"
            hypRunner -> hypNative "HY2.2"
            hypNative -> hypLlm "HY2.3"
            hypLlm -> bedrock "HY2.4"
            hypRunner -> sharedData "HY3｜写进 research/news/date=…/summary.jsonl、research/hypothesis/date=…/{run_id}.json；运行出错也写出这次的费用"
            sharedData -> hypMain "HY4｜list 命令打印最近的假设和最新状态"
            qr -> hypMain "HY5.1"
            hypMain -> hypReview "HY5.2"
            hypReview -> sharedData "HY5.3"
            properties {
                "plantuml.sequenceDiagram" "true"
            }
        }

        dynamic simulation "Workflow_BT" "Workflow BT backtest 回测｜{steps}｜Developer 在本机手动运行，随时可跑，不需要账户；上线前必须看过回测报告（LC6）" {
            qd -> simCli "BT1.1"
            simCli -> backtestRun "BT1.2"
            strategyLoad -> backtestRun "BT1.3"
            sharedData -> backtestRun "BT1.4"
            weightsPy -> backtestRun "BT1.5"
            backtestRun -> engine "BT1.6"
            rebalanceSessions -> engine "BT1.7"
            backtestRun -> simReturns "BT2.1"
            simReturns -> records "BT2.2"
            engine -> backtestReport "BT2.3"
            backtestReport -> records "BT2.4"
            properties {
                "plantuml.sequenceDiagram" "true"
            }
        }

        dynamic simulation "Workflow_DS" "Workflow DS daily_sim 每日仿真｜{steps}｜每个交易日 data_update 成功后自动运行（部署未定义）；performance 读它的结果做收益归因（PF7）" {
            simCli -> dailySimRun "DS1.1"
            strategyLoad -> dailySimRun "DS1.2"
            sharedData -> dailySimRun "DS1.3"
            weightsPy -> dailySimRun "DS1.4"
            dailySimRun -> engine "DS1.5"
            dailySimRun -> records "DS2｜列和策略每日盈亏、持仓快照相同"
            properties {
                "plantuml.sequenceDiagram" "true"
            }
        }

        dynamic fund "Workflow_FS" "Workflow FS 基金 Scorecard 和对账单｜{steps}｜人工在本机运行；不连 IBKR，不下单" {
            owner -> fundMain "FS1.1"
            fundMain -> fundFiles "FS1.2"
            fundFiles -> fundData "FS1.3"
            fundMain -> fundWorkflow "FS2.1"
            fundData -> fundFiles "FS2.2"
            fundFiles -> fundWorkflow "FS2.3"
            records -> fundResults "FS2.4"
            fundResults -> fundWorkflow "FS2.5"
            sharedData -> fundWorkflow "FS2.6"
            fundWorkflow -> fundAccounting "FS3.1"
            fundAccounting -> fundResults "FS3.2"
            fundWorkflow -> fundFiles "FS3.3"
            fundFiles -> fundData "FS3.4"
            fundWorkflow -> fundScorecard "FS4.1"
            fundFigures -> fundScorecard "FS4.2"
            fundScorecard -> fundData "FS4.3"
            fundWorkflow -> fundStatement "FS5.1"
            fundFigures -> fundStatement "FS5.2"
            fundStatement -> fundData "FS5.3"
            properties {
                "plantuml.sequenceDiagram" "true"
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
            element "Owner-Account" {
                opacity 100
            }
            element "Owner-Researcher" {
                opacity 100
            }
            element "Owner-PM" {
                opacity 100
            }
            element "Owner-Risk" {
                opacity 100
            }
            element "Owner-Trader" {
                opacity 100
            }
            element "Accept-Architect" {
                opacity 100
            }
            element "Accept-Risk" {
                opacity 100
            }
            element "Accept-Account" {
                opacity 100
            }
            element "Owner-Product" {
                opacity 100
            }
            element "Owner-Architect" {
                opacity 100
            }
            element "Owner-Developer" {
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
            element "Library" {
                background #5a9bd8
            }
            element "Store" {
                shape Cylinder
            }
            # Exported only when a tag has a style; compact-labels.py drops this node's box
            relationship "Relationship" {
                style solid
                thickness 2
                color #444444
            }
            # shared definitions a container imports (arrows.py TAGGED)
            relationship "Definition" {
                color #9e9e9e
                style dashed
                thickness 1
            }
            # a call, not a data flow (arrows.py TAGGED)
            relationship "Call" {
                color #424242
                style dotted
            }
            # decided, no code yet: grey dashed, like the "Planned" boxes
            relationship "Planned" {
                color #999999
                style dashed
            }
        }
    }
}
