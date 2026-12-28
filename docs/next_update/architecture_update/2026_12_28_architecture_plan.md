# 架构图更新计划：配色、部署图网络连线、合并策略加载、重新编号、container 描述

本文收齐 2026-12-28 架构评审之后要改的架构图和架构文档。评审对照了 C1-context、C2-containers、C2-deployment-ibkr（第 6 部分已改名为 Deployment-ibkr）、C3-live 四张图和 `src/`、`infra/` 的代码。代码的待办仍然记在 [src_update](../src_update/2026_12_28_plan.md)；第 4 部分合并策略加载会改代码，但它的目的是让图和代码一致，所以记在本文。做完一条就标"已完成"；日期变了以后，还没做完的事整体移到新日期的文件。

本文按从上到下的顺序分为 9 部分：

1. 执行顺序
2. 任务和命令的文字配色（已完成）
3. 部署图的网络连线（已完成）
4. 合并策略加载（已完成）
5. 重新编号和 container 描述
6. 评审里的其他改动
7. 需要确认的事
8. 需要你做的事
9. 每次改动都要做的事

## 1. 执行顺序

执行顺序指第 2–6 部分先做哪个。第 5 部分会改所有箭头的文字，放到最后，编号只换一次。

1. **第 2 部分配色**：2026-12-28 已完成。
2. **第 3 部分网络连线**：2026-12-28 已完成。
3. **第 4 部分合并策略加载**：2026-12-28 已完成。
4. **第 6 部分的其他改动**：2026-12-28 做完 10 条、做了一部分 1 条；剩下 3 条和第 5 部分一起做或暂不改，见第 6 部分的表。
5. **第 5 部分重新编号和 container 描述**：方案 2026-12-28 已确认（见 5.3），下一步做。

## 2. 任务和命令的文字配色

任务和命令的文字配色指图上 ECS task 名字和我们的命令名字用什么颜色。2026-12-28 已完成：

- `render/text-colors.py` 的术语表 `job` 拆成 `ecs`（ECS task、ECS service 的名字）和 `cmd`（我们的命令和任务）；`render/text-colors.iuml` 的 `$job` 拆成 `$ecs`、`$cmd`；D4、I1–I6 和 `Infra_architecture/common/links.iuml` 里的 124 处 `$job(...)` 按新分类替换。
- 颜色：ECS task 用深灰底白字（底 `#37474F`，字 `#FFFFFF`），命令用白底黑色粗体。没有用第 7 部分原来推荐的粉底，因为 D 图里粉色已经是 EXE 域的底色（`Data_architecture/README.md` 第 58 行）。想换颜色只改 `text-colors.iuml` 一处。
- `text-colors.py` 每次运行先检查带底色的样式，文字和底色的对比度低于 4.5:1 就报错。
- `Data_architecture/README.md` 第 59 行、`Infra_architecture/README.md` 第 7 节的颜色说明已同步；`make diagrams`、`make data-diagrams`、`make infra-diagrams` 通过。
- 红、紫、绿三类也改成带底色的样式（你 2026-12-28 确认），已完成：红底白字 = AWS service（底 `#C62828`），紫底白字 = AWS 资源类型和概念（底 `#7B1FA2`），绿底白字 = 我们给 AWS 资源起的名字（底 `#2E7D32`）；对比度检查同样覆盖这三类；两份 README 的颜色说明已同步；三个生成命令通过。
- 2026-12-28 你又改了两处，已完成：AWS service 去掉红底，改回默认黑字；我们的命令和任务（`$cmd`）从白底黑色粗体改成红底白字（底 `#C62828`）。图例 `$COLOR_KEY`、C4 图的图例和两份 README 的颜色说明已同步。
- 同时修好一个以前就有的问题：C2 下图（读的箭头）的带底色文字不显示，因为 `render/side-by-side.py` 合并两张图时没有带上下图的 `<defs>`（底色是 SVG filter）；现在下图的 filter 改名为 `below-…` 后并入上图。

## 3. 部署图的网络连线

