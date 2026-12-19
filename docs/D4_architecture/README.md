# D4 Architecture 数据架构

C4 图（`docs/C4_Architecture/`）讲**程序**怎么分；这里的图讲**数据**，分为 D1 → D4 四个级别：D1 画域，D2 画实体，D3 画物理存储，D4 画数据怎么流动。系统边界和外部系统不在这里另画，见 C4 的 [C1-context.svg](../C4_Architecture/C1-context.svg)。

本文件按从上到下的顺序分为 7 部分：级别、图清单、和 C4 的对应、读图约定、D3 物理规则、接入新数据供应商、修改和重新生成。

## 1. 级别

| 级别 | 回答什么 | 只画什么 | 不画什么 |
|---|---|---|---|
| **D1 数据域** | 有哪些业务对象、分属哪个域、以谁为准 | 域、概念实体、业务关系、真相来源、负责人 | 字段、主键、文件、任务 |
| **D2 逻辑数据模型** | 实体怎么定义 | 逻辑实体和字段、数据契约 | 数据集、文件路径、格式、存储、任务、代码 |
| **D3 物理数据架构** | 存在哪、放多久 | 存储布局、物理 schema、保留规则 | 转换、任务 |
| **D4 数据血缘** | 数据怎么流动、由哪个任务跑 | 数据集血缘、任务 DAG、执行流程 | 字段定义 |

技术名词（S3、Parquet、ECS、EventBridge、模块名）只出现在 D3、D4。部署（ECS、网络、镜像）不在这里另画，见 C4 的 [C2-deployment-ibkr.svg](../C4_Architecture/C2-deployment-ibkr.svg)。

## 2. 图清单（建议阅读顺序）

| ID | 图 | 视角 | 回答的问题 | 上级 | 文件 |
|---|---|---|---|---|---|
| D1 | 领域模型 | 概念实体 | 有哪些业务对象，分属哪个域，以谁为准？ | [C1-context](../C4_Architecture/C1-context.svg) | [svg](D1_domain/D1-domain-model.svg) · [源](D1_domain/D1-domain-model.puml) |
| D2.1 | 逻辑数据模型：业务实体 | ERD | 每个业务实体的主键、字段、基数，怎么按时点取数？ | D1 REF、MKT、STR、EXE | [svg](D2_logical/D2-1-logical-model-business.svg) · [源](D2_logical/D2-1-logical-model-business.puml) |
| D2.2 | 逻辑数据模型：数据目录与运行元数据 | ERD | 每份数据从哪来、哪次任务写的？ | D1 CAT | [svg](D2_logical/D2-2-logical-model-metadata.svg) · [源](D2_logical/D2-2-logical-model-metadata.puml) |
| — | 数据字典 | 字段契约 | 每个实体的字段、类型、必填、时间语义 | D2.1、D2.2 | [data-dictionary.md](D2_logical/data-dictionary.md) |
| D3.1 | 目标存储布局 | 存储 | 每个实体存在哪个对象、什么格式、怎么分区？ | D2.1、D2.2、D4.1 | [svg](D3_physical/D3-1-storage-layout.svg) · [源](D3_physical/D3-1-storage-layout.puml) |
| D3.2 | 保留规则 | 生命周期 | 每类对象放多久、什么时候删？ | D3.1 | [svg](D3_physical/D3-2-retention.svg) · [源](D3_physical/D3-2-retention.puml) |
| — | JSON Schema | 物理 schema | 每类元数据 JSON 的结构（机器可校验） | D2.2 | [schemas/](D3_physical/schemas/) |
| D4.1 | 数据集血缘 | 血缘 | 每个数据集由谁经过什么转换得到？ | D1；实现 D2.1、D2.2 的实体 | [svg](D4_lineage/D4-1-dataset-lineage.svg) · [源](D4_lineage/D4-1-dataset-lineage.puml) |
| D4.2 | 任务 DAG | 流水线 DAG | 每个转换由哪个任务执行，任务怎么衔接？ | D4.1、D3.1 | [svg](D4_lineage/D4-2-pipeline-dag.svg) · [源](D4_lineage/D4-2-pipeline-dag.puml) |
| D4.3 | 实盘交易轮执行流程 | 任务内部流程 | 一轮里每一步读写哪个对象？ | D4.2 | [svg](D4_lineage/D4-3-trading-round-execution.svg) · [源](D4_lineage/D4-3-trading-round-execution.puml) |

