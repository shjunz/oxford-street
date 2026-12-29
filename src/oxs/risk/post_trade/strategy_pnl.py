"""
strategy_pnl.py - Daily P&L and returns of one strategy from its own fills and positions.
"""

# The account equity is not used: it also moves with the exchange rate of the
# account's base currency, deposits and the other strategies of the account.
# Everything here is in the currency of the contracts (USD).

# %%
# Imports
import numpy as np
import pandas as pd

from oxs.broker_interface.base import order_id_parts

# %%
# Constants

# Columns of the daily P&L
PNL_COLUMNS = ["position_pnl", "trade_pnl", "commission", "pnl"]

# %%
# Strategy P&L

# Filled orders as signed trades
def _trades(orders):
    """
    One row per order with a fill.

    Parameters
    ----------
    orders : list of OrderRecord
        One strategy's orders.

    Returns
    -------
    trades : pd.DataFrame
        Trades. Index = row number, Columns = client_order_id, session, key,
        qty (negative for a sell), price, multiplier. key is the
        instrument_id, or the symbol if there is none.
    """

    rows = []
    for o in orders:
        filled = float(o.filled_qty or 0)
        if not filled or not o.filled_avg_price:
            continue
        rows.append({"client_order_id": o.client_order_id,
                     "session": pd.Timestamp(order_id_parts(o.client_order_id)[0]),
                     "key": getattr(o, "instrument_id", None) or o.symbol,
                     "qty": filled if str(o.side).lower() == "buy" else -filled,
                     "price": float(o.filled_avg_price),
                     "multiplier": float(getattr(o, "multiplier", 1.0) or 1.0)})
    trades = pd.DataFrame(rows, columns=["client_order_id", "session", "key", "qty", "price", "multiplier"])

    return trades

# Daily P&L
def risk_strategy_pnl(orders, fills, closes, sessions):
    """
    Daily P&L of a strategy that starts with no position:

        position_pnl  contracts held overnight x (close - previous close)
        trade_pnl     contracts traded today x (close - fill price)
        commission    commissions of today's fills, a positive cost
        pnl           position_pnl + trade_pnl - commission

    Prices are multiplied by the contract multiplier. A session without a
    close is valued at that session's last fill price, else at the previous
    value, so its price move falls on the next session that has a close.

    Parameters
    ----------
    orders : list of OrderRecord
        All of the strategy's orders since its first trade.
    fills : list of dict
        Fill ledger rows with client_order_id and commission.
    closes : pd.DataFrame
        Closing prices. Index = session, Columns = instrument_id.
    sessions : list of date
        Sessions to compute, ascending, from the first trade on.

    Returns
    -------
    pnl : pd.DataFrame
        P&L in USD. Index = session, Columns = position_pnl, trade_pnl,
        commission, pnl.

    Examples
    --------
    Buy 2 MES at 7000, hold a session, then sell them at 7030:

    >>> from types import SimpleNamespace as Order
    >>> orders = [Order(client_order_id="demo-2026-12-14T1445-MESH7-open", side="buy", symbol="MESH7",
    ...                 instrument_id="2", multiplier=5.0, filled_qty=2, filled_avg_price=7000.0),
    ...           Order(client_order_id="demo-2026-12-16T1445-MESH7-close", side="sell", symbol="MESH7",
    ...                 instrument_id="2", multiplier=5.0, filled_qty=2, filled_avg_price=7030.0)]
    >>> fills = [{"client_order_id": o.client_order_id, "commission": 1.24} for o in orders]
    >>> days = pd.to_datetime(["2026-12-14", "2026-12-15", "2026-12-16"])
    >>> closes = pd.DataFrame({"2": [7010.0, 7020.0, 7025.0]}, index=days)
    >>> risk_strategy_pnl(orders, fills, closes, [d.date() for d in days])
                position_pnl  trade_pnl  commission     pnl
    2026-12-14           0.0      100.0        1.24   98.76
    2026-12-15         100.0        0.0        0.00  100.00
    2026-12-16          50.0       50.0        1.24   98.76
    """

    index = pd.DatetimeIndex(pd.to_datetime(list(sessions)))
    pnl = pd.DataFrame(0.0, index=index, columns=PNL_COLUMNS)
    trades = _trades(orders)

    # Walk the sessions of each contract
    for key, own in trades.groupby("key"):
        multiplier = own["multiplier"].iloc[-1]
        close = closes[key].reindex(index) if key in closes else pd.Series(np.nan, index=index)
        held, value = 0.0, np.nan
        for session in index:
            today = own[own["session"] == session]
            price = close[session]
            if not np.isfinite(price):
                price = today["price"].iloc[-1] if len(today) else value
            if held:
                pnl.loc[session, "position_pnl"] += held * (price - value) * multiplier
            if len(today):
                pnl.loc[session, "trade_pnl"] += float((today["qty"] * (price - today["price"])).sum()) * multiplier
            held += today["qty"].sum()
            value = price

    # Commissions on the session of their order
    session_of = dict(zip(trades["client_order_id"], trades["session"]))
    for f in fills:
        session = session_of.get(f["client_order_id"])
        if session in pnl.index:
            pnl.loc[session, "commission"] += float(f.get("commission") or 0.0)
    pnl["pnl"] = pnl["position_pnl"] + pnl["trade_pnl"] - pnl["commission"]

    return pnl