部署图的网络连线指 C2-deployment-ibkr 上 ECS task 到 ib-gateway 的 TCP 连接。2026-12-28 已完成：

- `workspace.dsl` 的 `model` 末尾加了 `ibkrLiveTask -> gateway`、`ibkrDataTask -> gateway` 两条连线，tag `Network`（灰色虚线，无编号）；标签写明任务、端口 live 4003 / paper 4004 和 `ib-gateway.oxs.local`，协议 `TCP（VPC 内，ib_async）`。端口按 `infra/deploy_config.py` 第 53 行，评审里写的 4001/4002 是错的。
- `render/arrows.py` 加了"ECS task → IB Gateway"这种箭头的说明；部署视图标题、视图注释和 `System_architecture/README.md` 的部署图规则加上"和 task 到 ib-gateway 的网络连接"。
- 部署图上两根线编成 A、B，各在 rebalance、performance、data_update 的编号表里占一行。加线后部署图的布局重排了一次。

## 4. 合并策略加载

合并策略加载指把 `src/oxs/live/loader.py` 和 `src/oxs/simulation/loader.py` 合成一份，放进 live 和 simulation 共用的包。2026-12-28 已完成：

- 代码：`live/loader.py` 用 `git mv` 移到 `src/oxs/strategy_loader/loader.py`；删掉 `simulation/loader.py`（你已确认）；src、infra、tests 里的 import 改成 `oxs.strategy_loader`；`tests/unit_test/live/test_loader.py` 移到 `tests/unit_test/strategy_loader/`；`test_copies.py` 不再检查 loader。券商接口的领域定义没有抽出，留在第 6 部分。
- 图：`workspace.dsl` 新增 container"策略加载"（component `loader.py`，`Owner-Ops`、`Collab-Sim`），C2 上策略包 ⑦ 指向它，它再指向实盘交易（⑦）和仿真交易（backtest、daily_sim）；live、simulation 的 C3 去掉各自的 loader；新增 C3-strategy-loader、C4-strategy-loader。⑬ 的 `weightsPy -> live` 移到 `weightsPy -> runner` 前面，避免和隐含箭头重复。
- 文档：新增 `src/oxs/strategy_loader/README.md`；live、simulation README 的"相同的文件"说明、`System_architecture/README.md` 的 container 表、`test-diagrams.py` 的 `GROUPS`、`.claude/rules/code-style.md` 的导入例子已同步。
- 验收：`make diagrams`、`make test-diagrams` 通过；`uv run pytest` 1107 passed、20 skipped，比合并前少的 13 个是删掉副本里的 12 个 doctest 和 1 个副本检查。

## 5. 重新编号和 container 描述

重新编号和 container 描述指把现在全局统一的 ①–㉚ 改成按场景各自编号，让读者照着一张图的编号读下去，就能看懂一个场景；同时把 C2、C3 里每个 container 框的描述缩短成一句话。

### 5.1 现在的问题

编号原本的目的是让读者按 ①、②、③ 的顺序读，就能看懂整个架构。代码按任务拆开以后（rebalance、performance、data_update、data_update_fed、research_hypothesis、backtest、daily_sim），一个全局顺序已经没法同时代表 7 个任务的执行顺序：

- **顺序断了**：⑭、⑮ 不按执行顺序，写在 rebalance 的 ⑬ 和 ⑯ 中间；㉕ 在 performance 里却排在 rebalance 的 ㉔ 后面；②.1–②.8 是后来插进去的。
- **一个编号属于几个任务**：⑨–⑪ 同时属于 rebalance 和 data_update，⑭、⑮ 同时属于 backtest 和 daily_sim，只好写成 `⑭[backtest]`、`⑩[data_update]`。
- **编号越拆越深**：最深的是 ㉘.1.6；㉕ 没有自己的箭头，借用 ⑧、⑯ 的线。
- **颜色不够用**：每个编号一种颜色，已经有 6 组编号共用一种颜色（⑦⑮、⑩⑲㉕、⑫㉑、⑬㉓、⑳㉖、⑨⑱）。
- **改一次要动很多文件**：编号出现约 2600 次，在 66 个文件里：`docs/architecture` 25 个文件约 2070 次，`src` 28 个文件约 490 次，`tests` 8 个，`strategy` 3 个，`infra` 2 个。

