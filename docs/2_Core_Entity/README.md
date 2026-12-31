# Core Entity 核心登记

本文件夹放全系统共用的归类表：每个域、实体、字段、数据集、步骤、任务、岗位、网络连接叫什么、编号是什么、属于哪一类。C 图、D 图、I 图、T 图和代码注释里的名字和编号都以这里为准；改名或改编号时先改这里，再改图。

归类表按归的是什么分成 3 个文件夹：`Data_Entity/`（数据）、`Workflow_Entity/`（步骤和任务）、`Role_Entity/`（岗位）；网络连接的 `links.iuml` 不属于这三类，直接放在本文件夹。

本文件按归类表和层级分为 3 部分：

1. 归类表
2. 层级
3. 检查

## 1. 归类表

归类表指给系统里的东西定名字、编号和类别的表，每张表回答一个"它属于哪一类"的问题。

| 文件 | 内容 | 谁读它 |
|---|---|---|
| [data_registry.md](Data_Entity/data_registry.md) | R1 域、R2 实体、R3 数据集、R6 追溯矩阵、R7 术语统一、R8 未定义的信息 | D1–D4 图、T 图、`steps.py`、`test-diagrams.py` |
| [workflow_registry.md](Workflow_Entity/workflow_registry.md) | R4 步骤：每个步骤一行，写编号、转移数据、作用、逻辑转换、任务、代码位置、画了它的 C4 图和 D4 图；R5 任务和基础设施 | C2 任务流程图、C4 代码图、D 图、I 图、T 图、`steps.py` |
| [data-dictionary.csv](Data_Entity/data-dictionary.csv) | 每个实体的每个字段一行：域、实体编号、实体、序号、字段、键、外键指向、类型、必填、说明、示例 | D2 图、代码注释、各模块 README |
| [data-location.csv](Data_Entity/data-location.csv) | **找数据先看这份**：每个实体在 S3 和本机的哪个文件夹、哪个文件、保留多久；存在几个地方的实体有几行。生成的，不手改 | 所有人，用 Excel 打开 |
| [R1-R2-domains-entities.svg](Data_Entity/R1-R2-domains-entities.svg) | 7 个域各有哪些实体，编号怎么读。生成的，不手改 | 第一次读数据登记表的人 |
| [R3-datasets.svg](Data_Entity/R3-datasets.svg) | 每一层有哪些数据集，保存哪个实体，什么时候更新。生成的，不手改 | 第一次读数据登记表的人 |
| [R6-traceability.svg](Data_Entity/R6-traceability.svg) | 每个实体存在哪、由哪一步写、谁来读。生成的，不手改 | 找数据文件的人 |
| [roles.csv](Role_Entity/roles.csv) | 每个岗位一行：岗位、C3 简称、tag 代码、文件夹、负责人（简称）、GitHub 用户名（还不知道写"待填"） | `owners.py`（C3 框上的「验收」和模块 README 的验收表）、workspace.dsl 的 `Owner-`、`Accept-`、`Collab-` tag、CI 的岗位职责范围检查（`.github/scripts/role_scope.py`）、贡献图 |
| [role-data.csv](Role_Entity/role-data.csv) | 每个岗位要看的数据，一个问题一行：tag 代码、什么时候看、要回答的问题、实体编号、先看的字段（字段名加短的含义，用"；"分开）、现状 | [5_CICD](../5_CICD/README.md) 每个岗位的 `data.svg` |
| [links.iuml](links.iuml) | 每种网络连接一行：圈字母标号、连接、从 → 到、出口、协议和端口 | Infra_architecture 的 I 图（`!include`） |

R 编号在两个登记表里是同一套：R1–R3、R6–R8 在 data_registry.md，R4、R5 在 workflow_registry.md。

