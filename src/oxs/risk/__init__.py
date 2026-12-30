'''
oxs.risk - Risk checks before the orders are sent, and fill reconciliation
after they are filled.

Two parts, split by whether the orders have been sent:
    pre_trade/   before submitting: data, target weights, account, then the
                 whole-contract orders and their margin. Each returns a list of failures; any
                 failure blocks the run and no orders are sent.
    post_trade/  after the close (the `performance` command): fills against
                 the close, the strategy's daily P&L, and the live report PDF.

Order oxs.live's workflow_rb.py and workflow_pf.py call them in:
    pre_trade/data_freshness.py  risk_input_data
    post_trade/strategy_pnl.py   risk_strategy_returns  (with config.yaml drawdown or paper.reinvest)
    post_trade/drawdown.py       risk_live_drawdown  (only with config.yaml drawdown)
    pre_trade/weight_limits.py   risk_weights
    pre_trade/previous_round.py  risk_previous_round, risk_previous_round_check
    pre_trade/account_status.py  risk_account
    pre_trade/order_limits.py    risk_orders      (after oxs.execution plans the orders)
    pre_trade/margin_limits.py   risk_margin      (IBKR what-if margin of the planned orders)
    pre_trade/order_approval.py  risk_approve_orders  (runs the two above; its CheckedOrders is all
                                                   oxs.execution sends)
    post_trade/fills.py          risk_fills, risk_fill_summary
    post_trade/strategy_pnl.py   risk_strategy_pnl, risk_pnl_gaps, risk_strategy_returns, risk_strategy_positions
    post_trade/attribution.py    risk_attribution
    post_trade/live_report.py    write_live_report
'''

from oxs.risk.post_trade import (risk_attribution, risk_drawdown_scale, risk_fill_summary, risk_fills,
                                 risk_live_drawdown, risk_pnl_gaps, risk_strategy_pnl, risk_strategy_positions,
                                 risk_strategy_returns)
from oxs.risk.pre_trade import (risk_account, risk_approve_orders, risk_input_data, risk_margin, risk_orders,
                                risk_previous_round, risk_previous_round_check, risk_weights)

__all__ = ["risk_input_data", "risk_weights", "risk_previous_round", "risk_previous_round_check",
           "risk_account", "risk_orders", "risk_margin", "risk_approve_orders", "risk_fills", "risk_fill_summary",
           "risk_strategy_pnl", "risk_pnl_gaps", "risk_attribution", "risk_drawdown_scale",
           "risk_live_drawdown", "risk_strategy_returns", "risk_strategy_positions"]