### 5.2 资深架构师怎么画 C2

C2 指 container 图：系统由哪些能单独运行或部署的单元组成，每个单元用什么技术，单元之间怎么依赖。资深架构师一般这样画：

- **C2 是静态结构图，不画先后顺序**：C2 回答"有哪些部分、谁依赖谁"，不回答"先做什么、后做什么"。顺序放进动态视图（dynamic view，C4 model 的补充视图）或时序图，每个场景一张，每张从 1 开始编号。arc42 把这类图叫 runtime view，做法相同。
- **每个 container 写三样**：名字、技术、一句话职责。不在框里列步骤清单。
- **同一对 container 之间只画一根线**：标签是一句动词短语加协议，例如"下单、查账户（TWS API）"。几个步骤走同一对 container，就合成一根线，不按步骤各画一根。
- **一张图控制在 15–20 个元素以内**：再多就按子系统拆成几张 C2，或者把细节放到 C3。
- **图例只解释图上的线型和颜色**：步骤表、数据清单写在图外的文档里。
- **部署单独一张**：哪个 container 跑在哪个 ECS task、怎么连网，放部署视图，不和 C2 混在一张。

照这个做法，现在的 C2 有两个问题：每根线带着编号和几步的说明，框里写着步骤清单；而 rebalance 的先后顺序其实已经有一张 C3-live-rebalance 动态视图在画。

### 5.3 新的编号方案

新方案 2026-12-28 已确认，规则如下：

1. **C1、C2、C3 静态图不带编号**：每根线一句话加协议，同一对元素之间只画一根线。
2. **每个场景一张动态视图，场景内从 1 编号**：用 Structurizr 的 `dynamic` 视图，编号由视图里箭头的顺序决定。container 级的动态视图跨 container 画一个场景；只在一个 container 里发生的细节，用 component 级的动态视图（像现在的 C3-live-rebalance）。
3. **编号带两个字母的场景前缀**：两个字母不会和已有的 R4（registry）、D4、I1、T1、C2 混淆。`docs/architecture` 里的所有图和文档、模块 README、代码注释都用这套编号，规则见 5.4。
4. **一个场景用到另一个场景时，只画一根线，写明展开的地方**：例如 rebalance 的 RB3 写"增量更新数据（展开见 MD1–MD6）"，不把 data_update 的步骤再抄一遍。
5. **颜色按场景分**：一张动态视图只画一个场景，编号本身已经表明顺序，箭头用场景的颜色就行，不用每步一种颜色。

场景和前缀如下。原来的 DU（data update）和 NW（news）两个前缀分不清哪个是行情、哪个是新闻，2026-12-28 改成 MD（market data，行情数据）和 FN（Fed news）：

| 场景 | 前缀 | 现在的编号 | 动态视图 |
| --- | --- | --- | --- |
| 策略生命周期（研究、移植、回测、上线，人工） | LC | ①、②.8、③–⑥ | container 级 |
| 任务开始和结束（每个 ECS task 都有） | TK | ㉘、㉙ | 部署视图 |
| rebalance 实盘调仓 | RB | ⑦–⑬、⑯–㉔ | container 级 + C3-live-rebalance |
| performance 实盘表现评估 | PF | ㉕–㉗ | container 级 |
| data_update 行情数据更新（IBKR 合约信息和日线，写 gold、算共享特征） | MD | ⑨–⑪.5 | container 级 |
| data_update_fed Fed 新闻下载（Federal Reserve Board 新闻稿和讲话，写新闻目录） | FN | ②.1–②.2 | container 级 |
| research_hypothesis 经济假设 | HY | ②.3–②.7 | container 级 |
| backtest 回测 | BT | ⑭[backtest]、⑮[backtest] | container 级 |
| daily_sim 每日仿真 | DS | ⑭[daily_sim]、⑮[daily_sim] | container 级 |

旧编号和新编号的对照如下：

