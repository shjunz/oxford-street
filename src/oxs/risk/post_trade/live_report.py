'''
live_report.py - The live report PDF, written after the close by the
`performance` command: records/{last_session}-live-trading.pdf.

Page 1  live returns: metrics, growth of 1, live drawdown.
Page 2  positions and costs: what the strategy holds now, commissions, recent daily P&L
        (only if the positions are given).
Page 3  fill summary, most recent orders with their commissions.
Page 4  live minus the daily simulation, by cause (only if sessions were simulated).

A paper account with a saved backtest is also compared with it and with the
equal-weight universe on the sessions both have (page 1), and page 3 shows
the cumulative live minus backtest. Otherwise the report is live only.

Positions          = the strategy's own contracts from its fills (strategy_pnl.py),
                     not the whole IBKR account, valued at the last close.

Live daily return  = the strategy's P&L in USD from its own fills and positions,
                     after commissions (strategy_pnl.py) / config.yaml paper.capital.
                     The account equity is not used.
Execution          = each order's fill price against the session's
                     unadjusted SIP close; a MOC fill should be the close.
'''

# %%
# Imports

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402

from oxs.risk.post_trade.attribution import PARTS  # noqa: E402
from oxs.risk.post_trade.performance_metrics import BARS_PER_YEAR, metrics  # noqa: E402
from oxs.risk.post_trade.report_table import A4, pdf_table  # noqa: E402
from oxs.risk.post_trade.fills import risk_fill_summary, risk_fills  # noqa: E402,F401

# %%
# Constants

# Most recent orders listed in the live report's execution table
MAX_ORDER_ROWS = 28

# Most recent sessions listed in the attribution table
MAX_ATTRIBUTION_ROWS = 22

# Positions listed on the positions page; the rest are summed in one row
MAX_POSITION_ROWS = 14

# Most recent sessions listed in the daily P&L table of the positions page
MAX_PNL_ROWS = 12

# %%
# Live report

# Sessions with both live and backtest returns
def _compared(cmp):
    """
    The sessions on which live and backtest can be compared.

    Parameters
    ----------
    cmp : pd.DataFrame
        Daily returns, Columns = live, backtest, benchmark.

    Returns
    -------
    both : pd.DataFrame
        Rows without NaN; empty if there are fewer than 2.

    Examples
    --------
    >>> cmp = pd.DataFrame({"live": [0.01, 0.02, 0.01], "backtest": [0.01, 0.01, np.nan],
    ...                     "benchmark": [0.0, 0.01, np.nan]})
    >>> len(_compared(cmp)), len(_compared(cmp.iloc[1:]))
    (2, 0)
    """

    both = cmp.dropna()
    both = both if len(both) >= 2 else both.iloc[0:0]

    return both

