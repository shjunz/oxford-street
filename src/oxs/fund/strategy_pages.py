"""
strategy_pages.py - The pages about one strategy that both reports share: what it holds, how it trades, and why.
"""

# %%
# Imports
from dataclasses import dataclass

import pandas as pd

from oxs.fund.report_page import GRAY, LEFT, TEAL, cards, chart, heading, paragraphs, pct, table, usd
from oxs.fund.strategy_results import position_changes

# %%
# Constants

# Money of the examples for people who have not invested, USD
EXAMPLE = 100000

# Most changes of positions listed per strategy
CHANGES = 5


# %%
# Strategies

# One strategy the fund's money is in
@dataclass(frozen=True)
class StrategyView:
    """
    What the reports show of one strategy.

    Attributes
    ----------
    id : str
        Name in read_results: deployment id, or strategy folder for a backtest.
    name : str
        Name on the reports.
    profile : dict or None
        Its entry in fund.yaml profiles.
    share : float
        Share of the fund, and so of every investor's money, in it on the last session.
    returns : pd.Series
        Its daily returns, before the fund's fees. Index = pd.DatetimeIndex.
    held : pd.DataFrame or None
        Its entry of read_positions; None without positions of the last session.
    signal : pd.Series or None
        Rise per product symbol that decided the positions, highest first.
    segments : list of tuple
        Backtest only: (segment, first session, last session, return) of IS and OOS; empty without a split.
    """

    id: str
    name: str
    profile: dict | None
    share: float
    returns: pd.Series
    held: pd.DataFrame | None
    signal: pd.Series | None
    segments: list


# Return of a strategy after a day
def _since(returns, start):
    """
    Return of a strategy after a day.

    Parameters
    ----------
    returns : pd.Series
        Daily return per session.
    start : pd.Timestamp
        Day whose own return is left out.

    Returns
    -------
    total : float
        Compounded return, 0.0 without a later session.
    """
    return float((1 + returns[returns.index > start]).prod() - 1)


def benchmark_name(settings):
    """
    Name of the fund's benchmark for a label, without the remark in brackets.
    """
    return "基准" if not settings.benchmark else f"基准：{settings.benchmark['name'].split('（')[0]}"