| 新编号 | 旧编号 | 内容 |
| --- | --- | --- |
| LC1 | ① | 行情与基本面数据进 QuantConnect |
| LC2 | ②.8 | 在 QuantConnect 研究、回测 |
| LC3 | ③ | 策略通用函数移植到 `src/oxs/research/` |
| LC4 | ④ | 确定并购买数据 |
| LC5 | ⑤ | 策略移植到 `strategy/` |
| LC6 | — | 本机跑回测、看回测报告（展开见 BT1–BT2） |
| LC7 | ⑥ | 上线 / 下线 |
| （无编号） | ㉚ | gold、bronze 随时取到本机 |
| TK1 | ㉘.1.1–㉘.1.6 | EventBridge 或人启动任务，标签写明是哪个任务 |
| TK2 | ㉘.2 | 连接设置注入 task |
| TK3 | ㉘.3 | 登录信息注入 ib-gateway |
| TK4 | ㉘.4 | ib-gateway 登录并保持连接 |
| TK5 | ㉘.5 | 拿锁，取回上次保存的文件 |
| TK6 | ㉙ | 保存文件、写运行审计、删锁 |
| RB1 | ⑦ | 加载并校验策略 |
| RB2 | ⑧ | 时钟和交易日历，不是调仓日就结束 |
| RB3 | ⑨–⑪.4 | 增量更新行情数据（展开见 MD1–MD6） |
| RB4 | ⑫.1–⑫.2 | 读公有 gold |
| RB5 | ⑬ | 算每日权重 |
| RB6 | —（现在是 Aside） | 回撤降仓；和 RB7 谁先谁后，动手时按 `runner.py` 核对 |
| RB7 | ⑯.1–⑯.3 | 核对上一轮订单、撤单、写账本（RB7.1–RB7.3） |
| RB8 | ⑰ | 撤单后的账户快照 |
| RB9 | ⑱ | Pre-trade 检查数据、权重、账户 |
| RB10 | ⑲ | 算整数手订单 |
| RB11 | ⑳ | 检查订单 |
| RB12 | ㉑ | 判断能否提交 |
| RB13 | ㉒ | 发单前去重 |
| RB14 | ㉓ | 提交订单 |
| RB15 | ㉔ | 写调仓请求记录 |
| PF1–PF3 | ㉕.1–㉕.3 | 核对上一轮订单、撤单、写账本 |
| PF4 | ㉕.4 | 账户净值和收盘价 |
| PF5–PF8 | ㉖.1–㉖.4 | 读运行记录，算成交质量、策略每日盈亏、收益归因 |
| PF9 | ㉗ | 写表现评估报告 |
| MD1 | ⑨ | 看下载记录 |
| MD2 | ⑩ | 下载合约信息和日线 |
| MD3–MD6 | ⑪.1–⑪.4 | 写 bronze、建证券主表、标准化、写公有 gold |
| MD7 | ⑪.5 | 算共享特征（只在 data_update 里） |
| FN1–FN2 | ②.1–②.2 | 下载 Fed 新闻，写 bronze 和新闻目录 |
| HY1–HY5 | ②.3–②.7 | 读新闻、调用 Bedrock、写假设、查看、评审 |
| BT1–BT2 | ⑭、⑮[backtest] | 回测、写回测报告 |
| DS1–DS2 | ⑭、⑮[daily_sim] | 每日仿真、写当天结果 |

### 5.4 文件之间的关联

文件之间的关联指读者在任何一个文件里看到一个编号，都能找到同一步在其他文件里的样子。代码注释里的编号 2026-12-28 已确认一起换。规则如下：

