'''
workflow_ds.py - Daily simulation (Daily Sim) of a live strategy:
python -m oxs.simulation daily-sim STRATEGY --deployment ID --account ACCOUNT
--mode {paper,live}, once every session after the data update. One run per
deployment: the go-live session, the capital and the records/ are the
deployment's, so a paper and a live deployment of one strategy never share a
simulation. Without --deployment the strategy folder is used.

The run
    1. finds the go-live session: the first submitted rebalance in records/
    2. reads the public gold (no download, no IBKR) and computes the weights
       with today's code, like the backtest
    3. simulates from the go-live session on with the backtest's engine,
       holding nothing before it
    4. appends only the last completed session to records/
           sim-pnl.csv         P&L, same columns as strategy-pnl.csv, then
                               the cost assumptions and the run
           sim-positions.csv   positions at the close, same columns as
                               ibkr-positions.csv
       A session already in a file is never written again, so later changes
       of the code or the gold do not change the history.

`python -m oxs.live performance` compares these files with the live results;
it never runs the simulation.
'''

# %%
# Imports

import json
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import exchange_calendars as xcals
import pandas as pd

from oxs.etl.gold import read_table
from oxs.runtime import storage
from oxs.runtime.task import print_event
from oxs.runtime.timing import timed
from oxs.simulation.simulation_engine import simulate_detail, simulation_costs
from oxs.simulation.workflow.workflow_bt import _completed_sessions
from oxs.strategy_loader.loader import load_strategy

# %%
# Constants

# Files under strategy/{name}/records/; oxs/live/simulation_results.py reads the same names
SIM_PNL = "sim-pnl.csv"
SIM_POSITIONS = "sim-positions.csv"

# Columns of the two files
SIM_PNL_COLUMNS = ["session", "position_pnl", "trade_pnl", "commission", "pnl", "return",
                   "commission_per_contract", "slippage_ticks", "slippage", "data_as_of", "git_sha", "run_at"]
SIM_POSITION_COLUMNS = ["taken_at", "instrument_id", "session", "slot", "qty", "price", "multiplier", "market_value"]

# Time zone of run_at
NY = ZoneInfo("America/New_York")

# %%
# Deployment

# The deployment a simulation is compared with
@dataclass(frozen=True)
class SimDeployment:
    """
    What a daily simulation needs of a deployment. It comes from the command
    line, which infra/compute_stack.py writes from strategy/deployments.yaml:
    this package does not import oxs.live.

    Attributes
    ----------
    id, strategy, account : str
        Deployment id, strategy folder name and account name.
    mode : {"paper", "live"}
        Kind of account.
    folder : Path
        Folder of its records/ and _meta/.
    capital : float or None
        Capital in USD; None for config.yaml paper.capital.
    """

    id: str
    strategy: str
    account: str
    mode: str
    folder: Path
    capital: float | None = None

# %%
# Records

# Go-live session
def _go_live(folder):
    """
    Execution session of the strategy's first submitted rebalance.

    Parameters
    ----------
    folder : Path
        The strategy's records/ folder.

    Returns
    -------
    session : date or None
        None if no rebalance has been submitted yet.

    Examples
    --------
    >>> import tempfile
    >>> from pathlib import Path
    >>> folder = Path(tempfile.mkdtemp())
    >>> for day, status in [("2026-12-11", "dry_run"), ("2026-12-14", "submitted"), ("2026-12-15", "partial")]:
    ...     _ = (folder / f"{day}T1445-rebalance.json").write_text(
    ...         json.dumps({"status": status, "exec_session": day}))
    >>> _go_live(folder)
    datetime.date(2026, 12, 14)
    """

    records = [json.loads(p.read_text()) for p in folder.glob("*-rebalance.json")]
    days = [date.fromisoformat(r["exec_session"]) for r in records if r.get("status") in ("submitted", "partial")]

    return min(days) if days else None

# One session's rows at the end of a file
def _append_session(path, rows, session):
    """
    Append rows unless the file already has the session. Rows already there
    are kept byte for byte.

    Parameters
    ----------
    path : Path
        CSV file with a session column.
    rows : pd.DataFrame
        New rows, all of `session`.
    session : date
        Session of the rows.

    Returns
    -------
    written : bool
        False if the session was already there.

    Examples
    --------
    >>> import tempfile
    >>> from pathlib import Path
    >>> path = Path(tempfile.mkdtemp()) / SIM_PNL
    >>> row = pd.DataFrame({"session": ["2026-12-14"], "pnl": [349.0]})
    >>> _append_session(path, row, date(2026, 12, 14)), _append_session(path, row, date(2026, 12, 14))
    (True, False)
    >>> print(path.read_text().strip())
    session,pnl
    2026-12-14,349.0
    """

    before = path.read_text() if path.exists() else ""
    if before and session.isoformat() in set(pd.read_csv(path, dtype={"session": str})["session"]):
        return False
    storage.save(path, before + rows.to_csv(index=False, header=not before, lineterminator="\n"),
                 "oxs.simulation.workflow.workflow_ds")

    return True

