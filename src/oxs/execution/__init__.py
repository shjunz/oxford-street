'''
oxs.execution - How approved target weights become orders, and how the orders
are sent. Pure functions except order_submit.py, which is given the broker.

Files (in the order runner.py calls them):
    rebalance_sessions.py  execution_rebalance_sessions    which signal sessions rebalance
    tradable_assets.py     execution_remove_invalid_assets drop untradable / unshortable names
    order_plan.py          execution_plan_orders           target weights -> whole-share orders
                           execution_limit_prices          the strategy's limit price on each order (limit only)
                           execution_turnover              one-way turnover of the orders
    order_submit.py        execution_submit_gate           enabled, market open, before the MOC cut-off (moc only)
                           execution_submit                send market or MOC orders, never twice
'''

from oxs.execution.order_plan import execution_limit_prices, execution_plan_orders, execution_turnover
from oxs.execution.order_submit import execution_submit, execution_submit_gate
from oxs.execution.rebalance_sessions import execution_rebalance_sessions
from oxs.execution.tradable_assets import execution_remove_invalid_assets

__all__ = ["execution_rebalance_sessions", "execution_remove_invalid_assets",
           "execution_plan_orders", "execution_limit_prices", "execution_turnover",
           "execution_submit_gate", "execution_submit"]