# Live page 1: live returns, against the backtest if there is one
def _live_returns_page(pdf, strategy, info, cmp):
    """
    Page 1: run information, metrics table, growth curves and live drawdown.

    Parameters
    ----------
    pdf : PdfPages
        Open PDF.
    strategy : Strategy
        The loaded strategy.
    info : list of str
        Header lines.
    cmp : pd.DataFrame
        Daily returns, Columns = live, backtest, benchmark; the last two are
        NaN on sessions without a saved backtest.

    Returns
    -------
    None

    Examples
    --------
    >>> import tempfile
    >>> from pathlib import Path
    >>> from oxs.strategy_loader.loader import load_strategy
    >>> strategy = load_strategy("strategy_example")
    >>> rng = np.random.default_rng(0)
    >>> cmp = pd.DataFrame(rng.normal(0.0005, 0.01, (20, 3)),
    ...                    index=pd.bdate_range("2024-12-02", periods=20),
    ...                    columns=["live", "backtest", "benchmark"])
    >>> with PdfPages(Path(tempfile.mkdtemp()) / "live.pdf") as pdf:
    ...     _live_returns_page(pdf, strategy, ["Live since 2024-12-02"], cmp)
    ...     pdf.get_pagecount()
    1
    """

    fig = plt.figure(figsize=A4)
    fig.text(0.06, 0.95, f"{strategy.name} - live performance", fontsize=16, fontweight="bold")
    step = min(0.022, 0.077 / max(len(info) - 1, 1))   # keep every line above the metrics table
    size = min(9.0, step * 600)                         # many lines (warnings): smaller text, so lines do not overlap
    for i, line in enumerate(info):
        fig.text(0.06, 0.915 - i * step, line, fontsize=size)

    # Metrics of live; with a backtest, also both on the sessions they share
    both = _compared(cmp)
    series = [("Live", cmp["live"])]
    title = f"Performance, {len(cmp)} sessions"
    if len(both):
        if len(both) < len(cmp):
            series.append((f"Live, {len(both)} compared", both["live"]))
        series += [("Backtest", both["backtest"]), ("Equal-weight", both["benchmark"])]
        gap = both["live"] - both["backtest"]
        title += (f"    tracking error {gap.std() * np.sqrt(BARS_PER_YEAR):.2%}"
                  f"    correlation {both['live'].corr(both['backtest']):.2f}")
    rows = []
    for label, r in series:
        m = metrics(r)
        cum = (1 + r).prod() - 1
        rows.append([label, f"{cum:.2%}", *(f"{v:.2f}" if k == "Sharpe" else f"{v:.2%}" for k, v in m.items())])
    pdf_table(fig.add_axes([0.06, 0.70, 0.88, 0.11]), rows,
              ["", "Cumulative", "Annual return", "Annual vol", "Sharpe", "Max drawdown"], title)

    # Growth of 1
    ax1 = fig.add_axes([0.10, 0.36, 0.84, 0.30])
    growth = (1 + (cmp if len(both) else cmp[["live"]])).cumprod()
    growth.rename(columns={"live": "Live", "backtest": "Backtest",
                           "benchmark": "Equal-weight universe"}).plot(ax=ax1, lw=1.2)
    ax1.set_ylabel("Growth of 1")
    ax1.legend(fontsize=8)
    ax1.grid(alpha=0.3)

    # Live drawdown
    ax2 = fig.add_axes([0.10, 0.08, 0.84, 0.20])
    dd = growth["live"] / growth["live"].cummax() - 1
    ax2.fill_between(dd.index, dd.values, 0, color="tab:red", alpha=0.4)
    ax2.set_ylabel("Live drawdown")
    ax2.grid(alpha=0.3)

    pdf.savefig(fig)
    plt.close(fig)