# Simulated P&L before a session
def _earlier_pnl(path, session):
    """
    Simulated P&L of the sessions before `session`, summed.

    Parameters
    ----------
    path : Path
        records/sim-pnl.csv.
    session : date
        Session being simulated.

    Returns
    -------
    total : float
        Sum of the pnl column before `session` in USD; 0.0 without the file.

    Examples
    --------
    >>> import tempfile
    >>> from pathlib import Path
    >>> path = Path(tempfile.mkdtemp()) / SIM_PNL
    >>> pd.DataFrame({"session": ["2026-12-11", "2026-12-14"], "pnl": [300.0, 50.0]}).to_csv(path, index=False)
    >>> _earlier_pnl(path, date(2026, 12, 14))
    300.0
    """

    if not path.exists():
        return 0.0
    rows = pd.read_csv(path, usecols=["session", "pnl"])
    total = float(rows.loc[rows["session"] < session.isoformat(), "pnl"].sum())

    return total


# %%
# Rows

# sim-pnl.csv row
def _pnl_row(split, session, capital, data_as_of, git_sha, run_at, costs=None, equity=None):
    """
    The session's simulated P&L.

    Parameters
    ----------
    split : pd.Series
        The session's row of simulate_detail's split: position, trade,
        commission and slippage.
    session : date
        Session.
    capital : float
        Capital the session is sized on in USD: paper.capital, or the
        simulated strategy equity when paper.reinvest is true.
    data_as_of : str
        Time the gold was read.
    git_sha : str
        Commit of the running code.
    run_at : datetime
        Time of the run, New York time.
    costs : dict or None
        Output of simulation_costs. None for no costs, written as 0.
    equity : float or None
        Simulated strategy equity before the session in USD: paper.capital
        plus the earlier simulated P&L. The return is P&L / equity. None
        for `capital`.

    Returns
    -------
    row : pd.DataFrame
        One row, Columns = SIM_PNL_COLUMNS.

    Examples
    --------
    >>> run_at = datetime(2026, 12, 14, 18, 30, 12, tzinfo=NY)
    >>> split = pd.Series({"position": 0.004, "trade": -0.0005, "commission": 0.0, "slippage": 0.0})
    >>> row = _pnl_row(split, date(2026, 12, 14), 100_000,
    ...                "2026-12-14T23:30:00+00:00", "c7cdd1a", run_at)
    >>> row[["position_pnl", "trade_pnl", "commission", "pnl", "return"]].iloc[0].tolist()
    [400.0, -50.0, 0.0, 350.0, 0.0035]
    >>> row = _pnl_row(split, date(2026, 12, 14), 100_000,
    ...                "2026-12-14T23:30:00+00:00", "c7cdd1a", run_at, equity=125_000)
    >>> float(row["return"].iloc[0])
    0.0028
    """

    position, trade, commission, slippage = (float(split[c]) * capital
                                             for c in ("position", "trade", "commission", "slippage"))
    pnl = position + trade - commission
    assumed = costs or {"commission_per_contract": 0.0, "slippage_ticks": 0.0}
    row = [session.isoformat(), round(position, 6), round(trade, 6), round(commission, 6), round(pnl, 6),
           round(pnl / (equity or capital), 12), float(assumed["commission_per_contract"]), float(assumed["slippage_ticks"]),
           round(slippage, 6), data_as_of, git_sha, run_at.isoformat(timespec="seconds")]

    return pd.DataFrame([row], columns=SIM_PNL_COLUMNS)

# sim-positions.csv rows
def _position_rows(weights, closes, multipliers, session, capital, taken_at):
    """
    The positions at the session's close, in contracts of the continuous
    future, not rounded. A member without a position has qty 0.

    Parameters
    ----------
    weights : pd.Series
        Weight held per member.
    closes : pd.Series
        Close per member.
    multipliers : dict of str to float
        Contract multiplier per member.
    session : date
        Session.
    capital : float
        config.yaml paper.capital in USD.
    taken_at : pd.Timestamp
        Close of the session, UTC.

    Returns
    -------
    rows : pd.DataFrame
        One row per member with a close, Columns = SIM_POSITION_COLUMNS.

    Raises
    ------
    ValueError
        If a member held has no close or multiplier.

    Examples
    --------
    >>> rows = _position_rows(pd.Series({"CONTFUT:MES:CME": 0.3}), pd.Series({"CONTFUT:MES:CME": 6000.0}),
    ...                       {"CONTFUT:MES:CME": 5.0}, date(2026, 12, 14), 100_000,
    ...                       pd.Timestamp("2026-12-14 22:00", tz="UTC"))
    >>> rows["taken_at"].tolist(), rows["qty"].tolist(), rows["market_value"].tolist()
    (['2026-12-14T22:00:00Z'], [1.0], [30000.0])
    """

    stamp = taken_at.strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = []
    for member, weight in weights.items():
        price, multiplier, weight = float(closes[member]), multipliers.get(member), float(weight)
        if not price > 0 or not multiplier:
            if weight:
                raise ValueError(f"{member}: no close or multiplier on {session}")
            continue
        rows.append([stamp, member, session.isoformat(), None, weight * capital / (price * multiplier),
                     price, multiplier, round(weight * capital, 2)])

    return pd.DataFrame(rows, columns=SIM_POSITION_COLUMNS)

