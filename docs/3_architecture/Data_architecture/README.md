# D4 Architecture 数据架构

C4 图（`docs/3_architecture/System_architecture/`）讲**程序**怎么分；这里的图讲**数据**，分为 D1 → D4 四个级别：D1 画域，D2 画实体，D3 画物理存储，D4 画数据怎么流动。系统边界和外部系统不在这里另画，见 C4 的 [C1-context.svg](../System_architecture/C1-context.svg)。

本文件按从上到下的顺序分为 8 部分：级别、图清单、和 C4 的对应、读图约定、D3 物理规则、D4 任务规则、接入新数据供应商、修改和重新生成。

## 1. 级别

| 级别 | 回答什么 | 只画什么 | 不画什么 |
|---|---|---|---|
| **D1 数据域** | 有哪些业务对象、分属哪个域、以谁为准 | 7 个域、每个域有哪些实体、域和域之间的关系、以谁为准 | 实体之间的关系、字段、主键、文件、任务 |
| **D2 逻辑数据模型** | 实体怎么定义 | 逻辑实体和字段、数据契约 | 数据集、文件路径、格式、存储、任务、代码 |
| **D3 物理数据架构** | 存在哪、放多久 | 存储布局、物理 schema、保留规则 | 转换、任务 |
| **D4 数据血缘** | 数据怎么流动、由哪个任务跑 | 数据集血缘、任务 DAG、执行流程 | 字段定义 |

技术名词（S3、Parquet、ECS、EventBridge、模块名）只出现在 D3、D4。部署不在这里另画：每个 task 怎么启动、读写哪些文件见 [I2 计算与调度](../Infra_architecture/I2_Compute/I2-compute.svg)，哪个代码包跑在哪个任务里见 C2；ECS、网络、安全、S3 bucket 的配置见 [docs/3_architecture/Infra_architecture/](../Infra_architecture/README.md)。

## 2. 图清单（建议阅读顺序）

| ID | 图 | 视角 | 回答的问题 | 上级 | 文件 |
|---|---|---|---|---|---|
| D1 | 领域模型 | 域 | 有哪几类数据，每类有哪些实体、以谁为准，类和类之间什么关系？ | [C1-context](../System_architecture/C1-context.svg) | [svg](D1_domain/D1-domain-model.svg) · [源](D1_domain/D1-domain-model.puml) |
| D2.1-REF | 逻辑数据模型：参考数据 | ERD | 交易什么合约，什么时候能交易，什么时候换月？ | D1 REF | [svg](D2_logical/D2-1-REF-reference.svg) · [源](D2_logical/D2-1-REF-reference.puml) |
| D2.1-MKT | 逻辑数据模型：市场数据 | ERD | 每个合约的价格、成交量和特征，怎么按时点取数？ | D1 MKT | [svg](D2_logical/D2-1-MKT-market.svg) · [源](D2_logical/D2-1-MKT-market.puml) |
| D2.1-STR | 逻辑数据模型：策略与调仓 | ERD | 策略怎么配置，每次调仓定了什么目标，仿真结果是多少？ | D1 STR | [svg](D2_logical/D2-1-STR-strategy.svg) · [源](D2_logical/D2-1-STR-strategy.puml) |
| D2.1-EXE | 逻辑数据模型：执行与账户 | ERD | 下了什么订单，成交多少，盈亏多少，和 IBKR 对不对得上？ | D1 EXE | [svg](D2_logical/D2-1-EXE-execution.svg) · [源](D2_logical/D2-1-EXE-execution.puml) |
| D2.1-RES | 逻辑数据模型：研究 | ERD | 读了哪些新闻，提出了什么经济假设，采纳了没有？ | D1 RES | [svg](D2_logical/D2-1-RES-research.svg) · [源](D2_logical/D2-1-RES-research.puml) |
| D2.1-FND | 逻辑数据模型：基金 | ERD | 谁投了多少钱，每天值多少，发过哪些报告？ | D1 FND | [svg](D2_logical/D2-1-FND-fund.svg) · [源](D2_logical/D2-1-FND-fund.puml) |
| D2.2 | 逻辑数据模型：数据目录与运行元数据 | ERD | 每份数据从哪来、哪次任务写的？ | D1 CAT | [svg](D2_logical/D2-2-logical-model-metadata.svg) · [源](D2_logical/D2-2-logical-model-metadata.puml) |
| — | 数据字典 | 字段契约 | 每个实体的字段、类型、必填、时间语义 | D2.1、D2.2 | [data-dictionary.csv](../../2_Core_Entity/Data_Entity/data-dictionary.csv) |
| D3.1 | 目标存储布局和保留规则 | 存储、生命周期 | 每个实体存在哪个文件，放多久、什么时候删？ | D2.1、D2.2、D4.2 | [svg](D3_physical/D3-1-storage-layout.svg) · [源](D3_physical/D3-1-storage-layout.puml) |
| — | JSON Schema | 物理 schema | 每类元数据 JSON 的结构（机器可校验） | D2.2 | [schemas/](D3_physical/schemas/) |
| D4.1 | 任务 DAG | 流水线 DAG | 有哪些任务，多久触发一次，按什么顺序跑哪些步骤？ | [I2](../Infra_architecture/I2_Compute/I2-compute.svg) | [svg](D4_lineage/D4-1-pipeline-dag.svg) · [源](D4_lineage/D4-1-pipeline-dag.puml) |
| D4.2 | 数据集血缘 | 血缘 | 每个数据集由谁经过什么转换得到？ | D4.1；实现 D2.1、D2.2 的实体 | [svg](D4_lineage/D4-2-dataset-lineage.svg) · [源](D4_lineage/D4-2-dataset-lineage.puml) |
| D4.3 | 实盘交易轮执行流程 | 任务内部流程 | 一轮里每一步读写哪个对象？ | D4.1 | [svg](D4_lineage/D4-3-trading-round-execution.svg) · [源](D4_lineage/D4-3-trading-round-execution.puml) |