def operation_page(report, view, money, products, month, first, investor=None):
    """
    Page: what the strategy holds, why these products, the last changes, and how it trades.

    Parameters
    ----------
    report : Report
        Open report.
    view : StrategyView
        The strategy.
    money : float
        USD in the strategy: the investor's, or the part of EXAMPLE for people who have not invested.
    products : dict of str to str
        Symbol -> name.
    month, first : pd.Timestamp
        Last day before this month, and the day the money was paid in.
    investor : str or None
        Name on the statement. None for people who have not invested.
    """
    own = investor is not None
    column = "对应你的钱" if own else f"每 {usd(EXAMPLE)} 美元对应"
    who = "你" if own else f"投入 {usd(EXAMPLE)} 美元"
    label = lambda symbol: products.get(symbol, symbol)  # noqa: E731
    profile = view.profile or {}
    with report.page(f"{'你的' if own else ''}钱怎么运作：{view.name}", "　".join(filter(None, [investor, profile.get("summary")]))) as fig:
        y = cards(fig, 0.885, [("你的钱在这个策略里" if own else f"每 {usd(EXAMPLE)} 美元投进这个策略", usd(money)),
                               ("占你的钱" if own else "占基金", pct(view.share, 1)),
                               ("策略本月收益", pct(_since(view.returns, month))),
                               ("你入金以来策略的收益" if own else "成立以来策略的收益", pct(_since(view.returns, first)))])
        fig.text(LEFT, y - 0.017, "策略的收益还没有扣管理费和业绩报酬。", fontsize=7.5, color=GRAY)
        y -= 0.052
        if view.held is None:
            heading(fig, y, "现在买了什么")
            y = paragraphs(fig, y - 0.028, ["这一天的持仓没有数据。"])
        else:
            now = view.held.iloc[-1]
            changes = position_changes(view.held)
            holding = [s for s in now.index if now[s] != 0]
            cells = lambda s: [pct(now.get(s, 0.0), 1), usd(money * now.get(s, 0.0))] if s in holding else ["不持有", "0"]  # noqa: E731
            total = ["合计", pct(now.sum(), 1), usd(money * now.sum())]
            if view.signal is None:
                rows = [[label(s), *cells(s)] for s in holding] + [total]
                header, widths = ["品种", "占策略资金", column], [0.40, 0.23, 0.23]
            else:
                rows = [[label(s), pct(rise, 1), str(i + 1), *cells(s)] for i, (s, rise) in enumerate(view.signal.items())]
                rows.append([total[0], "", "", *total[1:]])
                header, widths = ["品种", "换仓前的半年涨幅", "排名", "占策略资金", column], [0.28, 0.17, 0.07, 0.13, 0.21]
            y = table(fig, y, rows, header, widths, "现在买了什么，为什么是它们", bold=(len(rows) - 1,))
            notes = []
            if view.signal is not None:
                day = changes[0][0].date() if changes else None
                notes.append(f"涨幅是上次换仓（{day}）前一天算的，不含最近一个月；买的是排名靠前的品种。" if day
                             else "涨幅是开始持有前一天算的，不含最近一个月；买的是排名靠前的品种。")
            notes.append(f"“{column}”是合约的总价值，不是已经付出去的钱：期货只要交一小部分保证金，但赚和亏按总价值算。")
            if holding:
                notes.append(f"例如这些品种都跌 1%，{who}大约亏 {usd(abs(money * now.sum()) * 0.01)} 美元；都涨 1%，大约赚同样多。"
                             if (now[holding] > 0).all() else "负数是做空：品种下跌时赚钱，上涨时亏钱。")
            y = paragraphs(fig, y - 0.022, notes)
            heading(fig, y - 0.02, "最近的换仓")
            if changes:
                y = table(fig, y - 0.032, [[str(s.date()), "、".join(map(label, new)) or "—", "、".join(map(label, old)) or "—"]
                                           for s, new, old in changes[:CHANGES]], ["日期", "买入", "卖出"], [0.16, 0.35, 0.35])
            else:
                y = paragraphs(fig, y - 0.048, ["有记录以来没有换过品种。"])
            fig.text(LEFT, y - 0.017, f"持仓记录从 {view.held.index[0].date()} 开始，更早的换仓不在表里。", fontsize=7.5, color=GRAY)
            y -= 0.03
        if profile:
            heading(fig, y - 0.03, "怎么操作")
            paragraphs(fig, y - 0.058, profile["how"])


def reason_page(report, view, benchmark, name, first, investor=None):
    """
    Page: why the strategy should earn, how it did, when it loses, and its limits. The strategy needs a profile.

    Parameters
    ----------
    report : Report
        Open report.
    view : StrategyView
        The strategy.
    benchmark : pd.Series or None
        Benchmark value. Index = pd.DatetimeIndex.
    name : str
        Its name on the chart.
    first : pd.Timestamp
        Day the money was paid in.
    investor : str or None
        Name on the statement. None for people who have not invested.
    """
    with report.page(f"我们为什么这么操作：{view.name}", investor or "") as fig:
        heading(fig, 0.87, "为什么这么做")
        y = paragraphs(fig, 0.842, view.profile["why"])
        own = view.returns[view.returns.index > first]
        curve = pd.concat([pd.Series([1.0], index=[first]), (1 + own).cumprod()]) - 1
        ax = chart(fig, y - 0.24, 0.20, "你入金以来的效果" if investor else "成立以来的效果")
        ax.plot(curve.index, curve, color=TEAL, lw=1.4, label=f"{view.name}（没有扣管理费和业绩报酬）")
        if benchmark is not None:
            since = benchmark[benchmark.index >= first]
            ax.plot(since.index, since / since.iloc[0] - 1, color=GRAY, lw=1, label=name)
        ax.legend(fontsize=7.5, frameon=False, loc="upper left")
        y -= 0.29
        for title, key in (("什么时候会亏", "loses"), ("怎么控制风险", "risk")):
            heading(fig, y, title)
            y = paragraphs(fig, y - 0.028, view.profile[key]) - 0.02