三张 R 图和 data-location.csv 由 `make data-map` 生成（`make data-diagrams` 也会运行它）：R 图的内容在 [data_registry.md](Data_Entity/data_registry.md) 里改；data-location.csv 的中文名在 D1 图里改，文件夹、文件名和保留时间在 D3.1 图里改。

data-location.csv 的用法：

- **S3 文件夹**：在 bucket `oxs-s3-bucket-1213` 里的位置，真实运行的数据以 S3 为准。策略写的是现在运行的 `strategy_example`，供应商写的是 `ibkr`，看别的按备注替换。
- **本机文件夹**：从仓库根目录算起。本机只有在这台电脑上运行或下载过的文件，可能是空的或旧的。
- **大括号**：运行时才定的部分，例如 `{YYYY}` 是年份，`{run_id}` 是一次运行的编号。

每个岗位管什么、负责哪些需求和代码、谁担任，见 [5_CICD](../5_CICD/README.md)；它的文件夹按 roles.csv 的“文件夹”一列建立。

除 role-data.csv 以外的 5 个归类表的内容整理成了一份 10 页的说明 `core-entity`（在 [7_presentation](../7_presentation/) 里），由 `make presentation` 从这些文件生成。

## 2. 层级

层级指归类表里从大类到小类的上下级关系。数据和步骤各有一条层级，两条由 R5 任务和 R6 追溯矩阵连起来。

### 2.1 数据的层级

数据从大到小分 4 级，每一级在 data_registry.md 里有一张表：

- **域（R1）**：一组属于同一业务范围、以同一个来源为准的实体，共 7 个：参考数据 `REF`、市场数据 `MKT`、策略与调仓 `STR`、执行与账户 `EXE`、研究 `RES`、基金 `FND`、数据目录与运行元数据 `CAT`。
- **实体（R2）**：业务上的一类记录，编号写成 `域-序号`，例如 `STR-3` = Run。每个实体的字段写在 data-dictionary.csv 里，一个字段一行，按实体编号排列。
- **数据集（R3）**：实体落到数据平台上的一张表，ID 写成 `层.名字`，层是来源、bronze、silver、gold、feature、研究、基金、策略输入、运行输出之一。
- **存放对象（R6）**：数据集在 S3 上的 key，见 D3.1。

### 2.2 步骤的层级

步骤从大到小分 3 级，全部写在 workflow_registry.md 里：

- **场景**：编号的两个字母前缀，一个场景对应一个任务或一段人工流程，共 10 个：LC 策略生命周期、TK 任务开始和结束、RB rebalance、PF performance、MD data_update、FN data_update_fed、HY research_hypothesis、BT backtest、DS daily_sim、FS 基金报告。
- **步骤**：场景前缀加序号，例如 RB7。
- **子步骤**：步骤后面加小数点和序号，例如 RB7.1、RB7.1.1；只写 RB7 时指它的全部子步骤。

### 2.3 两条层级怎么连起来

任务（R5）列出它按什么顺序跑哪些步骤，例如 `trading_round` 的 rebalance 请求跑 TK1–TK5、RB1–RB15、TK6。追溯矩阵（R6）列出每个实体存进哪个数据集、哪个存放对象，以及哪一步写它。所以从一个实体可以找到写它的步骤，从一个步骤可以找到它所在的任务。

## 3. 检查

检查指生成图之前脚本对 workflow_registry.md 做的核对，任何一项不通过就报错停下：

- **步骤编号**：`docs/3_architecture/System_architecture/render/steps.py`（`make diagrams`、`make data-diagrams`、`make infra-diagrams` 都会运行）检查 workflow_registry.md 的编号格式和顺序，检查每个文档、图和代码文件只用 workflow_registry.md 里有的编号，检查每一步都画在某张任务流程图或 I 图的线上。
- **D4 列**：同一个脚本检查 R4 每一步的「D4」列和实际用到它的 D4 图一致。
- **测试图**：`make test-diagrams` 从 workflow_registry.md 取步骤名字，从 data_registry.md R6 取每一步读写的实体。