# %%
# Strategy Positions

# Contracts the strategy holds now, from its own fills
def risk_strategy_positions(orders, fills, closes, equity):
    """
    The strategy's open positions after its last fill, valued at the last
    close, with the average entry price and the commissions paid on each
    contract. Built from the strategy's own fills like the P&L, so other
    strategies or manual trades in the account are not in it.

        avg_price  average cost: a fill that adds to the position moves it,
                   one that reduces it leaves it, one that flips it starts
                   again at that fill's price
        notional   qty x close x multiplier, negative for a short
        weight     notional / equity
        open_pnl   qty x (close - avg_price) x multiplier

    Parameters
    ----------
    orders : list of OrderRecord
        All of the strategy's orders since its first trade.
    fills : list of dict
        Fill ledger rows with client_order_id and commission.
    closes : pd.DataFrame
        Closing prices. Index = session, Columns = instrument_id.
    equity : float
        Strategy equity in USD: capital plus all P&L so far.

    Returns
    -------
    positions : pd.DataFrame
        Open positions, largest absolute notional first. Index = row number,
        Columns = symbol, key, qty, avg_price, close, close_session,
        multiplier, notional, weight, open_pnl, commission. close is the
        last fill price (close_session NaT) if the contract has no close.

    Examples
    --------
    Buy 3 MES at 7000, sell 1 at 7020, then the close is 7030:

    >>> from types import SimpleNamespace as Order
    >>> orders = [Order(client_order_id="demo-2026-12-14T1445-MESH7-open", side="buy", symbol="MESH7",
    ...                 instrument_id="2", multiplier=5.0, filled_qty=3, filled_avg_price=7000.0),
    ...           Order(client_order_id="demo-2026-12-15T1445-MESH7-adjust", side="sell", symbol="MESH7",
    ...                 instrument_id="2", multiplier=5.0, filled_qty=1, filled_avg_price=7020.0)]
    >>> fills = [{"client_order_id": o.client_order_id, "commission": 0.62 * n} for o, n in zip(orders, [3, 1])]
    >>> closes = pd.DataFrame({"2": [7010.0, 7030.0]}, index=pd.to_datetime(["2026-12-14", "2026-12-15"]))
    >>> p = risk_strategy_positions(orders, fills, closes, 100000.0)
    >>> p[["symbol", "qty", "avg_price", "close", "notional", "weight", "open_pnl", "commission"]].round(4)
      symbol  qty  avg_price   close  notional  weight  open_pnl  commission
    0  MESH7  2.0     7000.0  7030.0   70300.0   0.703     300.0        2.48
    """

    columns = ["symbol", "key", "qty", "avg_price", "close", "close_session", "multiplier", "notional",
               "weight", "open_pnl", "commission"]
    trades = _trades(orders)
    symbols = {getattr(o, "instrument_id", None) or o.symbol: o.symbol for o in orders}

    # Commissions per contract, over all of its fills
    key_of = dict(zip(trades["client_order_id"], trades["key"]))
    paid = {}
    for f in fills:
        key = key_of.get(f["client_order_id"])
        if key is not None:
            paid[key] = paid.get(key, 0.0) + float(f.get("commission") or 0.0)

    rows = []
    for key, own in trades.sort_values("session", kind="stable").groupby("key", sort=False):
        # Average cost of what is still held
        held, avg = 0.0, np.nan
        for qty, price in zip(own["qty"], own["price"]):
            if not held or np.sign(qty) == np.sign(held):
                avg = price if not held else (held * avg + qty * price) / (held + qty)
            elif abs(qty) > abs(held):
                avg = price
            held += qty
        if abs(held) < 1e-9:
            continue

        # Last close, else the last fill price
        series = closes[key].dropna() if key in closes else pd.Series(dtype=float)
        if len(series):
            close, session = float(series.iloc[-1]), series.index[-1]
        else:
            close, session = float(own["price"].iloc[-1]), pd.NaT
        multiplier = float(own["multiplier"].iloc[-1])
        notional = held * close * multiplier
        rows.append({"symbol": symbols.get(key, key), "key": key, "qty": held, "avg_price": avg, "close": close,
                     "close_session": session, "multiplier": multiplier, "notional": notional,
                     "weight": notional / equity if equity else np.nan,
                     "open_pnl": held * (close - avg) * multiplier, "commission": paid.get(key, 0.0)})
    positions = pd.DataFrame(rows, columns=columns)
    order = positions["notional"].abs().sort_values(ascending=False, kind="stable").index
    positions = positions.loc[order].reset_index(drop=True)

    return positions