**先看哪张**：

- 第一次了解有哪些数据：看 D1，一张图看完 7 个域。
- 要写代码或查一张表的主键、字段、和谁对应：看 D2.1 里这个域的那张；CAT 域看 D2.2。实体编号的前三个字母就是域，例如 `EXE-5` 在 D2.1-EXE。
- 要知道一个数是怎么算出来的：看 D4.2。
- 要找文件：看 [data-location.csv](../../2_Core_Entity/Data_Entity/data-location.csv)。

**D2.1 指六张图**：每个业务域一张。一条关系只画一次，画在有外键的实体所在的图里；另一端在别的域时画成虚线框，框里写去哪张图看。

**ERD、DAG、血缘、部署各自分开**：ERD 是 D2.1、D2.2；DAG 是 D4.1、D4.3；血缘是 D4.2；部署是 I2。

另有三个不是图的文件：

- [data_registry.md](../../2_Core_Entity/Data_Entity/data_registry.md)：数据登记表。所有图用的域、实体、数据集的名字和 ID（步骤、任务、基础设施在 [workflow_registry.md](../../2_Core_Entity/Workflow_Entity/workflow_registry.md)），以及实体 → 数据集 → 物理对象 → 步骤的追溯矩阵（R6）、术语统一（R7）、未定义的信息（R8）。
- [common/](common/)：所有图共用的样式（`style.iuml`）、D2.1 六张图共用的排版（`erd.iuml`）和符号表（`erd-legend.iuml`）、数据平台步骤说明（`steps.iuml`）。
- [provider/IBKR/futures-data-catalog.md](provider/IBKR/futures-data-catalog.md)：IBKR 期货数据能力目录。IBKR 能给的每项期货数据按"Schema 支持 / IBKR 可提供 / 实际采集 / 生产启用"四级标出；只有决定采集的才进 registry 和 D2。

## 3. 和 C4 的对应

和 C4 的对应指数据图复用了 C4 图（`docs/3_architecture/System_architecture/`）的哪些内容。复用的部分名字、编号和 C4 完全相同，数据图只换一个视角，不另起名字。

