'''
fills.py - Fill reconciliation after the orders were sent: what each order
asked for, what was filled, and the fill price against the session close.
A market-on-close order fills at the close, so this runs after the close
(the `performance` command), never in the --submit run that sent the orders.

risk_fills         one row per order: qty, filled, fill, close, slippage
risk_fill_summary  order counts, fill rate, notional-weighted slippage
'''

# %%
# Imports

import numpy as np
import pandas as pd

from oxs.broker_interface.base import order_id_parts

# %%
# Fills

# Fill quality of each order
def risk_fills(orders, closes, name, fills=None):
    """
    One row per order: what was asked, what was filled, the fill price
    against the session close, and the commission paid.

    Parameters
    ----------
    orders : list of OrderRecord
        This strategy's orders, from broker.orders_with_prefix.
    closes : pd.DataFrame
        Output of broker.daily_closes: Columns = instrument_ids.
    name : str
        Strategy name, the client_order_id prefix.
    fills : list of dict or None
        Fill ledger rows with client_order_id and commission. None leaves
        the commission column NaN.

    Returns
    -------
    ex : pd.DataFrame
        Index = row number, Columns = session, symbol, side, qty,
        filled_qty, fill, close, notional (filled * fill * multiplier),
        slippage_bps, commission, status. slippage_bps > 0 means the fill
        was worse than the close; commission is in USD.

    Examples
    --------
    >>> from types import SimpleNamespace as Order
    >>> orders = [Order(client_order_id="demo-2026-12-14T1445-MESH7-open", side="buy",
    ...                 symbol="MESH7", instrument_id="2", multiplier=5.0, qty="5", filled_qty="5",
    ...                 filled_avg_price="7071.5", status="filled"),
    ...           Order(client_order_id="demo-2026-12-14T1445-MGCG7-open", side="sell",
    ...                 symbol="MGCG7", instrument_id="3", multiplier=10.0, qty="2", filled_qty="0",
    ...                 filled_avg_price=None, status="canceled")]
    >>> closes = pd.DataFrame({"2": [7068.75], "3": [3743.7]},
    ...                       index=pd.to_datetime(["2026-12-14"]))
    >>> ex = risk_fills(orders, closes, "demo")
    >>> ex[["symbol", "side", "fill", "close", "notional", "slippage_bps", "status"]].round(2)
      symbol  side    fill    close  notional  slippage_bps    status
    0  MESH7   buy  7071.5  7068.75  176787.5          3.89    filled
    1  MGCG7  sell     NaN  3743.70       0.0           NaN  canceled
    >>> fills = [{"client_order_id": "demo-2026-12-14T1445-MESH7-open", "commission": 3.1}]
    >>> risk_fills(orders, closes, "demo", fills)["commission"].tolist()
    [3.1, 0.0]
    """

    # Commission per order, over all of its fills
    paid = None
    if fills is not None:
        paid = {}
        for f in fills:
            paid[f["client_order_id"]] = paid.get(f["client_order_id"], 0.0) + float(f.get("commission") or 0.0)

    rows = []
    for o in orders:
        session = pd.Timestamp(order_id_parts(o.client_order_id)[0] or o.client_order_id[len(name) + 1:len(name) + 11])
        side = str(o.side).lower()
        fill = float(o.filled_avg_price) if o.filled_avg_price else np.nan
        filled = float(o.filled_qty or 0)
        key = getattr(o, "instrument_id", None) or o.symbol
        close = closes[key].get(session, np.nan) if key in closes else np.nan
        multiplier = float(getattr(o, "multiplier", 1.0) or 1.0)
        sign = 1 if side == "buy" else -1
        rows.append({
            "session": session, "symbol": o.symbol, "side": side,
            "qty": float(o.qty or 0), "filled_qty": filled, "fill": fill, "close": close,
            "notional": filled * fill * multiplier if filled else 0.0,
            "slippage_bps": sign * (fill / close - 1) * 1e4,
            "commission": paid.get(o.client_order_id, 0.0) if paid is not None else np.nan,
            "status": str(o.status),
        })
    ex = pd.DataFrame(rows, columns=["session", "symbol", "side", "qty", "filled_qty", "fill", "close",
                                     "notional", "slippage_bps", "commission", "status"])

    return ex

# Execution summary
def risk_fill_summary(ex):
    """
    Order counts, fill rate and notional-weighted slippage.

    Parameters
    ----------
    ex : pd.DataFrame
        Output of risk_fills.

    Returns
    -------
    s : dict
        orders, filled, not_filled, fill_rate, slippage_bps, slippage_usd,
        commission (USD, NaN if risk_fills had no fills).

    Examples
    --------
    >>> from types import SimpleNamespace as Order
    >>> orders = [Order(client_order_id="demo-2026-12-14T1445-MESH7-open", side="buy",
    ...                 symbol="MESH7", instrument_id="2", multiplier=5.0, qty="5", filled_qty="5",
    ...                 filled_avg_price="7071.5", status="filled"),
    ...           Order(client_order_id="demo-2026-12-14T1445-MGCG7-open", side="sell",
    ...                 symbol="MGCG7", instrument_id="3", multiplier=10.0, qty="2", filled_qty="0",
    ...                 filled_avg_price=None, status="canceled")]
    >>> closes = pd.DataFrame({"2": [7068.75], "3": [3743.7]},
    ...                       index=pd.to_datetime(["2026-12-14"]))
    >>> s = risk_fill_summary(risk_fills(orders, closes, "demo"))
    >>> {k: round(float(v), 2) for k, v in s.items()}
    {'orders': 2.0, 'filled': 1.0, 'not_filled': 1.0, 'fill_rate': 0.71, 'slippage_bps': 3.89, 'slippage_usd': 68.78, 'commission': nan}
    """

    priced = ex[ex["filled_qty"] > 0].dropna(subset=["slippage_bps"])
    weight = priced["notional"].sum()
    s = {
        "orders": len(ex),
        "filled": int((ex["filled_qty"] >= ex["qty"]).sum()),
        "not_filled": int((ex["filled_qty"] < ex["qty"]).sum()),
        "fill_rate": ex["filled_qty"].sum() / ex["qty"].sum() if ex["qty"].sum() else np.nan,
        "slippage_bps": (priced["slippage_bps"] * priced["notional"]).sum() / weight if weight else np.nan,
        "slippage_usd": (priced["slippage_bps"] / 1e4 * priced["notional"]).sum(),
        "commission": ex["commission"].sum() if ex["commission"].notna().any() else np.nan,
    }

    return s
