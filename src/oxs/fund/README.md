# 基金（oxs.fund）

把各策略的盈亏往上算一层：基金净值多少、每个投资人现在值多少、付了多少费用，并写成两份 PDF。只读策略已有的记录，不连 IBKR，不下单。

本文按从业务到技术的顺序分为 5 部分，技术索引附在文末：01. Business Overview、02. Business Workflow、03. Available Resources、04. Daily Operations、05. Current Status & Roadmap。

## 01. Business Overview

Business Overview 指这个模块替谁做什么、在整个系统的哪一步。

| 项目 | 内容 |
| --- | --- |
| 业务目标 | 随时能拿出任何一天的基金表现，给没投资的人看；也能告诉已投资的人他的钱怎么样了 |
| 适用岗位 | Ops（主）；Account Owner 看报告，Risk & Trader 核对净值和费用 |
| 职责 | 记录入金和赎回、算基金净值、按每笔入金收管理费和业绩报酬、写基金 Scorecard 和投资人对账单 |
| 不做的事 | 不转账、不改策略的资金、不下单、不修改策略的记录；不声称符合 GIPS |
| 什么时候运行 | 手动，在本机运行 |

两份报告给不同的人看：

| | 基金 Scorecard | 投资人对账单 |
| --- | --- | --- |
| 给谁看 | 还没投资的人 | 已投资的人，每人一份 |
| 怎么投资的 | 按投入 100,000 美元说明买了什么、为什么、什么时候会亏、付多少费用 | 他的钱在哪个策略、买了什么、为什么、什么时候会亏 |
| 收益按什么算 | 成立第一天入金、扣掉全部费用后的收益，旁边列扣费前 | 他自己每笔入金扣费后的收益 |
| 不会出现 | 任何投资人的信息 | 其他投资人的信息 |

样例见 [募资报告](../../../docs/6_fund_record/fund/fund_example/raise_report/)、[投资人报告](../../../docs/6_fund_record/fund/fund_example/Investor_report/)的样例，用两个虚拟客户（客户A、客户B）和策略回测生成，不是真钱。

### 谁负责哪个 component

下表列出本模块 C3 图上每个 component 由哪个岗位负责：负责的岗位可以直接改，别人要改先找它。改了计算规则、输出字段或函数接口，还要联系“改了找谁”里的岗位；只改内部写法不用。由 `make diagrams` 生成。

<!-- component-owners:start（make diagrams 从 workspace.dsl 生成，不要手改） -->
| C3 分组 | 状态 | 负责岗位 | 改了找谁 | component |
| --- | --- | --- | --- | --- |
| 入口和流程 | 已实现 | Ops | Account Owner | `__main__.py` |
| 入口和流程 | 已实现 | Ops | Account Owner | `workflow_fs.py` |
| 输入和保存 | 已实现 | Ops | Account Owner | `fund_files.py` |
| 输入和保存 | 已实现 | Ops | Researcher & PM、Risk & Trader | `strategy_results.py` |
| 净值和费用 | 已实现 | Ops | Risk & Trader | `accounting.py` |
| 净值和费用 | 已实现 | Ops | Risk & Trader | `figures.py` |
| 报告 | 已实现 | Ops | Account Owner、Researcher & PM | `scorecard.py` |
| 报告 | 已实现 | Ops | Account Owner | `statement.py` |
| 报告 | 已实现 | Ops | Account Owner | `report_page.py` |
<!-- component-owners:end -->

## 02. Business Workflow

Business Workflow 指一次报告从资金进出到 PDF 经过的 5 步。

**场景和步骤**：本 container 的代码执行 [Workflow_FS](../../../docs/3_architecture/System_architecture/C2_Container/9_Workflows/2_Local/FS_FundReport/Workflow_FS.svg) 的 FS1–FS5；编号和每一步的转移数据见 [workflow_registry.md](../../../docs/2_Core_Entity/Workflow_Entity/workflow_registry.md)。

![C3 基金](../../../docs/3_architecture/System_architecture/C3_Component/fund/C3-fund.svg)

**接口**：代码文件之间、和别的 container 之间调用哪些函数，见 [API-fund](../../../docs/3_architecture/System_architecture/C3_Component/fund/API-fund.svg)；每个函数的输入、输出和出错见 [接口目录](../../../docs/3_architecture/System_architecture/render/api/interface-catalogue.md)。

### 净值和费用怎么算

1. **每份价格**：整个基金一个价格，扣费前，第一天是 1；每天按"各策略盈亏之和 ÷ 基金市值"涨跌。
2. **每笔入金单独记**：入金按当天收盘的价格换成份数，有自己的高水位，所以不会为入金以前的收益付费。
3. **管理费**：前一交易日的市值 × 年费率 × 自然天数 ÷ 365，每天收；周一收 3 天。
4. **业绩报酬**：比例 × max(0, 市值 − 高水位)，每天计提，每年第一个交易日结算上一年的，结算后高水位提高到当时的市值。
5. **赎回**：先赎回最早的一笔入金，赎回部分已计提的业绩报酬当场结算。
6. **生效时间**：入金和赎回在当天收盘后生效，不影响当天的收益率；不是交易日时等下一个交易日。

费用都用减少份数的方式收，所以每份价格对所有人相同。

**数值示例**（业绩报酬 5%，不算管理费）：A 在价格 1.00 时投 100,000，涨到 1.20 时 B 投 120,000，两人都是 100,000 份。

| 每份价格 | A 的业绩报酬 | A 的市值 | B 的业绩报酬 | B 的市值 |
| --- | --- | --- | --- | --- |
| 跌到 1.10 | 500 | 109,500 | 0 | 110,000 |