1. **一个编号只有一个含义**：`step-mapping.csv` 是唯一的来源，每个新编号一行，写明场景、内容、动态视图、D4 图、registry R4 行、T2 测试组和实现它的代码文件。
2. **每个用到编号的地方都用新编号**：`workspace.dsl` 的动态视图、D4.1–D4.3、registry R4、T2 追溯矩阵、`System_architecture/README.md`、`Data_architecture/README.md`、`Test_architecture/README.md`、`Infra_architecture/README.md`、模块 README、`src`、`tests`、`strategy`、`infra` 的代码注释。
3. **每张动态视图写明去哪里看细节**：标题写场景名和前缀；编号表的每行写这一步的数据在 D4 哪张图、R4 哪一行，代码在哪个 C3。
4. **D 图、T2、模块 README 写明属于哪个场景**：D4 每张图的标题写它画的场景前缀，并链到对应的动态视图；T2 每个测试组写它验证的编号；模块 README 的 02. Business Workflow 写本模块参与哪些场景、哪几步。
5. **检查脚本保证不漏**：`render/steps.py` 扫描 `docs/architecture` 和 `src`、`tests`、`strategy`、`infra`，检查每个编号都在 `step-mapping.csv` 里、每个编号至少出现在一张动态视图和 R4 里，旧编号（①–㉚）一个都不剩。

### 5.5 container 描述

container 描述指 C2、C3 里每个 container 框里的文字。现在的描述太长：框里列着步骤清单、命令清单和目录清单（例如"数据ETL"有 10 行，"策略数据"有 14 行），框被撑大，读者要先读完一大段才知道它是做什么的。按 5.2 的做法改成：

- **每个 container 写一句话职责**：不超过约 25 个汉字，不写编号、不分行列步骤。
- **细节放到别处**：步骤放进 5.3 的动态视图，命令和目录放进模块 README 和 D 图；框的技术栏（`Python CLI`、`Python library` 等）不变。

新描述如下（2026-12-28 确认按这份改），动手时按代码再核对一次：

| container | 新描述 |
| --- | --- |
| 策略包 | 每个策略一个文件夹：配置、取数和算权重的代码 |
| 数据ETL | 下载行情和 Fed 新闻，写 bronze、gold 和共享特征 |
| 仿真交易 | 用历史数据跑回测和每日仿真，不需要账户 |
| 实盘交易 | 定时调仓、评估实盘表现 |
| 策略加载 | 读取并校验策略配置，导入策略代码 |
| Pre-trade 风控 | 下单前检查数据、权重、账户和订单 |
| 订单生成与提交 | 把权重换成整数手订单，去重后提交 |
| Post-trade 风控 | 收盘后算成交质量、每日盈亏和收益归因 |
| 任务运行与存储 | 任务开始取回、结束保存文件，管理锁和运行审计 |
| 策略研究 | 研究阶段用的函数，实盘不调用 |
| 经济假设 | 用 LLM 读 Fed 新闻，提出经济假设 |
| 策略数据 | 每个策略的运行记录、报告、账本和锁 |
| 共享数据 | 供应商数据、公有 gold、共享特征和研究数据 |

### 5.6 改动步骤

1. **定方案**：2026-12-28 已完成（编号方案、MD 和 FN 前缀、代码注释一起换）。
2. **写对照表**：把 5.3 的表存成 `docs/architecture/System_architecture/step-mapping.csv`，列按 5.4 第 1 条。后面的替换都用脚本读这张表，不手改。
3. **改检查**：`render/steps.py` 的 `STEPS` 改成认场景前缀加数字；原来的 4 条检查保留。加两条：静态视图（C1、C2、C3）的箭头不能带编号；5.4 第 5 条的扫描。
4. **改 `workspace.dsl`**：
   - C1、C2 的箭头去掉编号，同一对元素合成一根线，写成一句话加协议。
   - 加 8 个 container 级 `dynamic` 视图。
   - C3-live-rebalance 改成 RB 编号。
   - 部署视图只留 TK 编号和第 3 部分的网络连线。
   - `styles` 里每步一种颜色的 `Step01`–`Step30` 改成每个场景一种颜色。
   - 每个 container 的描述换成 5.5 的一句话；C3 的 component 描述同样去掉步骤清单。
