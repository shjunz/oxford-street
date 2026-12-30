# Core Entity 核心登记

本文件夹放全系统共用的归类表：每个域、实体、字段、数据集、步骤、任务、岗位、网络连接叫什么、编号是什么、属于哪一类。C 图、D 图、I 图、T 图和代码注释里的名字和编号都以这里为准；改名或改编号时先改这里，再改图。

本文件按归类表和层级分为 3 部分：

1. 归类表
2. 层级
3. 检查

## 1. 归类表

归类表指给系统里的东西定名字、编号和类别的表，每张表回答一个"它属于哪一类"的问题。

| 文件 | 内容 | 谁读它 |
|---|---|---|
| [registry.md](registry.md) | R1 域、R2 实体、R3 数据集、R4 步骤、R5 任务和基础设施、R6 追溯矩阵、R7 术语统一、R8 未定义的信息 | D1–D4 图、T 图、`steps.py`、`test-diagrams.py` |
| [step-mapping.csv](step-mapping.csv) | 每个步骤一行：编号、转移数据、作用、旧编号、代码位置、用到它的 D4 图 | C2 任务流程图、C4 代码图、D 图、I 图、T 图、`steps.py` |
| [data-dictionary.csv](data-dictionary.csv) | 每个实体的每个字段一行：域、实体编号、实体、序号、字段、键、外键指向、类型、必填、说明、示例 | D2 图、代码注释、各模块 README |
| [roles.csv](roles.csv) | 每个业务验收岗位一行：岗位、C3 简称、tag 代码 | `owners.py`（C3 框上的「验收」和模块 README 的验收表）、workspace.dsl 的 `Owner-`、`Collab-` tag |
| [links.iuml](links.iuml) | 每种网络连接一行：圈字母标号、连接、从 → 到、出口、协议和端口 | Infra_architecture 的 I 图（`!include`） |

registry.md R4 的「转移数据」列和 step-mapping.csv 的同名列逐字相同，生成图之前由脚本核对。

这 5 个文件的内容整理成了一份 10 页的说明 [core-entity.pdf](../6_presentation/core-entity.pdf)，由 `make presentation` 从这些文件生成。

## 2. 层级

层级指归类表里从大类到小类的上下级关系。数据和步骤各有一条层级，两条由 R5 任务和 R6 追溯矩阵连起来。

### 2.1 数据的层级

数据从大到小分 4 级，每一级在 registry.md 里有一张表：

- **域（R1）**：一组属于同一业务范围、以同一个来源为准的实体，共 6 个：参考数据 `REF`、市场数据 `MKT`、策略与调仓 `STR`、执行与账户 `EXE`、研究 `RES`、数据目录与运行元数据 `CAT`。
- **实体（R2）**：业务上的一类记录，编号写成 `域-序号`，例如 `STR-3` = Run。每个实体的字段写在 data-dictionary.csv 里，一个字段一行，按实体编号排列。
- **数据集（R3）**：实体落到数据平台上的一张表，ID 写成 `层.名字`，层是来源、bronze、silver、gold、feature、研究、策略输入、运行输出之一。
- **存放对象（R6）**：数据集在 S3 上的 key，见 D3.1。

### 2.2 步骤的层级

步骤从大到小分 3 级，全部写在 step-mapping.csv 里：

- **场景**：编号的两个字母前缀，一个场景对应一个任务或一段人工流程，共 9 个：LC 策略生命周期、TK 任务开始和结束、RB rebalance、PF performance、MD data_update、FN data_update_fed、HY research_hypothesis、BT backtest、DS daily_sim。
- **步骤**：场景前缀加序号，例如 RB7。
- **子步骤**：步骤后面加小数点和序号，例如 RB7.1、RB7.1.1；只写 RB7 时指它的全部子步骤。

### 2.3 两条层级怎么连起来

任务（R5）列出它按什么顺序跑哪些步骤，例如 `trading_round` 的 rebalance 请求跑 TK1–TK5、RB1–RB15、TK6。追溯矩阵（R6）列出每个实体存进哪个数据集、哪个存放对象，以及哪一步写它。所以从一个实体可以找到写它的步骤，从一个步骤可以找到它所在的任务。

## 3. 检查

检查指生成图之前脚本对这两个文件做的核对，任何一项不通过就报错停下：

- **步骤编号**：`docs/3_architecture/System_architecture/render/steps.py`（`make diagrams`、`make data-diagrams`、`make infra-diagrams` 都会运行）检查 step-mapping.csv 的编号格式和顺序，检查每个文档、图和代码文件只用 step-mapping.csv 里有的编号，检查每一步都画在某张任务流程图或 I 图的线上。
- **R4 和 CSV 一致**：同一个脚本检查 registry.md R4 每一步只有一行，「转移数据」和 step-mapping.csv 逐字相同。
- **测试图**：`make test-diagrams` 从 step-mapping.csv 取步骤名字，从 R6 取每一步读写的实体。
