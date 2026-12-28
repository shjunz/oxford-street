'''
order_plan.py - execution_plan_orders: target weights -> whole-contract
futures orders, rolls included; execution_limit_prices: the strategy's limit
price on each order, on the contract's tick grid; execution_turnover:
one-way turnover of those orders.

A member's target weight is notional / capital: contracts =
weight * capital / (price * multiplier), rounded to a whole contract.
'''

# %%
# Imports
import math
from dataclasses import replace

from oxs.broker_interface import OrderIntent

# %%
# Orders

# Whole-contract orders from targets
def execution_plan_orders(targets, contracts, positions, held, prices, capital, min_order_notional,
                          strategy, round_key):
    """
    Whole-contract orders that move the positions to the target weights.

    Each member's target goes to its trade contract. Any other contract held
    goes to 0: reason "roll" if it is an older contract of a member that has
    a target, else "close". Sells come first, then buys. A trade that flips
    the sign of a position is split into a closing leg and an opening leg.
    Futures need margin, not cash, so nothing is scaled to buying power; the
    margin is checked afterwards (risk_margin).

    Parameters
    ----------
    targets : dict of str to float
        Target weight per universe member, as a fraction of `capital`.
    contracts : dict of str to dict
        Member -> trade contract, from execution_trade_contracts.
    positions : dict of str to int
        Contracts held per instrument_id.
    held : dict of str to dict
        instrument_id -> contract info of the positions, from
        execution_contract_info.
    prices : dict of str to float
        Latest price per instrument_id.
    capital : float
        config.yaml paper.capital in USD.
    min_order_notional : float
        Smaller trades are skipped, except closing a position.
    strategy : str
        Strategy name, first part of client_order_id.
    round_key : str
        {exec_session}T{HHMM}, second part of client_order_id.

    Returns
    -------
    orders : list of OrderIntent
        Sells, then buys.
    notes : list of str
        Skipped trades and positions left unchanged.

    Examples
    --------
    >>> from datetime import date
    >>> mesz6 = {"instrument_id": "1", "symbol": "MESZ6", "product": "CONTFUT:MES:CME",
    ...          "multiplier": 5.0, "min_tick": 0.25, "last_trade_date": date(2026, 12, 18)}
    >>> mesh7 = {**mesz6, "instrument_id": "2", "symbol": "MESH7", "last_trade_date": date(2027, 3, 19)}
    >>> mgcg7 = {"instrument_id": "3", "symbol": "MGCG7", "product": "CONTFUT:MGC:COMEX",
    ...          "multiplier": 10.0, "min_tick": 0.1, "last_trade_date": date(2027, 2, 24)}
    >>> orders, notes = execution_plan_orders(
    ...     {"CONTFUT:MES:CME": 0.6}, {"CONTFUT:MES:CME": mesh7}, {"1": 4, "3": 2},
    ...     {"1": mesz6, "3": mgcg7}, {"1": 7000.0, "2": 7050.0, "3": 3750.0},
    ...     capital=300_000, min_order_notional=50, strategy="demo", round_key="2026-12-11T1445")
    >>> [(o.side, o.symbol, o.qty, o.reason) for o in orders]
    [('sell', 'MESZ6', 4, 'roll'), ('sell', 'MGCG7', 2, 'close'), ('buy', 'MESH7', 5, 'open')]
    >>> orders[0].client_order_id
    'demo-2026-12-11T1445-MESZ6-roll'
    """

    notes = []

    # Target contracts of each trade contract: weight * capital / (price * multiplier), rounded
    info = {**held, **{c["instrument_id"]: c for c in contracts.values()}}
    weight = {c["instrument_id"]: targets.get(m, 0.0) for m, c in contracts.items()}
    target_qty = {}
    for cid in sorted(set(weight) | set(positions)):
        w, c, price = weight.get(cid, 0.0), info.get(cid), prices.get(cid)
        if c is None:
            notes.append(f"conId {cid}: not in the gold instrument table, position left unchanged")
            target_qty[cid] = positions.get(cid, 0)
        elif w == 0.0:
            target_qty[cid] = 0
        elif not price or price <= 0:
            notes.append(f"{c['symbol']}: no price, position left unchanged")
            target_qty[cid] = positions.get(cid, 0)
        else:
            target_qty[cid] = int(round(w * capital / (price * c["multiplier"])))

    # One order per leg from current to target contracts
    rolling = {c["product"] for m, c in contracts.items() if targets.get(m, 0.0) != 0.0}
    sells, buys = [], []
    for cid, tgt in target_qty.items():
        cur, c = positions.get(cid, 0), info.get(cid)
        if tgt == cur or c is None:
            continue

        # A sign flip is two legs: close the old position, then open the new one
        if cur != 0 and tgt != 0 and (cur > 0) != (tgt > 0):
            legs = [(-cur, "close"), (tgt, "open")]
        elif tgt == 0:
            legs = [(-cur, "roll" if cid not in weight and c["product"] in rolling else "close")]
        else:
            legs = [(tgt - cur, "open" if cur == 0 else "adjust")]

        notional = prices.get(cid, 0.0) * c["multiplier"]
        for delta, reason in legs:
            # Skip small trades, but always close a position fully
            if notional and abs(delta) * notional < min_order_notional and tgt != 0:
                notes.append(f"{c['symbol']}: trade of {delta} contracts below min notional, skipped")
                continue
            side = "buy" if delta > 0 else "sell"
            intent = OrderIntent(
                instrument_id=cid, symbol=c["symbol"], side=side, qty=abs(delta),
                client_order_id=f"{strategy}-{round_key}-{c['symbol']}-{reason}",
                target_weight=weight.get(cid, 0.0), reason=reason, multiplier=c["multiplier"],
            )
            (buys if side == "buy" else sells).append(intent)

    orders = sells + buys

    return orders, notes

