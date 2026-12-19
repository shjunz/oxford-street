'''
oxs.risk.post_trade - After the orders are sent and filled: record how each
whole-share order filled against the close, and write the live report PDF.
Runs after the close (the `performance` command), since market-on-close
orders fill at the close. Planned: drawdown.py (scale exposure after a
drawdown, from realised equity).

Files:
    fills.py        risk_fills, risk_fill_summary  fill, close and slippage per order
    strategy_pnl.py risk_strategy_pnl, risk_pnl_gaps  daily P&L from fills and positions
    live_report.py  write_live_report              live returns, fills, paper: vs backtest (needs matplotlib)
    performance_metrics.py, report_table.py       same files as in oxs/simulation
'''

from oxs.risk.post_trade.fills import risk_fill_summary, risk_fills
from oxs.risk.post_trade.strategy_pnl import risk_pnl_gaps, risk_strategy_pnl

__all__ = ["risk_fills", "risk_fill_summary", "risk_strategy_pnl", "risk_pnl_gaps"]