# %%
# Run

# Simulate one session of one strategy
def run_daily_sim(name, session=None, now=None, deployment=None):
    """
    Simulate a live strategy and append one session to sim-pnl.csv and
    sim-positions.csv.

    Parameters
    ----------
    name : str
        Folder name under strategy/.
    session : date or None
        Completed session to write, to catch up a missed day with today's
        code and gold. None for the last completed session.
    now : datetime or None
        Time zone aware time of the run. None for the current time.
    deployment : SimDeployment or None
        Deployment whose records/ and capital are used. None for the strategy
        folder and config.yaml paper.capital.

    Returns
    -------
    code : int
        0 if the session is in both files or the strategy is not live yet, 1
        if the session cannot be simulated.

    Examples
    --------
    Needs the public gold, so this call is not run here:

    >>> run_daily_sim("strategy_example")  # doctest: +SKIP
    strategy_example: daily sim 2026-12-14, P&L 349 USD (0.12%)
    0
    """

    s = load_strategy(name)
    now = now or datetime.now(timezone.utc)
    folder = Path(deployment.folder if deployment is not None else s.folder) / "records"
    live_since = _go_live(folder)
    if live_since is None:
        print(f"{name}: not live yet (no submitted rebalance in records/); nothing to simulate")
        return 0

    # Session to write, and the history its weights need before the go-live session
    lookback = int(s.config["lookback_sessions"])
    completed = _completed_sessions(s.calendar, now, (now.date() - live_since).days + lookback + 10)
    session = session or completed[-1]
    if session not in completed:
        print(f"{name}: {session} is not a completed session")
        return 1
    if session < live_since:
        print(f"{name}: {session} is before the go-live session {live_since}; nothing to simulate")
        return 0
    before = [d for d in completed if d < live_since]

    # Gold up to the session, weights and simulation, as in the backtest
    config = {**s.config, "data": {**(s.config.get("data") or {}), "download": False}}
    with timed("DS1.3 gold"):
        data = s.data.fetch(config, before[-lookback:][0], session)
    day = pd.Timestamp(session)
    if data is None or data.empty or day not in data.index:
        print(f"{name}: no gold for {session}; run the data update first")
        return 1
    params = s.config["params"]
    order_type = s.paper.get("order_type") or "market"
    with timed("DS1.4 weights"):
        weights = s.weights.compute(data, params)
        limits = s.weights.limit_prices(data, params) if order_type == "limit" else None
    for note in data.attrs.get("notes", []):
        print(f"{name}: WARNING {note}")
    with timed("DS1.5 simulation"):
        instruments, _ = read_table("instrument")
        costs = simulation_costs(s.config, order_type, instruments)
        _, split, held = simulate_detail(data, weights, s.config["rebalance"]["days"], order_type, limits, live_since,
                                         costs)

    # Nothing filled yet: a P&L of 0 and no positions
    split = split.loc[day] if day in split.index else pd.Series(0.0, index=split.columns)
    held = held.loc[day] if day in held.index else pd.Series(0.0, index=data["close"].columns)

    # Equity before the session: capital plus the earlier simulated P&L; sized on it when reinvesting
    capital = float((deployment.capital if deployment is not None else None) or s.paper["capital"])
    equity = capital + _earlier_pnl(folder / SIM_PNL, session)
    if not equity > 0:
        print(f"{name}: simulated equity before {session} is not positive; nothing to simulate")
        return 1
    if s.paper.get("reinvest", False):
        capital = equity

    # Positions first: a P&L row without its positions could not be attributed
    multipliers = dict(zip(instruments["instrument_id"].astype(str), instruments["multiplier"].astype(float)))
    close = xcals.get_calendar(s.calendar).session_close(day)
    positions = _position_rows(held, data["close"].loc[day], multipliers, session, capital, close)
    data_as_of = data.attrs.get("data_as_of") or now.astimezone(timezone.utc).isoformat(timespec="seconds")
    pnl = _pnl_row(split, session, capital, data_as_of, storage.code_version(), now.astimezone(NY), costs, equity)
    with timed("DS2 save"):
        written = [_append_session(folder / SIM_POSITIONS, positions, session),
                   _append_session(folder / SIM_PNL, pnl, session)]
    if not any(written):
        print(f"{name}: {session} already simulated, left unchanged")
        return 0
    ids = ({"deployment": deployment.id, "account": deployment.account, "trading_mode": deployment.mode}
           if deployment is not None else {})
    row = pnl.iloc[0]
    print_event("daily_sim", {"strategy": name, **ids, "session": session, "capital": capital,
                              **{k: float(row[k]) for k in ("pnl", "commission", "slippage")},
                              "sim_return": float(row["return"])})
    print(f"{name}: daily sim {session}, P&L {pnl['pnl'].iloc[0]:,.0f} USD ({pnl['return'].iloc[0]:.2%})")

    return 0
