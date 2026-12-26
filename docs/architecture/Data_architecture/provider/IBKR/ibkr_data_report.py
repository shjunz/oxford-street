"""
ibkr_data_report.py - Write ibkr_futures_data.pdf: which IBKR futures data is
free (measured with the scripts next to this file) and what each paid market
data subscription adds.

Run after ibkr_futures_free_data.py and ibkr_subscription_check.py:
    uv run --extra live python ibkr_data_report.py
"""

# %%
# Imports
import csv
import textwrap
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

# %%
# Constants

# Files next to this script
HERE = Path(__file__).parent
FREE_CSV = HERE / "ibkr_futures_free_data.csv"
CHECK_CSV = HERE / "ibkr_subscription_check.csv"
OUT_PDF = HERE / "ibkr_futures_data.pdf"

# Date of the measurement and of the price search
CHECKED_ON = "2026-12-13"

# A4 portrait, inches
PAGE = (8.27, 11.69)

# Exchange code -> name shown in the report
EXCHANGES = {"CME": "CME", "CBOT": "CBOT", "NYMEX": "NYMEX", "COMEX": "COMEX", "CFE": "CFE (Cboe)",
             "NYBOT": "ICE US", "IPE": "ICE Europe", "EUREX": "Eurex", "OSE.JPN": "OSE (日本)", "HKFE": "HKFE (香港)"}

# Report columns that hold a daily-bar result
BAR_COLUMNS = ("front_TRADES", "expired_TRADES", "CONTFUT_TRADES")

# Paid subscriptions, one page each; fees are for non-professional users
PAID = [
    {"name": "US Securities Snapshot and Futures Value Bundle",
     "adds": "CME、CBOT、NYMEX、COMEX 期货的实时 L1 报价\n（最优买卖价、最新成交价）；美股快照报价",
     "fee": "USD 10 / 月；当月佣金满 USD 30 免收",
     "needs": "只给非专业用户；账户要有美国期货交易权限",
     "use": "日内信号、下单前看实时价格。日线回测用不到"},
    {"name": "US Futures Value PLUS Bundle",
     "adds": "CME、CBOT、NYMEX、COMEX 的 L2 盘口深度\n（多档买卖价和挂单量）",
     "fee": "USD 5 / 月",
     "needs": "先订阅 US Securities Snapshot and Futures Value Bundle",
     "use": "订单簿特征、估计冲击成本"},
    {"name": "单个交易所 L1（例：CME Real-Time L1）",
     "adds": "一个交易所的实时 L1 报价；\nCME、CBOT、NYMEX、COMEX 各自单独订阅",
     "fee": "约 USD 1.55 / 月 / 交易所（较早的页面写 USD 1.25）",
     "needs": "非专业用户",
     "use": "只交易一两个交易所时，比打包便宜"},
    {"name": "Eurex Core",
     "adds": "L1：DAX、Euro Stoxx 50、德国国债等的实时报价；\nL2：盘口深度",
     "fee": "L1 对非专业用户免收费（仍要在账户里订阅）；\nL2 EUR 13 / 月",
     "needs": "非专业用户",
     "use": "交易欧洲股指、德国国债时先订 L1，基本不花钱"},
    {"name": "ICE Futures Europe Commodities (IPE)",
     "adds": "布伦特原油、柴油等 ICE 欧洲商品期货的实时报价",
     "fee": "约 USD 139.50–155 / 月（不同版本的页面不一致）",
     "needs": "非专业用户",
     "use": "很贵，只在交易布伦特等品种时考虑"},
    {"name": "其他交易所：CFE、ICE US、OSE、HKFE",
     "adds": "VIX 期货、ICE 美国软商品和美元指数、\n日经 225、恒生指数的实时报价",
     "fee": "这次没查到，订阅前在 IBKR 账户的行情订阅页面确认",
     "needs": "—",
     "use": "历史日线已经免费，只有要实时报价时才需要"},
]

# Sources of the paid information
SOURCES = [
    "IBKR Market Data Pricing: interactivebrokers.com/en/pricing/market-data-pricing.php",
    "IBKR FAQ: Subscription considerations for U.S. market data (non-professional)",
    "IBKR FAQ: What market data package do I need to see pricing on CME / NYMEX futures",
    "IBKR TWS API: Historical Data Limitations",
]

