"""
report_page.py - Pages, tables and number formats that the fund scorecard and the investor statement share.
"""

# %%
# Imports
from contextlib import contextmanager
from dataclasses import dataclass, field

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402

from oxs.risk.post_trade.report_table import A4  # noqa: E402

# %%
# Constants

DARK, TEAL, AMBER, RED, GRAY, LINE, TINT = "#0B3C49", "#0F766E", "#D98E2B", "#B4483C", "#6B7B8C", "#D5DDE2", "#EAF2F3"
SERIES = [TEAL, AMBER, "#3A6EA5", "#7A5195", "#8C564B", "#637939"]
CASH = "#C9D3D9"

# Chinese fonts of macOS, Windows and Linux; the first one installed is used. Type 3 keeps the shapes of any font: Hiragino
# is an OpenType CFF font, which matplotlib breaks when it embeds it as Type 42
FONTS = ["Hiragino Sans GB", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", "DejaVu Sans"]
INSTALLED = {f.name for f in matplotlib.font_manager.fontManager.ttflist}
SETTINGS = {"font.family": next(f for f in FONTS if f in INSTALLED), "pdf.fonttype": 3, "axes.unicode_minus": False, "text.parse_math": False,
            "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": LINE, "axes.labelcolor": GRAY,
            "xtick.color": GRAY, "ytick.color": GRAY, "xtick.labelsize": 7.5, "ytick.labelsize": 7.5,
            "axes.grid": True, "grid.color": "#EDF1F3", "axes.axisbelow": True}

# Text printed for a figure that is None
SHORT, NONE = "数据不足", "没有数据"

# Left edge and width of the text, as shares of the page
LEFT, WIDTH = 0.07, 0.86


# %%
# Numbers

def pct(value, digits=2, missing=SHORT):
    """
    Share as a percentage; never -0%.

    Examples
    --------
    >>> pct(0.0512), pct(-0.2, 0), pct(-0.0001, 1), pct(None)
    ('5.12%', '-20%', '0.0%', '数据不足')
    """
    return missing if value is None or pd.isna(value) else f"{round(value, digits + 2) + 0:.{digits}%}"


def num(value, digits=2, missing=SHORT):
    """
    Plain number.
    """
    return missing if value is None or pd.isna(value) else f"{value:,.{digits}f}"


def usd(value):
    """
    Amount in USD without cents; never -0.

    Examples
    --------
    >>> usd(1234.5), usd(-0.2)
    ('1,234', '0')
    """
    return f"{round(value) + 0:,}"


# %%
# Pages

# One open report
@dataclass
class Report:
    """
    A PDF being written.

    Attributes
    ----------
    pdf : PdfPages
        Open file.
    fund : str
        Name in the page header.
    asof : date
        Last session.
    simulated : str or None
        Banner on every page if the P&L is not real money.
    pages : int
        Pages written.
    """

    pdf: PdfPages
    fund: str
    asof: object
    simulated: str | None
    pages: int = field(default=0)

    @contextmanager
    def page(self, title, subtitle=""):
        """
        One A4 page with header, banner and page number; yields the figure and saves it.
        """
        fig = plt.figure(figsize=A4)
        self.pages += 1
        fig.text(LEFT, 0.955, title, fontsize=17, fontweight="bold", color=DARK)
        fig.text(LEFT, 0.935, subtitle, fontsize=8.5, color=GRAY)
        fig.text(LEFT + WIDTH, 0.962, self.fund, fontsize=9, color=DARK, ha="right")
        fig.text(LEFT + WIDTH, 0.945, f"截至 {self.asof}　单位：美元", fontsize=8, color=GRAY, ha="right")
        if self.simulated:
            band = fig.add_axes([LEFT, 0.902, WIDTH, 0.022])
            band.set_facecolor("#FBE9E7")
            band.set(xticks=[], yticks=[], xlim=(0, 1), ylim=(0, 1))
            band.grid(False)
            for spine in band.spines.values():
                spine.set_visible(False)
            band.text(0.012, 0.47, self.simulated, fontsize=8, color=RED, va="center", fontweight="bold")
        fig.text(LEFT, 0.03, "过往业绩不代表将来的表现。", fontsize=7, color=GRAY)
        fig.text(LEFT + WIDTH, 0.03, f"第 {self.pages} 页", fontsize=7, color=GRAY, ha="right")
        yield fig
        self.pdf.savefig(fig)
        plt.close(fig)


@contextmanager
def open_report(path, fund, asof, simulated):
    """
    Open a report file with the shared fonts and colours.

    Parameters
    ----------
    path : Path
        PDF to write.
    fund : str
        Name in the page header.
    asof : date
        Last session.
    simulated : str or None
        Banner on every page if the P&L is not real money.

    Yields
    ------
    report : Report
        Write pages with `with report.page(title) as fig`.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with plt.rc_context(SETTINGS), PdfPages(path) as pdf:
        yield Report(pdf, fund, asof, simulated)


# %%
# Parts of a Page

def heading(fig, y, text, x=LEFT):
    """
    Section title at a height.
    """
    fig.text(x, y, text, fontsize=10.5, fontweight="bold", color=DARK)


def chart(fig, y, height, title, percent=True, x=LEFT, width=WIDTH):
    """
    Axis for a chart with its title above.

    Parameters
    ----------
    fig : matplotlib Figure
        Page.
    y, height : float
        Bottom edge and height, as shares of the page.
    title : str
        Title.
    percent : bool
        True to write the values as percentages.
    x, width : float
        Left edge and width, as shares of the page.

    Returns
    -------
    ax : matplotlib Axes
        The axis.
    """
    heading(fig, y + height + 0.011, title, x)
    ax = fig.add_axes([x + 0.045, y, width - 0.045, height])
    ax.margins(x=0)
    if percent:
        ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1, decimals=None))
    return ax


def table(fig, top, rows, header, widths, title=None, row_height=0.0185, x=LEFT, size=8.3, bold=()):
    """
    Table with a coloured header; the first column is left-aligned, the others right-aligned.

    Parameters
    ----------
    fig : matplotlib Figure
        Page.
    top : float
        Upper edge, as a share of the page.
    rows : list of list of str
        Cells.
    header : list of str
        Column names.
    widths : list of float
        Column widths, as shares of the page.
    title : str or None
        Section title above.
    row_height : float
        Height of a row, as a share of the page.
    x : float
        Left edge.
    size : float
        Font size.
    bold : collection of int
        Rows in bold.

    Returns
    -------
    bottom : float
        Lower edge.
    """
    if title:
        heading(fig, top, title, x)
        top -= 0.012
    height, width = row_height * (len(rows) + 1), sum(widths)
    ax = fig.add_axes([x, top - height, width, height])
    ax.set(xlim=(0, width), ylim=(len(rows) + 1, 0))
    ax.axis("off")
    ax.axhspan(0, 1, color=TINT, lw=0)
    for i, cells in enumerate([header, *rows]):
        left = 0.0
        for j, (cell, w) in enumerate(zip(cells, widths, strict=True)):
            at, side = (left + 0.006, "left") if j == 0 else (left + w - 0.006, "right")
            ax.text(at, i + 0.54, cell, ha=side, va="center", fontsize=size,
                    color=DARK if i == 0 else GRAY if cell in (SHORT, NONE) else "#1B2430",
                    fontweight="bold" if i == 0 or i - 1 in bold else "normal")
            left += w
        ax.axhline(i + 1, color=LINE, lw=0.5)
    return top - height


def cards(fig, top, items):
    """
    A row of key figures.

    Parameters
    ----------
    fig : matplotlib Figure
        Page.
    top : float
        Upper edge, as a share of the page.
    items : list of tuple
        (label, value) texts.

    Returns
    -------
    bottom : float
        Lower edge.
    """
    height, gap = 0.052, 0.012
    width = (WIDTH - gap * (len(items) - 1)) / len(items)
    for i, (label, value) in enumerate(items):
        ax = fig.add_axes([LEFT + i * (width + gap), top - height, width, height])
        ax.set_facecolor(TINT)
        ax.set(xticks=[], yticks=[], xlim=(0, 1), ylim=(0, 1))
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.text(0.07, 0.76, label, fontsize=7.5, color=GRAY, va="center")
        ax.text(0.07, 0.34, value, fontsize=13 if len(value) < 11 else 10.5, color=DARK, va="center", fontweight="bold")
    return top - height


def paragraphs(fig, top, items, step=0.0175, width=56):
    """
    Bullet texts, wrapped by the number of characters.

    Parameters
    ----------
    fig : matplotlib Figure
        Page.
    top : float
        Upper edge, as a share of the page.
    items : list of str
        Texts.
    step : float
        Line height, as a share of the page.
    width : float
        Characters per line; a Latin letter counts as half.

    Returns
    -------
    bottom : float
        Lower edge.
    """
    for item in items:
        lines, used = [""], 0.0
        for c in item:
            used += 0.55 if ord(c) < 0x2000 else 1
            if used > width and c not in "，。、；：）":
                lines, used = [*lines, ""], 0.0
            lines[-1] += c
        for i, line in enumerate(lines):
            fig.text(LEFT + 0.004, top, "•" if i == 0 else "", fontsize=8.6, color=TEAL)
            fig.text(LEFT + 0.02, top, line, fontsize=8.6, color="#1B2430")
            top -= step
        top -= step * 0.35
    return top