| 数据图 | 复用的 C4 内容 | 怎么复用 |
|---|---|---|
| D3.1 目标存储布局 | [C2_Container_Dataflow](../System_architecture/C2_Container/C2_Container_Dataflow.svg) 的 Store "共享数据"；写它的步骤 MD3–MD7、TK6（data_update），读它的步骤 MD1、RB3–RB4、BT1、DS1 和使用者本机 | "共享数据" = D3.1 的 `providers/`、`gold/` 和 `feature/` |
| D4.1、D4.2 | [Workflow_MD](../System_architecture/C2_Container/9_Workflows/3_AWS/MD_DataUpdate/Workflow_MD.svg) 的步骤 MD1–MD7；[C3-etl](../System_architecture/C3_Component/etl/C3-etl.svg) 的四个分组：原始数据下载、数据清洗、共享特征、文件布局（框里是代码文件） | 原始数据下载 = MD1–MD3；数据清洗 = MD4–MD6；共享特征 = MD7；文件布局 = D3.1 的路径规则 |
| D4.2 | [Workflow_RB](../System_architecture/C2_Container/9_Workflows/3_AWS/RB_Rebalance/Workflow_RB.svg) 的 `config.yaml` → `data.py`；步骤 RB4.1 | RB4.1 由策略包的数据获取在 rebalance 里执行 |
| D4.1、D4.3 | [I2](../Infra_architecture/I2_Compute/I2-compute.svg) 的 EventBridge、ECS Fargate（oxs-live、oxs-data-update）、S3、SSM Parameter Store、IB Gateway；步骤 TK1–TK6 | 部署不另画；D4.1 的 data_update = ECS task oxs-data-update；D4.3 的 TK 编号和 I2 相同，RB、PF 编号和 [Workflow_RB](../System_architecture/C2_Container/9_Workflows/3_AWS/RB_Rebalance/Workflow_RB.svg)、[Workflow_PF](../System_architecture/C2_Container/9_Workflows/3_AWS/PF_Performance/Workflow_PF.svg) 相同 |
| 全部 | 步骤编号（[workflow_registry.md](../../2_Core_Entity/Workflow_Entity/workflow_registry.md)） | 同一个编号在 任务流程图（C2_Container/9_Workflows/）、I2 计算与调度图和数据图里是同一步、同一个含义；每一步的转移数据、出现在哪张 C4 图见 workflow_registry.md R4 |

## 4. 读图约定

每张图的标题只写编号、名称和一行目的；视角和上级见第 2 节的图清单。图例不解释形状、颜色、边框（统一写在下面），只写箭头的含义、图上看不出的内容和 D2.2 的连线编号表。D3、D4 的图例只写箭头的含义，规则写在第 5、6 节。

- **ID**：域（`REF`、`MKT`、`STR`、`EXE`、`RES`、`FND`、`CAT`）、实体（PascalCase）、数据集（`层.名字`）、步骤（`LC1`、`RB5` 这类场景前缀加序号）、任务（`data_update_{provider}`、`data_update_fed`、`research_hypothesis`、`trading_round_{strategy}`、`backtest_{strategy}`、`daily_sim_{strategy}`）在所有图里写法一致，定义见 data_registry.md。
- **实体编号**：每个实体有一个固定编号 `域-序号`，例如 `STR-3` = Run，全表见 data_registry.md R2。D1、D2 标在实体名前（D1 是框里表格的第一列），D3、D4 标在实体名和它的文件名前，数据字典是"实体编号"列；搜同一个编号就能找到这个实体的定义、文件和读写它的步骤。
- **底色只表示域**：绿 = REF，蓝 = MKT，橙 = STR，粉 = EXE，米黄 = RES，青 = FND，紫 = CAT，黄 = 系统外部，灰 = 数据层或基础设施。D1、D2.1、D2.2、D3.1、D4.2 用同一套颜色，所以同一个实体在各级图上颜色相同。例外是 D4.1：深蓝卡片 = 任务名，黄色卡片 = 触发频率。
- **文字颜色**：和 C4、I 图用同一套：AWS service（S3、EventBridge）不上色，紫底白字 = AWS 资源类型和概念（ECS task、versioning），深灰底白字 = ECS task、ECS service 的名字（`oxs-live`、`oxs-data-update`），红底白字 = 我们的命令和任务（`rebalance`、`data_update`），绿底白字 = 我们给 AWS 资源起的名字（`oxs-s3-bucket-1213`）。`.puml` 里写成 `$aws("S3")`、`$awst("ECS task")`、`$ecs("oxs-live")`、`$cmd("rebalance")`、`$res("oxs-s3-bucket-1213")`，函数在 C4 的 [render/text-colors.iuml](../System_architecture/render/text-colors.iuml)。
- **换行**：方框文字不按宽度自动换行（`common/style.iuml` 设了 `wrapWidth 0`，C4 和 I 图也一样），每行在意思完整的地方手动写 `\n`，一行不超过约 28 个汉字。
- **边框**：实线黑框 = 已经决定的设计；橙色点线框 = 未定义。图上只画已经决定的设计，代码还没做到的地方列在 [docs/8_Project_Management/](../../8_Project_Management/README.md) 的草案和 `next_update.md`。
- **编号**：步骤编号只有一套，定义在 [workflow_registry.md](../../2_Core_Entity/Workflow_Entity/workflow_registry.md)，任务流程图（C2_Container/9_Workflows/）、I2 计算与调度图和数据图直接用。编号由场景前缀和序号组成：LC 策略生命周期、TK 任务启动和文件存取、RB rebalance、PF performance、MD data_update、FN data_update_fed、HY research_hypothesis、BT backtest、DS daily_sim、FS 基金报告；带小数点的是子步骤，例如 RB7.2 是 RB7 的第 2 步。全表见 workflow_registry.md R4。生成图之前脚本会检查：D 图用了 workflow_registry.md 没有的编号，或 R4 的「D4」列和 D4 图不一致，就报错。
- **一步有多个作用**：按执行顺序写成 (1)、(2)、(3)，每个占一行，不用"｜"连成一句；C4 图里的表格也一样。
- **箭头**：每张图的图例写明本图每种箭头的含义。各图的箭头意思不同：D1 = 域和域之间的关系，D2 = 记录怎么对应，D3 = 存在哪个文件、按什么规则保留，D4.1 = 先后顺序，D4.2 = 数据流，D4.3 = 向下是先后顺序、向右是这一步读写什么。C1–C3 = 数据流，C4 = 代码依赖。图例缺箭头说明，生成图时会报错。
- **连线上的字**：D1、D2.1 直接写关系。D2.2 只写 1、2、3…，含义在图顶部的编号表里；编号只在本图内有效，和上面的步骤编号无关，改连线时同步改 `.puml` 里的编号表。

