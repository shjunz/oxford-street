"""
drawdown.py - risk_drawdown_scale: scale the exposure down after a drawdown.
"""

# A strategy switches it on with config.yaml drawdown (threshold, scale,
# resume); no number is set here. oxs.live calls it in rebalance, on the live
# P&L. The backtest and the daily simulation do not scale down.

# %%
# Imports
import pandas as pd

# %%
# Drawdown Scale

# Live drawdown and the exposure scale of the next round
def risk_live_drawdown(returns, rounds, threshold, scale, resume):
    """
    Drawdown after the last session and the factor on the next round's
    weights. The factor can only change on a round, so the earlier rounds
    decide whether the strategy is still scaled down.

    Parameters
    ----------
    returns : pd.Series
        Live return per session (risk_strategy_returns: the P&L over the
        equity before it), from the first trade to the session before the
        next round; equity = the compounded returns.
    rounds : iterable of date
        Execution sessions of the rounds sent so far. Each one used the
        equity of the session before it.
    threshold, scale, resume : float
        As in risk_drawdown_scale.

    Returns
    -------
    drawdown : float
        Fall from the peak, the starting capital included, over the peak.
    factor : float
        1 or `scale`.

    Raises
    ------
    ValueError
        As risk_drawdown_scale.

    Examples
    --------
    Down 12% from the start (-5%, then -7 of the 95 left): the next round
    is cut to half.

    >>> from datetime import date
    >>> days = pd.to_datetime(["2026-12-14", "2026-12-15"])
    >>> down, factor = risk_live_drawdown(pd.Series([-0.05, -0.07 / 0.95], index=days), [date(2026, 12, 14)],
    ...                                   0.10, 0.5, 0.05)
    >>> round(down, 4), factor
    (0.12, 0.5)
    """

    # The starting capital, one day before the first session, can be the peak
    start = pd.Series([1.0], index=[returns.index[0] - pd.Timedelta(days=1)])
    equity = pd.concat([start, (1 + returns).cumprod()])

    # Session whose close each round used; the next round uses the last one
    closes = [equity.index[equity.index < pd.Timestamp(d)] for d in rounds]
    decided = {c[-1].date() for c in closes if len(c)} | {equity.index[-1].date()}
    factor = risk_drawdown_scale(equity, decided, threshold, scale, resume)

    return float(1 - equity.iloc[-1] / equity.max()), float(factor.iloc[-1])

# Exposure scale per session
def risk_drawdown_scale(equity, rebalance_sessions, threshold, scale, resume):
    """
    Factor on all target weights of each session. On a rebalance session a
    drawdown >= threshold sets it to `scale`, and only a drawdown < resume
    sets it back to 1; between rebalance sessions it does not change.

    Parameters
    ----------
    equity : pd.Series
        Equity at each close. Index = session, ascending.
    rebalance_sessions : iterable of date
        Sessions whose weights are traded (execution_rebalance_sessions).
    threshold : float
        Drawdown from the running peak that scales down, e.g. 0.10.
    scale : float
        Factor while scaled down, from 0 to 1.
    resume : float
        Drawdown below which the full weights return, at most `threshold`.

    Returns
    -------
    factor : pd.Series
        1 or `scale`. Index as `equity`.

    Raises
    ------
    ValueError
        If a parameter is out of range or equity is missing or not positive.

    Examples
    --------
    Down 12% scales to half; 6% is not yet below resume, 4% is:

    >>> days = pd.to_datetime(["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11"])
    >>> equity = pd.Series([100.0, 88.0, 94.0, 96.0, 97.0], index=days)
    >>> risk_drawdown_scale(equity, [d.date() for d in days], 0.10, 0.5, 0.05).tolist()
    [1.0, 0.5, 0.5, 1.0, 1.0]
    """

    if not 0 < resume <= threshold < 1:
        raise ValueError(f"need 0 < resume <= threshold < 1, got resume {resume}, threshold {threshold}")
    if not 0 <= scale <= 1:
        raise ValueError(f"scale must be from 0 to 1, got {scale}")
    if not (equity > 0).all():
        raise ValueError("equity must be positive on every session")

    drawdown = 1 - equity / equity.cummax()
    rebalance = set(rebalance_sessions)
    current, factor = 1.0, []
    for session, down in drawdown.items():
        if session.date() in rebalance:
            if down >= threshold:
                current = float(scale)
            elif down < resume:
                current = 1.0
        factor.append(current)

    return pd.Series(factor, index=equity.index, dtype=float)
