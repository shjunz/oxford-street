# 基金记录：策略、基金和系统

本文件夹放每个基金的概要、策略和报告，以及系统的运行情况，给想了解基金表现或系统状态的人看。本文分为 4 部分：

1. 每个文件夹放什么
2. 真实报告在哪里
3. 基金报告
4. 样例怎么生成

**这里的报告都是样例，数字不代表真实业绩**：样例只放在 git 仓库里，不上传 S3；真实运行写出的报告在 S3，见第 2 节。

## 1. 每个文件夹放什么

只有两个文件夹：`fund/` 放基金，每个基金一个文件夹；`infra/` 放系统。基金用过的每个策略，在这个基金的文件夹里再建一个文件夹。

| 文件夹 | 内容 | 状态 |
| --- | --- | --- |
| [fund/fund_example/](fund/fund_example/README.md) | 示例基金的概要：谁出资、投资理念、回报、用过的策略 | 虚构，用来看格式；还没有真实基金 |
| [fund/fund_example/S01_futures_momentum/](fund/fund_example/S01_futures_momentum/README.md) | S01 期货动量：理念、持仓明细、回测、每日仿真、实盘三种报告、AWS dashboard | 已上线 paper 账户 |
| [fund/fund_example/S02_qullamaggie_breakout/](fund/fund_example/S02_qullamaggie_breakout/README.md) | S02 突破进场：理念和研究进度 | 研究中，还不能运行 |
| [fund/OXS-Strategy-filters.svg](fund/OXS-Strategy-filters.svg) | 看策略的 dashboard `OXS-Strategy`：看什么，每个下拉框包含哪些表 | 全部基金共用 |
| [infra/](infra/README.md) | 系统仪表盘和部署：现在部署了什么、每天几点运行、去哪里看状态 | 已部署 |

- **策略编号**：每个策略一个编号 `S01`、`S02`……，写在文件夹名最前面；按建立的先后往下排，下线后也不给别的策略用，下一个是 `S03`。
- **期货动量的代码名**：代码、S3 路径和定时里仍叫 `strategy_example`。
- **新增策略**：取下一个编号，在用它的基金里建一个文件夹，按期货动量的 README 写理念、持仓明细和报告位置，再加进基金概要的策略表。

## 2. 真实报告在哪里

真实报告指策略实际运行写出的文件，都在 S3 bucket `oxs-s3-bucket-1213`，要先用 `aws login` 登录。

| 报告 | S3 位置 | 什么时候写 |
| --- | --- | --- |
| 回测 | `strategy/{策略}/records/` | 上线前在本机手动运行，再上传 |
| 每日仿真 | 和实盘同一个文件夹 | 2027-01-02 已部署，第一次运行在 2027-01-04，之前 S3 上没有文件 |
| 实盘 | `strategy/{策略}/deployments/{id}/records/`；期货动量在 `strategy/strategy_example/records/` | 每个交易日收盘后 |
| 基金 | `fund_record/{基金}/` | 手动运行 `python -m oxs.fund` |

每个策略的 README 里有可以直接复制的下载命令。

## 3. 基金报告

基金报告分两种，各一个文件夹：[raise_report/](fund/fund_example/raise_report/) 用来募资，[Investor_report/](fund/fund_example/Investor_report/) 给已投资的人。两个文件夹现在只放样例，不能发给投资人；还没做的部分见 [草案](../8_Project_Management/Draft/llx/fund_report_redesign.md)。客户A、客户B 是虚拟客户，金额和费率都是虚构的，业绩来自期货动量的回测，每页都标"模拟业绩"。

| 文件 | 给谁看 | 内容 |
| --- | --- | --- |
| `raise_report/{最后交易日}-raise-report.pdf` | 还没投资的人 | 钱投在哪里、怎么运作、为什么、业绩、风险、费用怎么算；不出现投资人 |
| `Investor_report/Client_{投资人}/{最后交易日}-statement.pdf` | 已投资的人，每人一个文件夹 | 钱在哪个策略、买了什么、为什么这么操作、市值怎么变的、收益率、每笔入金 |

- **出资、费率和回报**：见[基金概要](fund/fund_example/README.md)。
- **真实基金不进 git**：仓库是公开的，`.gitignore` 只放行 `fund/fund_example/`，其他基金的文件夹只在本机和 S3。
- **命令和算法**：见 [oxs.fund](../../src/oxs/fund/README.md)。

## 4. 样例怎么生成

样例和说明图由下面四个命令生成，在仓库根目录运行。报告或 dashboard 的格式改了，同一个 PR 里重新生成对应的样例。

| 命令 | 生成什么 | 需要什么 |
| --- | --- | --- |
| `make task-report-examples` | `fund/fund_example/S01_futures_momentum/` 的 `backtest_report/`、`daily_sim_report/`、`live_report/` | 本机 gold，约 30 秒 |
| `make fund-scorecard-example` | `fund/fund_example/` 的 `raise_report/`、`Investor_report/`，以及基金概要里的投资人表和回报表 | 本机 gold 里 6 个品种的日线；在上一个命令之后运行 |
| `make dashboard-examples` | `infra/`、`fund/fund_example/S01_futures_momentum/aws_dashboard/` | 登录 AWS；加 `FROM_JSON=1` 只重画 PDF，不用登录 |
| `make dashboard-filters` | `infra/OXS-Infra-filters.svg`、`fund/OXS-Strategy-filters.svg` | 本机的 `cdk synth`，不用登录；`make infra-diagrams` 也会运行它 |
