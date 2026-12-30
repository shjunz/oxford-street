"""
scorecard.py - The fund scorecard PDF for people who have not invested: performance, risk, portfolio, strategies, notes.
"""

# No investor appears in it: returns after fees are those of 1 USD paid in on the first day (net_index).

# %%
# Imports
import numpy as np
import pandas as pd

from oxs.fund.figures import drawdowns, monthly_returns, performance_figures, relative_figures
from oxs.fund.report_page import (AMBER, CASH, DARK, GRAY, LEFT, NONE, RED, SERIES, TEAL, WIDTH, cards, chart, heading, num,
                                  open_report, paragraphs, pct, table, usd)

# %%
# Constants

# Sessions of the rolling volatility, a quarter
ROLLING = 63

BANNERS = {"paper": "模拟业绩：来自 IBKR paper 账户，不是真钱", "backtest": "模拟业绩：来自策略的历史回测，不是真钱",
           "live": None}


# %%
# Parts

# Year x month table of returns
def _monthly_rows(index):
    monthly = monthly_returns(index)
    rows = []
    for year in sorted({m.year for m in monthly.index}, reverse=True):
        own = monthly[[m.year == year for m in monthly.index]]
        cells = {m.month: pct(v, 1) for m, v in own.items()}
        rows.append([str(year), *(cells.get(m, "") for m in range(1, 13)), pct((1 + own).prod() - 1, 1)])
    return rows


# Growth curves on one chart
def _growth(ax, curves):
    for (label, index), colour in zip(curves, [TEAL, AMBER, GRAY]):
        ax.plot(index.index, index / index.iloc[0] - 1, color=colour, lw=1.4 if colour == TEAL else 1, label=label)
    ax.legend(fontsize=7.5, frameon=False, loc="upper left")


# Falls from the peak
def _falls(ax, index):
    fall = index / index.cummax() - 1
    ax.fill_between(fall.index, fall, 0, color=RED, alpha=0.35, lw=0)


# Figures of one column, in the order of the figure tables
def _return_cells(f):
    return [pct(f[k]) for k in ("cumulative", "annual", "mtd", "ytd", "one_year")]


# %%
# Report