**ERD、血缘、DAG、部署各自分开**：ERD 是 D2.1、D2.2；血缘是 D4.1；DAG 是 D4.2、D4.3；部署是 C2-deployment-ibkr。

另有两个不是图的文件：

- [registry.md](registry.md)：规范登记表。所有图用的域、实体、数据集、步骤、任务、基础设施的名字和 ID，以及实体 → 数据集 → 物理对象 → 步骤的追溯矩阵（R6）、术语统一（R7）、未定义的信息（R8）。
- [common/](common/)：所有图共用的样式（`style.iuml`）和 Ⅰ-Ⅸ 步骤说明（`steps.iuml`）。

## 3. 和 C4 的对应

和 C4 的对应指数据图复用了 C4 图（`docs/C4_Architecture/`）的哪些内容。复用的部分名字、编号和 C4 完全相同，数据图只换一个视角，不另起名字。

| 数据图 | 复用的 C4 内容 | 怎么复用 |
|---|---|---|
| D3.1 目标存储布局 | [C2-containers](../C4_Architecture/C2-containers.svg) 的 Store "共享数据"；箭头 Ⅰ、Ⅱ、Ⅳ、⑪（写）、Ⅸ 和 ⑫（读公有 gold） | "共享数据" = D3.1 的 `providers/`、`gold/` 和 `feature/` |
| D4.1、D4.2 | [C3-etl](../C4_Architecture/etl/C3-etl.svg) 的三个组件：原始数据下载、数据清洗、文件布局；箭头 Ⅰ-Ⅳ | 原始数据下载 = Ⅰ；数据清洗 = Ⅱ、Ⅲ、Ⅳ；文件布局 = D3.1 的路径规则 |
| D4.1 | [C3-strategy](../C4_Architecture/strategy/C3-strategy.svg) 的策略配置 → 数据获取；箭头 Ⅶ | Ⅶ 由策略包的数据获取在 rebalance 里执行 |
| D4.2、D4.3 | [C2-deployment-ibkr](../C4_Architecture/C2-deployment-ibkr.svg) 的 EventBridge、ECS Fargate（oxs-live、oxs-data-update）、S3、Secrets Manager、IB Gateway；步骤 Ⅰ-Ⅱ、Ⅳ、Ⅵ、Ⅷ、⑥-㉗ | 部署不另画；D4.2 的 data_update = ECS task oxs-data-update；D4.3 的每一步编号和 C2-deployment-ibkr 相同 |
| 全部 | C4 的 ①-㉗ 和 Ⅰ-Ⅳ、Ⅵ-Ⅸ 编号 | 同一个编号在 C4 和数据图里是同一步；Ⅰ-Ⅸ 是数据平台步骤，每一步出现在哪张 C4 图见 registry.md R4（Ⅴ 不画在 C4 上） |

## 4. 读图约定

每张图的标题块都写五项：**级别**、**视角**、**范围**、**问题**、**上级**。图例不解释形状、颜色、边框（统一写在下面），只写图上看不出的内容和 Ⅰ-Ⅸ 编号表。

- **ID**：域（`REF`、`MKT`、`STR`、`EXE`、`CAT`）、实体（PascalCase）、数据集（`层.名字`）、步骤（①-㉗、Ⅰ-Ⅸ）、任务（`data_update_{provider}`、`trading_round_{strategy}`、`backtest_{strategy}`、`daily_sim_{strategy}`）在所有图里写法一致，定义见 registry.md。
- **颜色只表示域**：绿 = REF，蓝 = MKT，橙 = STR，粉 = EXE，紫 = CAT，黄 = 系统外部，灰 = 数据层或基础设施。D1、D2.1、D2.2、D3.1、D4.1 用同一套颜色，所以同一个实体在各级图上颜色相同。
- **边框**：实线黑框 = 已经决定的设计；橙色点线框 = 未定义。图上只画已经决定的设计，代码还没做到的地方列在 [docs/src_next_update/](../src_next_update/)。
- **编号**：①-㉗ 和 C4 图同一步、同一个含义；Ⅰ-Ⅸ 是数据平台步骤，Ⅰ-Ⅳ、Ⅵ-Ⅸ C4 图也用（Ⅴ 不画在 C4 上）。两套编号的全表见 registry.md R4。

