"""
figures.py - Return and risk figures of a scorecard, from an index that starts at any value.
"""

# A figure that needs more history than there is, is None and is printed as 数据不足: no return is annualized below one
# year (GIPS 2020, 2.A.12), and volatility and what is built on it need one year too.

# %%
# Imports
import numpy as np
import pandas as pd

from oxs.risk.post_trade.performance_metrics import BARS_PER_YEAR

# %%
# Constants

YEAR = 365

# Share of the worst sessions behind VaR and Expected Shortfall
TAIL = 0.05


# %%
# Returns

def monthly_returns(index):
    """
    Return per calendar month; the first and the last month can be incomplete.

    Parameters
    ----------
    index : pd.Series
        Value over time, first row = start. Index = pd.DatetimeIndex.

    Returns
    -------
    monthly : pd.Series
        Index = month (pd.PeriodIndex).

    Examples
    --------
    >>> days = pd.to_datetime(["2026-01-30", "2026-02-10", "2026-02-27", "2026-03-31"])
    >>> monthly_returns(pd.Series([1.0, 1.05, 1.1, 0.99], index=days)).round(4).to_dict()
    {Period('2026-02', 'M'): 0.1, Period('2026-03', 'M'): -0.1}
    """
    last = index.groupby(index.index.to_period("M")).last()
    monthly = last / last.shift(1, fill_value=index.iloc[0]) - 1
    if (index.index.to_period("M") == monthly.index[0]).sum() == 1:
        monthly = monthly.iloc[1:]
    return monthly


def period_return(index, start):
    """
    Return since the last value on or before a day.

    Parameters
    ----------
    index : pd.Series
        Value over time. Index = pd.DatetimeIndex.
    start : pd.Timestamp
        Day whose closing value is the base.

    Returns
    -------
    value : float or None
        None if the index starts later.
    """
    base = index[index.index <= start]
    return None if base.empty else float(index.iloc[-1] / base.iloc[-1] - 1)


def drawdowns(index, count=5):
    """
    The deepest falls from a peak, deepest first.

    Parameters
    ----------
    index : pd.Series
        Value over time. Index = pd.DatetimeIndex.
    count : int
        Most rows.

    Returns
    -------
    table : pd.DataFrame
        Index = row number, Columns = peak, trough, recovered (NaT = not yet), depth, days (peak to recovery or to now).

    Examples
    --------
    >>> days = pd.date_range("2026-01-01", periods=6)
    >>> table = drawdowns(pd.Series([1.0, 0.9, 1.0, 1.1, 0.88, 1.045], index=days))
    >>> table["depth"].round(4).tolist(), table["days"].tolist(), table["recovered"].isna().tolist()
    ([-0.2, -0.1], [2, 2], [True, False])
    """
    fall = index / index.cummax() - 1
    under, rows = fall < 0, []
    for _, part in fall[under].groupby((~under).cumsum()[under]):
        peak = index.index[index.index.get_loc(part.index[0]) - 1]
        after = index.index[index.index > part.index[-1]]
        recovered = after[0] if len(after) else pd.NaT
        rows.append([peak, part.idxmin(), recovered, float(part.min()),
                     ((recovered if len(after) else index.index[-1]) - peak).days])
    table = pd.DataFrame(rows, columns=["peak", "trough", "recovered", "depth", "days"])

    return table.sort_values("depth", kind="stable").head(count).reset_index(drop=True)


# %%
# Figures