def write_scorecard(path, settings, fee, daily, results, shares, benchmark, notes):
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
        # Page 1: what the fund is and how it did
        with report.page("基金 Scorecard", settings.description) as fig:
            y = cards(fig, 0.885, [("累计收益（扣费后）", pct(f_net["cumulative"])), ("年化收益（扣费后）", pct(f_net["annual"])),
                                   ("最大回撤", pct(f_net["max_drawdown"])), ("Sharpe", num(f_net["sharpe"])),
                                   ("基金规模", usd(daily["nav"].iloc[-1]))])
            curves = [("扣费后", net), ("扣费前", gross)] + ([("基准", benchmark)] if benchmark is not None else [])
            _growth(chart(fig, y - 0.245, 0.205, "累计收益"), curves)
            y = table(fig, y - 0.29, [[label, *_return_cells(f)] for label, f in columns],
                      ["", "成立以来", "年化", "本月", "本年", "近一年"], [0.16] + [0.14] * 5, "收益")
            y = table(fig, y - 0.03, _monthly_rows(net), ["年", *(f"{m} 月" for m in range(1, 13)), "全年"],
                      [0.06] + [0.0605] * 12 + [0.074], "每月收益（扣费后）", size=7.2)
            table(fig, y - 0.03, [
                ["成立日", str(daily.index[0].date())],
                ["每份净值（成立日 = 1）", f"{net.iloc[-1]:.4f}"],
                ["管理费", f"每年 {pct(fee.management)}，每天计提"],
                ["业绩报酬", f"超过高水位的收益的 {pct(fee.performance)}，每年结算"],
                ["基金管理人自己的钱", "同样收费" if settings.manager_pays_fees else "不收费"],
                ["赎回", settings.redemption or NONE],
                ["基准", settings.benchmark["name"] if settings.benchmark else NONE]],
                ["基金条款", ""], [0.26, 0.60])

        # Page 2: risk
        with report.page("风险", "没有另外注明时，都按扣费后的收益计算；无风险利率还没有数据，Sharpe 和 Sortino 按 0 计算") as fig:
            def row(label, key, form=pct):
                return [label, *(form(f[key]) for _, f in columns)]
            widths = [0.18] + [0.23 / len(columns)] * len(columns)
            top = 0.88
            y = table(fig, top, [
                row("年化波动率", "volatility"), row("3 年波动率（月收益）", "volatility_3y"), row("Sharpe", "sharpe", num),
                row("Sortino", "sortino", num), row("Calmar", "calmar", num), row("最大回撤", "max_drawdown"),
                row("当前回撤", "drawdown")],
                ["", *(label for label, _ in columns)], widths, "风险指标", size=7.4)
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
            table(fig, y - 0.478, [
                [str(i + 1), pct(d.depth), str(d.peak.date()), str(d.trough.date()),
                 "还没恢复" if pd.isna(d.recovered) else str(d.recovered.date()), str(d.days)]
                for i, d in enumerate(worst.itertuples())],
                ["", "跌幅", "最高点", "最低点", "恢复日", "天数"], [0.06, 0.14, 0.17, 0.17, 0.17, 0.15], "最深的 5 次回撤")

        # Page 3: portfolio
        with report.page("组合", "基金的钱分到哪些策略，收益从哪里来") as fig:
            ax = chart(fig, 0.655, 0.21, "资金配比")
            names = list(results)
            colours = [*(SERIES[i % len(SERIES)] for i in range(len(names))), CASH]
            ax.stackplot(shares.index, shares.clip(lower=0).T.to_numpy(), colors=colours, labels=[*names, "现金"], lw=0)
            ax.set_ylim(0, 1)
            ax.legend(fontsize=7.5, frameon=True, facecolor="white", edgecolor="none", loc="lower left")
            opening = daily["nav"].shift(1)
            part = pd.DataFrame({n: t["pnl"].reindex(daily.index).fillna(0) / opening for n, t in results.items()})
            this_year = part.index.year == last.year
            y = table(fig, 0.61, [
                [n, usd(results[n]["equity"].iloc[-1]) if shares[n].iloc[-1] else "0", pct(shares[n].iloc[-1], 1),
                 pct(part.loc[this_year, n].sum()), pct(part[n].sum())] for n in names]
                + [["现金", usd(shares["cash"].iloc[-1] * daily["nav"].iloc[-1]), pct(shares["cash"].iloc[-1], 1),
                    NONE, NONE]],
                ["", "资金", "配比", "本年收益贡献", "成立以来收益贡献"], [0.26, 0.15, 0.13, 0.15, 0.17], "配比和收益贡献")
            fig.text(LEFT, y - 0.017, "收益贡献 = 每天的盈亏 ÷ 前一天的基金净值，逐日相加，扣费前。现金利息还没有数据。",
                     fontsize=7.5, color=GRAY)
            y -= 0.055
            if len(names) > 1:
                corr = pd.DataFrame({n: t["return"] for n, t in results.items()}).corr()
                table(fig, y, [[n, *(num(corr.loc[n, m]) for m in names)] for n in names], ["", *names],
                      [0.26] + [0.60 / len(names)] * len(names), "策略日收益的相关性")
            else:
                heading(fig, y, "策略日收益的相关性")
                fig.text(LEFT, y - 0.022, "现在只有一个策略。", fontsize=8.6, color=GRAY)

        # One page per strategy
        for name in names:
            index = pd.concat([pd.Series([1.0], index=[daily.index[0]]), (1 + results[name]["return"]).cumprod()])
            f = performance_figures(index)
            first = results[name].index[0].date()
            with report.page(f"策略：{name}", f"从 {first} 开始；策略自己的收益，扣交易成本，没有扣基金的费用") as fig:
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
                    ["占基金的配比", pct(shares[name].iloc[-1], 1)],
                    ["总敞口、保证金、换手率、交易成本", NONE]], ["其他指标", ""], [0.36, 0.50])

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
                "上涨 / 下跌捕获率：基准上涨（下跌）的月份里，基金平均收益 ÷ 基准平均收益。"])
            heading(fig, y - 0.01, "基准和还没有的数据")
            y = paragraphs(fig, y - 0.038, [
                f"基准：{settings.benchmark['name']}。期货收益大致等于标普 500 总回报减去无风险利率，所以比总回报低。"
                if benchmark is not None else "基准：没有数据。",
                "现金利息、无风险利率、总敞口、保证金、换手率和交易成本明细还没有接入，报告里写“没有数据”，没有当作 0 展示；"
                "因此基金收益不含现金利息。",
                *notes])
            heading(fig, y - 0.01, "风险提示")
            paragraphs(fig, y - 0.038, [
                *(["本报告的业绩是模拟的，不是真钱业绩。模拟业绩是用事后知道的历史数据算出来的，真实交易的成交价、"
                   "流动性和成本可能更差。"] if BANNERS[settings.mode] else []),
                *(["历史不满一年，不能说明策略的长期表现。"] if short else []),
                "期货有杠杆，亏损可能超过保证金。过往业绩不代表将来的表现。",
                "本报告只供内部展示，不是投资建议，也不是募集资金的要约；没有声称符合 GIPS。"])

    return path
