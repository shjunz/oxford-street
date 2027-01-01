"""
statement.py - The statement PDF of one investor: where the money is, how and why it is
traded, what it is worth, what it earned and what it cost.
"""

# %%
# Imports
import pandas as pd

from oxs.fund.figures import money_weighted_return, period_return
from oxs.fund.report_page import (GRAY, LEFT, NONE, SERIES, TEAL, cards, chart, heading, open_report, paragraphs, pct,
                                  table, usd)
from oxs.fund.scorecard import BANNERS
from oxs.fund.strategy_pages import benchmark_name, operation_page, reason_page

# %%
# Constants

FLOW_NAMES = {"contribution": "入金", "redemption": "赎回"}


# %%
# Periods

def period_moves(history, start):
    """
    What changed an investor's money after a day; the parts add up to the closing value.

    Parameters
    ----------
    history : pd.DataFrame
        Output of investor_history. Index = pd.DatetimeIndex.
    start : pd.Timestamp or None
        Day whose closing value opens the period; None for the whole history.

    Returns
    -------
    moves : dict of str to float
        opening, contribution, redemption, pnl, management_fee, performance_fee, closing, return.
    """
    before = history.iloc[:0] if start is None else history[history.index <= start]
    part = history.iloc[len(before):]
    moves = part[["contribution", "redemption", "pnl", "management_fee", "performance_fee"]].sum().to_dict()

    return {"opening": float(before["net_value"].iloc[-1]) if len(before) else 0.0, **moves,
            "closing": float(history["net_value"].iloc[-1]), "return": float((1 + part["return"]).prod() - 1)}


# %%
# Report