5. **改图例和编号表**：`compact-labels.py`、`side-by-side.py` 生成的编号表只留在动态视图里；C1、C2 的图例只解释线型和颜色。C2 不再需要拆成上下两张（拆开是为了让读的箭头不绕路，线合并之后就没必要了）。
6. **改 D 图和 T2**：D4.1–D4.3、T2 追溯矩阵、`registry.md` R4 按对照表替换，并按 5.4 第 3、4 条加上场景和链接；R4 加一列"旧编号"，过渡期结束后再删这一列。
7. **改代码注释、测试和模块 README**：`src` 28 个文件、`tests` 8 个、`strategy` 3 个、`infra` 2 个里的编号，以及各模块 README，用脚本按对照表替换。
8. **改阅读顺序**：`docs/architecture/System_architecture/README.md` 写成：C1 → C2 → LC → RB → PF → MD → FN、HY → BT、DS → 部署图（TK）→ 各 container 的 C3。
9. **重新生成**：`make diagrams`、`make data-diagrams`、`make test-diagrams`、`make infra-diagrams` 全部通过。

### 5.7 代价

- 一次改约 2600 处、66 个文件，要分几个 PR：检查脚本和 `workspace.dsl` 一个，D 图和 registry 一个，代码注释和测试一个。
- 读者要重新熟悉新编号；R4 的"旧编号"列在过渡期内帮读者对照。
- C2 上每根线不再写清楚每一步做什么，container 框里也不再列步骤，要看对应场景的动态视图和模块 README。

## 6. 评审里的其他改动

评审里的其他改动指 2026-12-28 评审列出的、第 2–5 部分没有覆盖的问题。优先级：P1 是应该改的大问题，P2 是建议改，P3 是可选。