# Limit prices on the orders
def execution_limit_prices(orders, limit_prices, min_ticks):
    """
    Put the limit price on each order, on the contract's tick grid: a buy
    rounds down and a sell rounds up, so rounding never makes the limit more
    aggressive.

    Parameters
    ----------
    orders : list of OrderIntent
        Planned orders.
    limit_prices : dict of str to float
        Limit price per instrument_id.
    min_ticks : dict of str to float
        Minimum price increment per instrument_id (gold instrument.min_tick).

    Returns
    -------
    priced : list of OrderIntent
        Orders that have a positive limit price, with limit_price set.
    failures : list of str
        One line per order without a positive limit price.

    Examples
    --------
    >>> orders = [OrderIntent("1", "MESZ6", "sell", 4, "demo-2026-12-11T1445-MESZ6-roll", 0.0, "roll", 5.0),
    ...           OrderIntent("2", "MESH7", "buy", 5, "demo-2026-12-11T1445-MESH7-open", 0.6, "open", 5.0)]
    >>> priced, failures = execution_limit_prices(orders, {"2": 6979.4}, {"1": 0.25, "2": 0.25})
    >>> [(o.symbol, o.limit_price) for o in priced], failures
    ([('MESH7', 6979.25)], ['MESZ6: no limit price for a limit order'])
    """

    priced, failures = [], []
    for o in orders:
        price = limit_prices.get(o.instrument_id)
        if price is None or not float(price) > 0:
            failures.append(f"{o.symbol}: no limit price for a limit order")
            continue
        tick = float(min_ticks.get(o.instrument_id) or 0.01)
        steps = float(price) / tick
        steps = math.floor(steps + 1e-9) if o.side == "buy" else math.ceil(steps - 1e-9)
        decimals = max(0, -math.floor(math.log10(tick))) + 2
        priced.append(replace(o, limit_price=round(steps * tick, decimals)))

    return priced, failures

# One-way turnover
def execution_turnover(orders, prices, capital):
    """
    One-way turnover: half the traded notional, as a fraction of capital.

    Parameters
    ----------
    orders : list of OrderIntent
        Planned orders.
    prices : dict of str to float
        Latest price per instrument_id.
    capital : float
        config.yaml paper.capital in USD.

    Returns
    -------
    to : float
        Turnover, 0 if capital is 0.

    Examples
    --------
    >>> orders = [OrderIntent("1", "MESZ6", "sell", 4, "demo-2026-12-11T1445-MESZ6-roll", 0.0, "roll", 5.0),
    ...           OrderIntent("2", "MESH7", "buy", 5, "demo-2026-12-11T1445-MESH7-open", 0.6, "open", 5.0)]
    >>> round(execution_turnover(orders, {"1": 7000.0, "2": 7050.0}, 300_000), 4)
    0.5271
    >>> execution_turnover(orders, {"1": 7000.0, "2": 7050.0}, 0)
    0.0
    """

    traded = sum(o.qty * prices.get(o.instrument_id, 0.0) * o.multiplier for o in orders)
    to = traded / capital / 2 if capital else 0.0

    return to
