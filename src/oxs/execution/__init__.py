'''
oxs.execution - How approved target weights become futures orders, and how
the orders are sent. Pure functions except order_submit.py, which is given
the broker.

Files (in the order oxs.live's workflow_rb.py calls them):
    rebalance_sessions.py  execution_rebalance_sessions    which sessions rebalance (config rebalance.days)
    rebalance_schedule.py  execution_session_slots         the rebalance times (slots) of a session
                           execution_pick_slot             the slot a run belongs to
                           execution_schedule              EventBridge Scheduler expressions of the times
    futures_contracts.py   execution_trade_contracts       dated contract of each universe member (roll rule)
                           execution_contract_info         attributes of the contracts held
    tradable_assets.py     execution_remove_invalid_assets drop untradable / disallowed short targets
    order_plan.py          execution_plan_orders           target weights -> whole-contract orders, rolls
                           execution_limit_prices          limit price on the tick grid (limit only)
                           execution_turnover              one-way turnover of the orders
    cost_estimate.py       execution_estimate_costs        cost per order before sending (config costs)
    order_submit.py        execution_submit_gate           enabled, market open, before the MOC cut-off (moc only)
                           execution_submit                send the orders, never twice
'''

from oxs.execution.cost_estimate import execution_estimate_costs
from oxs.execution.futures_contracts import ROLL_DAYS, execution_contract_info, execution_trade_contracts
from oxs.execution.order_plan import execution_limit_prices, execution_plan_orders, execution_turnover
from oxs.execution.order_submit import execution_submit, execution_submit_gate
from oxs.execution.rebalance_schedule import (WINDOW_MINUTES, execution_pick_slot, execution_rebalance_label,
                                              execution_rebalance_times, execution_schedule,
                                              execution_session_slots)
from oxs.execution.rebalance_sessions import execution_rebalance_sessions
from oxs.execution.tradable_assets import execution_remove_invalid_assets

__all__ = ["execution_rebalance_sessions", "execution_rebalance_times", "execution_session_slots",
           "execution_pick_slot", "execution_schedule", "execution_rebalance_label", "WINDOW_MINUTES",
           "execution_trade_contracts", "execution_contract_info", "ROLL_DAYS",
           "execution_remove_invalid_assets", "execution_plan_orders", "execution_limit_prices",
           "execution_turnover", "execution_estimate_costs", "execution_submit_gate", "execution_submit"]
