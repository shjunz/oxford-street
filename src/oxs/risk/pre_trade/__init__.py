'''
oxs.risk.pre_trade - Checks before any order is sent: is the data fresh, are
the target weights inside the limits, is the account usable, are the planned
whole-contract orders and their margin inside the limits. Any failure blocks
the whole rebalance.

Files (in the order oxs.live's workflow_rb.py calls them):
    data_freshness.py  risk_input_data  data not empty, reaches the session before the execution session
    weight_limits.py   risk_weights     gross / net / single-name / shorts
    previous_round.py  risk_previous_round, risk_previous_round_check
                                        status of the strategy's earlier orders, cancel the
                                        open ones; then no open order left
    account_status.py  risk_account     account active, not blocked, capital <= equity
    order_limits.py    risk_orders      order count / order notional / turnover (after oxs.execution plans them)
    margin_limits.py   risk_margin      what-if initial margin <= max_margin * capital and <= equity
    order_approval.py  risk_approve_orders  runs risk_orders and risk_margin; gives the CheckedOrders
                                        oxs.execution sends, only if every check passed
'''

from oxs.risk.pre_trade.account_status import risk_account
from oxs.risk.pre_trade.data_freshness import risk_input_data
from oxs.risk.pre_trade.margin_limits import risk_margin
from oxs.risk.pre_trade.order_approval import risk_approve_orders
from oxs.risk.pre_trade.order_limits import risk_orders
from oxs.risk.pre_trade.previous_round import risk_previous_round, risk_previous_round_check
from oxs.risk.pre_trade.weight_limits import risk_weights

__all__ = ["risk_input_data", "risk_weights", "risk_previous_round", "risk_previous_round_check",
           "risk_account", "risk_orders", "risk_margin", "risk_approve_orders"]