## 5. D3 物理规则

这些规则是 D3.1、D4.2、D4.3 共用的做法，图上只写一行，完整说明在这里。

**账本怎么写**：账本只存在 S3（和 C2-deployment-ibkr 一致）。

- 写完立刻上传：⑯.3 写状态、㉓ 写 pending_new、⑰ 写下单前的持仓、㉕.3 写状态、㉕.4 写净值和收盘后的持仓之后，马上把这一个文件 PUT 到 S3，不等任务结束（Ⅷ）。发单后容器死掉也不会丢记录；当天重跑还有 ㉒ 查 IBKR orderRef 兜底。
- 加锁：任务开始时用条件写（`If-None-Match: *`）建 `_meta/lock`，已存在就退出；任务结束删除。锁里写 `started_at` 和 `expires`，过期的锁视为崩溃留下的，用 `If-Match` 覆盖；任务在锁过期之前自己停下。同一策略同一时间只有一个任务在跑，整文件上传不会互相覆盖。
- 账本被误删或误改：靠 S3 版本控制恢复，`records/` 永不过期（D3.2）。

**容器怎么读数据**：调仓前 ⑨-⑪ 增量补本策略缺的数据，⑫ 直接读公有 `gold/`；策略文件夹里没有数据副本。

- 只读 gold，不读 bronze；按 universe 的 instrument_id 和日期范围（rebalance 用 lookback_sessions，手动回测用 backtest_start）过滤。
- 直接读 `s3://…/gold/{表}/year=YYYY/`，只取需要的年分区，在内存里过滤行，不落盘。
- 需要落盘时放容器的 `/tmp/gold/`，不能放 `strategy/{name}/` 下（Ⅷ 会把那里整个上传，又变成私有 gold）。任务结束容器磁盘自动清空。
- 使用者本机（Ⅸ）可以留一份本地缓存，只在自己电脑上，不上传。

**可复现**：每次调仓在 rebalance.json 里记两样东西。

- `data_as_of`：读 gold 的截止时刻（= ⑪ 写完、⑫ 开始读的时刻，这样 ⑪ 刚补的数据也能读到）。⑫ 只取 `known_from ≤ data_as_of` 且 `known_to` 为空或 `> data_as_of` 的行，以后 gold 再更新、修正，用同一个 `data_as_of` 读出来的行也和当时一样。这一层不过期。
- `gold_inputs`：读过的每个 gold 对象的 key、S3 `version_id`、旁边 CleanRecord 的 run_id。90 天内可以按 `version_id` 读回当时的文件逐字节核对；90 天后旧版本被删（D3.2），只剩 `data_as_of` 这一层。
- 前提：Ⅳ 只加新版本、不改旧行的值（只补 `known_to`）；`known_from` 取 bronze 的下载时间，所以从 bronze 重建 gold 后结果也不变。代码版本记在同一次运行的 AuditLog（`git_sha`），和 rebalance.json 用 run_id 对上。

**公有 gold 怎么加锁**：data_update（Ⅱ、Ⅳ）和每个策略的 rebalance（⑪）都会写公有 gold，可能同时改同一个年分区。

- 写之前用条件写（`If-None-Match: *`）建 `gold/_meta/lock`；已存在就等几秒重试，超过总等待时间就报错。
- 锁里写持有者、`started_at` 和 `expires`，过期的锁视为崩溃留下的，用 `If-Match` 覆盖。
- 拿到锁后再读、合并、写回年分区，写完删除锁。同一时刻只有一个任务在写，不会丢更新。

**gold 年分区怎么写**：在本地写新的 `year=YYYY/daily_bar.parquet`，上传覆盖同一个 key。S3 单个对象的 PUT 是原子的，读的人要么读到旧文件、要么读到新文件；旧版本靠 S3 版本控制留着（D3.2）。

**元数据记三层**（从细到粗）：