A 还赚着，付 5%；B 亏了，不付。整个基金共用一条高水位时，B 亏钱也要分担 A 的报酬。

### 展示规则

- 不满一年不年化，Sharpe、波动率、VaR 也不显示，写"数据不足"。
- 还没接入的数据写"没有数据"，不当作 0。
- 盈亏来自 paper 账户或回测时，每一页都标"模拟业绩"；三种来源不会合在一起。

- 盈亏来自回测、策略设了 `split` 时，Scorecard 把选参数用的时段（IS）和之后的时段（OOS）分开列。

## 03. Available Resources

Available Resources 指一个基金的文件，本机在 `docs/6_fund_record/fund/{fund}/`，S3 上在 `fund_record/{fund}/`；字段见 [data-dictionary.csv](../../../docs/2_Core_Entity/Data_Entity/data-dictionary.csv) 的 `FND`。

| 文件 | 内容 | 谁写 |
| --- | --- | --- |
| `fund.yaml` | 名字、盈亏来源 `mode`、费率和有效期、管理人自己的钱收不收费 `manager_pays_fees`、基准、赎回规则、适合谁 `suits`、不适合谁 `unsuitable`、策略说明 `profiles`、品种中文名 `products` | 人工 |
| `investors.csv` | 投资人代号、称呼、是不是基金管理人自己的钱 | 人工 |
| `flows.csv` | 每笔入金、赎回、更正，只追加 | `flow` 命令 |
| `records/fund-daily.csv`、`investor-lots.csv`、`allocation.csv` | 每天的净值、每笔入金的份额、资金配比；每次重算并覆盖 | 不带 `--asof` 的 `scorecard`、`statement` |
| `records/{最后交易日}-scorecard.pdf`、`-statement-{投资人}.pdf` | 两份报告，可以重算 | `scorecard`、`statement` |
| `records/issued/` | 发出去的报告和记录，不覆盖 | 带 `--issue` 的命令 |

**真实基金不进 git**：仓库是公开的，`.gitignore` 只放行示例基金 `docs/6_fund_record/fund/fund_example/`。

报告上的持仓：`live`、`paper` 读 `ibkr-positions.csv` 收盘后的记录；回测不保存持仓，读每日仿真的 `sim-positions.csv`，两者规则和价格相同。最后一天没有持仓记录时写"没有数据"。

`mode` 决定盈亏从哪来：

| mode | 读哪里 | 资金从哪来 |
| --- | --- | --- |
| `live` | mode 是 live 的 deployment 的 `strategy-pnl.csv` | `strategy/deployments.yaml` 的 `capital`，没填就报错 |
| `paper` | mode 是 paper 的 deployment 的 `strategy-pnl.csv` | `capital`，没填用策略 `config.yaml` 的 `paper.capital` |
| `backtest` | 策略的 `backtest-returns.csv` | `fund.yaml` 的 `strategies` |

## 04. Daily Operations

Daily Operations 指常用的操作，都在仓库根目录运行。

```bash
python -m oxs.fund scorecard fund_example                       # 基金 Scorecard，到最近一个有盈亏的交易日
python -m oxs.fund statement fund_example A                     # 客户A 的对账单
python -m oxs.fund scorecard fund_example --asof 2025-12-31     # 过去任何一天
python -m oxs.fund statement fund_example A --issue             # 要发给别人时：另存一份，不再覆盖
make fund-scorecard-example                                # 重新生成示例基金的报告样例
```

记录资金进出：

```bash
python -m oxs.fund flow my_fund --date 2027-01-04 --investor A --type contribution --amount 10000
python -m oxs.fund flow my_fund --date 2027-06-01 --investor A --type redemption --amount all
python -m oxs.fund flow my_fund --void F0002               # 录错了：撤掉 F0002，再录一条对的
```

常见问题：

| 现象 | 原因和处理 |
| --- | --- |
| `redeems … but holds …` | 赎回超过持有的金额；核对金额，或用 `--amount all` |
| `WARNING fund-daily.csv differs from the saved one from … on` | 重算的历史和上次不同：策略的盈亏、费率或资金进出改过；已发出的报告不会变，核对原因后决定要不要重发 |
| 报告最后一页写"还没生效的入金、赎回" | 那天之后还没有交易日的盈亏，等下一个交易日 |
| 报告最后一页写"现金是负数" | 各策略的资金合计超过基金净值；核对策略的资金 |

## 05. Current Status & Roadmap

Current Status 指现在能用到什么程度。没做完的事在 [真实数据的草案](../../../docs/8_Project_Management/Draft/llx/fund_scorecard_real_data.md)和 [llx 的 next_update](../../../docs/8_Project_Management/code_next_update/llx/next_update.md)。

- **已完成**：三个命令、两份报告、示例基金和样例。
- **还没有的数据**：现金利息、无风险利率（Sharpe 按 0 算）、总敞口、保证金、换手率、交易成本明细。
- **不能在运行中改策略的资金**：live 和 paper 的 deployment 从头到尾只有一个资金数，新入金只能先放在现金里（Scorecard PR 15）。
- **两个人同时录入**：`flows.csv` 没有加锁，同一时间只能一个人录入。
- **没有部署到 AWS**：手动在本机运行。

## 技术索引

![C4 基金](../../../docs/3_architecture/System_architecture/C4_Code/C4-fund.svg)

测试在 `tests/3_unit_test/fund/`，运行 `uv run pytest tests/3_unit_test/fund`。
