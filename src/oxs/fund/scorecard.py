"""
scorecard.py - The fund scorecard PDF for people who have not invested: what the fund does with the money and why,
then performance, risk and fees.
"""

# No investor appears in it: returns after fees are those of 1 USD paid in on the first day (net_index).

# %%
# Imports
import numpy as np
import pandas as pd

from oxs.fund.figures import drawdowns, monthly_returns, performance_figures, period_return, relative_figures
from oxs.fund.report_page import (AMBER, CASH, GRAY, LEFT, RED, SERIES, SHORT, TEAL, cards, chart, heading, num,
                                  open_report, paragraphs, pct, table, usd)
from oxs.fund.strategy_pages import EXAMPLE, benchmark_name, operation_page, reason_page

# %%
# Constants

# Sessions of the rolling volatility, a quarter
ROLLING = 63

# Most complete years listed
YEARS = 5

SEGMENTS = {"IS": "选参数用的时段（IS）", "OOS": "选完参数以后的时段（OOS）"}

BANNERS = {"paper": "模拟业绩：来自 IBKR paper 账户，不是真钱", "backtest": "模拟业绩：来自策略的历史回测，不是真钱",
           "live": None}


# %%
# Parts

# Year x month table of returns
def _monthly_rows(index):
    """
    Year by month table of returns, newest year first.

    Parameters
    ----------
    index : pd.Series
        Index value per session.

    Returns
    -------
    rows : list of list of str
        Year, the 12 months ("" without a return) and the whole year.
    """
    monthly = monthly_returns(index)
    rows = []
    for year in sorted({m.year for m in monthly.index}, reverse=True):
        own = monthly[[m.year == year for m in monthly.index]]
        cells = {m.month: pct(v, 1) for m, v in own.items()}
        rows.append([str(year), *(cells.get(m, "") for m in range(1, 13)), pct((1 + own).prod() - 1, 1)])
    return rows


# Return of every complete 12 months, counted back from the last session
def _year_rows(columns, last):
    """
    Return of every complete 12 months, counted back from the last session.

    Parameters
    ----------
    columns : list of pd.Series
        Index value per session of each column; the first decides how far back the rows go.
    last : pd.Timestamp
        Last session.

    Returns
    -------
    rows : list of list of str
        Period and the return of each column, at most YEARS rows.
    """
    rows = []
    for n in range(YEARS):
        start, end = last - pd.DateOffset(years=n + 1), last - pd.DateOffset(years=n)
        cells = [period_return(index[index.index <= end], start) for index in columns]
        if cells[0] is None:
            break
        rows.append([f"{start.date()} 至 {end.date()}", *map(pct, cells)])
    return rows


# Growth curves on one chart
def _growth(ax, curves):
    """
    Draw growth curves on one chart.

    Parameters
    ----------
    ax : plt.Axes
        Axes to draw on.
    curves : list of tuple
        (label, pd.Series of index values) of each curve, at most 3.

    Returns
    -------
    None
    """
    for (label, index), colour in zip(curves, [TEAL, AMBER, GRAY]):
        ax.plot(index.index, index / index.iloc[0] - 1, color=colour, lw=1.4 if colour == TEAL else 1, label=label)
    ax.legend(fontsize=7.5, frameon=False, loc="upper left")


# Falls from the peak
def _falls(ax, index):
    """
    Draw the falls from the peak.

    Parameters
    ----------
    ax : plt.Axes
        Axes to draw on.
    index : pd.Series
        Index value per session.

    Returns
    -------
    None
    """
    fall = index / index.cummax() - 1
    ax.fill_between(fall.index, fall, 0, color=RED, alpha=0.35, lw=0)


# Figures of one column, in the order of the figure tables
def _return_cells(f):
    """
    Returns of one column, in the order of the figure tables.

    Parameters
    ----------
    f : dict
        Figures of the column.

    Returns
    -------
    cells : list of str
        Cumulative, annual, month-to-date, year-to-date and one-year return.
    """
    return [pct(f[k]) for k in ("cumulative", "annual", "mtd", "ytd", "one_year")]


# %%
# Report