## 5. D3 物理规则

这些规则是 D3.1、D4.1、D4.3 共用的做法，完整说明在这里。

**每个实体的文件格式**：存在哪个文件见 D3.1，由哪一步写、哪一步读见 [data_registry.md R6](../../2_Core_Entity/Data_Entity/data_registry.md#r6-追溯矩阵)。

| 实体 | 格式 | 分区 | 文件内排序 | 写入方式 |
|---|---|---|---|---|
| CAT-1 Provider、CAT-2 ProviderDataset、CAT-3 ProviderField、CAT-4 FieldMap | YAML / CSV | 供应商 | — | 人工改，git 为准，S3 留副本 |
| CAT-5 DataFile + CAT-6 DownloadRecord（bronze） | CSV + JSON | 供应商 / 表 / 下载日期 | — | 只增不改；json 和 csv 同名 |
| REF-1 Instrument | Parquet | 不分区 | 主键 | 只补新出现、有变化的证券；`--rebuild` 全量重写 |
| REF-2 InstrumentIdentifier | Parquet | 不分区 | id_type, id_value, valid_from | 只补有变化的行；`--rebuild` 全量重写；IBKR 改了合约的日期时，这个合约的旧行删掉 |
| REF-3 TradingSession | Parquet | 年（session） | instrument_id, session, kind, segment, known_from | 只重写有变化的年份 |
| REF-4 RollSchedule | Parquet | 不分区 | product, last_trade_date | 每次 MD4 全量重算，有变化时整文件重写 |
| MKT-1 DailyBar | Parquet | 年（timestamp） | instrument_id, timestamp, known_from | 只重写有变化的年份 |
| MKT-3 IntradayBar | Parquet | UTC 日（timestamp） | instrument_id, bar_minutes, timestamp, known_from | 只重写有变化的日期 |
| CAT-7 CleanRecord | JSON | 同旁边的 gold 文件 | — | 和 gold 文件一起写 |
| MKT-2 FeatureValue + CAT-8 FeatureRecord | Parquet + JSON | 特征集 / 定义版本 / 年（timestamp） | instrument_id, timestamp | gold 有变化的年份重算；改定义写新版本 v{n} |
| STR-1 Strategy、STR-2 UniverseMembership | YAML | 策略 | — | 人工改，git 为准，S3 留副本；universe 每个成员加 valid_from / valid_to |
| STR-3 Run + STR-4 TargetWeight | JSON | 策略 | — | 一次调仓一个文件；带 data_as_of、gold_inputs |
| STR-5 SimPnl | CSV | 策略 | session | 每个交易日追加一行，已有就不写；前面的列和 StrategyPnl 相同，后面加 data_as_of、git_sha 等 |
| STR-6 SimPosition | CSV | 策略 | taken_at, instrument_id | 和 SimPnl 一起追加；列和 PositionSnapshot 相同 |
| EXE-1 Order、EXE-2 Fill | JSON | 策略 | — | 写完立刻上传 |
| EXE-3 EquitySnapshot | CSV | 策略 | — | 写完立刻上传；加 known_from 列留版本 |
| EXE-4 PositionSnapshot | CSV | 策略 | taken_at, instrument_id | 只增不改；写完立刻上传 |
| EXE-5 StrategyPnl、EXE-6 PerformanceAttribution | CSV | 策略 | session | 每次 performance 重算并覆盖 |
| EXE-10 MarginSnapshot | CSV | 策略 | taken_at | 只增不改；写完立刻上传 |
| EXE-11 OrderEvent | CSV | 策略 | client_order_id, event_at, seq | 只增不改，同一个事件已有就不写；写完立刻上传 |
| EXE-7 ClosePrice | CSV | 策略 | session, instrument_id | performance 只向 IBKR 要还持有或新交易过的合约最近几天的收盘价，同一天的新值覆盖旧值；有变化时整文件重写 |
| CAT-11 Report | PDF；每日回测收益是 CSV | 策略 | — | PDF 一次运行一个文件；backtest-returns.csv 每次回测覆盖 |
| FND-1 Fund | YAML | 基金 | — | 人工改；改费率时旧的一行写上 valid_to，再加一行 |
| FND-2 Investor | CSV | 基金 | — | 人工改 |
| FND-3 CapitalFlow | CSV | 基金 | flow_id | 只追加；更正也是追加一行 |
| FND-4 FundDaily、FND-6 Allocation | CSV | 基金 | session | 每次从第一天重算并覆盖；和上次不同时打印从哪天起不同 |
| FND-5 InvestorLot | CSV | 基金 | session, lot | 和 FundDaily 一起重算并覆盖 |
| FND-7 IssuedReport | PDF + JSON | 基金 | — | 一份报告一个文件，不覆盖；JSON 见 [issued-report.schema.json](D3_physical/schemas/issued-report.schema.json) |
| CAT-9 AuditLog + CAT-10 ObjectEntry | JSON | 供应商 / 策略 | — | 每个任务一个文件 |

**基金报告的预留位置**：`fund_record/{fund}/` 下留出 `raise_report/`（募资报告）、`Investor_report/`（投资人报告），以及报告要用的按品种持仓和盈亏、敞口、成本、每期说明。命令现在不写这两个文件夹，只有示例基金放样例（对账单每人一个 `Client_{投资人}/`）；其他数据不记录，所以没有实体编号、字段和 schema；开始做时再按第 8 节登记。FND-1 到 FND-7 已经实现，只在手动运行 `python -m oxs.fund` 时写。

**账本怎么写**：账本只存在 S3（和 I2 一致）。

- 写完立刻上传：RB2 写上一交易日的净值、RB7.3 写状态、RB14 写 pending_new、RB8 写下单前的持仓和保证金、PF3 写状态、PF4 写净值、收盘后的持仓和保证金之后（RB7.3、RB14、PF3 写状态时同时追加订单状态变化事件），马上把这一个文件 PUT 到 S3，不等任务结束（TK6）。RB14 发单直接失败 = IBKR 没收到，从账本删掉这条。发单后 container 死掉也不会丢记录；当天重跑还有 RB13 查 IBKR orderRef 兜底。
- 加锁：任务开始时用条件写（`If-None-Match: *`）建 `_meta/lock`，已存在就退出；任务结束删除。锁里写 `started_at` 和 `expires`，过期的锁视为崩溃留下的，用 `If-Match` 覆盖；任务在锁过期之前自己停下。同一策略同一时间只有一个任务在跑，整文件上传不会互相覆盖。
- 账本被误删或误改：靠 S3 versioning 恢复，`records/` 永不过期（D3.1）。

**container 怎么读数据**：调仓前 RB3 增量补本策略缺的数据，RB4 直接读公有 `gold/`；策略文件夹里没有数据副本。

- 只读 gold，不读 bronze；按 universe 的 instrument_id 和日期范围（rebalance 用 lookback_sessions，手动回测用 backtest_start）过滤。
- 直接读 `s3://…/gold/{表}/year=YYYY/`，只取需要的年分区，在内存里过滤行，不落盘。
- 需要落盘时放 container 的 `/tmp/gold/`，不能放 `strategy/{name}/` 下（TK6 会把那里整个上传，又变成私有 gold）。任务结束 container 磁盘自动清空。
- 使用者本机可以留一份本地缓存，只在自己电脑上，不上传。

**可复现**：每次调仓在 rebalance.json 里记两样东西。

- `data_as_of`：读 gold 的截止时刻（= RB3 写完、RB4 开始读的时刻，这样 RB3 刚补的数据也能读到）。RB4 只取 `known_from ≤ data_as_of` 且 `known_to` 为空或 `> data_as_of` 的行，以后 gold 再更新、修正，用同一个 `data_as_of` 读出来的行也和当时一样。这一层不过期。
- `gold_inputs`：读过的每个 gold 对象（日线、证券主表）的 key、S3 `version_id`。30 天内可以按 `version_id` 读回当时的文件逐字节核对；30 天后旧版本被删（D3.1），只剩 `data_as_of` 这一层。证券主表直接覆盖、不带 `known_from`，`data_as_of` 管不到它，所以 30 天后不能再还原当时的合约乘数、最小变动价位。
- 前提：MD6 只加新版本、不改旧行的值（只补 `known_to`）；`known_from` 取 bronze 的下载时间，重建时每次下载都按先后合并，所以从 bronze 重建 gold 后结果也不变（例外：同一天用同样的过滤条件下载两次，bronze 只留后一次，前一次的版本重建不出来）。代码版本记在同一次运行的 AuditLog（`git_sha`），用 AuditLog 的 `run_record`（rebalance.json 的 key）对上。

**公有 gold 怎么加锁**：data_update（MD4、MD6）和每个策略的 rebalance（RB3 里的同样两步）都会写公有 gold，可能同时改同一个年分区。

- 写之前用条件写（`If-None-Match: *`）建 `gold/_meta/lock`；已存在就等几秒重试，超过总等待时间就报错。
- 锁里写持有者、`started_at` 和 `expires`，过期的锁视为崩溃留下的，用 `If-Match` 覆盖。
- 拿到锁后再读、合并、写回年分区，写完删除锁。同一时刻只有一个任务在写，不会丢更新。data_update 要合并的 bronze 文件（这次下载的，加上 gold 的 CleanRecord sources 里还没有的）也在拿到锁之后才确定，等锁期间别的任务新下载、上次中断没写进 gold 的文件都不会漏；第一次运行 gold 为空，所有 bronze 都合并。

**gold 年分区怎么写**：在内存里生成新的 `year=YYYY/daily_bar.parquet`，直接上传覆盖同一个 key，不落盘（没有配置 S3 时写本地文件）。S3 单个对象的 PUT 是原子的，读的人要么读到旧文件、要么读到新文件；旧版本靠 S3 versioning 留着（D3.1）。

**storage class**：`research/news/` 写入时直接用 Glacier Instant Retrieval（AD-62）；其他全部用 Standard，不转低频存储。文件都很小，S3 默认不转存小于 128 KB 的对象，转了也省不了多少钱。

**元数据记三层**（从细到粗）：

1. 同名 `.json`：每个数据文件旁边一份。bronze 写 DownloadRecord，gold 写 CleanRecord，feature 写 FeatureRecord。
2. S3 对象元数据头 `x-amz-meta-*`：每个对象上传时带 sha256、producer、run-id、git-sha，不用下载就知道它是哪次运行写的。
3. 审计日志 `_meta/audit/{run_id}.json`：每个任务结束时写一份，列出这次上传的每个对象和它的 S3 `version_id`，可以把策略文件夹还原到任意一次运行结束时的状态。

## 6. D4 任务规则

这些规则是 D4.1 的任务怎么衔接、失败和重跑，图上不展开。

**任务之间怎么衔接**：任务之间都不等，各读上游最近一次成功的结果。daily_sim 靠时间排在 data_update 之后（17:15 和 16:45）；gold 还没有当天的数据时它返回 1，不写结果，要补跑。trading_round 和 data_update 连 IBKR，daily_sim 和 backtest 不连。

**代码和失败的影响**：

| 任务 | 代码 | 失败的影响 |
|---|---|---|
| data_update | `oxs.etl.extraction.market.extract_market` 和供应商的 `extract_{provider}`（MD1、MD2、MD3）、`oxs.etl.transform.market.transform_market` 和供应商的 `transform_{provider}`、`instruments`（MD4、MD5）、`oxs.etl.unify`（MD5）、`oxs.etl.gold`（MD6）、`oxs.etl.feature`（MD7） | (1) 不影响 trading_round，调仓前自己增量补数据（RB3）<br>(2) 补完后数据仍没到信号日，RB9 的数据检查不通过，这次调仓停下 |
| data_update 的 MD7 | `oxs.etl.feature` | (1) 已写好的 gold 不回滚<br>(2) feature 停在上一次成功的结果，notes 里记 feature 的数据日期 |
| rebalance | `oxs.live rebalance` | (1) 可以重新触发<br>(2) 已发过的订单由 RB13 跳过 |
| performance | `oxs.live performance` | (1) 不影响 rebalance（RB7 自己核对上一轮）<br>(2) 当天的净值和报告缺失，IBKR 补不回历史净值 |
| daily_sim | `oxs.simulation daily-sim` | (1) 不影响 trading_round<br>(2) 缺的那天没有收益归因，补跑后下一次 performance 会算出来 |
| backtest | `oxs.simulation` | 不影响其他任务，修好后重跑 |

**重跑不出错（幂等）**：

- MD2、MD3：同一天、同样的过滤条件写同一个文件名，重跑时用新下载的内容覆盖。
- MD6：按主键合并，值没变不加新版本；`known_from` 不晚于当前版本的行不合并，所以较旧的下载不会盖掉较新的值。
- MD7：同一定义版本、同样的 gold 得到同样的结果，重跑覆盖同一个年分区。
- 订单：`client_order_id` 由策略、执行日、调仓时间点、合约、原因决定，先写账本再发单。同一个 id 已有的跳过，但被拒、被撤销或过期而且一手都没成交的重新发送；同一时间点、同一合约还有挂单时，新订单也跳过，等挂单成交或撤销。
- rebalance.json：已提交（submitted / partial）的记录只会被另一次已提交的记录覆盖，dry run 和被拦下的运行都不覆盖。
- sim-pnl.csv、sim-positions.csv：这个交易日已有行就不写。

**基金报告不是定时任务**：`python -m oxs.fund` 的三个命令由 Account Owner 或 Developer 在本机运行（FS1–FS5），所以 D4.1 不画。它只读策略的盈亏，失败不影响任何任务，修好后重跑。

**不定时的操作**（不需要单独的任务）：

- 回补历史：手动运行 data_update，`--start` 早于已下载的最早起点时从新起点重新下载。没有结束日期的选项：IBKR 的复权日线和连续合约只能取到今天。MD2、MD3 写成新的 bronze 文件，MD6 只重写涉及的年分区；写进来的行 `known_from` = 这次的下载时间，所以过去某一时刻的按时点结果不变。
- 新加字段或新表：`python -m oxs.etl.workflow.workflow_md --no-download` 跳过 MD1–MD3，不连 IBKR，从已有 bronze 重放 MD4–MD7。
- 新特征或改特征定义：改策略 config.yaml 的 `features`、`version` 加 1，下一次 data_update 的 MD7 从 gold 全量算，写新的 `v{n}`；旧版本不动。之后每次只从 gold 变了的年份起重算。
- 特征只按最新 gold 算：gold 修订后，同一版本里受影响的年份重算并覆盖，不保留修订前的值。
- 使用者本机下载：Researcher / Developer 用 `python -m oxs.etl.copy_local` 从 S3 取 gold 或 bronze，不经过 ECS。

**TK6 保存文件**：跳过 `*.part`、`*.tmp`。

## 7. 接入新数据供应商

供应商相关的东西都按同一结构放，MVP 只有 IBKR 一个供应商。下表是一个供应商的文件放在哪：

| 放什么 | 本地 | S3 | 进 git |
|---|---|---|---|
| 数据表 CAT-2 ProviderDataset | `src/oxs/etl/extraction/market/{provider}/metadata/datasets.csv` | `providers/{provider}/metadata/datasets.csv` | 是 |
| 字段和代码表 CAT-3 ProviderField / ProviderCode | `src/oxs/etl/extraction/market/{provider}/metadata/fields.csv`、`codes.csv` | `providers/{provider}/metadata/fields.csv`、`codes.csv` | 是 |
| 字段映射 CAT-4 FieldMap | `src/oxs/etl/extraction/market/{provider}/metadata/field_map.csv` | `providers/{provider}/metadata/field_map.csv` | 是 |
| 供应商信息 CAT-1 Provider（只有连接设置的变量名） | `src/oxs/etl/extraction/{kind}/{provider}/metadata/provider.yaml`（`{kind}` 是 `market` 或 `news`） | `providers/{provider}/metadata/provider.yaml` | 是 |
| 连接设置的值（IBKR：账户 ID、Gateway 地址；别的供应商可能是 API key） | 本地 `.env`；生产 SSM Parameter Store（API key 这类机密用 SecureString，I 文档 AD-9） | 不上 S3 | 否 |
| 原始下载（bronze） | `src/oxs/etl/extraction/market/{provider}/Raw_Data_Sample/{dataset}/`（小样本，测试用） | `providers/{provider}/bronze/{dataset}/`（完整，只增不改） | 否 |
| 下载代码 | `src/oxs/etl/extraction/market/{provider}/extract_{provider}.py`（实现 `MarketSource`） | — | 是 |
| 清洗代码 | `src/oxs/etl/transform/market/{provider}/transform_{provider}.py`（实现 `MarketTransform`） | — | 是 |

`providers/` 是唯一一个 S3 key ≠ 仓库路径的前缀：代码留在 `src/`，S3 上只放数据。

接一个新供应商的步骤：

1. 新建 `src/oxs/etl/extraction/market/{provider}/`，写 `extract_{provider}.py`：一个实现 `extract_market.py` 里 `MarketSource` 接口的 class，下载时写 DownloadRecord；再新建 `src/oxs/etl/transform/market/{provider}/`，写 `transform_{provider}.py`：一个实现 `transform_market.py` 里 `MarketTransform` 接口的 class。新闻供应商只写 `src/oxs/etl/extraction/news/{provider}/extract_{provider}.py`，实现 `extract_news.py` 里的 `NewsSource`。
2. 写 `metadata/datasets.csv`、`fields.csv`、`codes.csv`，对应 ProviderDataset、ProviderField、ProviderCode。供应商有可下载的数据字典就从它整理，没有就人工维护（例如 IBKR）。
3. 写 `metadata/field_map.csv`，把字段映射到标准字段（D2.1 事实的列）。
4. 写 `metadata/provider.yaml`：provider、vendor、api、**connection_env（只写环境变量的名字或前缀，不写值；IBKR 是 `IBKR_{ACCOUNT}_`，不用连接设置的 Fed 写 `null`）**、extractor。新闻供应商只写 `provider.yaml`，任务结束时把 `metadata/` 复制到 S3（TK6），所以每个供应商都要有这个文件。
5. 放连接设置的值，不进 git（IBKR 没有 API key，只有账户 ID、Gateway 地址和端口、client ID，用户名和密码只给 IB Gateway；别的供应商有 API key 时也放在这里）：本地在仓库根目录 `.env` 里按 `connection_env` 的名字加；生产在 SSM Parameter Store 建同名的 standard parameter（免费；API key 这类机密用 SecureString，I 文档 AD-9），都加到 ECS task definition的 `secrets` 里，作为同名环境变量注入。

gold 的格式和引擎都不用改。新供应商能给哪些数据，照 [IBKR 期货数据能力目录](provider/IBKR/futures-data-catalog.md) 的四级写一份同样的目录。

## 8. 修改和重新生成

- **改名或加实体、数据集、步骤**：先改 [data_registry.md](../../2_Core_Entity/Data_Entity/data_registry.md)（步骤改 [workflow_registry.md](../../2_Core_Entity/Workflow_Entity/workflow_registry.md)），再改用到它的图。加实体或改中文名，改 D1 里这个域的表格（`data-location.csv` 从这里读中文名，格式不能变）；实体、字段或实体之间的关系变了，改 D2.1 里这个域的图（CAT 改 D2.2）和数据字典；域和域之间的关系变了，改 D1 的连线；数据集或转换变了，同步 D4.2；存放位置变了，同步 D3.1 和 registry R6。
- **改图**：编辑 `*.puml`，然后在仓库根目录运行 `make data-diagrams` 生成 SVG（用和 C4 图同一个 PlantUML jar，没有就先 `make diagram-tools`）。
- **改字段**：JSON 文件先改 `D3_physical/schemas/*.schema.json`，再同步数据字典。数据字典是一个 CSV（UTF-8 带 BOM，Excel 可以直接打开），每个字段一行。用 Excel 看可以，改的时候用文本编辑器，因为 Excel 保存会改写日期、长数字这类示例值。
- **校验已有文件是否符合 schema**：

  ```bash
  uv run --no-project --with jsonschema python -c "
  import json, glob
  from jsonschema import Draft202012Validator as V, FormatChecker
  S = 'docs/3_architecture/Data_architecture/D3_physical/schemas/'
  for name, pat in [('download-record', '**/bronze/**/*.json'),
                    ('run-record', 'strategy/*/records/*-rebalance.json'),
                    ('order-ledger', 'strategy/*/records/ibkr-orders.json')]:
      v = V(json.load(open(S + name + '.schema.json')), format_checker=FormatChecker())
      for f in glob.glob(pat, recursive=True):
          for e in v.iter_errors(json.load(open(f))): print(f, e.message)
  "
  ```