| 优先级 | 改动 | 要改的地方 |
| --- | --- | --- |
| P1 | **部分完成（2026-12-28）**：C1 瘦身。已完成：IBKR 用户名移到新图 `Infra_architecture/I3-ibkr-usernames.puml`（prod、dev 两组 7 个用户名，谁用、谁建），C1 只留 Account Owner 和 Trader 两个人；③⑤ 的起点从 QuantConnect 改成 Quant Researcher（C1、C2、C3 一起改），QuantConnect 仍留在 C1；Infra README 第 5.3 节、System README 第 7 行指向新图。没做："Oxford Street Data Provider"并进 IBKR TWS，你 2026-12-28 决定保留，只把说明改成"(1) IBKR"；箭头标签不超过 8 个词，和第 5 部分一起做 | `workspace.dsl` 的 C1 部分；`Infra_architecture` 的 I3 |
| P1 | **已完成（2026-12-28）**：`src/oxs/live/brokers/base.py` 移到新的共享库 `src/oxs/broker_interface/`（`git mv`，测试也移到 `tests/unit_test/broker_interface/`）；execution、pre_trade、post_trade、`strategy_loader` 和 D3 订单账本 schema 改为 import `oxs.broker_interface`；`oxs.live.brokers` 仍重新导出这些名字，旧写法还能用。C2 新增 container "券商接口定义"（`Owner-Trader`、`Collab-Ops`），到 5 个库各一条"定义"线（浅灰虚线，无编号，`arrows.py` 图例新增一行）；C3/C4 新增 `broker-interface/` 两张图，模块 README 按模块格式新写。还剩：`etl/provider/ibkr/pipeline.py` 和策略包的 `data.py` 仍 import `oxs.live.brokers.ibkr` 的 `connect`、`settings`，那是连接实现，不属于这次 | 代码；C2 的依赖线 |
| P1 | **已完成（2026-12-28）**：C2 恢复"策略包 → 数据ETL"的箭头（`[rebalance]`，"data.py 调用数据ETL 的 update()，调仓前增量更新"）；只在 C2 上图去掉 `exclude`，部署图保留 | `workspace.dsl` |
| P1 | **已完成（2026-12-28）**：C2 新增"调用"线型（深灰点线，tag `Call`）：实盘交易 → Pre-trade 风控、订单生成与提交、Post-trade 风控 三条，图例写明 Pre-trade 和订单生成之间没有调用；C3-execution 和部署图不显示这三条 | `workspace.dsl`；`arrows.py` 图例 |
| P1 | **未做**：编号表移出图外，和第 5 部分一起做 | `compact-labels.py`、`side-by-side.py` |
| P2 | **已完成（2026-12-28）**：两条 Aside 箭头加 tag `Planned`（灰色虚线），文字加"（计划，还没有代码）"，不删。这两条本来就不在任何视图里显示，tag 只标在模型上 | `workspace.dsl` |
| P2 | **已完成（2026-12-28）**：`DATA_DIR` 移到 `runtime/storage.py`，`etl/paths.py` 改成从 runtime import；`runtime/task.py` 新增 `PROVIDER_CODE_DIR`，不再 import etl，环已断开。路径的值没变；GitNexus 把 `storage_key` 标为 CRITICAL（96 处受影响），测试全部通过 | 代码；runtime README 规则 |
| P2 | **已完成（2026-12-28）**：部署图加 "VPC oxs" 框和 public subnet 框（subnet-public-a / subnet-public-b），oxs-live、ib-gateway、oxs-data-update、oxs-research 四个 task 在框里，Bedrock 在框外；ib-gateway 写明 security group `sg-ib-gateway` 只允许 `sg-oxs-task` 连 4003 / 4004 | `workspace.dsl` 部署部分 |
| P2 | **已完成（2026-12-28）**：`daily_sim_{strategy}` 部署节点加 tag `Planned`（灰色虚线） | `workspace.dsl`；`styles` |
| P2 | **未做**：`idPad1`–`idPad31` 占位元素和"declared last"的写法：第 5 部分重画 C1、C2 时一起去掉，接受布局改变 | `workspace.dsl` 第 104–136 行 |
| P2 | **已完成，已部署（2026-12-28）**：oxs-live 和 oxs-data-update 原来共用 task role `oxs`，可以读写整个 bucket。现在拆成两个：`oxs` 给 oxs-live，读写 `providers/`、`gold/`、`strategy/`、`accounts/`，读 `feature/`；新的 `oxs-data-update` 读写 `providers/`、`gold/`、`feature/`、`research/news/`。`oxs-scheduler` 的 PassRole 加上新 role，测试、AD-10、Infra README 第 5 节、I3 已同步。prod 已部署 `oxs-identity`、`oxs-compute`：`oxs-data-update:17` 用新 role，两个 schedule 都指向 `:17`；`oxs-live:16` 仍用 `oxs`；IAM policy simulator 按前缀核对，允许和拒绝都符合预期；Gateway 没有变动。还剩第二天看日志，见第 8 部分 | `infra/identity_stack.py`、`infra/compute_stack.py`；I3；Infra README AD-10 |
| P3 | **已完成（2026-12-28）**：`C2-deployment-ibkr` 改名为 `Deployment-ibkr`（视图 key、SVG 文件名、Makefile、render 脚本、README、registry、D4、I2、计划里的链接），文字里的"C2 Deployment"改成"Deployment"；`src_update/2026_12_26_plan.md` 是历史记录，没改 | 视图 key、文件名、所有链接 |
| P3 | **已完成（2026-12-28）**：System README 第 22 行改成"超过 $2 发邮件通知，到 $3 由 `oxs-research-budget` 停用 schedule"，和 Infra README AD-65 一致 | `docs/architecture/System_architecture/README.md` |
| P2 | **代码已完成，待部署（2026-12-28，你提出）**：经济假设从 `src/oxs/research/hypothesis/` 移到 `src/oxs/agent_hypothesis/`（`git mv`，测试移到 `tests/unit_test/agent_hypothesis/`），命令改成 `python -m oxs.agent_hypothesis run|list|review`；图的文件夹改成 `System_architecture/agent_hypothesis/`（`C3-agent_hypothesis`、`C4-agent_hypothesis`），C2 上它进了 `/src/oxs` 框。任务名 `research_hypothesis`、ECS task `oxs-research`、S3 前缀 `research/news/`、`research/hypothesis/` 都不变：`runtime/task.py` 的 `_command_kind` 把 `oxs.agent_*` 认成 `research_*`。`llm.py` 找 D3 schema 的路径少一层（`parents[3]`）。System README 的 container 表补上以前漏掉的经济假设一行。`Makefile` 的 `diagrams` 每次先清掉旧的 C4 输出，免得改名后旧图又被拷回旧文件夹。部署见第 8 部分 | 代码；`infra/compute_stack.py` 的 `RESEARCH_COMMAND`；`workspace.dsl`；render 脚本；README |
| P3 | I1 的 Ⓔ Ⓣ 线：IGW 到 Internet 的线贴着 ECS cluster 的右边往下走（以前就是这样）；试过两种排法都更乱，暂时不改，**未做**（2026-12-28 从 `src_update/2026_12_27_plan.md` 第 6.5 节移来） | `docs/architecture/Infra_architecture/I1-network.puml` |