# Live page 2: positions and costs
def _positions_page(pdf, positions, pnl, equity):
    """
    Page 2: what the strategy holds now and what it cost, so a reader does
    not need the IBKR account: exposure and commission summary, one row per
    open position, and the most recent sessions' P&L with commissions.

    Parameters
    ----------
    pdf : PdfPages
        Open PDF.
    positions : pd.DataFrame
        Output of risk_strategy_positions.
    pnl : pd.DataFrame
        Daily P&L in USD. Index = session, Columns = position_pnl,
        trade_pnl, commission, pnl, return.
    equity : float
        Strategy equity in USD: capital plus all P&L so far.

    Returns
    -------
    None

    Examples
    --------
    >>> import tempfile
    >>> from pathlib import Path
    >>> positions = pd.DataFrame([{"symbol": "MESH7", "key": "2", "qty": 2.0, "avg_price": 7000.0,
    ...                            "close": 7030.0, "close_session": pd.Timestamp("2026-12-15"),
    ...                            "multiplier": 5.0, "notional": 70300.0, "weight": 0.703,
    ...                            "open_pnl": 300.0, "commission": 2.48}])
    >>> pnl = pd.DataFrame({"position_pnl": [0.0, 100.0], "trade_pnl": [100.0, 0.0],
    ...                     "commission": [1.86, 0.62], "pnl": [98.14, 99.38], "return": [0.001, 0.001]},
    ...                    index=pd.to_datetime(["2026-12-14", "2026-12-15"]))
    >>> with PdfPages(Path(tempfile.mkdtemp()) / "live.pdf") as pdf:
    ...     _positions_page(pdf, positions, pnl, 100197.52)
    ...     pdf.get_pagecount()
    1
    """

    fig = plt.figure(figsize=A4)
    fig.text(0.06, 0.95, "Positions and costs", fontsize=14, fontweight="bold")

    # Summary: as of when, exposure, commissions
    gross, net = positions["notional"].abs().sum(), positions["notional"].sum()
    sessions = positions["close_session"].dropna()
    as_of = f"the close of {sessions.max().date()}" if len(sessions) else "the last fill price"
    paid = pnl["commission"] if len(pnl) else pd.Series(dtype=float)
    share = (lambda x: f" ({x / equity:.0%} of equity)") if equity else (lambda x: "")
    lines = [
        f"Valued at {as_of}; from the strategy's own fills, not the whole IBKR account.",
        f"Open contracts {len(positions)}    gross exposure {gross:,.0f} USD{share(gross)}"
        f"    net {net:,.0f} USD{share(net)}",
        (f"Strategy equity {equity:,.0f} USD    " if equity else "")
        + f"open P&L {positions['open_pnl'].sum():,.0f} USD",
        f"Commissions {paid.sum():,.2f} USD over {len(paid)} sessions"
        + (f", {paid.iloc[-1]:,.2f} USD on {paid.index[-1].date()}" if len(paid) else ""),
    ]
    for i, line in enumerate(lines):
        fig.text(0.06, 0.91 - i * 0.022, line, fontsize=9)

    # One row per open position, largest first; the rest summed
    shown, rest = positions.head(MAX_POSITION_ROWS), positions.iloc[MAX_POSITION_ROWS:]
    rows = [[r.symbol, f"{r.qty:+g}", f"{r.avg_price:,.2f}", f"{r.close:,.2f}",
             "-" if pd.isna(r.close_session) else r.close_session.date(), f"{r.multiplier:g}",
             f"{r.notional:,.0f}", f"{r.weight:.1%}", f"{r.open_pnl:,.0f}", f"{r.commission:,.2f}"]
            for r in shown.itertuples()]
    if len(rest):
        rows.append([f"{len(rest)} more", "", "", "", "", "", f"{rest['notional'].sum():,.0f}",
                     f"{rest['weight'].sum():.1%}", f"{rest['open_pnl'].sum():,.0f}",
                     f"{rest['commission'].sum():,.2f}"])
    # The table is only as tall as its rows, so the daily P&L follows right below it
    top = 0.80
    height = 0.04 + (max(len(rows), 1) + 1) * 0.019
    pdf_table(fig.add_axes([0.06, top - height, 0.88, height]), rows,
              ["Symbol", "Contracts", "Avg price", "Close", "Close date", "Mult", "Notional USD", "% equity",
               "Open P&L", "Comm. USD"],
              f"Open positions ({len(positions)})",
              col_widths=[0.10, 0.09, 0.11, 0.11, 0.11, 0.06, 0.12, 0.09, 0.10, 0.11])

    # Most recent sessions: where the P&L and the commissions came from
    recent = pnl.tail(MAX_PNL_ROWS).iloc[::-1]
    rows = [[day.date(), f"{r['position_pnl']:,.0f}", f"{r['trade_pnl']:,.0f}", f"{r['commission']:,.2f}",
             f"{r['pnl']:,.0f}", "-" if pd.isna(r.get("return", np.nan)) else f"{r['return']:.2%}"]
            for day, r in recent.iterrows()]
    if len(pnl):
        total = pnl.sum()
        rows.insert(0, ["Total", f"{total['position_pnl']:,.0f}", f"{total['trade_pnl']:,.0f}",
                        f"{total['commission']:,.2f}", f"{total['pnl']:,.0f}", ""])
    pdf_table(fig.add_axes([0.06, 0.04, 0.88, top - height - 0.10]), rows,
              ["Session", "Position P&L", "Trade P&L", "Commission", "P&L", "Return"],
              f"Daily P&L in USD ({len(recent)} of {len(pnl)} sessions; P&L = positions + trades - commission)")

    pdf.savefig(fig)
    plt.close(fig)

