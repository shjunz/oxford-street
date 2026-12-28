'''
backtest_run.py - One backtest run, started by hand by the Quant Developer:
python -m oxs.simulation backtest STRATEGY.

oxs.live never calls this module. The run
    1. loads the strategy (load_strategy accepts only paper.mode: paper)
    2. reads the public gold from config backtest_start (else the last
       lookback_sessions) to the last completed session, without connecting
       to IBKR: the data update downloads, the backtest only reads
    3. computes the weights and backtests them
    4. writes to records/
           {last_session}-backtest_IS-..._OOS-....pdf   the report, read by a
                                                        person before the strategy
                                                        goes to a real account
           backtest-returns.csv                         daily returns, compared with
                                                        the paper account by
                                                        python -m oxs.live performance
'''

# %%
# Imports

from datetime import datetime, timedelta, timezone

import exchange_calendars as xcals
import pandas as pd

from oxs.etl.gold import read_table
from oxs.simulation.backtest_returns import write_backtest_returns
from oxs.simulation.simulation_engine import simulate, simulation_costs
from oxs.strategy_loader.loader import load_strategy

# %%
# Constants

# Calendar days the gold may start after backtest_start without a warning (weekends, holidays)
START_SLACK_DAYS = 7

# %%
# Sessions

# Sessions that have already closed
def _completed_sessions(calendar, now, count):
    """
    The last `count` sessions that have closed by `now`.

    Parameters
    ----------
    calendar : str
        exchange_calendars name, e.g. "CMES".
    now : datetime
        Time zone aware time.
    count : int
        Number of sessions.

    Returns
    -------
    sessions : list of date
        Ascending.

    Examples
    --------
    Monday 2026-12-14 14:50 in Chicago: Monday's session is still trading.

    >>> _completed_sessions("CMES", datetime(2026, 12, 14, 20, 50, tzinfo=timezone.utc), 2)
    [datetime.date(2026, 12, 10), datetime.date(2026, 12, 11)]
    """

    cal = xcals.get_calendar(calendar)
    today = now.astimezone(timezone.utc).date()
    days = cal.sessions_in_range(today - timedelta(days=int(count * 1.6) + 30), today)
    sessions = [d.date() for d in days if cal.session_close(d) <= pd.Timestamp(now)][-count:]

    return sessions

# %%
# Run

# Backtest one strategy
def run_backtest(name, now=None):
    """
    Backtest a strategy up to the last completed session; write the report
    PDF and the daily returns to records/.

    Parameters
    ----------
    name : str
        Folder name under strategy/.
    now : datetime or None
        Time zone aware time of the run. None for the current time.

    Returns
    -------
    code : int
        0 if the report was written, 1 if there is no gold or fewer than 2
        sessions have positions.

    Examples
    --------
    Needs the public gold, so this call is not run here:

    >>> run_backtest("strategy_example")  # doctest: +SKIP
    strategy_example: backtest 2024-07-01 to 2026-12-11, 617 sessions
    report: strategy/strategy_example/records/2026-12-11-backtest_IS-20240701-20250630_OOS-20250731-20261211.pdf
    returns: strategy/strategy_example/records/backtest-returns.csv
    0
    """

    from oxs.simulation.simulation_report import backtest_report_name, write_backtest_report

    s = load_strategy(name)
    params = s.config["params"]

    # Gold only: data.fetch must not download through IB Gateway
    config = {**s.config, "data": {**(s.config.get("data") or {}), "download": False}}
    sessions = _completed_sessions(s.calendar, now or datetime.now(timezone.utc), int(s.config["lookback_sessions"]))
    last = sessions[-1]
    asked = s.config.get("backtest_start")
    start = pd.Timestamp(asked).date() if asked else sessions[0]
    data = s.data.fetch(config, start, last)
    if data is None or data.empty:
        print(f"{name}: no gold from {start} to {last}; run the data update first")
        return 1

    # Gold that does not cover the period gives a shorter backtest: say so
    first_bar, last_bar = data.index.min().date(), data.index.max().date()
    if first_bar > start + timedelta(days=START_SLACK_DAYS):
        print(f"{name}: WARNING gold starts {first_bar}, after {start}; run the data update for more history")
    if last_bar < last:
        print(f"{name}: WARNING gold ends {last_bar}, before the last session {last}; run the data update")
    for note in data.attrs.get("notes", []):
        print(f"{name}: WARNING {note}")

    # Weights and backtest, fills by paper.order_type, costs by config.yaml costs
    frame = s.weights.compute(data, params)
    order_type = s.paper.get("order_type", "market")
    limits = s.weights.limit_prices(data, params) if order_type == "limit" else None
    costs = simulation_costs(s.config, order_type, read_table("instrument")[0]) if s.config.get("costs") else None
    bt = simulate(data, frame, s.config["rebalance"]["days"], order_type, limits, costs)
    if len(bt) < 2:
        print(f"{name}: fewer than 2 sessions with positions; nothing written")
        return 1

    # Report and daily returns
    folder = s.folder / "records"
    folder.mkdir(exist_ok=True)
    report = write_backtest_report(folder / backtest_report_name(last_bar.isoformat(), bt, s.config.get("split")), s, bt)
    returns = write_backtest_returns(folder, bt)
    print(f"{name}: backtest {bt.index[0].date()} to {bt.index[-1].date()}, {len(bt)} sessions")
    print(f"report: {report.relative_to(s.folder.parents[1])}")
    print(f"returns: {returns.relative_to(s.folder.parents[1])}")

    return 0