# %%
# Checks

# What makes the P&L incomplete
def risk_pnl_gaps(orders, fills, closes, positions):
    """
    Reasons the strategy P&L may be wrong, one line each.

    Parameters
    ----------
    orders : list of OrderRecord
        All of the strategy's orders since its first trade.
    fills : list of dict
        Fill ledger rows with client_order_id, qty and commission.
    closes : pd.DataFrame
        Closing prices. Index = session, Columns = instrument_id.
    positions : dict of str to int
        Contracts the account holds per instrument_id.

    Returns
    -------
    gaps : list of str
        Empty if nothing is missing: orders without their full commission,
        contracts without any close, and contracts whose position from the
        fills differs from the account (flatten, a manual trade, or another
        strategy trading the same contract).

    Examples
    --------
    >>> from types import SimpleNamespace as Order
    >>> orders = [Order(client_order_id="demo-2026-12-14T1445-MESH7-open", side="buy", symbol="MESH7",
    ...                 instrument_id="2", multiplier=5.0, filled_qty=2, filled_avg_price=7000.0)]
    >>> for gap in risk_pnl_gaps(orders, [], pd.DataFrame(), {}):
    ...     print(gap)
    commission missing for 1 of 1 filled orders
    no closing price: MESH7
    position from fills differs from the account: MESH7 2 vs 0
    """

    trades = _trades(orders)
    symbols = {getattr(o, "instrument_id", None) or o.symbol: o.symbol for o in orders}
    gaps = []

    # Commissions; CME contracts always have one, so 0 also means not reported
    paid = {}
    for f in fills:
        if f.get("commission"):
            paid[f["client_order_id"]] = paid.get(f["client_order_id"], 0.0) + float(f["qty"])
    missing = sum(paid.get(t.client_order_id, 0.0) < abs(t.qty) - 1e-9 for t in trades.itertuples())
    if missing:
        gaps.append(f"commission missing for {missing} of {len(trades)} filled orders")

    # Closing prices
    unpriced = [symbols[k] for k in trades["key"].unique() if k not in closes or closes[k].isna().all()]
    if unpriced:
        gaps.append("no closing price: " + ", ".join(unpriced))

    # Positions
    held = trades.groupby("key")["qty"].sum()
    differ = [f"{symbols[k]} {q:g} vs {positions.get(k, 0):g}" for k, q in held.items()
              if abs(q - positions.get(k, 0)) > 1e-9]
    if differ:
        gaps.append("position from fills differs from the account: " + ", ".join(differ))

    return gaps

# %%
# Strategy Returns

# Time-weighted daily returns of the strategy P&L
def risk_strategy_returns(pnl, capital):
    """
    Daily return of the strategy: the session's P&L over the equity before
    it, capital plus all earlier P&L. Compounding these returns gives the
    equity in USD over capital, whether the orders are sized on the fixed
    capital or on that equity (config.yaml paper.reinvest), and cash left
    out of the weights stays in the equity.

    Parameters
    ----------
    pnl : pd.Series
        Strategy P&L in USD per session, from the first trade, ascending.
    capital : float
        Capital in USD before the first session.

    Returns
    -------
    returns : pd.Series
        Return per session. Index as `pnl`.

    Raises
    ------
    ValueError
        If capital is not positive.
        If the equity before a session is not positive.

    Examples
    --------
    +10 then -10 on 100 is back to 100: 10%, then -9.09%, compounding to 0.

    >>> days = pd.to_datetime(["2026-12-14", "2026-12-15"])
    >>> r = risk_strategy_returns(pd.Series([10.0, -10.0], index=days), 100.0)
    >>> [round(v, 4) for v in r], round(float((1 + r).prod() - 1), 12)
    ([0.1, -0.0909], 0.0)
    """

    if not capital > 0:
        raise ValueError(f"capital must be positive, got {capital}")
    before = capital + pnl.cumsum().shift(1, fill_value=0.0)
    if not (before > 0).all():
        raise ValueError("the strategy equity before a session is not positive")
    returns = pnl / before

    return returns