# %%
# Helpers

# Chinese-capable font, embedded as TrueType
def _setup_fonts():
    """
    Use a macOS TrueType font with Chinese glyphs and embed it as TrueType in the PDF.
    """

    matplotlib.rcParams["font.sans-serif"] = ["Arial Unicode MS"]
    matplotlib.rcParams["font.family"] = "sans-serif"
    matplotlib.rcParams["pdf.fonttype"] = 42

# Blank page with a title
def _page(title, subtitle=""):
    """
    A blank A4 page with a title and an optional subtitle.

    Parameters
    ----------
    title : str
        Page title.
    subtitle : str
        Grey line under the title.

    Returns
    -------
    fig : matplotlib.figure.Figure
        The page.
    """

    fig = plt.figure(figsize=PAGE)
    fig.text(0.07, 0.95, title, fontsize=16, fontweight="bold", va="top")
    if subtitle:
        fig.text(0.07, 0.915, subtitle, fontsize=9, color="#666666", va="top")

    return fig

# Table on a page
def _table(fig, rect, header, rows, col_widths, font_size=9.5):
    """
    Draw a table with a shaded header in `rect` of the page.

    Parameters
    ----------
    fig : matplotlib.figure.Figure
        The page.
    rect : list of float
        [left, bottom, width, height] in page fractions.
    header : list of str
        Column names.
    rows : list of list of str
        Table cells.
    col_widths : list of float
        Column widths as fractions of the table width.
    font_size : float
        Cell font size.
    """

    ax = fig.add_axes(rect)
    ax.axis("off")
    table = ax.table(cellText=rows, colLabels=header, colWidths=col_widths, loc="upper left", cellLoc="left")
    table.auto_set_font_size(False)
    table.set_fontsize(font_size)
    table.scale(1, 1.6)
    for (row, _), cell in table.get_celld().items():
        lines = 1 + max(c.count("\n") for c in (header if row == 0 else rows[row - 1]))
        cell.set_height(cell.get_height() * lines)
        cell.set_edgecolor("#cccccc")
        if row == 0:
            cell.set_facecolor("#eeeeee")
            cell.set_text_props(fontweight="bold")

# Lines of text with bold labels
def _lines(fig, top, items, size=11, step=0.045):
    """
    Write "label  text" lines from `top` downwards.

    Parameters
    ----------
    fig : matplotlib.figure.Figure
        The page.
    top : float
        Y of the first line, page fraction.
    items : list of tuple
        (label, text) per line; text may break lines with "\\n".
    size : float
        Font size.
    step : float
        Height of one text line, page fraction.
    """

    y = top
    for label, text in items:
        fig.text(0.07, y, label, fontsize=size, fontweight="bold", va="top")
        fig.text(0.27, y, text, fontsize=size, va="top", linespacing=1.6)
        y -= step * (1.6 + text.count("\n"))

# %%
# Pages

# Page 1: free vs paid at a glance
def page_summary(pdf):
    """
    One page: what is free, what is paid, and the caveats.

    Parameters
    ----------
    pdf : PdfPages
        The report.
    """

    fig = _page("IBKR 期货数据：免费和付费", f"paper 账户实测，{CHECKED_ON}；付费价格是非专业用户的月费，以 IBKR 官网为准")
    rows = [
        ["合约信息（conId、合约乘数、到期日）", "免费", "含已到期合约"],
        ["历史日线 TRADES", "免费", "实测 10 个交易所都能取到"],
        ["历史日线 ADJUSTED_LAST", "免费", "期货也支持"],
        ["已到期合约的日线", "免费", "只能查到期 2 年内的合约"],
        ["连续合约 CONTFUT 日线", "免费", "最早 2018–2024 年，按品种"],
        ["实时报价 L1", "付费", "未订阅时 IBKR 返回 354 / 2186"],
        ["盘口深度 L2", "付费", "要先订阅 L1"],
    ]
    _table(fig, [0.07, 0.55, 0.86, 0.33], ["数据", "免费 / 付费", "说明"], rows, [0.42, 0.14, 0.44], 10)
    _lines(fig, 0.66, [
        ("结论", "做日线回测和日频策略，不需要付费。\n只有日内信号、实时下单价、盘口特征才需要订阅。"),
        ("要注意", "IBKR 文档说历史数据一般需要订阅，实测不需要；\nIBKR 以后可能改，data_update 取不到数据时先查这一点。"),
        ("最划算的付费", "美国四个交易所的实时 L1：打包 USD 10 / 月（佣金满 USD 30 免收），\n或单个交易所约 USD 1.55 / 月；Eurex L1 对非专业用户免收费。"),
    ], size=10.5, step=0.022)
    pdf.savefig(fig)
    plt.close(fig)

