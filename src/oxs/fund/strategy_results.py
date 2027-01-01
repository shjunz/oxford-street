"""
strategy_results.py - P&L, money and positions of every strategy of a fund per session, from the strategies' own records.
"""

# %%
# Imports
import pandas as pd

from oxs.etl.gold import read_instruments
from oxs.live import deployments
from oxs.live.shared import STRATEGY_PNL
from oxs.live.simulation_results import SIM_POSITIONS
from oxs.risk import risk_strategy_returns
from oxs.strategy_loader import loader

# %%
# Constants

BACKTEST_RETURNS = "backtest-returns.csv"
IBKR_POSITIONS = "ibkr-positions.csv"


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
    """
    Capital a deployment was given.

    Parameters
    ----------
    d : Deployment
        The deployment.

    Returns
    -------
    capital : float
        USD from deployments.yaml; a paper deployment without one uses paper.capital of config.yaml.

    Raises
    ------
    ValueError
        If a live deployment has no capital.
    """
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


# %%
# Positions

# Product symbol per instrument id: CONTFUT:MES:CME or an IBKR conId
def _symbols(ids):
    """
    Product symbol of each instrument.

    Parameters
    ----------
    ids : iterable of str
        instrument_id: CONTFUT:MES:CME or an IBKR conId.

    Returns
    -------
    symbols : dict of str to str
        Symbol per instrument_id; an unknown one keeps its id.
    """
    known = {i: i.split(":")[1] for i in ids if i.startswith("CONTFUT:")}
    if len(known) < len(ids):
        table, _ = read_instruments()
        if not table.empty:
            known |= dict(zip(table["instrument_id"].astype(str), table["symbol"]))
    return {i: known.get(i, i) for i in ids}


def read_positions(settings, results):
    """
    What every strategy held after the close, as shares of its money.

    A backtest keeps no positions, so the daily simulation's are used: it applies the same rules to the same prices.

    Parameters
    ----------
    settings : Fund
        The fund.
    results : dict of str to pd.DataFrame
        Output of read_results. Index = pd.DatetimeIndex.

    Returns
    -------
    held : dict of str to pd.DataFrame
        Name as in results -> contract value over the strategy's money, negative for a short. Index = session
        (pd.DatetimeIndex), Columns = product symbol. A strategy without saved positions is left out.
    """
    held, registry = {}, {} if settings.mode == "backtest" else {d.id: d for d in deployments.load_registry()}
    for name, result in results.items():
        folder = registry[name].folder if registry else loader.STRATEGY_ROOT / name
        path = folder / "records" / (IBKR_POSITIONS if registry else SIM_POSITIONS)
        if not path.exists():
            continue
        rows = pd.read_csv(path, dtype={"instrument_id": str, "slot": str}, parse_dates=["session"])

        # Only the last snapshot after each close; one before a rebalance has a slot
        rows = rows[rows["slot"].isna() & (rows["session"] <= result.index[-1])]
        rows = rows[rows["taken_at"] == rows.groupby("session")["taken_at"].transform("max")]
        if rows.empty:
            continue
        rows = rows.assign(symbol=rows["instrument_id"].map(_symbols(rows["instrument_id"].unique())))
        value = rows.pivot_table(index="session", columns="symbol", values="market_value", aggfunc="sum").fillna(0.0)

        # The simulation always trades the capital of the config, a deployment has its own equity
        money = result["equity"].reindex(value.index).ffill() if registry else loader.load_strategy(name).paper["capital"]
        held[name] = value.div(money, axis=0) if registry else value / money

    return held


def position_changes(held):
    """
    Sessions on which a product was bought into or left, latest first; a roll into the next contract is not one.

    Parameters
    ----------
    held : pd.DataFrame
        One strategy of read_positions.

    Returns
    -------
    changes : list of tuple
        (session, symbols that came in, symbols that went out). The first saved session is never one.

    Examples
    --------
    >>> held = pd.DataFrame({"MES": [0.3, 0.3, 0.0], "MCL": [0.0, 0.0, 0.3]}, index=pd.date_range("2026-03-02", periods=3))
    >>> [(str(s.date()), new, old) for s, new, old in position_changes(held)]
    [('2026-03-04', ['MCL'], ['MES'])]
    """
    changes, before = [], None
    for session, row in held.iterrows():
        now = set(row.index[row != 0])
        if before is not None and now != before:
            changes.append((session, sorted(now - before), sorted(before - now)))
        before = now
    return changes[::-1]