## 7. 需要确认的事

现在没有要确认的事。

已确认（2026-12-28）：
- 编号方案：C1、C2、C3 静态图去掉编号，按场景画动态视图，前缀 LC、TK、RB、PF、MD、FN、HY、BT、DS。
- 代码注释里的编号一起换。
- container 描述按 5.5 的草稿改。
- 命令名 `data_update`、`data_update_fed` 和 ECS task、EventBridge schedule 的名字不改，MD、FN 只用在图上的场景前缀和场景名。
- 红、紫、绿三类文字改成带底色的样式，已完成，见第 2 部分。
- task role 收窄，按推荐的前缀拆成两个 role，已部署，见第 6 部分。
- AWS service 改回默认黑字；命令和任务改成红底白字，已完成，见第 2 部分。
- "Oxford Street Data Provider"保留，不并进 IBKR TWS；它的说明从"(1) IBKR TWS"改成"(1) IBKR"，已完成。

## 8. 需要你做的事

1. **检查收窄后的 task role（2026-12-29）**：task role 已在 2026-12-28 部署。第二天在 CloudWatch Logs 里看 `/oxs/oxs-data-update-*` 和 `oxs-live` 的日志，搜 `AccessDenied`：没有就算完成；有的话把报错的 S3 key 发给我，我补进 `infra/identity_stack.py` 的前缀清单。
2. **部署经济假设的新命令**：`oxs-research` 的 task definition 现在还是旧 image 和旧命令 `python -m oxs.research.hypothesis run`，照常运行；新代码要提交以后才能部署（image 的 tag 是当前提交）。顺序：提交 → 登录 AWS → `make push-image` → `cd infra && npx aws-cdk diff oxs-compute -c env=prod`（应该只看到各 task definition 换 image，`oxs-research` 的命令换成 `oxs.agent_hypothesis`；出现 `GatewayService`、`GatewayTask` 就在 Gateway 时间窗口外再部署）→ `npx aws-cdk deploy oxs-compute -c env=prod`。第二天看 `/ecs/oxs-research` 的日志有 `exit 0`。
3. 打开重新生成的 C1-context、C2-containers、Deployment-ibkr、`broker-interface/C3-broker-interface.svg` 和 `Infra_architecture/I3-ibkr-usernames.svg`，看这些地方清不清楚：新配色（命令红底白字，AWS service 黑字），C2 的调用线和定义线，部署图的 VPC 框和 subnet 框，新的 container "券商接口定义"。

## 9. 每次改动都要做的事

- 改函数或类之前，先跑 GitNexus `impact`；风险是 HIGH 或 CRITICAL 时先告诉你。
- 改 `src/`、`strategy/`、`infra/`、`tests/` 之前，先读对应的架构文档（`.claude/rules/architecture-docs.md` 第 1 节）。
- 改完后按改了什么运行 `make diagrams`、`make data-diagrams`、`make test-diagrams`、`make infra-diagrams`，生成出错时修文档或代码，不绕过检查。
- 不手改生成的文件：`.svg`、`Test_architecture/` 里的 `.puml`、模块 README 里 `component-owners` 标记之间的表。
- 提交前跑 GitNexus `detect_changes`，结果里有 `partial` 或 `truncated` 就重跑。
- 做完一条就在本文标"已完成"，写明做了什么；日期变了以后，还没做完的事整体移到新日期的文件。