# Live page 3: tracking and execution
def _live_execution_page(pdf, cmp, ex, summary):
    """
    Page 3: cumulative live minus backtest (if there is a backtest),
    execution summary and the most recent orders.

    Parameters
    ----------
    pdf : PdfPages
        Open PDF.
    cmp : pd.DataFrame
        Daily returns, Columns = live, backtest, benchmark; the last two are
        NaN on sessions without a saved backtest.
    ex : pd.DataFrame
        Output of risk_fills.
    summary : dict
        Output of risk_fill_summary.

    Returns
    -------
    None

    Examples
    --------
    >>> import tempfile
    >>> from pathlib import Path
    >>> rng = np.random.default_rng(0)
    >>> cmp = pd.DataFrame(rng.normal(0.0005, 0.01, (20, 3)),
    ...                    index=pd.bdate_range("2024-12-02", periods=20),
    ...                    columns=["live", "backtest", "benchmark"])
    >>> from types import SimpleNamespace as Order
    >>> orders = [Order(client_order_id="demo-2024-12-31-SPY-open", side="buy",
    ...                 symbol="SPY", qty="10", filled_qty="10",
    ...                 filled_avg_price="586.37", status="filled"),
    ...           Order(client_order_id="demo-2024-12-31-QQQ-open", side="sell",
    ...                 symbol="QQQ", qty="5", filled_qty="0",
    ...                 filled_avg_price=None, status="canceled")]
    >>> closes = pd.DataFrame({"SPY": [586.08], "QQQ": [511.23]},
    ...                       index=pd.to_datetime(["2024-12-31"]))
    >>> ex = risk_fills(orders, closes, "demo")
    >>> with PdfPages(Path(tempfile.mkdtemp()) / "live.pdf") as pdf:
    ...     _live_execution_page(pdf, cmp, ex, risk_fill_summary(ex))
    ...     pdf.get_pagecount()
    1
    """

    fig = plt.figure(figsize=A4)
    fig.text(0.06, 0.95, "Tracking and execution", fontsize=14, fontweight="bold")

    # Cumulative return gap: where live and backtest part ways
    both = _compared(cmp)
    if len(both):
        ax = fig.add_axes([0.13, 0.72, 0.81, 0.20])
        ((1 + both["live"]).cumprod() - (1 + both["backtest"]).cumprod()).plot(ax=ax, lw=1.2, color="tab:purple")
        ax.axhline(0, color="grey", lw=0.8)
        ax.set_ylabel("Live - backtest\n(growth of 1)")
        ax.grid(alpha=0.3)
    else:
        fig.text(0.06, 0.82, "No backtest comparison", fontsize=9)

    # Summary
    lines = [
        f"Orders {summary['orders']}    fully filled {summary['filled']}    not fully filled "
        f"{summary['not_filled']}    fill rate {summary['fill_rate']:.1%} of shares",
        f"Slippage against the close: {summary['slippage_bps']:.1f} bps notional-weighted, "
        f"{summary['slippage_usd']:,.0f} USD in total (positive = cost)",
    ]
    if np.isfinite(summary.get("commission", np.nan)):
        lines.append(f"Commissions: {summary['commission']:,.2f} USD on these orders")
    for i, line in enumerate(lines):
        fig.text(0.06, 0.62 - i * 0.022, line, fontsize=9)

    # Most recent orders
    recent = ex.sort_values("session").tail(MAX_ORDER_ROWS).iloc[::-1]
    rows = [[r.session.date(), r.symbol, r.side, f"{r.filled_qty:g}/{r.qty:g}",
             "-" if np.isnan(r.fill) else f"{r.fill:.2f}", "-" if np.isnan(r.close) else f"{r.close:.2f}",
             "-" if np.isnan(r.slippage_bps) else f"{r.slippage_bps:.1f}",
             "-" if np.isnan(r.commission) else f"{r.commission:.2f}", r.status]
            for r in recent.itertuples()]
    pdf_table(fig.add_axes([0.06, 0.04, 0.88, 0.50]), rows,
           ["Session", "Symbol", "Side", "Filled", "Fill", "Close", "Slip bps", "Commission", "Status"],
           f"Most recent orders ({len(recent)} of {len(ex)})")

    pdf.savefig(fig)
    plt.close(fig)

