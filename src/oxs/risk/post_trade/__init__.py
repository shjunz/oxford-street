'''
oxs.risk.post_trade - After the orders are sent and filled: record how each
whole-share order filled against the close, and write the live report PDF.
Runs after the close (the `performance` command), since market-on-close
orders fill at the close.

Files:
    fills.py        risk_fills, risk_fill_summary  fill, close and slippage per order
    strategy_pnl.py risk_strategy_pnl, risk_pnl_gaps, risk_strategy_returns, risk_strategy_positions
                    daily P&L from fills and positions, return on the equity before, open positions now
    attribution.py  risk_attribution               live minus simulated return, by cause
    drawdown.py     risk_live_drawdown, risk_drawdown_scale            scale exposure after a drawdown (from rebalance)
    live_report.py  write_live_report              live returns, fills, paper: vs backtest (needs matplotlib)
    performance_metrics.py, report_table.py       same files as in oxs/simulation
'''

from oxs.risk.post_trade.attribution import risk_attribution
from oxs.risk.post_trade.drawdown import risk_drawdown_scale, risk_live_drawdown
from oxs.risk.post_trade.fills import risk_fill_summary, risk_fills
from oxs.risk.post_trade.strategy_pnl import (risk_pnl_gaps, risk_strategy_pnl, risk_strategy_positions,
                                              risk_strategy_returns)

__all__ = ["risk_fills", "risk_fill_summary", "risk_strategy_pnl", "risk_pnl_gaps", "risk_strategy_returns",
           "risk_strategy_positions", "risk_attribution", "risk_drawdown_scale", "risk_live_drawdown"]