def write_statement(path, settings, fee, investor, history, lots, flows, daily, benchmark, views):
    """
    Write the statement of one investor. No other investor appears in it.

    Parameters
    ----------
    path : Path
        PDF to write.
    settings : Fund
        The fund.
    fee : Fee
        Fee valid on the last session.
    investor : str
        Name on the statement.
    history : pd.DataFrame
        Output of investor_history. Index = pd.DatetimeIndex.
    lots : pd.DataFrame
        The investor's lots on the last session.
    flows : pd.DataFrame
        The investor's flows that took effect. Index = row number, Columns = flow_id, date, type, paid (USD).
    daily : pd.DataFrame
        The fund, from fund_ledger. Index = pd.DatetimeIndex.
    benchmark : pd.Series or None
        Benchmark value on the sessions of `daily`.
    views : list of StrategyView
        Strategies the investor's money is in; empty after everything was redeemed.

    Returns
    -------
    path : Path
        The PDF.
    """
    last, first = history.index[-1], history.index[0]
    starts = [last.replace(day=1) - pd.Timedelta(days=1), pd.Timestamp(last.year - 1, 12, 31), None]
    month, year, total = periods = [period_moves(history, s) for s in starts]
    paid_in, paid_out = total["contribution"], total["redemption"]
    gain = total["closing"] + paid_out - paid_in
    signed = [(f.date, f.paid if f.type == "contribution" else -f.paid) for f in flows.itertuples()]
    own_rate = money_weighted_return(signed, total["closing"], last.date())
    full_year = (last - first).days >= 365

    # The fund and its benchmark over the investor's own periods
    since = [s if s is not None and s >= first else first for s in starts]

    with open_report(path, settings.name, last.date(), BANNERS[settings.mode]) as report:
        with report.page("投资人对账单", investor) as fig:
            y = cards(fig, 0.885, [("现在的市值", usd(total["closing"])), ("累计入金", usd(paid_in)),
                                   ("累计赎回", usd(paid_out)), ("总盈亏（扣费后）", usd(gain)),
                                   ("总盈亏 ÷ 累计入金", pct(gain / paid_in))])
            if views:
                cash = 1 - sum(v.share for v in views)
                rows = [[" ".join(filter(None, [(v.profile or {}).get("id"), v.name])), usd(v.share * total["closing"]), pct(v.share, 1)]
                        for v in views] + [["现金（没有投出去）", usd(cash * total["closing"]), pct(cash, 1)]]
                y = table(fig, y - 0.035, rows, ["", "你的钱", "占比"], [0.50, 0.18, 0.18], "你的钱在哪里")
                fig.text(LEFT, y - 0.017, "你的钱和基金里其他的钱放在一起运作，盈亏按份额分。每个策略怎么操作、为什么这么操作，见后面几页。",
                         fontsize=7.5, color=GRAY)
                y -= 0.017

            # Row of one amount for every period
            def line(label, key, sign=1):
                return [label, *(usd(sign * p[key]) for p in periods)]
            y = table(fig, y - 0.035, [
                line("期初市值", "opening"), line("+ 入金", "contribution"), line("- 赎回", "redemption", -1),
                line("+ 盈亏（扣费前）", "pnl"), line("- 管理费", "management_fee", -1),
                line("- 业绩报酬（含已计提）", "performance_fee", -1), line("= 期末市值", "closing")],
                ["", "本月", "本年", "入金以来"], [0.32, 0.18, 0.18, 0.18], "市值怎么变的", bold=(6,))
            y = table(fig, y - 0.035, [
                ["你的收益（时间加权，扣费后）", *(pct(p["return"]) for p in periods)],
                ["基金（成立第一天入金，扣费后）", *(pct(period_return(daily["net_index"], s)) for s in since)],
                [benchmark_name(settings), *(pct(period_return(benchmark, s)) if benchmark is not None else NONE for s in since)],
                ["你的收益（资金加权" + ("，年化" if full_year else "") + "）", "", "", pct(own_rate)]],
                ["", "本月", "本年", "入金以来"], [0.32, 0.18, 0.18, 0.18], "收益率")
            fig.text(LEFT, y - 0.017, "时间加权：不受入金、赎回时点影响，用来和基金、基准比较。资金加权：反映你在什么时候投入了多少钱。",
                     fontsize=7.5, color=GRAY)
            height = min(0.20, y - 0.135)
            ax = chart(fig, y - 0.065 - height, height, "市值和净投入", percent=False)
            invested = (history["contribution"] - history["redemption"]).cumsum()
            ax.plot(history.index, history["net_value"], color=TEAL, lw=1.4, label="市值（扣费后）")
            ax.step(history.index, invested, where="post", color=SERIES[1], lw=1, label="累计入金 - 累计赎回")
            ax.yaxis.set_major_formatter(lambda v, _: f"{v:,.0f}")
            ax.legend(fontsize=7.5, frameon=False, loc="upper left")

        for view in views:
            operation_page(report, view, view.share * total["closing"], settings.products, starts[0], first, investor)
            if view.profile:
                reason_page(report, view, benchmark, benchmark_name(settings), first, investor)

        with report.page("入金明细和交易记录", investor) as fig:
            y = table(fig, 0.88, [
                [r.lot, str(r.opened), f"{r.entry_price:.4f}", f"{r.units:,.2f}", usd(r.value), usd(r.high_water_mark),
                 usd(r.accrued_fee), usd(r.net_value)] for r in lots.itertuples()],
                ["入金编号", "生效日", "入金价格", "剩余份数", "市值", "高水位", "已计提报酬", "扣费后市值"],
                [0.11, 0.115, 0.10, 0.12, 0.105, 0.105, 0.10, 0.105], "每笔入金", size=7.6)
            y = table(fig, y - 0.035, [[f.flow_id, str(f.date), FLOW_NAMES[f.type], usd(f.paid)] for f in flows.itertuples()],
                      ["编号", "生效日", "类型", "金额"], [0.20, 0.22, 0.22, 0.22], "你的入金和赎回")
            heading(fig, y - 0.035, "说明")
            charged = lots.empty or settings.manager_pays_fees or total["management_fee"] > 0
            paragraphs(fig, y - 0.063, [
                f"管理费每年 {pct(fee.management)}，按自然天数每天计提，用减少份数的方式收取。" if charged
                else "这是基金管理人自己的钱，按基金的设置不收管理费和业绩报酬。",
                f"业绩报酬 {pct(fee.performance)}，每笔入金单独算：只对这笔钱的市值超过高水位的部分收。高水位从入金金额开始，"
                "每年结算后提高到结算时的市值，所以不会为入金以前的收益付费，也不会为同一段收益付两次费。",
                "“扣费后市值”已经减去还没结算的业绩报酬，是现在全部赎回能拿到的钱。",
                f"赎回：{settings.redemption or NONE}。先赎回最早的一笔入金。",
                "整个基金的风险指标见同一天的基金 Scorecard。",
                *(["本对账单的业绩是模拟的，不是真钱业绩。"] if BANNERS[settings.mode] else [])])

    return path