def performance_figures(index):
    """
    Return and risk figures of one index.

    Parameters
    ----------
    index : pd.Series
        Value over time, first row = start. Index = pd.DatetimeIndex.

    Returns
    -------
    figures : dict of str to float or None
        cumulative, annual, mtd, ytd, one_year, volatility, volatility_3y (monthly returns), sharpe and sortino (risk-free
        rate 0), max_drawdown, drawdown (now), calmar, best_month, worst_month, positive_months, var, shortfall (one
        session, positive = loss). None if the history is too short.

    Examples
    --------
    >>> days = pd.bdate_range("2026-01-01", periods=4)
    >>> f = performance_figures(pd.Series([1.0, 1.1, 1.045, 1.1], index=days))
    >>> round(f["cumulative"], 4), round(f["max_drawdown"], 4), f["annual"], f["sharpe"]
    (0.1, -0.05, None, None)
    """
    daily, monthly, end = index.pct_change().iloc[1:], monthly_returns(index), index.index[-1]
    days = (end - index.index[0]).days
    full_year = days >= YEAR
    growth = float(index.iloc[-1] / index.iloc[0])
    fall = index / index.cummax() - 1
    f = {"cumulative": growth - 1, "annual": growth ** (YEAR / days) - 1 if full_year else None,
         "mtd": period_return(index, end.replace(day=1) - pd.Timedelta(days=1)),
         "ytd": period_return(index, pd.Timestamp(end.year - 1, 12, 31)),
         "one_year": period_return(index, end - pd.DateOffset(years=1)),
         "max_drawdown": float(fall.min()), "drawdown": float(fall.iloc[-1])}
    # A fund younger than the month or the year: since its start
    f["mtd"] = f["cumulative"] if f["mtd"] is None else f["mtd"]
    f["ytd"] = f["cumulative"] if f["ytd"] is None else f["ytd"]

    f.update(dict.fromkeys(["volatility", "volatility_3y", "sharpe", "sortino", "calmar", "best_month", "worst_month",
                            "positive_months", "var", "shortfall"]))
    if len(monthly):
        f.update(best_month=float(monthly.max()), worst_month=float(monthly.min()),
                 positive_months=float((monthly > 0).mean()))
    if full_year and daily.std() > 0:
        downside = float(np.sqrt((daily.clip(upper=0) ** 2).mean()))
        tail = daily.quantile(TAIL)
        f.update(volatility=float(daily.std() * np.sqrt(BARS_PER_YEAR)),
                 sharpe=float(daily.mean() / daily.std() * np.sqrt(BARS_PER_YEAR)),
                 sortino=float(daily.mean() / downside * np.sqrt(BARS_PER_YEAR)) if downside else None,
                 calmar=f["annual"] / -f["max_drawdown"] if f["max_drawdown"] else None,
                 var=float(-tail), shortfall=float(-daily[daily <= tail].mean()))
    if len(monthly) >= 36:
        f["volatility_3y"] = float(monthly.iloc[-36:].std() * np.sqrt(12))

    return f


def relative_figures(index, benchmark):
    """
    An index against its benchmark, from complete daily and monthly returns of both.

    Parameters
    ----------
    index, benchmark : pd.Series
        Values on the same days. Index = pd.DatetimeIndex.

    Returns
    -------
    figures : dict of str to float or None
        correlation, beta (daily), up_capture, down_capture (mean monthly return in the benchmark's rising or falling
        months, over the benchmark's). None below one year.
    """
    empty = dict.fromkeys(["correlation", "beta", "up_capture", "down_capture"])
    if (index.index[-1] - index.index[0]).days < YEAR:
        return empty
    r, b = index.pct_change().iloc[1:], benchmark.pct_change().iloc[1:]
    if not (r.std() > 0 and b.std() > 0):
        return empty
    rm, bm = monthly_returns(index), monthly_returns(benchmark)
    up, down = bm > 0, bm < 0

    return {"correlation": float(r.corr(b)), "beta": float(r.cov(b) / b.var()),
            "up_capture": float(rm[up].mean() / bm[up].mean()) if up.any() else None,
            "down_capture": float(rm[down].mean() / bm[down].mean()) if down.any() else None}


def money_weighted_return(flows, value, end):
    """
    Return of an investor's own money, which depends on when it was paid in: the rate that turns the flows into the value.

    Parameters
    ----------
    flows : list of tuple
        (day, amount) in USD: contributions positive, redemptions negative, the first a contribution.
    value : float
        Net value on the last day.
    end : date
        Last day.

    Returns
    -------
    rate : float or None
        Per year; over the whole period if it is shorter than a year. None if no rate fits.

    Examples
    --------
    >>> from datetime import date
    >>> round(money_weighted_return([(date(2024, 1, 1), 100.0)], 121.0, date(2025, 12, 31)), 4)
    0.1
    >>> round(money_weighted_return([(date(2026, 1, 1), 100.0)], 105.0, date(2026, 3, 1)), 4)
    0.05
    """
    # Final value of the flows at this yearly rate, minus the real value
    def gap(rate):
        return sum(cash * (1 + rate) ** ((end - day).days / YEAR) for day, cash in flows) - value

    days = (end - flows[0][0]).days
    low, high = -0.9999, 100.0
    if days <= 0 or gap(low) * gap(high) > 0:
        return None
    for _ in range(200):
        middle = (low + high) / 2
        low, high = (middle, high) if gap(low) * gap(middle) > 0 else (low, middle)

    return (1 + low) ** (days / YEAR) - 1 if days < YEAR else low
