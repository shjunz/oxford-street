"""
strategy_results.py - P&L and money of every strategy of a fund per session, from the strategies' own records.
"""

# %%
# Imports
import pandas as pd

from oxs.live import deployments
from oxs.live.shared import STRATEGY_PNL
from oxs.risk import risk_strategy_returns
from oxs.strategy_loader import loader

# %%
# Constants

BACKTEST_RETURNS = "backtest-returns.csv"


# %%
# One Strategy

# P&L and equity of a return series on money that is added or taken away
def _on_capital(returns, capital):
    """
    Turn daily returns into USD on the strategy's money.

    Parameters
    ----------
    returns : pd.Series
        Daily returns. Index = session (date).
    capital : list of dict
        from (after its close), amount: the money the strategy is given in total; ascending.

    Returns
    -------
    table : pd.DataFrame
        Index = session, Columns = pnl, equity (after the close), return.

    Examples
    --------
    >>> from datetime import date
    >>> days = [date(2026, 3, 2), date(2026, 3, 3)]
    >>> steps = [{"from": date(2026, 3, 1), "amount": 100.0}, {"from": days[0], "amount": 150.0}]
    >>> _on_capital(pd.Series([0.1, 0.1], index=days), steps).round(2).values.tolist()
    [[10.0, 160.0, 0.1], [16.0, 176.0, 0.1]]
    """
    returns = returns[[s > capital[0]["from"] for s in returns.index]]
    steps, equity, given, rows = list(capital), 0.0, 0.0, []
    for session, r in returns.items():
        while steps and steps[0]["from"] < session:
            equity, given = equity + steps[0]["amount"] - given, steps[0]["amount"]
            steps.pop(0)
        pnl = equity * r
        equity += pnl
        rows.append([pnl, equity, r])
    table = pd.DataFrame(rows, index=returns.index, columns=["pnl", "equity", "return"], dtype=float)

    # Money given after the last close of the step's day is part of that day's equity
    for before, after in zip(capital, capital[1:]):
        if after["from"] in table.index:
            table.loc[after["from"], "equity"] += after["amount"] - before["amount"]
    return table


# Capital a deployment was given
def _capital(d):
    if d.capital:
        return float(d.capital)
    if d.mode == "live":
        raise ValueError(f"deployment {d.id} has no capital in strategy/{deployments.REGISTRY}")
    return float(loader.load_strategy(d.strategy).paper["capital"])


# %%
# All Strategies

def read_results(settings, start, end):
    """
    Results of every strategy of the fund, each only over its own period.

    Parameters
    ----------
    settings : Fund
        The fund.
    start, end : date
        First day of the fund (its P&L is left out) and last day wanted.

    Returns
    -------
    results : dict of str to pd.DataFrame
        Deployment id, or strategy name for a backtest -> Index = session (date), Columns = pnl, equity, return.
    notes : list of str
        Deployments left out because they have no P&L yet.

    Raises
    ------
    ValueError
        If a live deployment has no capital, or a backtest was never run.
    """
    results, notes = {}, []
    if settings.mode == "backtest":
        for s in settings.strategies:
            path = loader.STRATEGY_ROOT / s["strategy"] / "records" / BACKTEST_RETURNS
            if not path.exists():
                raise ValueError(f"no {path}; run python -m oxs.simulation backtest {s['strategy']} first")
            saved = pd.read_csv(path, parse_dates=["session"]).set_index("session")["strategy"]
            saved.index = saved.index.date
            results[s["strategy"]] = _on_capital(saved.sort_index(), s["capital"])
    else:
        for d in deployments.load_registry():
            if d.mode != settings.mode or d.status not in (*deployments.HOLDING, "closed"):
                continue
            path = d.folder / "records" / STRATEGY_PNL
            if not path.exists():
                notes.append(f"{d.id} 还没有每日盈亏")
                continue
            pnl = pd.read_csv(path, parse_dates=["session"]).set_index("session")["pnl"].astype(float).sort_index()
            pnl.index = pnl.index.date
            capital = _capital(d)
            table = pd.DataFrame({"pnl": pnl, "equity": capital + pnl.cumsum(),
                                  "return": risk_strategy_returns(pnl, capital)})
            first, last = d.start.date() if d.start else None, d.end.date() if d.end else None
            results[d.id] = table[[(first is None or s >= first) and (last is None or s <= last) for s in table.index]]

    results = {name: t[[start < s <= end for s in t.index]] for name, t in results.items()}
    return {name: t for name, t in results.items() if len(t)}, notes


def allocation(results, daily):
    """
    Share of the fund in every strategy and in cash after each session; each row adds up to 1.

    Parameters
    ----------
    results : dict of str to pd.DataFrame
        Output of read_results.
    daily : pd.DataFrame
        The fund, from fund_ledger.

    Returns
    -------
    shares : pd.DataFrame
        Index = session, Columns = strategy names, cash. Cash is negative if the strategies were given more than the
        fund has.
    """
    equity = pd.DataFrame({name: t["equity"].reindex(daily.index) for name, t in results.items()}, index=daily.index)
    # Between its first and its last session a strategy keeps its money on a day without P&L
    equity = equity.where(equity.notna(), equity.ffill().where(equity.bfill().notna())).fillna(0.0)
    shares = equity.div(daily["nav"].where(daily["nav"] > 0), axis=0)
    shares["cash"] = 1 - shares.sum(axis=1)

    return shares