def write_scorecard(path, settings, fee, daily, results, shares, benchmark, notes, views, example):
    """
    Write the scorecard.

    Parameters
    ----------
    path : Path
        PDF to write.
    settings : Fund
        The fund.
    fee : Fee
        Fee valid on the last session.
    daily : pd.DataFrame
        The fund, from fund_ledger. Index = pd.DatetimeIndex.
    results : dict of str to pd.DataFrame
        Output of read_results. Index = pd.DatetimeIndex.
    shares : pd.DataFrame
        Output of allocation. Index = pd.DatetimeIndex.
    benchmark : pd.Series or None
        Benchmark value on the sessions of `daily`; None without prices.
    notes : list of str
        Lines about missing data, for the last page.
    views : list of StrategyView
        Strategies the fund's money is in.
    example : dict of str to float
        Output of example_costs for EXAMPLE.

    Returns
    -------
    path : Path
        The PDF.
    """
    net, gross, last = daily["net_index"], daily["price"], daily.index[-1]
    f_net, f_gross = performance_figures(net), performance_figures(gross)
    f_bench = performance_figures(benchmark) if benchmark is not None else None
    columns = [("扣费后", f_net), ("扣费前", f_gross)] + ([("基准", f_bench)] if f_bench else [])
    short = last - daily.index[0] < pd.Timedelta(days=365)

    with open_report(path, settings.name, last.date(), BANNERS[settings.mode]) as report:
        # What the fund does with the money, for whom, on which terms
        with report.page("基金介绍", settings.description) as fig:
            cash = 1 - sum(v.share for v in views)
            y = table(fig, 0.87, [[" ".join(filter(None, [(v.profile or {}).get("id"), v.name])), usd(v.share * EXAMPLE),
                                   pct(v.share, 1)] for v in views]
                      + [["现金（没有投出去）", usd(cash * EXAMPLE), pct(cash, 1)]],
                      ["", f"每 {usd(EXAMPLE)} 美元", "占比"], [0.50, 0.18, 0.18], "钱投在哪里")
            y = paragraphs(fig, y - 0.022, [f"{v.name}：{v.profile['summary']}。" for v in views if v.profile]
                           + ["所有投资人的钱放在一起运作，盈亏按份额分。每个策略怎么操作、为什么这么操作，见后面几页。"])
            for title, texts in (("适合谁", settings.suits), ("不适合谁", settings.unsuitable)):
                if texts:
                    heading(fig, y - 0.02, title)
                    y = paragraphs(fig, y - 0.048, texts)
            terms = [["成立日", str(daily.index[0].date())], ["基金规模", f"{usd(daily['nav'].iloc[-1])} 美元"],
                     ["管理费", f"每年 {pct(fee.management)}，每天计提"],
                     ["业绩报酬", f"超过历史最高市值的收益的 {pct(fee.performance)}，每年结算"],
                     ["基金管理人自己的钱", "同样收费" if settings.manager_pays_fees else "不收费"]]
            terms += [["赎回", settings.redemption]] if settings.redemption else []
            terms += [["和谁比", settings.benchmark["name"]]] if settings.benchmark else []
            table(fig, y - 0.03, terms, ["基金条款", ""], [0.26, 0.60])

        # How and why, per strategy
        month = last.replace(day=1) - pd.Timedelta(days=1)
        for view in views:
            operation_page(report, view, view.share * EXAMPLE, settings.products, month, daily.index[0])
            if view.profile:
                reason_page(report, view, benchmark, benchmark_name(settings), daily.index[0])

        # Performance
        with report.page("业绩", "没有另外注明时，都是成立第一天投入、扣掉全部费用以后的收益") as fig:
            y = cards(fig, 0.885, [("累计收益（扣费后）", pct(f_net["cumulative"])), ("年化收益（扣费后）", pct(f_net["annual"])),
                                   ("最大回撤", pct(f_net["max_drawdown"])),
                                   (f"{usd(EXAMPLE)} 美元变成", usd(example["closing"]))])
            curves = [("扣费后", net), ("扣费前", gross)] + ([(benchmark_name(settings), benchmark)] if benchmark is not None else [])
            _growth(chart(fig, y - 0.225, 0.185, "累计收益"), curves)
            y = table(fig, y - 0.27, [[label, *_return_cells(f)] for label, f in columns],
                      ["", "成立以来", "年化", "本月", "本年", "近一年"], [0.16] + [0.14] * 5, "收益")
            years = _year_rows([index for _, index in curves], last)
            if years:
                y = table(fig, y - 0.03, years, ["", *(label for label, _ in columns)],
                          [0.41] + [0.45 / len(columns)] * len(columns), "每个完整的 12 个月")
            y = table(fig, y - 0.03, _monthly_rows(net), ["年", *(f"{m} 月" for m in range(1, 13)), "全年"],
                      [0.06] + [0.0605] * 12 + [0.074], "每月收益（扣费后）", size=7.2)
            split = [[f"{v.name}：{SEGMENTS[s]}", f"{a} 至 {b}", pct(r)] for v in views for s, a, b, r in v.segments]
            if split:
                y = table(fig, y - 0.03, split, ["", "日期", "收益"], [0.46, 0.26, 0.14], "回测分两段看（策略自己的收益，扣费前）")
                fig.text(LEFT, y - 0.017, "参数是看着第一段的数据选的，所以第一段偏乐观；第二段更能说明策略以后的表现。中间隔开的一段不计。",
                         fontsize=7.5, color=GRAY)

        # Page 2: risk
        with report.page("风险", "没有另外注明时，都按扣费后的收益计算；名词解释见最后一页") as fig:
            # Row of one figure for every column
            def row(label, key, form=pct):
                return [label, *(form(f[key]) for _, f in columns)]
            widths = [0.18] + [0.23 / len(columns)] * len(columns)
            top = 0.88
            rows = [
                row("年化波动率", "volatility"), row("3 年波动率（月收益）", "volatility_3y"), row("Sharpe", "sharpe", num),
                row("Sortino", "sortino", num), row("Calmar", "calmar", num), row("最大回撤", "max_drawdown"),
                row("当前回撤", "drawdown")]
            # A figure that needs more history is left out until there is some
            rows = [cells for cells in rows if set(cells[1:]) != {SHORT}]
            y = table(fig, top, rows, ["", *(label for label, _ in columns)], widths, "风险指标", size=7.4)
            relative = relative_figures(net, benchmark) if benchmark is not None else {}
            table(fig, top, [
                ["最好的一个月", pct(f_net["best_month"])], ["最差的一个月", pct(f_net["worst_month"])],
                ["盈利月份占比", pct(f_net["positive_months"], 0)],
                ["95% 单日 VaR", pct(f_net["var"])], ["95% Expected Shortfall", pct(f_net["shortfall"])],
                ["和基准的相关性 / beta", f"{num(relative.get('correlation'))} / {num(relative.get('beta'))}"],
                ["上涨 / 下跌捕获率", f"{pct(relative.get('up_capture'), 0)} / {pct(relative.get('down_capture'), 0)}"]],
                ["", "扣费后"], [0.22, 0.19], "分布和基准", x=LEFT + 0.45, size=7.4)
            _falls(chart(fig, y - 0.21, 0.165, "回撤"), net)
            ax = chart(fig, y - 0.43, 0.165, f"滚动波动率（{ROLLING} 个交易日，年化）")
            for (label, index), colour in zip([("扣费后", net), *([("基准", benchmark)] if benchmark is not None else [])],
                                              [TEAL, GRAY]):
                ax.plot(index.index, index.pct_change().rolling(ROLLING).std() * np.sqrt(252), color=colour, lw=1.2,
                        label=label)
            ax.legend(fontsize=7.5, frameon=False, loc="upper left")
            worst = drawdowns(net)
            y = table(fig, y - 0.478, [
                [str(i + 1), pct(d.depth), str(d.peak.date()), str(d.trough.date()),
                 "还没恢复" if pd.isna(d.recovered) else str(d.recovered.date()), str(d.days)]
                for i, d in enumerate(worst.itertuples())],
                ["", "跌幅", "最高点", "最低点", "恢复日", "天数"], [0.06, 0.14, 0.17, 0.17, 0.17, 0.15], "最深的 5 次回撤")
            if len(worst):
                paragraphs(fig, y - 0.024, [
                    f"最坏的情况：在 {worst.peak[0].date()} 的最高点投入 {usd(EXAMPLE)} 美元，到 {worst.trough[0].date()} "
                    f"大约剩 {usd(EXAMPLE * (1 + worst.depth[0]))} 美元。以后的亏损可能更大。"])

        # Portfolio and the figures of each strategy, once there are several
        label = {n: n for n in results} | {v.id: v.name for v in views}
        if len(results) > 1:
            with report.page("组合", "基金的钱分到哪些策略，收益从哪里来") as fig:
                ax = chart(fig, 0.655, 0.21, "资金配比")
                names = list(results)
                colours = [*(SERIES[i % len(SERIES)] for i in range(len(names))), CASH]
                ax.stackplot(shares.index, shares.clip(lower=0).T.to_numpy(), colors=colours, labels=[*label.values(), "现金"], lw=0)
                ax.set_ylim(0, 1)
                ax.legend(fontsize=7.5, frameon=True, facecolor="white", edgecolor="none", loc="lower left")
                opening = daily["nav"].shift(1)
                part = pd.DataFrame({n: t["pnl"].reindex(daily.index).fillna(0) / opening for n, t in results.items()})
                this_year = part.index.year == last.year
                y = table(fig, 0.61, [
                    [label[n], usd(results[n]["equity"].iloc[-1]) if shares[n].iloc[-1] else "0", pct(shares[n].iloc[-1], 1),
                     pct(part.loc[this_year, n].sum()), pct(part[n].sum())] for n in names]
                    + [["现金", usd(shares["cash"].iloc[-1] * daily["nav"].iloc[-1]), pct(shares["cash"].iloc[-1], 1), "", ""]],
                    ["", "资金", "配比", "本年收益贡献", "成立以来收益贡献"], [0.26, 0.15, 0.13, 0.15, 0.17], "配比和收益贡献")
                fig.text(LEFT, y - 0.017, "收益贡献 = 每天的盈亏 ÷ 前一天的基金净值，逐日相加，扣费前；不含现金利息。",
                         fontsize=7.5, color=GRAY)
                y -= 0.055
                corr = pd.DataFrame({n: t["return"] for n, t in results.items()}).corr()
                table(fig, y, [[label[n], *(num(corr.loc[n, m]) for m in names)] for n in names], ["", *label.values()],
                      [0.26] + [0.60 / len(names)] * len(names), "策略日收益的相关性（1 = 总是一起涨跌，0 = 没有关系）")

            # One page per strategy
            for name in names:
                index = pd.concat([pd.Series([1.0], index=[daily.index[0]]), (1 + results[name]["return"]).cumprod()])
                f = performance_figures(index)
                first = results[name].index[0].date()
                with report.page(f"策略：{label[name]}", f"从 {first} 开始；策略自己的收益，扣交易成本，没有扣基金的费用") as fig:
                    y = cards(fig, 0.885, [("累计收益", pct(f["cumulative"])), ("年化收益", pct(f["annual"])),
                                           ("年化波动率", pct(f["volatility"])), ("Sharpe", num(f["sharpe"])),
                                           ("最大回撤", pct(f["max_drawdown"]))])
                    _growth(chart(fig, y - 0.225, 0.185, "累计收益"), [("策略", index)])
                    _falls(chart(fig, y - 0.42, 0.14, "回撤"), index)
                    y = table(fig, y - 0.47, _monthly_rows(index), ["年", *(f"{m} 月" for m in range(1, 13)), "全年"],
                              [0.06] + [0.0605] * 12 + [0.074], "每月收益", size=7.2)
                    table(fig, y - 0.03, [
                        ["本月 / 本年 / 近一年", " / ".join(pct(f[k]) for k in ("mtd", "ytd", "one_year"))],
                        ["Sortino / Calmar", f"{num(f['sortino'])} / {num(f['calmar'])}"],
                        ["占基金的配比", pct(shares[name].iloc[-1], 1)]], ["其他指标", ""], [0.36, 0.50])

        # Fees, on an example
        with report.page("费用怎么算", f"例子：{daily.index[0].date()} 投入 {usd(EXAMPLE)} 美元，一直没有赎回") as fig:
            y = table(fig, 0.87, [
                ["投入", usd(EXAMPLE), "当天收盘后生效"],
                ["+ 交易盈亏", usd(example["pnl"]), "基金每天的涨跌 × 前一天的市值，逐日相加"],
                ["- 管理费", usd(-example["management_fee"]), f"每天的市值 × {pct(fee.management)} × 天数 ÷ 365，逐日相加"],
                ["- 业绩报酬", usd(-example["performance_fee"]), f"市值超过历史最高的部分 × {pct(fee.performance)}，每年结算"],
                [f"= {last.date()} 的市值", usd(example["closing"]), "现在全部赎回能拿到的钱"]],
                ["", "美元", "怎么算"], [0.24, 0.12, 0.50], "从投入到现在", bold=(4,))
            heading(fig, y - 0.035, "怎么理解")
            texts = ["管理费不管赚钱还是亏钱都收。",
                     "业绩报酬只对赚到的新高收：市值超过以前结算过的最高值，才对超过的部分收。所以同一段收益不会收两次。"]
            if example["performance_fee"] > 0.5 and example["closing"] < EXAMPLE:
                texts.append("这个例子最后亏了，却付过业绩报酬：以前年底结算时是赚的，报酬在那时已经收取，后来亏损不会退回。")
            paragraphs(fig, y - 0.063, [*texts, "每笔入金单独算。晚入金的人从自己的入金金额开始算，不会为别人以前赚的钱付费。",
                                        "费率以后可能调整；调整只影响之后的日子，不改以前的数字。"])

        # Last page: how to read it
        with report.page("说明") as fig:
            y = 0.87
            heading(fig, y, "数字怎么算")
            y = paragraphs(fig, y - 0.028, [
                f"数据区间：{daily.index[0].date()} 到 {last.date()}，{len(daily) - 1} 个交易日。",
                "扣费后收益：成立第一天投入的钱，扣掉管理费、业绩报酬和交易成本以后的收益，每天的收益连乘。别的日子投入的人，"
                "收益会不同，以自己的对账单为准。",
                "扣费前收益：只扣交易成本，没有扣管理费和业绩报酬。",
                f"管理费每年 {pct(fee.management)}，按自然天数每天计提；业绩报酬 {pct(fee.performance)}，只对超过高水位的部分收，"
                "每天计提，每年结算一次。",
                "入金和赎回当天收盘后生效，不影响当天的收益率。",
                "年化收益只在满一年以后计算；年化波动率、Sharpe、Sortino、Calmar、VaR 和基准对比也要满一年。",
                "95% 单日 VaR：最差的 5% 交易日里，亏损至少有多少；Expected Shortfall：这些交易日平均亏多少。",
                "上涨 / 下跌捕获率：基准上涨（下跌）的月份里，基金平均收益 ÷ 基准平均收益。",
                "波动率：收益上下起伏的幅度，越大越不稳。最大回撤：从最高点跌到最低点的幅度。",
                "Sharpe、Sortino、Calmar：每承担一份风险换来多少收益，越高越好；三者的风险分别用全部波动、下跌的波动、最大回撤衡量。"])
            heading(fig, y - 0.01, "基准和没有包含的内容")
            y = paragraphs(fig, y - 0.038, [
                f"基准：{settings.benchmark['name']}。期货收益大致等于标普 500 总回报减去无风险利率，所以比总回报低。"
                if benchmark is not None else "这份报告没有和基准比较。",
                "基金收益不含现金利息；计算 Sharpe 和 Sortino 时，无风险利率按 0 算。",
                *notes])
            heading(fig, y - 0.01, "风险提示")
            paragraphs(fig, y - 0.038, [
                *(["本报告的业绩是模拟的，不是真钱业绩。模拟业绩是用事后知道的历史数据算出来的，真实交易的成交价、"
                   "流动性和成本可能更差。"] if BANNERS[settings.mode] else []),
                *(["历史不满一年，不能说明策略的长期表现。"] if short else []),
                "期货有杠杆，亏损可能超过保证金。过往业绩不代表将来的表现。",
                "本报告只供内部展示，不是投资建议，也不是募集资金的要约；没有声称符合 GIPS。"])

    return path
