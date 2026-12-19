'''
simulation_engine.py - simulate: daily strategy and equal-weight benchmark
returns of the target weights, and one-way turnover, with fills by the
strategy's order type (config.yaml paper.order_type). Shared by the backtest
and the daily simulation (Daily Sim, not written yet).

Daily bars of the continuous futures (open, high, low, close from
data.fetch). Weights of signal session t are traded on session t+1:

    market  at the open of t+1
    moc     at the close of t+1
    limit   at the limit price of t (weights.limit_prices) if t+1 reaches
            it: a buy fills if the low <= limit, a sell if the high >=
            limit; a member that does not fill keeps its old weight

On t+1 a filled member earns old weight x (fill / previous close - 1) +
new weight x (close / fill - 1); a member not traded or not filled earns
its held weight x the close-to-close return. A live run trades during t+1
at a rebalance time (config.yaml rebalance.times) and may also see t+1's
bar so far, which the simulation never uses. Weights are refreshed only on
the rebalance.days sessions and held in between (no intra-period drift, no
costs); intraday times are not simulated.
'''

# %%
# Imports

import numpy as np
import pandas as pd

from oxs.execution import execution_rebalance_sessions

# %%
# Constants

# paper.order_type -> bar field the order fills at (limit: the limit price)
FILL_FIELDS = {"market": "open", "moc": "close", "limit": None}

# %%
# Simulation

# Daily simulated returns
def simulate(bars, weights, rule, order_type="moc", limit_prices=None):
    """
    Daily strategy and equal-weight benchmark returns, and one-way turnover.

    Parameters
    ----------
    bars : pd.DataFrame
        Daily bars from data.fetch. Index = session dates, Columns = two
        levels (field, member); fields open, high, low, close.
    weights : pd.DataFrame
        Target weights from weights.compute. Index = session dates, Columns
        = members.
    rule : {"D", "W", "M"}
        config.yaml rebalance.days.
    order_type : {"market", "moc", "limit"}
        config.yaml paper.order_type.
    limit_prices : pd.DataFrame or None
        weights.limit_prices, same shape as `weights`; required for "limit".

    Returns
    -------
    bt : pd.DataFrame
        Index = session dates from the first session with a fill, Columns =
        strategy, benchmark (daily returns) and turnover.

    Raises
    ------
    ValueError
        Unknown order type, or "limit" without limit_prices.

    Examples
    --------
    >>> idx = pd.bdate_range("2024-01-01", periods=4)
    >>> bars = pd.concat({"open": pd.DataFrame({"ES": [100, 102, 104, 103]}, index=idx),
    ...                   "high": pd.DataFrame({"ES": [101, 103, 105, 106]}, index=idx),
    ...                   "low": pd.DataFrame({"ES": [99, 100, 102, 101]}, index=idx),
    ...                   "close": pd.DataFrame({"ES": [100, 101, 103, 105]}, index=idx)}, axis=1)
    >>> weights = pd.DataFrame({"ES": [1.0, 1.0, 1.0, 1.0]}, index=idx)

    moc buys at the close of the next session; it earns from the session after:

    >>> simulate(bars, weights, "D", "moc").round(4)
                strategy  benchmark  turnover
    2024-01-02    0.0000     0.0100       0.5
    2024-01-03    0.0198     0.0198       0.0
    2024-01-04    0.0194     0.0194       0.0

    market buys at the next open, so it also earns that session's open to close:

    >>> simulate(bars, weights, "D", "market").round(4)
                strategy  benchmark  turnover
    2024-01-02   -0.0098     0.0100       0.5
    2024-01-03    0.0198     0.0198       0.0
    2024-01-04    0.0194     0.0194       0.0

    The limit buys at 99.5 do not fill (lows 100 and 102); the limit of 101
    set on 2024-01-03 fills on 2024-01-04 (low 101), at 101:

    >>> limits = pd.DataFrame({"ES": [99.5, 99.5, 101.0, 101.0]}, index=idx)
    >>> simulate(bars, weights, "D", "limit", limits).round(4)
                strategy  benchmark  turnover
    2024-01-04    0.0396     0.0194       0.5
    """

    if order_type not in FILL_FIELDS:
        raise ValueError(f"order_type must be one of {sorted(FILL_FIELDS)}, got {order_type!r}")
    if order_type == "limit" and limit_prices is None:
        raise ValueError("a limit-order simulation needs weights.limit_prices")

    close = bars["close"].astype(float)
    members = close.columns
    rets = close.pct_change(fill_method=None)

    # Target held after each session: refreshed on rebalance sessions, carried forward in between
    weights = weights.reindex(index=close.index, columns=members)
    sessions = list(weights.index.date)
    is_rebalance = pd.Series(weights.index.date, index=weights.index).isin(execution_rebalance_sessions(sessions, rule))
    targets = weights.where(is_rebalance, axis=0).ffill().fillna(0.0)

    # On session d the account trades toward the targets of d-1, at the fill price of d
    want = targets.shift(1).fillna(0.0).to_numpy()
    if order_type == "limit":
        fill = limit_prices.reindex(index=close.index, columns=members).astype(float).shift(1).to_numpy()
    else:
        fill = bars[FILL_FIELDS[order_type]].reindex(columns=members).astype(float).to_numpy()
    high = bars["high"].reindex(columns=members).astype(float).to_numpy()
    low = bars["low"].reindex(columns=members).astype(float).to_numpy()
    c = close.to_numpy()
    prev = close.shift(1).to_numpy()

    # Walk the sessions: a limit that does not fill leaves the member at its old weight
    held = np.zeros(len(members))
    strategy, turnover, holding = [], [], []
    with np.errstate(invalid="ignore", divide="ignore"):
        for i in range(len(c)):
            diff = want[i] - held
            traded = (np.abs(diff) > 1e-12) & np.isfinite(fill[i])
            if order_type == "limit":
                traded &= ((diff > 0) & (low[i] <= fill[i])) | ((diff < 0) & (high[i] >= fill[i]))
            new = np.where(traded, want[i], held)
            whole_day = np.nan_to_num(c[i] / prev[i] - 1)
            before = np.nan_to_num(fill[i] / prev[i] - 1)
            after = np.nan_to_num(c[i] / fill[i] - 1)
            r = np.where(traded, held * before + new * after, held * whole_day)
            strategy.append(float(r.sum()))
            turnover.append(float(np.abs(new - held).sum() / 2))
            held = new
            holding.append(bool(np.abs(held).sum() > 0))

    bt = pd.DataFrame({"strategy": strategy, "benchmark": rets.mean(axis=1).fillna(0.0).to_numpy(),
                       "turnover": turnover}, index=close.index)

    # Start on the first session with a fill
    holding = pd.Series(holding, index=close.index)
    if not holding.any():
        return bt.iloc[0:0]
    bt = bt.loc[holding.idxmax():]

    return bt