1. 同名 `.json`：每个数据文件旁边一份。bronze 写 DownloadRecord，gold 写 CleanRecord。
2. S3 对象元数据头 `x-amz-meta-*`：每个对象上传时带 sha256、producer、run-id、git-sha，不用下载就知道它是哪次运行写的。
3. 审计日志 `_meta/audit/{run_id}.json`：每个任务结束时写一份，列出这次上传的每个对象和它的 S3 `version_id`，可以把策略文件夹还原到任意一次运行结束时的状态。

## 6. 接入新数据供应商

供应商相关的东西都按同一结构放，MVP 只有 IBKR 一个供应商。下表是一个供应商的文件放在哪：

| 放什么 | 本地 | S3 | 进 git |
|---|---|---|---|
| 数据表 ProviderDataset | `src/oxs/etl/provider/{provider}/metadata/datasets.csv` | `providers/{provider}/metadata/datasets.csv` | 是 |
| 字段和代码表 ProviderField / ProviderCode | `src/oxs/etl/provider/{provider}/metadata/fields.csv`、`codes.csv` | `providers/{provider}/metadata/fields.csv`、`codes.csv` | 是 |
| 字段映射 FieldMap | `src/oxs/etl/provider/{provider}/metadata/field_map.csv` | `providers/{provider}/metadata/field_map.csv` | 是 |
| 供应商信息 Provider（只有连接设置的变量名） | `src/oxs/etl/provider/{provider}/metadata/provider.yaml` | `providers/{provider}/metadata/provider.yaml` | 是 |
| API key 的值 | 本地 `.env`；生产 AWS Secrets Manager | 不上 S3 | 否 |
| 原始下载（bronze） | `src/oxs/etl/provider/{provider}/Raw_Data_Sample/{dataset}/`（小样本，测试用） | `providers/{provider}/bronze/{dataset}/`（完整，只增不改） | 否 |
| 下载代码 | `src/oxs/etl/provider/{provider}/extract.py` | — | 是 |

`providers/` 是唯一一个 S3 key ≠ 仓库路径的前缀：代码留在 `src/`，S3 上只放数据。

接一个新供应商的步骤：

1. 新建 `src/oxs/etl/provider/{provider}/`，写 `extract.py`（`download_table`、`read_table`，下载时写 DownloadRecord）。
2. 把供应商的数据字典存成 `metadata/DD_{as_of}_ALL.csv`，对应 ProviderDataset、ProviderField（数据字典）。
3. 写 `metadata/field_map.csv`，把字段映射到标准字段（D2.1 事实的列）。
4. 写 `metadata/provider.yaml`：provider、vendor、api、**api_key_env（只写环境变量的名字，不写 key）**、extractor。
5. 放 API key 的值，不进 git：本地在仓库根目录 `.env` 里加一行 `{api_key_env}=...`；生产在 AWS Secrets Manager 建一个 secret，加到 ECS 任务定义的 `secrets` 里，作为同名环境变量注入。

gold 的格式和引擎都不用改。

## 7. 修改和重新生成

- **改名或加实体、数据集、步骤**：先改 [registry.md](registry.md)，再改用到它的图。实体或关系变了，同步 D1、D2.1 / D2.2 和数据字典；数据集或转换变了，同步 D4.1；存放位置变了，同步 D3.1 和 registry R6。
- **改图**：编辑 `*.puml`，然后在仓库根目录运行 `make data-diagrams` 生成 SVG（用和 C4 图同一个 PlantUML jar，没有就先 `make diagram-tools`）。
- **改字段**：JSON 文件先改 `D3_physical/schemas/*.schema.json`，再同步数据字典。
- **校验已有文件是否符合 schema**：

  ```bash
  uv run --no-project --with jsonschema python -c "
  import json, glob
  from jsonschema import Draft202012Validator as V, FormatChecker
  S = 'docs/D4_architecture/D3_physical/schemas/'
  for name, pat in [('download-record', '**/bronze/**/*.json'),
                    ('run-record', 'strategy/*/records/*-rebalance.json'),
                    ('order-ledger', 'strategy/*/records/ibkr-orders.json')]:
      v = V(json.load(open(S + name + '.schema.json')), format_checker=FormatChecker())
      for f in glob.glob(pat, recursive=True):
          for e in v.iter_errors(json.load(open(f))): print(f, e.message)
  "
  ```
