/*
 * Oxford Street - C4 model (Structurizr DSL)
 *
 * Source of every diagram in docs/architecture/System_architecture/. Edit this file, then run
 *     make diagrams
 * to regenerate the SVGs (Structurizr CLI -> PlantUML -> SVG).
 *
 * Views (file name = view key), placed by render/place.py: C1 in System_architecture/, the full C2 in C2_Container/, each
 * task workflow next to its own C2 (C2_<scene>, cut from the full C2 by render/compact-labels.py) in
 * C2_Container/<scene folder>/, the C3s in C3_Component/, the C4s in C4_Code/, and the deployment view in
 * Infra_architecture/ as I0 (I0-deployment-ibkr.svg):
 *   C1-context            people, this system, external systems
 *   C2-containers         runnable parts, shared libraries, data stores
 *   Workflow_<scene>      one sequence diagram per scene (task workflow): LC, RB, PF, MD, FN, HY, BT, DS (render/steps.py
 *                         SCENES); a step drawn by several arrows is split into sub-steps (LC6.1, LC6.2) in step-mapping.csv
 *   C2_<scene>            not a view here: the full C2 cut down to one workflow by render/compact-labels.py
 *   C3-<container>        one per container: one box = one code file, grouped by responsibility; fill = code status,
 *                         badge = deployment status (tags in the component declaration, legend in render/arrows.py)
 *   C3-live-rebalance     one `oxs.live rebalance` run, file by file, as a sequence diagram
 *   I0-deployment-ibkr    AWS and IBKR: how each ECS task starts and ends (TK steps), paper.broker: ibkr; first of the I diagrams
 *   C4-<container>        not in this workspace: render/code-diagrams.py draws one per C3 from the .py files
 *   Note: a C4 "container" (box inside a deployment node) is a Python package, not a Docker container;
 *   the Docker containers are the "ECS task ..." deployment nodes, one container each.
 *
 * Conventions:
 *   Arrows are data flows: the start gives the data, the end receives it; one arrow per pair and direction.
 *   Static views (C1, C2, C3) write on each arrow what it carries, in a few words, and no step number; C1 and C2 also
 *   number every arrow 1, 2, 3… (compact-labels.py, valid in that view only).
 *   Steps: one number per step, a scene prefix and a number inside the scene (RB5, RB7.1). The numbers and their
 *   text are defined in step-mapping.csv only. A dynamic view writes "RB5" or "RB5｜<what happens on this arrow>" on
 *   each message, in step order; compact-labels.py takes the rest from the CSV. The deployment view writes the TK steps
 *   as "TK1[rebalance]｜<detail>"; its unnumbered arrows name their tasks ("[data_update] <data> >> <effect>") and get a
 *   letter. render/steps.py checks every file against the CSV; Data_architecture/registry.md R4 lists the same steps.
 *   C1 / C2 boxes are named by what they do, never by file name. A C3 box is named by its file's path in the
 *   container's folder; function names are in C4 only.
 *   Tag "Library" = shared code, never run on its own (dashed border).
 *   Tag "Aside" = a link left out of C2 and the busier C3 views.
 *   Every box and arrow is the decided design; what the code does not do yet is listed in docs/next_update/src_update/.
 *   Only C3 marks the code status: no tag = implemented, "Partial" = in use, part of the design not done yet (yellow),
 *   "Planned" = decided, no code file yet (grey dashed), "TBD" = how to do it is not confirmed (orange dotted); and the
 *   deployment status: "Deployed" [prod·paper], "NotDeployed" [未部署], "LocalOnly" [只在本机]; and the business
 *   owner: "Owner-<role>" (one, drawn on the box) and "Collab-<role>" (roles in render/owners.py ROLES, which also
 *   writes the owner table of each module README; "Owner-TBD" = owner not confirmed yet).
 *   Container arrows are declared before the component arrows, so Structurizr adds no implied arrow next to them.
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
            }

            # Stores on S3, drawn outside the code; 策略数据 = strategy/{name}/ (records/, _meta/, config and code copies); market data is only in 共享数据
            group "AWS S3 · Oxford Street 云数据 · s3://oxs-s3-bucket-1213/" {
                records = container "策略数据" "每个策略的运行记录、报告、\n账本和锁" "Files" "Store"
                sharedData = container "共享数据" "供应商数据、公有 gold、\n共享特征和研究数据" "Files" "Store"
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
                config = component "config.yaml" "资产集、调仓频率、回看长度、样本划分、参数、风控上限；\n可选：回撤降仓、成本假设、收益归因、共享特征\n（不填就不启用）" "YAML" "Deployed,Partial,Owner-Strategy,Collab-Risk"
            }
            group "数据获取" {
                dataPy = component "data.py" "调用数据ETL 补齐缺失数据，\n再从公有 gold 读本策略品种池的价格表\n（按 data_as_of 过滤，不落盘）" "Python" "Deployed,Partial,Owner-ETL,Collab-Strategy"
            }
            group "权重计算" {
                weightsPy = component "weights.py" "用价格表和策略参数算每个交易日的目标权重；\n限价单还给出限价" "Python" "Deployed,Owner-Strategy,Collab-ETL"
            }
        }
        !element etl {
            group "行情下载" {
                download = component "provider/ibkr/extract.py" "从 IBKR 下载合约信息和日线；\n原样存成 bronze，附下载记录；\n也负责读回已下载的文件" "Python, ib_async" "Deployed,Owner-ETL,Collab-Ops"
            }
            group "数据清洗" {
                pipeline = component "provider/ibkr/pipeline.py" "串起一次行情更新：\n看下载记录找出缺的数据、下载、清洗、写 gold，\ndata_update 里再算共享特征；\noxs-data-update 的入口" "Python" "Deployed,Partial,Owner-ETL,Collab-Ops"
                instruments = component "provider/ibkr/instruments.py" "用合约信息建证券主表和代码有效期；\n连续合约的 instrument_id、品种池的交易所日历" "Python" "Deployed,Owner-ETL,Collab-Trader"
                unify = component "unify.py" "字段改成标准名，日期换成收盘时间戳（UTC）" "Python, CSV" "Deployed,Owner-ETL"
                gold = component "gold.py" "先加写锁；按主键合并，\n值变了加新版本（known_from），写 Parquet 和同名 .json；\n也负责按 data_as_of 读" "Python" "Deployed,Owner-ETL,Collab-Sim"
                tradingCalendar = component "交易日历、换月日历" "由合约信息的交易时段和到期日算出：\n每个品种的交易日、开收盘时间、换月日；\n给调仓日历和换月判断用" "Python" "Planned,Owner-ETL,Collab-Trader"
            }
            group "共享特征" {
                features = component "feature.py" "只在 data_update 里，写完公有 gold 之后：\n按各策略 config.yaml 的定义算共享特征，\n相同的定义只算一次，写进 feature/；\n也负责给 data.py 读" "Python" "Deployed,Partial,Owner-ETL,Collab-Strategy"
            }
            group "新闻下载" {
                fedNews = component "provider/fed/news.py" "读 Fed RSS，下载新闻网页、取出正文；\n用新闻目录去重，当天正文到 1 MB 就停；\n全文写 bronze 附下载记录，目录另存；\noxs-data-update-fed 的入口" "Python" "Deployed,Owner-ETL,Collab-Strategy"
            }
            group "文件布局" {
                layout = component "paths.py" "bronze、gold、feature 的目录和文件名规则" "Python" "Deployed,Owner-ETL,Collab-Ops"
            }
        }
        !element simulation {
            group "Backtest 运行流程" {
                simCli = component "__main__.py" "命令行入口：python -m oxs.simulation backtest / daily-sim {name}" "Python" "LocalOnly,Owner-Sim,Collab-Ops"
                backtestRun = component "backtest_run.py" "一次回测的步骤：\n读到最近一个已收盘交易日的公有 gold（不下载、不连 IBKR），\n算每日权重，交给仿真引擎，写报告和每日回测收益" "Python" "LocalOnly,Owner-Sim,Collab-Strategy"
                simReturns = component "backtest_returns.py" "把每日回测收益写成 backtest-returns.csv" "Python" "LocalOnly,Owner-Sim,Collab-Strategy"
            }
            group "Daily Sim 运行流程" {
                dailySimRun = component "daily_sim.py" "每个交易日自动运行，从策略上线日起：\n和 Backtest 同样的步骤、同一个引擎；\n只保存当天的仿真盈亏、仿真持仓，已有就不改" "Python" "NotDeployed,Owner-Sim,Collab-Risk"
            }
            group "仿真引擎" {
                engine = component "simulation_engine.py" "Backtest 和 Daily Sim 共用：t 日信号，t+1 按策略的订单类型成交\n（市价 = 开盘价，moc = 收盘价，限价 = 碰到限价才成交）；\n算每日收益，按 config.yaml 的 costs 扣手续费和滑点；\n和实盘用同一个调仓日历" "Python" "LocalOnly,Partial,Owner-Sim,Collab-Strategy"
            }
            group "仿真报告" {
                backtestReport = component "simulation_report.py" "把回测收益画成 PDF：\n回测曲线、回撤、IS / Embargo / OOS 指标；\n上线前由人看" "Python, matplotlib" "LocalOnly,Owner-Sim,Collab-Strategy"
                sampleSplit = component "sample_split.py" "把回测区间分成 IS / Embargo / OOS" "Python" "LocalOnly,Owner-Sim,Collab-ETL"
                simMetrics = component "performance_metrics.py" "年化收益、波动、Sharpe、最大回撤" "Python" "LocalOnly,Partial,Owner-Sim,Collab-Risk"
                simTable = component "report_table.py" "在 PDF 里画表格" "Python, matplotlib" "LocalOnly,Owner-Sim"
            }
        }
        !element live {
            group "命令行入口" {
                cli = component "__main__.py" "解析命令和参数，交给对应的运行流程" "Python" "Deployed,Owner-Ops,Collab-Trader"
            }
            group "运行流程" {
                runner = component "runner.py" "每个命令的步骤：\nrebalance 按顺序调用 pre-trade 风控（先核对上一轮订单）、\n订单生成与提交；\nperformance 调用上一轮订单核对、post-trade，\n另读已保存的仿真盈亏、仿真持仓；\n都不跑回测和仿真" "Python" "Deployed,Partial,Owner-Ops,Collab-Trader"
                liveReturns = component "backtest_returns.py" "读回测保存的每日收益（backtest-returns.csv），\n给 performance 对比；每日仿真做好后删掉" "Python" "Deployed,Owner-Sim,Collab-Strategy"
                simResults = component "simulation_results.py" "读每日仿真保存的仿真盈亏、仿真持仓\n（sim-pnl.csv、sim-positions.csv），给收益归因" "Python" "Deployed,Owner-Sim,Collab-Risk"
            }
            group "deployment 登记" {
                deploymentsPy = component "deployments.py" "deployment 登记 strategy/deployments.yaml：\n创建、激活、暂停、恢复、停止、关闭；\n一个账户同一时间一个 deployment；\n每次任务开始核对状态和账户 fence" "Python" "Deployed,Owner-Ops,Collab-Strategy"
            }
            group "券商接口" {
                brokerInit = component "brokers/__init__.py" "按 paper.broker 选券商并连接；支持的券商和订单类型" "Python" "Deployed,Owner-Ops,Collab-Trader"
                brokerPy = component "brokers/ibkr.py" "唯一连接 IBKR 的地方（经 IB Gateway）：\n账户、持仓、价格、下单、撤单；\n同时读写 IBKR 订单账本、成交账本、净值账本、持仓快照" "Python, ib_async" "Deployed,Owner-Trader,Collab-Ops"
                orderTypes = component "订单类型扩展" "Stop、Stop Limit、Trailing、MIT、LIT、TIF、改单；\nBracket、OCA、Combo 只到接口和测试；\n现有策略的订单类型不变" "Python" "Planned,Owner-Trader,Collab-Risk"
            }
        }
        !element strategyLoader {
            group "策略加载" {
                strategyLoad = component "loader.py" "读取并校验策略配置，导入取数和算权重的代码；\n实盘交易、仿真交易都经它加载策略" "Python" "Deployed,Owner-Ops,Collab-Sim"
            }
        }
        !element preTradeRisk {
            group "上一轮订单核对" {
                prevOrders = component "previous_round.py" "rebalance 算出每日权重之后、performance 开头都运行：\n查上一轮本策略订单，撤掉仍未成交的\n（只撤 client_order_id 前缀是本策略的单）；\n撤单后仍有挂单就不让调仓，未成交比例只写进记录" "Python" "Deployed,Owner-Trader,Collab-Risk"
            }
            group "调仓权重检查" {
                dataFresh = component "data_freshness.py" "数据不为空，且包含信号日" "Python" "Deployed,Owner-Risk,Collab-ETL"
                weightCheck = component "weight_limits.py" "权重不超过 gross / net / 单个品种 / 做空上限" "Python" "Deployed,Owner-Risk,Collab-Strategy"
                accountCheck = component "account_status.py" "账户正常，策略资金不超过账户净值" "Python" "Deployed,Owner-Risk,Collab-Trader"
            }
            group "整数手订单检查" {
                orderCheck = component "order_limits.py" "订单数、单笔金额、换手率不超上限" "Python" "Deployed,Owner-Risk,Collab-Trader"
                marginCheck = component "margin_limits.py" "下单后的初始保证金不超上限\n（IBKR what-if 估算，不会真的下单）" "Python" "Deployed,Owner-Risk,Collab-Trader"
            }
        }
        !element execution {
            group "调仓日历" {
                rebalanceSessions = component "rebalance_sessions.py" "按 rebalance.days（D / W / M）判断哪天调仓，\n实盘和回测共用" "Python" "Deployed,Owner-Strategy,Collab-Trader"
                rebalanceTimes = component "rebalance_schedule.py" "一天里的调仓时间点：这次运行属于哪个时间点；\n生成 EventBridge 定时表达式" "Python" "Deployed,Owner-Ops,Collab-Trader"
            }
            group "订单生成" {
                futures = component "futures_contracts.py" "每个品种当前该交易哪个到期月合约；快到期就换月" "Python" "Deployed,Owner-Trader,Collab-ETL"
                tradable = component "tradable_assets.py" "去掉不能交易或不能做空的品种" "Python" "Deployed,Owner-Trader,Collab-Risk"
                orderPlan = component "order_plan.py" "目标权重 → 整数手订单（含换月的平仓和开仓），算换手；\n限价单按最小价格变动取整" "Python" "Deployed,Owner-Trader,Collab-Risk"
                protectiveOrders = component "跨轮保护性订单管理" "Stop、Bracket、OCA 等挂单跨调仓轮保留；\n和每轮撤掉上一轮挂单的规则怎么并存，\n等设计草案确认" "Python" "TBD,Owner-Trader,Collab-Risk"
                comboRoll = component "Combo 换月" "用交易所的日历价差一单完成换月；\n现在是旧合约平仓、新合约开仓两笔，\n是否启用等设计草案确认" "Python" "TBD,Owner-Trader,Collab-Risk"
            }
            group "成本估算" {
                costEstimate = component "cost_estimate.py" "下单前估算每笔订单的手续费和滑点，\n写进调仓请求记录，不拦单；\n假设由 config.yaml 的 costs 定，不填就不估算" "Python" "Deployed,Owner-Trader,Collab-Sim"
            }
            group "订单提交" {
                orderSubmit = component "order_submit.py" "能否提交（enabled、开盘、下单截止前）；\n按 client_order_id 去重后逐笔提交，临时错误重试" "Python" "Deployed,Owner-Trader,Collab-Ops"
            }
        }
        !element postTradeRisk {
            group "成交核对" {
                fills = component "fills.py" "每笔订单的成交数量、成交价 vs 收盘价、滑点" "Python" "Deployed,Owner-Trader,Collab-Risk"
                strategyPnl = component "strategy_pnl.py" "按持仓和成交算策略每日盈亏（不用账户净值）" "Python" "Deployed,Owner-Sim,Collab-Risk"
                flexRecon = component "IBKR Flex 结单对账" "下载 IBKR Flex 结单（成交、手续费、持仓、净值），\n和订单账本、成交账本、净值账本逐项核对，\n差异写进对账记录" "Python" "Planned,Owner-Risk,Collab-Ops"
            }
            group "收益归因" {
                attribution = component "attribution.py" "同一天的实盘收益减仿真收益，差额拆成：\n成交价差、手续费、未成交、整数手取整、换月、剩余项；\n拆哪几项、滚动天数和阈值由 config.yaml 的 attribution 定" "Python" "Deployed,TBD,Owner-Sim,Collab-Strategy"
            }
            group "表现评估报告" {
                liveReport = component "live_report.py" "写 PDF：实盘收益、成交质量、收益归因" "Python, matplotlib" "Deployed,Owner-Strategy,Collab-Risk"
                postMetrics = component "performance_metrics.py" "年化收益、波动、Sharpe、最大回撤" "Python" "Deployed,Owner-Sim,Collab-Risk"
                postTable = component "report_table.py" "在 PDF 里画表格" "Python, matplotlib" "Deployed,Owner-Sim"
            }
            group "回撤降仓（rebalance 调用）" {
                drawdown = component "drawdown.py" "rebalance 调用：按实盘每日盈亏算回撤，\n达到阈值后全部目标权重按比例缩小；\n阈值、比例、恢复线由 config.yaml 的 drawdown 定，\n不填就不启用" "Python" "Deployed,Owner-Risk,Collab-Strategy"
            }
        }
        !element runtime {
            group "任务开始和结束" {
                taskPy = component "task.py" "任务开始时拿任务锁（deployment 拿账户锁），取回 records/；运行命令；\n任务结束时保存有变化的文件、写运行审计、删除锁，\n出错或被停止时也执行；\n只读命令不拿锁、不上传" "Python" "Deployed,Owner-Ops,Collab-Trader"
            }
            group "文件读写和写锁" {
                storagePy = component "storage.py" "所有文件读写的入口：\n有 OXS_S3_BUCKET 就用 S3，没有就用本机；\n只覆盖自己读过的版本；建锁、接管过期的锁" "Python, boto3" "Deployed,Owner-Ops,Collab-ETL"
            }
        }
        !element brokerInterface {
            group "券商接口定义" {
                brokerBase = component "base.py" "券商接口的定义和数据结构（账户、订单、成交）；\n订单号规则、交易日历和时钟；\n实盘交易、订单生成、风控、策略加载共用" "Python" "Deployed,Owner-Trader,Collab-Ops"
            }
        }
        !element research {
            group "因子算子" {
                factorOps = component "factor/operators.py" "构造因子用的时间序列和截面算子：\n滞后、滚动最小 / 最大 / 均值、滚动相关、条件选择等，\n输入输出都是 日期 × 品种 的宽表" "Python, numba" "LocalOnly,Owner-ETL"
            }
            group "样本收益" {
                sampleReturns = component "sample/returns.py" "从收盘价算前向收益和按目标波动率调整后的收益，\n作为评价因子的标签" "Python" "LocalOnly,Owner-ETL"
            }
            group "因子评价" {
                factorEval = component "eval/cs/metrics.py" "Rank IC、分组收益、Fama-MacBeth、IC 衰减、换手、尾部风险" "Python" "LocalOnly,Owner-ETL,Collab-Strategy"
            }
            group "因子组合" {
                factorCombo = component "combination_factor/combine.py" "每个因子先按截面排名或 z-score 标准化，\n再加权平均成一个信号" "Python" "LocalOnly,Owner-ETL,Collab-Strategy"
            }
        }
        !element hypothesis {
            group "入口和配置" {
                hypMain = component "__main__.py" "命令行：run（经 run_task 运行）、list、review；\noxs-research 的入口" "Python CLI" "Deployed,Owner-Ops,Collab-ETL"
                hypConfig = component "config.yaml" "模型 ID、单价、月预算、每次调用的 token 上限、\n能涉及的品种、每次最多几条假设、去重读几天、\nagent 的轮数和工具的上限" "YAML" "Deployed,Owner-ETL,Collab-Ops"
            }
            group "workflow" {
                hypWorkflow = component "workflow.py" "读当天新闻、已有摘要、当天以前的运行和最近的假设；\n分批过滤、写摘要（每批 10 篇，由代码固定），\n再把新的有关摘要交给 agent.py 提出经济假设；\n按 D3 schema 校验后写出摘要和这次运行的结果" "Python" "Deployed,Owner-ETL,Collab-Strategy"
            }
            group "提出假设的 agent" {
                hypAgent = component "agent.py" "从当天新的有关摘要开始，最多 10 轮：\n模型自己选只读工具（read_articles、search_news、\npast_hypotheses、price_history），最后 record_hypotheses；\n假设只能引用当天的有关新闻、配置里的品种" "Python" "NotDeployed,Owner-Strategy,Collab-ETL"
            }
            group "Bedrock 调用" {
                hypLlm = component "llm.py" "Converse API，每次发一段对话和几个工具，\ntoolChoice 让模型只用工具回答（摘要和最后一轮指定一个）；\n按 token 数 × 单价算费用，当天累计到上限就不再发；\n每次调用写进运行审计（只记新增的消息）和日志" "Python, boto3" "Deployed,Owner-Ops,Collab-ETL"
            }
            group "评审" {
                hypReview = component "review.py" "追加一条评审：待看、采纳或否决（要写原因）；\n以前的不改，最新的一条是当前状态" "Python" "LocalOnly,Owner-ETL"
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
        dataPy -> pipeline "本策略要用的数据" "Python 调用"
        sharedData -> dataPy "公有 gold、共享特征"
        # data.py reads through gold.py and feature.py of the ETL (left out of C2, which shows the store directly)
        gold -> dataPy "按时点过滤的日线"
        features -> dataPy "算好的共享特征"
        dataPy -> weightsPy "价格表"
        weightsPy -> runner "每日权重"
        weightsPy -> backtestRun "每日权重"
        weightsPy -> dailySimRun "每日权重"

        # strategy loading
        strategyLoad -> runner "校验过的策略"
        strategyLoad -> backtestRun "校验过的策略"
        strategyLoad -> dailySimRun "校验过的策略"

        # etl
        sharedData -> download "已有数据、下载记录"
        dp -> download "期货合约信息和日线" "TWS API socket（ib_async）"
        download -> sharedData "bronze、下载记录"
        download -> pipeline "bronze"
        pipeline -> instruments "期货合约信息"
        pipeline -> unify "bronze"
        instruments -> unify "合约信息"
        pipeline -> gold "证券主表、标准化的日线"
        gold -> sharedData "公有 gold"
        gold -> features "公有 gold 的日线"
        features -> sharedData "共享特征"
        layout -> download "bronze 的目录和文件名"
        layout -> features "feature 的目录和文件名"
        layout -> gold "gold 的目录和文件名"
        instruments -> tradingCalendar "交易时段、到期日"
        fed -> fedNews "新闻目录和正文" "HTTPS（RSS、网页）"
        fedNews -> sharedData "新闻全文、新闻目录"

        # live
        qd -> cli "上线 / 下线指令"
        cli -> runner "命令和参数"
        cli -> deploymentsPy "deployment 命令"
        deploymentsPy -> runner "账户、资金、文件夹"
        broker -> brokerPy "时钟、账户、订单状态、净值" "TWS API socket（ib_async）"
        brokerPy -> broker "订单、撤单请求" "TWS API socket（ib_async）"
        brokerPy -> runner "时钟和交易日历"
        brokerPy -> records "IBKR 账本、持仓快照"
        records -> brokerPy "IBKR 订单账本、成交账本"
        runner -> brokerInit "券商名、账户名"
        brokerInit -> brokerPy "账户名"
        rebalanceSessions -> runner "调仓日历"
        rebalanceTimes -> runner "当天的调仓时间点"
        runner -> records "调仓请求记录 JSON"
        records -> runner "调仓请求记录、每日盈亏"
        records -> liveReturns "每日回测收益"
        liveReturns -> runner "每日回测收益"
        records -> simResults "仿真盈亏、仿真持仓"
        simResults -> runner "仿真盈亏、仿真持仓"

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
        runner -> dataFresh "数据"
        runner -> weightCheck "信号日调仓权重"
        weightCheck -> tradable "通过检查的调仓权重"
        orderPlan -> orderCheck "整数手订单"
        orderPlan -> marginCheck "整数手订单"
        orderCheck -> orderSubmit "通过检查的订单"
        marginCheck -> orderSubmit "通过检查的订单"

        # execution
        brokerPy -> tradable "可交易、可做空"
        brokerPy -> orderPlan "持仓、最新价、购买力"
        runner -> futures "品种池、证券主表、执行日"
        tradable -> orderPlan "能交易的品种的权重"
        futures -> orderPlan "要交易的合约、合约乘数"
        orderPlan -> costEstimate "整数手订单"
        orderPlan -> protectiveOrders "整数手订单"
        futures -> comboRoll "要换月的合约"
        records -> orderSubmit "IBKR 订单账本"
        orderSubmit -> brokerPy "整数手订单"

        # post-trade: drawdown (rebalance), then the performance request after the close
        runner -> drawdown "实盘每日盈亏"
        drawdown -> runner "回撤和缩放比例"
        runner -> fills "订单和收盘价"
        runner -> strategyPnl "订单、手续费、收盘价"
        runner -> attribution "成交、持仓快照、仿真结果"
        runner -> liveReport "实盘收益"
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
        hypMain -> hypWorkflow "run 命令"
        hypConfig -> hypLlm "模型、单价、上限"
        sharedData -> hypWorkflow "新闻、以前的运行和假设"
        sharedData -> hypAgent "新闻正文、摘要、日线"
        hypWorkflow -> hypLlm "过滤、写摘要的请求"
        hypWorkflow -> hypAgent "有关摘要、最近的假设"
        hypAgent -> hypLlm "agent 每一轮的请求"
        hypLlm -> bedrock "Converse API 请求" "HTTPS（Bedrock Converse API）"
        hypWorkflow -> sharedData "新闻摘要、经济假设"
        sharedData -> hypMain "最近的假设和状态"
        qr -> hypMain "review 命令"
        hypMain -> hypReview "评审"
        hypReview -> sharedData "评审记录"

        # broker interface: what each file imports from base.py
        brokerBase -> brokerPy "接口定义、数据结构"
        brokerBase -> orderTypes "订单接口定义"
        brokerBase -> runner "订单号规则、交易时段"
        brokerBase -> strategyLoad "支持的券商、订单类型"
        brokerBase -> orderPlan "订单数据结构"
        brokerBase -> orderSubmit "订单状态"
        brokerBase -> prevOrders "订单号规则、交易日历"
        brokerBase -> fills "订单号规则"
        brokerBase -> strategyPnl "订单号规则"
        brokerBase -> attribution "订单号规则、交易日历"

        # Every relationship above is a business data flow (tag "Flow"); the deployment view leaves them out and draws
        # only the arrows of the deployment environment below (task start and end, network links)
        !relationships "*->*" {
            tags "Flow"
        }

        # --------------------------------------------- deployment (AWS, paper.broker: ibkr)
        # IBKR = TWS API socket to a logged-in IB Gateway: the Gateway is a second, always-on service,
        # and the order / equity ledgers in records/ must round-trip through S3 on every run.
        deploymentEnvironment "AWS-IBKR" {
            # One group per task, so a container instance is linked only to the instances of its own task
            ibkrLiveGroup = deploymentGroup "live"
            ibkrDataGroup = deploymentGroup "data-update"
            ibkrBacktestGroup = deploymentGroup "backtest"
            ibkrSimulationGroup = deploymentGroup "daily-sim"
            ibkrResearchGroup = deploymentGroup "research"

            ibkrAws = deploymentNode "Amazon Web Services" "" "AWS" {
                ibkrScheduler = infrastructureNode "EventBridge Scheduler" "每个策略的 schedule：\nrebalance 每个调仓时间点一条；\nperformance 一条，每个交易日收盘后\n（回测没有 schedule，在本机手动运行）\n上线、下线步骤见 基础设施 README 5.6" "Amazon EventBridge"
                ibkrParams = infrastructureNode "SSM Parameter Store" "standard parameter（免费）：IBKR 账户 ID、\nGateway 地址和端口、client ID（String）；\nGateway 登录的 IBKR 用户名、密码（SecureString，\nIBKR 没有 API key）" "AWS Systems Manager Parameter Store"

                # The tasks run in the public subnets of VPC oxs (no private subnet, no NAT Gateway, I1);
                # S3 and the AWS services stay outside the VPC, reached through the gateway endpoint / IGW
                ibkrVpc = deploymentNode "VPC oxs" "一个 VPC，两个 AZ 各一个 public subnet；没有 private subnet 和 NAT Gateway｜网络见 I1" "Amazon VPC" {
                    ibkrSubnet = deploymentNode "public subnet: subnet-public-a / subnet-public-b" "每个 task 每次只落在其中一个 subnet，有 public IP；inbound 由 security group 挡住｜见 I1" "public subnet（2 个 AZ）" {
                        ibkrLiveTask = deploymentNode "ECS task: oxs-live" "临时任务，EventBridge 的每个请求启动一次，每次独立运行。下面的方框是同一个 Python 进程里的包，不是多个 container｜规格、生命周期见 I2" "Fargate ARM64, image: oxs" {
                            instances 1
                            ibkrLive = containerInstance live ibkrLiveGroup
                            containerInstance strategy ibkrLiveGroup
                            containerInstance strategyLoader ibkrLiveGroup
                            containerInstance etl ibkrLiveGroup
                            containerInstance preTradeRisk ibkrLiveGroup
                            containerInstance postTradeRisk ibkrLiveGroup
                            containerInstance execution ibkrLiveGroup
                            containerInstance brokerInterface ibkrLiveGroup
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

                        # The nightly incremental update, one task per data provider: same image and 数据ETL code as
                        # oxs-live, another command (data_update_{provider})
                        ibkrDataTask = deploymentNode "ECS task: oxs-data-update" "image oxs，命令 data_update_{provider}；每个数据供应商一条 EventBridge schedule，每个交易日休市后增量更新｜规格、生命周期见 I2" "Fargate ARM64, image: oxs｜每日休市执行" {
                            containerInstance etl ibkrDataGroup
                            containerInstance runtime ibkrDataGroup
                        }

                        ibkrResearchTask = deploymentNode "ECS task: oxs-research" "image oxs，命令 python -m oxs.agent_hypothesis run；schedule group oxs-research-sg 里的一条 schedule，每个交易日 17:15（芝加哥时间），在新闻下载之后；不连 ib-gateway｜规格、权限见 I2、I3" "Fargate ARM64, image: oxs｜每个交易日" {
                            containerInstance hypothesis ibkrResearchGroup
                            containerInstance runtime ibkrResearchGroup
                        }
                    }
                }

                ibkrS3 = deploymentNode "Amazon S3" "策略数据和共享数据的长期副本；IBKR 账本只存在这里｜桶的配置、恢复见 I4" "s3://oxs-s3-bucket-1213/" {
                    containerInstance records ibkrLiveGroup,ibkrSimulationGroup
                    containerInstance sharedData ibkrLiveGroup,ibkrBacktestGroup,ibkrSimulationGroup
                }

                # Bedrock is an AWS regional service, outside the VPC (reached through the IGW, I1)
                ibkrBedrock = infrastructureNode "Amazon Bedrock" "Amazon Nova Micro（amazon.nova-micro-v1:0）\neu-west-2，Converse API；凭证来自 task role oxs-research" "Amazon Bedrock"

                # The daily Daily Sim: what is decided is when it runs and what it writes; trigger and task definition are open (registry.md R8)
                ibkrSimulationTask = deploymentNode "daily_sim_{strategy}" "每日仿真：用当天的代码和公有 gold 跑一遍回测，只追加当天的行；不连 IBKR｜触发方式、ECS task：未定义" "ECS task：未定义｜每个交易日自动运行" "Planned" {
                    instances 1
                    containerInstance strategy ibkrSimulationGroup
                    containerInstance strategyLoader ibkrSimulationGroup
                    containerInstance simulation ibkrSimulationGroup
                    containerInstance brokerInterface ibkrSimulationGroup
                    containerInstance runtime ibkrSimulationGroup
                }
            }
            deploymentNode "Interactive Brokers" "" "外部服务" {
                ibkrServers = infrastructureNode "IBKR 交易服务器" "账户、持仓、行情、订单\n真钱账户每周要在 IBKR Mobile 批准一次登录（2FA，见 基础设施 README 5.6）" "IBKR"
            }
            # The backtest runs on the Quant Developer's machine, outside AWS: no ECS task, no IBKR connection, no secrets
            ibkrBacktestLocal = deploymentNode "Quant Developer 本机" "运行 python -m oxs.simulation backtest {name}；只读 S3 上的公有 gold，不连 IBKR；结果写在本机，不上传 S3" "本机 Python（uv）｜手动运行" {
                containerInstance strategy ibkrBacktestGroup
                containerInstance strategyLoader ibkrBacktestGroup
                containerInstance simulation ibkrBacktestGroup
                containerInstance brokerInterface ibkrBacktestGroup
                containerInstance runtime ibkrBacktestGroup
            }
            # The person who runs the backtest: deployment views cannot draw people, so a box without a node box
            ibkrQdNode = deploymentNode "Quant Developer" "" "人" "Unwrapped" {
                ibkrQd = infrastructureNode "Quant Developer" "手动运行回测" "Person"
            }
            # Drawn without its node box: the data provider is one box on its own (compact-labels.py, "Unwrapped")
            ibkrDpNode = deploymentNode "Oxford Street Data Provider" "" "外部服务" "Unwrapped" {
                softwareSystemInstance dp ibkrLiveGroup
            }

            # TK1 start, TK2 / TK3 settings, TK4 Gateway login, TK5 files fetched at the start, TK6 files saved at the end
            ibkrScheduler -> ibkrLive "TK1[rebalance]｜EventBridge 按调仓频率定时启动 / TK1[performance]｜EventBridge 每个交易日收盘后启动" "" "Infra"
            ibkrParams -> ibkrLive "TK2[rebalance,performance]｜作为环境变量 IBKR_*_ACCOUNT_ID / _HOST / _PORT 注入 oxs-live 任务；下单和下载数据共用；变量名见 provider.yaml 的 connection_env" "" "Infra"
            ibkrS3 -> ibkrLiveTask "TK5[rebalance,performance]｜取回前先建 _meta/lock；只取 strategy/{name}/records/（含账本）；config 用 image 里的" "" "Infra"
            ibkrLiveTask -> ibkrS3 "TK6[rebalance,performance]｜保存 strategy/{name}/（成功和失败都保存）；写 strategy/{name}/_meta/audit/；删除 _meta/lock" "" "Infra"
            ibkrScheduler -> ibkrDataTask "TK1[data_update,data_update_fed]｜EventBridge 每日休市后启动；每个数据供应商一条 schedule" "" "Infra"
            ibkrParams -> ibkrDataTask "TK2[data_update]｜作为环境变量注入数据更新任务；变量名见 provider.yaml 的 connection_env" "" "Infra"
            ibkrS3 -> ibkrDataTask "[data_update] 已有数据、下载记录 >> 看下载记录；每张表从上次下载到的那天接着下"
            ibkrDataTask -> ibkrS3 "TK6[data_update,data_update_fed]｜供应商目录有变化时写进 providers/{provider}/metadata/；运行审计写进 providers/{provider}/_meta/audit/" "" "Infra"
            ibkrDataTask -> ibkrSimulationTask "TK1[daily_sim]｜data_update 成功后启动；怎么触发：未定义" "" "Infra"
            ibkrS3 -> ibkrSimulationTask "TK5[daily_sim]" "" "Infra"
            ibkrSimulationTask -> ibkrS3 "TK6[daily_sim]" "" "Infra"
            ibkrQd -> ibkrBacktestLocal "TK1[backtest]｜Quant Developer 在本机手动运行" "" "Infra"
            ibkrScheduler -> ibkrResearchTask "TK1[research_hypothesis]｜EventBridge 每个交易日 17:15 启动；Amazon Bedrock 当月到 $3 时 oxs-research-stop 停用这条 schedule" "" "Infra"
            ibkrS3 -> ibkrResearchTask "[research_hypothesis] 当天的新闻、以前的假设 >> 读 providers/fed/bronze/news/、research/、gold/（agent 的 price_history 读日线）"
            ibkrResearchTask -> ibkrBedrock "HY2.4[research_hypothesis]｜凭证来自 task role oxs-research" "HTTPS（Bedrock Converse API）"
            ibkrResearchTask -> ibkrS3 "TK6[research_hypothesis]｜只写运行审计 research/_meta/audit/，带每次 LLM 调用" "" "Infra"
            ibkrParams -> gateway "TK3[rebalance,performance,data_update]" "" "Infra"
            gateway -> ibkrServers "TK4[rebalance,performance,data_update]" "IBKR 专有协议，outbound TLS" "Infra,Undirected"
            # Network links to the Gateway (tag Network, unnumbered); ports from infra/deploy_config.py GATEWAY_PORTS; Ⓖ in I1
            ibkrLiveTask -> gateway "[rebalance,performance] TWS API 连接 >> 读时钟、账户、订单，提交和撤销订单｜live 4003 / paper 4004 · ib-gateway.oxs.local" "TCP（VPC 内，ib_async）" "Network"
            ibkrDataTask -> gateway "[data_update] TWS API 连接 >> 下载期货合约信息和日线｜live 4003 / paper 4004 · ib-gateway.oxs.local" "TCP（VPC 内，ib_async）" "Network"
            ibkrDpNode -> gateway "[rebalance,data_update] 期货合约信息和日线 >> 经 IB Gateway 下载" "TWS API socket（ib_async）"
        }
    }

    views {

        systemContext oxs "C1-context" "C1 System Context｜Oxford Street 和用它的人、外部系统；系统内部见 C2-containers，每个任务的先后顺序见 C2_Container/ 的各任务文件夹" {
            include *
            # QuantConnect has no arrow to Oxford Street: the Quant Researcher ports the code by hand
            include qc qcDp
            include owner trader
            autoLayout lr
            properties {
                # path is relative to build/diagrams/, where the .puml files are rendered
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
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
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component live "C3-live" "C3 Component：实盘交易 /src/oxs/live｜rebalance 由 EventBridge 按调仓频率定时触发，performance 每个交易日收盘后；顺序见 Workflow_RB、Workflow_PF、C3-live-rebalance" {
            include *
            exclude "relationship.tag==Aside"
            # the "Definition" container arrows are drawn in C2-containers; C3 shows the file-level ones
            exclude "relationship.tag==Definition"
            autoLayout tb
            properties {
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component preTradeRisk "C3-risk-pre-trade" "C3 Component：Pre-trade 风控 /src/oxs/risk/pre_trade｜rebalance 里算出每日权重之后、下单之前；上一轮订单核对 performance 也调用" {
            include *
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component postTradeRisk "C3-risk-post-trade" "C3 Component：Post-trade 风控 /src/oxs/risk/post_trade｜performance 每个交易日收盘后；回撤降仓由 rebalance 调用；券商数据和 IBKR 账本读写见 C3-live" {
            include *
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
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
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component simulation "C3-simulation" "C3 Component：仿真交易 /src/oxs/simulation｜backtest 由 Quant Developer 手动运行，不需要账户；Daily Sim 每个交易日自动运行；实盘交易都不调用；输入是策略包算出的原始每日权重，不经过风控和整数手取整" {
            include *
            exclude "relationship.tag==Aside"
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component etl "C3-etl" "C3 Component：数据ETL /src/oxs/etl｜oxs-live 调仓前只补本策略缺的数据，oxs-data-update 每日休市后增量更新（第一次即全量），共享特征只在 data_update 里算；新闻只在 data_update_fed 里下载" {
            include *
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component strategy "C3-strategy" "C3 Component：策略包 /strategy/{name}｜下载和清洗见 C3-etl" {
            include *
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component research "C3-research" "C3 Component：策略研究 /src/oxs/research｜研究、移植的顺序见 Workflow_LC" {
            include *
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component hypothesis "C3-agent_hypothesis" "C3 Component：经济假设 /src/oxs/agent_hypothesis｜新闻下载见 C3-etl；顺序见 Workflow_HY" {
            include *
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component strategyLoader "C3-strategy-loader" "C3 Component：策略加载 /src/oxs/strategy_loader｜rebalance、performance 由实盘交易调用，backtest、daily_sim 由仿真交易调用，用的是同一个文件" {
            include *
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component brokerInterface "C3-broker-interface" "C3 Component：券商接口定义 /src/oxs/broker_interface｜实盘交易、订单生成与提交、Pre-trade 风控、Post-trade 风控、策略加载都 import 这一个文件，不 import 实盘交易" {
            include *
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
            }
        }

        component runtime "C3-runtime" "C3 Component：任务运行与存储 /src/oxs/runtime｜每个任务开始和结束时运行；各 container 读写文件也经过 storage.py，写在各自的 C3 图里" {
            include *
            exclude "relationship.tag==Definition"
            autoLayout lr
            properties {
                "plantuml.includes" "../../docs/architecture/System_architecture/render/layout-elk.puml"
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

        dynamic oxs "Workflow_RB" "Workflow RB rebalance 实盘调仓｜{steps}｜EventBridge 按调仓频率定时触发；数据更新的内部见 Workflow_MD，每个文件的顺序见 C3-live-rebalance" {
            strategy -> strategyLoader "RB1.1"
            strategyLoader -> live "RB1.2"
            broker -> live "RB2.1"
            execution -> live "RB2.2"
            strategy -> etl "RB3.1"
            sharedData -> etl "RB3.2"
            dp -> etl "RB3.3"
            etl -> sharedData "RB3.4"
            sharedData -> strategy "RB4"
            strategy -> live "RB5"
            records -> live "RB6.1"
            live -> postTradeRisk "RB6.2"
            postTradeRisk -> live "RB6.3"
            broker -> live "RB7.1.1"
            live -> preTradeRisk "RB7.1.2"
            preTradeRisk -> live "RB7.2.1"
            live -> broker "RB7.2.2"
            live -> records "RB7.3"
            broker -> live "RB8.1"
            live -> preTradeRisk "RB8.2"
            live -> execution "RB8.3"
            live -> preTradeRisk "RB9"
            preTradeRisk -> execution "RB10"
            execution -> preTradeRisk "RB11"
            preTradeRisk -> execution "RB12"
            records -> execution "RB13"
            execution -> live "RB14.1"
            live -> broker "RB14.2"
            live -> records "RB15"
            properties {
                "plantuml.sequenceDiagram" "true"
            }
        }

        dynamic live "C3-live-rebalance" "C3 Dynamic：一次 python -m oxs.live rebalance {name} --submit｜{steps}｜container 一级的顺序见 Workflow_RB，收盘后的 performance 见 Workflow_PF" {
            strategyLoad -> runner "RB1.2｜加载策略配置、取数和算权重的代码"
            broker -> brokerPy "RB2.1｜经 IB Gateway"
            brokerPy -> runner "RB2.1｜信号日 t、执行日 t+1"
            rebalanceSessions -> runner "RB2.2｜今天不是调仓日就结束"
            dataPy -> pipeline "RB3.1｜data.py 调用数据ETL 的 update()"
            config -> dataPy "RB4.1｜universe 每个成员带 valid_from / valid_to；按日期换成 instrument_id"
            sharedData -> dataPy "RB4.2"
            weightsPy -> runner "RB5"
            records -> runner "RB6.1｜读 strategy-pnl.csv；文件没更新到信号日时，--submit 先跑一次 performance 再读"
            runner -> drawdown "RB6.2"
            drawdown -> runner "RB6.3｜drawdown.py 自己不写文件"
            broker -> brokerPy "RB7.1.1"
            brokerPy -> prevOrders "RB7.1.2｜交给上一轮订单核对"
            prevOrders -> brokerPy "RB7.2.1"
            brokerPy -> broker "RB7.2.2"
            brokerPy -> records "RB7.3"
            broker -> brokerPy "RB8.1"
            brokerPy -> accountCheck "RB8.2｜Pre-trade 用到账户状态"
            brokerPy -> orderPlan "RB8.3｜订单生成用到持仓、最新价、购买力"
            runner -> dataFresh "RB9｜检查数据"
            runner -> weightCheck "RB9｜检查信号日调仓权重"
            weightCheck -> tradable "RB10｜RB9 的检查全部通过才继续"
            orderPlan -> orderCheck "RB11｜订单超限就停"
            orderCheck -> orderSubmit "RB12｜干跑到此为止"
            records -> orderSubmit "RB13"
            orderSubmit -> brokerPy "RB14.1｜逐笔提交"
            brokerPy -> broker "RB14.2｜先写进 IBKR 订单账本再发"
            runner -> records "RB15｜每次实盘调仓请求一个文件"
            properties {
                "plantuml.sequenceDiagram" "true"
            }
        }

        dynamic oxs "Workflow_PF" "Workflow PF performance 实盘表现评估｜{steps}｜每个交易日收盘后；上一轮订单核对和 rebalance 用同一个文件（C3-risk-pre-trade）" {
            broker -> live "PF1.1"
            live -> preTradeRisk "PF1.2"
            preTradeRisk -> live "PF2.1"
            live -> broker "PF2.2"
            live -> records "PF3"
            broker -> live "PF4.1"
            live -> records "PF4.2"
            records -> live "PF5"
            records -> live "PF6"
            records -> live "PF7"
            live -> postTradeRisk "PF8.1"
            postTradeRisk -> records "PF8.2"
            postTradeRisk -> records "PF9"
            properties {
                "plantuml.sequenceDiagram" "true"
            }
        }

        dynamic etl "Workflow_MD" "Workflow MD data_update 行情数据更新｜{steps}｜每日休市后增量更新（第一次即全量）；oxs-live 调仓前也跑 MD1–MD6，只补本策略缺的数据（RB3）" {
            sharedData -> download "MD1"
            dp -> download "MD2"
            download -> sharedData "MD3｜写进 providers/{provider}/bronze/"
            pipeline -> instruments "MD4.1"
            pipeline -> gold "MD4.2"
            gold -> sharedData "MD4.3"
            download -> pipeline "MD5.1"
            pipeline -> unify "MD5.2"
            pipeline -> gold "MD6.1"
            gold -> sharedData "MD6.2"
            gold -> features "MD7.1"
            features -> sharedData "MD7.2"
            properties {
                "plantuml.sequenceDiagram" "true"
            }
        }

        dynamic etl "Workflow_FN" "Workflow FN data_update_fed Fed 新闻下载｜{steps}｜每日休市后；新闻由 Workflow_HY 读" {
            fed -> fedNews "FN1"
            fedNews -> sharedData "FN2｜写进 providers/fed/bronze/news/、research/news/"
            properties {
                "plantuml.sequenceDiagram" "true"
            }
        }

        dynamic hypothesis "Workflow_HY" "Workflow HY research_hypothesis 经济假设｜{steps}｜每个交易日 17:15（芝加哥时间），在新闻下载之后；review 由 Quant Researcher 手动运行" {
            hypMain -> hypWorkflow "HY1.1"
            sharedData -> hypWorkflow "HY1.2"
            sharedData -> hypAgent "HY1.3"
            hypWorkflow -> hypLlm "HY2.1"
            hypWorkflow -> hypAgent "HY2.2"
            hypAgent -> hypLlm "HY2.3"
            hypLlm -> bedrock "HY2.4"
            hypWorkflow -> sharedData "HY3｜写进 research/news/date=…/summary.jsonl、research/hypothesis/date=…/{run_id}.json；运行出错也写出这次的费用"
            sharedData -> hypMain "HY4｜list 命令打印最近的假设和最新状态"
            qr -> hypMain "HY5.1"
            hypMain -> hypReview "HY5.2"
            hypReview -> sharedData "HY5.3"
            properties {
                "plantuml.sequenceDiagram" "true"
            }
        }

        dynamic simulation "Workflow_BT" "Workflow BT backtest 回测｜{steps}｜Quant Developer 在本机手动运行，随时可跑，不需要账户；上线前必须看过回测报告（LC6）" {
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

        deployment oxs "AWS-IBKR" "I0-deployment-ibkr" "I0 Deployment：AWS 定时运行，券商 IBKR（Docker container：schedule 临时启动的 task + 常驻的 ib-gateway task，只有它由 ECS service 维持）｜{steps}｜箭头只画每个 task 怎么启动、拿到哪些设置（TK1–TK4）、开始时取回和结束时保存的文件（TK5、TK6），另加 oxs-research 调用 Amazon Bedrock（HY2）和 task 到 ib-gateway 的网络连接（虚线，无编号）；业务步骤见 System_architecture/C2_Container/ 的各任务文件夹 的任务流程图｜各 task 里跑的场景：rebalance（RB）、performance（PF）、data_update（MD）、data_update_fed（FN）、research_hypothesis（HY）由 EventBridge 定时启动，daily_sim（DS）每个交易日自动（部署未定义），backtest（BT）在 Quant Developer 本机手动运行" {
            include *
            # the business data flows are in the dynamic and C3 views
            exclude "relationship.tag==Flow"
            autoLayout lr
            properties {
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
            # deployment view: task start, settings, files fetched and saved (TK steps)
            relationship "Infra" {
                color #3182bd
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
        }
    }
}
