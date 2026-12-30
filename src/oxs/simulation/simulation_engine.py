'''
simulation_engine.py - simulate: daily strategy and equal-weight benchmark
returns of the target weights, and one-way turnover, with fills by the
strategy's order type (config.yaml paper.order_type). simulate_detail: the
same run with each session's P&L split and the weights held. Shared by the
backtest (workflow/workflow_bt.py) and the daily simulation (workflow/workflow_ds.py).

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
the rebalance.days sessions and held in between (no intra-period drift);
intraday times are not simulated. With costs (config.yaml costs) every trade
pays a commission per contract and slippage in ticks; the rolls inside the
continuous future are not charged.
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

# Costs of the simulated trades
def simulation_costs(config, order_type, instruments):
    """
    What simulate needs to charge the costs of config.yaml. A limit order
    fills at its limit price, so it has no slippage.

    Parameters
    ----------
    config : dict
        config.yaml: universe and costs are used.
    order_type : {"market", "moc", "limit"}
        config.yaml paper.order_type.
    instruments : pd.DataFrame
        Gold instrument table. Index = row number, Columns = instrument_id,
        multiplier, min_tick, others.

    Returns
    -------
    costs : dict or None
        commission_per_contract, slippage_ticks, and multiplier and min_tick
        per member. None if config.yaml has no costs.

    Raises
    ------
    ValueError
        If a member has no multiplier or min_tick.

    Examples
    --------
    >>> instruments = pd.DataFrame({"instrument_id": ["CONTFUT:MES:CME"], "multiplier": [5.0], "min_tick": [0.25]})
    >>> config = {"universe": ["CONTFUT:MES:CME"], "costs": {"commission_per_contract": 0.5, "slippage_ticks": 1}}
    >>> simulation_costs(config, "limit", instruments)["slippage_ticks"]
    0
    >>> simulation_costs({"universe": ["CONTFUT:MES:CME"]}, "market", instruments) is None
    True
    """

    assumed = config.get("costs")
    if assumed is None:
        return None
    table = instruments.assign(instrument_id=instruments["instrument_id"].astype(str)).set_index("instrument_id")
    table = table[["multiplier", "min_tick"]].astype(float).reindex(list(config["universe"]))
    unknown = table.index[~(table > 0).all(axis=1)]
    if len(unknown):
        raise ValueError(f"no multiplier or min_tick in the gold instrument table: {', '.join(unknown)}")

    return {"commission_per_contract": assumed["commission_per_contract"],
            "slippage_ticks": 0 if order_type == "limit" else assumed["slippage_ticks"],
            "multiplier": table["multiplier"], "min_tick": table["min_tick"]}

# Daily simulated returns
def simulate(bars, weights, rule, order_type="moc", limit_prices=None, costs=None):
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
    costs : dict or None
        Output of simulation_costs. None for no costs.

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

    bt, _, _ = simulate_detail(bars, weights, rule, order_type, limit_prices, costs=costs)

    return bt

# Daily simulated returns, their split and the weights held
def simulate_detail(bars, weights, rule, order_type="moc", limit_prices=None, start=None, costs=None):
    """
    simulate, also returning each session's return split into overnight
    positions and trades, and the weights held at its close.

    Parameters
    ----------
    bars, weights, rule, order_type, limit_prices
        As in simulate.
    start : date or None
        First session that may trade: the simulation holds nothing before it
        and trades on it toward the weights of the session before, whether
        or not that one is a rebalance session, like the first live round.
        None to trade from the first rebalance session on.
    costs : dict or None
        As in simulate.

    Returns
    -------
    bt : pd.DataFrame
        As in simulate.
    split : pd.DataFrame
        Index as bt, Columns = position (return of the contracts held
        overnight, close to close), trade (return of the contracts traded,
        fill to close, after slippage), commission and slippage (costs,
        positive); position + trade - commission is bt["strategy"].
    held : pd.DataFrame
        Weight held at each close, a fraction of capital. Index as bt,
        Columns = members.

    Raises
    ------
    ValueError
        As simulate, or no session before `start`.

    Examples
    --------
    >>> idx = pd.bdate_range("2024-01-01", periods=4)
    >>> bars = pd.concat({"open": pd.DataFrame({"ES": [100, 102, 104, 103]}, index=idx),
    ...                   "high": pd.DataFrame({"ES": [101, 103, 105, 106]}, index=idx),
    ...                   "low": pd.DataFrame({"ES": [99, 100, 102, 101]}, index=idx),
    ...                   "close": pd.DataFrame({"ES": [100, 101, 103, 105]}, index=idx)}, axis=1)
    >>> weights = pd.DataFrame({"ES": [0.5, 0.5, 0.5, 0.5]}, index=idx)
    >>> _, split, held = simulate_detail(bars, weights, "M", "market", start=idx[2].date())
    >>> split.round(4)
                position   trade  commission  slippage
    2024-01-03    0.0000 -0.0048         0.0       0.0
    2024-01-04    0.0097  0.0000         0.0       0.0
    >>> held["ES"].tolist()
    [0.5, 0.5]

    0.5 of capital bought at 104 with 1 tick of 0.25 and 2 USD per contract
    of 50 x 104 USD:

    >>> costs = {"commission_per_contract": 2.0, "slippage_ticks": 1,
    ...          "multiplier": pd.Series({"ES": 50.0}), "min_tick": pd.Series({"ES": 0.25})}
    >>> _, split, _ = simulate_detail(bars, weights, "M", "market", start=idx[2].date(), costs=costs)
    >>> split[["commission", "slippage"]].iloc[0].round(6).tolist()
    [0.000192, 0.001202]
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
    if start is not None:
        before = weights.index[weights.index < pd.Timestamp(start)]
        if before.empty:
            raise ValueError(f"no bars before {start}, the first session that may trade")
        weights = weights.where(pd.Series(weights.index >= before[-1], index=weights.index), 0.0, axis=0)
        is_rebalance |= weights.index == before[-1]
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

    # Cost of trading 1.0 of capital, as a fraction of capital, before dividing by the fill price
    per_contract, per_tick = np.zeros(len(members)), np.zeros(len(members))
    if costs is not None:
        per_contract = costs["commission_per_contract"] / costs["multiplier"].reindex(members).to_numpy(dtype=float)
        per_tick = costs["slippage_ticks"] * costs["min_tick"].reindex(members).to_numpy(dtype=float)

    # Walk the sessions: a limit that does not fill leaves the member at its old weight
    held = np.zeros(len(members))
    strategy, turnover, positions, weights_held, commissions, slippages = [], [], [], [], [], []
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
            size = np.where(traded, np.abs(new - held) / np.abs(fill[i]), 0.0)
            commissions.append(float((size * per_contract).sum()))
            slippages.append(float((size * per_tick).sum()))
            strategy.append(float(r.sum()) - commissions[-1] - slippages[-1])
            turnover.append(float(np.abs(new - held).sum() / 2))
            positions.append(float((held * whole_day).sum()))
            held = new
            weights_held.append(held)

    bt = pd.DataFrame({"strategy": strategy, "benchmark": rets.mean(axis=1).fillna(0.0).to_numpy(),
                       "turnover": turnover}, index=close.index)

    # Start on the first session with a fill
    split = pd.DataFrame({"position": positions, "trade": bt["strategy"] - positions + commissions,
                          "commission": commissions, "slippage": slippages}, index=close.index)
    weights_held = pd.DataFrame(weights_held, index=close.index, columns=members)
    holding = weights_held.abs().sum(axis=1) > 0
    first = holding.idxmax() if holding.any() else None
    bt, split, weights_held = (x.loc[first:] if first is not None else x.iloc[0:0]
                               for x in (bt, split, weights_held))

    return bt, split, weights_held