# Live page 4: live minus the daily simulation
def _attribution_page(pdf, table):
    """
    Page 4: cumulative difference and its parts, and the most recent sessions.

    Parameters
    ----------
    pdf : PdfPages
        Open PDF.
    table : pd.DataFrame
        Output of risk_attribution, not empty.

    Returns
    -------
    None

    Examples
    --------
    >>> import tempfile
    >>> from pathlib import Path
    >>> table = pd.DataFrame(0.001, index=pd.bdate_range("2026-12-14", periods=3),
    ...                      columns=["live_return", "sim_return", "diff", *PARTS, "residual"])
    >>> with PdfPages(Path(tempfile.mkdtemp()) / "live.pdf") as pdf:
    ...     _attribution_page(pdf, table)
    ...     pdf.get_pagecount()
    1
    """

    fig = plt.figure(figsize=A4)
    fig.text(0.06, 0.95, "Live minus daily simulation", fontsize=14, fontweight="bold")
    # A part the strategy did not choose is empty
    columns = ["diff", *(p for p in PARTS if table[p].notna().any()), "residual"]

    # Cumulative sums, so the parts add up to the difference
    ax = fig.add_axes([0.13, 0.64, 0.81, 0.28])
    total = table[columns].cumsum() * 1e4
    for name in columns:
        ax.plot(total.index, total[name], label=name, marker="o", ms=2,
                **({"color": "black", "lw": 1.8} if name == "diff" else {"lw": 1.0}))
    ax.axhline(0, color="grey", lw=0.8)
    ax.set_ylabel("Cumulative, bps of capital")
    ax.tick_params(axis="x", labelrotation=30, labelsize=8)
    ax.legend(fontsize=7, ncol=4)
    ax.grid(alpha=0.3)

    # Total, then the most recent sessions
    recent = table[columns].tail(MAX_ATTRIBUTION_ROWS).iloc[::-1] * 1e4
    rows = [["Total", *(f"{v:.1f}" for v in table[columns].sum() * 1e4)]]
    rows += [[day.date(), *(f"{v:.1f}" for v in row)] for day, row in recent.iterrows()]
    pdf_table(fig.add_axes([0.06, 0.04, 0.88, 0.50]), rows, ["Session", *columns],
              f"Bps of capital, positive = live did better ({len(recent)} of {len(table)} sessions)")

    pdf.savefig(fig)
    plt.close(fig)

# Live PDF
def write_live_report(path, strategy, info, cmp, ex, attribution=None, positions=None, pnl=None, equity=None):
    """
    Write the live performance PDF.

    Parameters
    ----------
    path : Path
        Destination .pdf file.
    strategy : Strategy
        The loaded strategy.
    info : list of str
        Header lines for page 1.
    cmp : pd.DataFrame
        Daily returns, Columns = live, backtest, benchmark; the last two are
        NaN on sessions without a saved backtest.
    ex : pd.DataFrame
        Output of risk_fills.
    attribution : pd.DataFrame or None
        Output of risk_attribution; no attribution page if None or empty.
    positions : pd.DataFrame or None
        Output of risk_strategy_positions; no positions page if None.
    pnl : pd.DataFrame or None
        Daily P&L for the positions page. Index = session, Columns =
        position_pnl, trade_pnl, commission, pnl, return.
    equity : float or None
        Strategy equity in USD for the positions page.

    Returns
    -------
    path : Path
        The written file.

    Examples
    --------
    >>> import tempfile
    >>> from pathlib import Path
    >>> from oxs.strategy_loader.loader import load_strategy
    >>> strategy = load_strategy("strategy_example")
    >>> rng = np.random.default_rng(0)
    >>> cmp = pd.DataFrame(rng.normal(0.0005, 0.01, (20, 3)),
    ...                    index=pd.bdate_range("2024-12-02", periods=20),
    ...                    columns=["live", "backtest", "benchmark"])
    >>> from types import SimpleNamespace as Order
    >>> orders = [Order(client_order_id="demo-2024-12-31-SPY-open", side="buy",
    ...                 symbol="SPY", qty="10", filled_qty="10",
    ...                 filled_avg_price="586.37", status="filled"),
    ...           Order(client_order_id="demo-2024-12-31-QQQ-open", side="sell",
    ...                 symbol="QQQ", qty="5", filled_qty="0",
    ...                 filled_avg_price=None, status="canceled")]
    >>> closes = pd.DataFrame({"SPY": [586.08], "QQQ": [511.23]},
    ...                       index=pd.to_datetime(["2024-12-31"]))
    >>> path = Path(tempfile.mkdtemp()) / "2024-12-31-live-trading.pdf"
    >>> write_live_report(path, strategy, ["Live since 2024-12-02"], cmp,
    ...                   risk_fills(orders, closes, "demo")).name
    '2024-12-31-live-trading.pdf'
    """

    with PdfPages(path) as pdf:
        _live_returns_page(pdf, strategy, info, cmp)
        if positions is not None:
            _positions_page(pdf, positions, pnl if pnl is not None else pd.DataFrame(), equity)
        _live_execution_page(pdf, cmp, ex, risk_fill_summary(ex))
        if attribution is not None and len(attribution):
            _attribution_page(pdf, attribution)

    return path