# Page 2: measured free data
def page_free(pdf):
    """
    One page: per exchange, which products returned free daily bars, and how
    far back continuous futures go.

    Parameters
    ----------
    pdf : PdfPages
        The report.
    """

    fig = _page("免费数据：实测结果", f"ibkr_futures_free_data.py、ibkr_subscription_check.py，{CHECKED_ON}，账户没有任何行情订阅")

    # Products with free daily bars, per exchange
    rows = list(csv.DictReader(FREE_CSV.open()))
    table = []
    for code, name in EXCHANGES.items():
        products = [r for r in rows if r["exchange"] == code]
        ok = [r["symbol"] for r in products if any("ok " in (r.get(k) or "") for k in BAR_COLUMNS)]
        table.append([name, f"{len(ok)} / {len(products)}", "\n".join(textwrap.wrap(", ".join(ok), 60))])
    _table(fig, [0.07, 0.50, 0.86, 0.39], ["交易所", "能取日线", "品种"], table, [0.18, 0.12, 0.70], 8.5)

    # Continuous-future depth
    checks = list(csv.DictReader(CHECK_CSV.open()))
    depth = [[c["symbol"], EXCHANGES.get(c["exchange"], c["exchange"]),
              f"{c['contfut_first'][:4]}-{c['contfut_first'][4:6]}", c["contfut_bars"]] for c in checks]
    fig.text(0.07, 0.46, "连续合约 CONTFUT 日线最早到哪个月（回测能用的长度）", fontsize=11, fontweight="bold", va="top")
    _table(fig, [0.07, 0.17, 0.60, 0.27], ["品种", "交易所", "最早", "日线数"], depth, [0.2, 0.3, 0.25, 0.25], 9.5)
    fig.text(0.07, 0.12, "没测到的：SR3、SIL 是脚本里的代码写错；SB 近月合约还没成交；COIL 近月合约的到期日格式脚本没处理。\n"
             "SB、COIL 的已到期合约能取到，不影响结论。", fontsize=8.5, color="#666666", va="top", linespacing=1.6)
    pdf.savefig(fig)
    plt.close(fig)

# One page per paid subscription
def page_paid(pdf, option, number):
    """
    One page for one paid subscription.

    Parameters
    ----------
    pdf : PdfPages
        The report.
    option : dict
        One item of PAID.
    number : int
        Position in PAID, from 1.
    """

    fig = _page(f"付费 {number}：{option['name']}", "非专业用户的月费；价格来自 IBKR 官网和 FAQ 的搜索结果，订阅前在账户里确认")
    _lines(fig, 0.86, [
        ("解锁", option["adds"]),
        ("月费", option["fee"]),
        ("前提", option["needs"]),
        ("对研究的用处", option["use"]),
    ], size=11.5, step=0.025)
    fig.text(0.07, 0.1, "来源：\n" + "\n".join(SOURCES), fontsize=7.5, color="#888888", va="top", linespacing=1.6)
    pdf.savefig(fig)
    plt.close(fig)

# %%
# Main

# Write the report
def main():
    """
    Write OUT_PDF: summary, free data, then one page per paid subscription.
    """

    _setup_fonts()
    with PdfPages(OUT_PDF) as pdf:
        page_summary(pdf)
        page_free(pdf)
        for number, option in enumerate(PAID, 1):
            page_paid(pdf, option, number)
    print(f"wrote {OUT_PDF}")

if __name__ == "__main__":
    main()
