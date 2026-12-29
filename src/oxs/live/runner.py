'''
runner.py - Paper-trading commands for one strategy, called by __main__.py.

Commands:
    rebalance    check and plan the orders that move the account to
                 the target weights; dry run by default, --submit sends them.
                 The first run on an empty account is the initial build.
    status       print the account, positions and the last week's orders
    performance  post-trade, after the close: reconcile the previous round
                 (latest order status, cancel what is still open), then fills
                 of the submitted orders and live results, as the live report
                 PDF in records/; a paper account is also compared with the
                 returns saved by the last `python -m oxs.simulation backtest` run.
                 Also writes strategy-pnl.csv and, for the sessions the daily
                 simulation has saved, performance-attribution.csv; keeps the
                 closing prices in ibkr-closes.csv, so IBKR is asked only for
                 recent sessions
    halt         cancel all open orders; with flatten=True also close every
                 position (the CLI's `flatten` command)
    history      strategy lifetime: the live P&L of every deployment of a
                 strategy, only over the periods each one ran

Every command runs for one deployment (oxs.live.deployments): the account and
capital come from strategy/deployments.yaml, the records are the deployment's
records/, the client_order_ids start with the deployment id. A --submit run
sends nothing unless the deployment is active, inside its period, and the
account fence names it (stale deployment protection).

Timing of rebalance (config.yaml rebalance: days + times; EventBridge starts
one --submit run per time):
    exec session      = the session trading now (CME Globex: 17:00 to 16:00
                        Chicago time), or the next one if the market is closed
    signal session    = the session before the execution session; `days`
                        applies to it (M: the last session of a month, so the
                        orders go out in the first session of the next month)
    slot              = one of the rebalance times in the execution session;
                        its orders' client_order_id carry {exec_session}T{HHMM}
    data              = the public gold as of the run: bars up to the signal
                        session, plus the execution session's bar so far if
                        IBKR has one; the weights of the last row are traded
    orders            = whole futures contracts of each member's dated
                        contract (rolled paper.roll_days sessions before its
                        last trade date), as config.yaml paper.order_type:
                        market (fills when sent) or limit (at the strategy's
                        weights.limit_prices); CME takes no moc orders
No command here runs a backtest: that is oxs.simulation, started by hand.
A paper and a real account would run the same steps.

rebalance runs these steps in order; a failure in step 4 or 5 blocks the run
(no orders) and goes straight to step 6:

    Step 1: Pick the sessions and the slot.
        The execution session is the session trading now, otherwise the next
        one. The signal session is the session before it. The slot is the
        rebalance time this run belongs to: a scheduled --submit run must
        start within rebalance.window_minutes after one; a dry run or --force
        takes the latest time already passed (else the first). A dry run
        with --asof uses the given day as the signal session, the next
        session as the execution session and its first slot.

    Step 2: Stop early if there is nothing to do.
        With --submit, stop if no slot is due now. Then stop if the signal
        session is not a rebalance day under rebalance.days (e.g. M only
        trades after the last session of a month). --force skips both.

    Step 3: Compute the weights.
        The strategy's data.py updates the public gold and reads it up to the
        execution session (--asof: the signal session); its weights.py
        computes the target weight of every member on every session. With
        config.yaml drawdown, the live drawdown up to the signal session
        (records/strategy-pnl.csv, written by `performance`) can scale all
        weights down before the checks. If that file does not reach the
        signal session (e.g. the scheduled performance failed), a --submit
        run first runs `performance` once (PF1–PF9); the run is blocked if
        performance fails or the file still does not reach it, and a dry run
        is blocked without running it. With config.yaml paper.reinvest, the
        orders, turnover and margin of the round are sized on the strategy
        equity after the signal session (paper.capital plus all live P&L, from
        the same file and with the same catch-up) instead of paper.capital.

    Step 4: Pre-trade (oxs.risk.pre_trade): previous round, account, checks.
        Reconcile the previous round: the latest status of this strategy's
        orders from earlier slots and sessions and, with --submit and
        paper.enabled, cancel the ones still open (a dry run only reports
        them). Pick each member's dated contract from the gold instrument
        table, then read the account, positions, trading permissions and
        latest prices of those contracts and of the ones held. Block the run
        if the data does not reach the signal session, a weight breaks the
        limits in config.yaml paper, a member has no contract to trade, the
        account is not usable, or an earlier order is still open after the
        cancel. The previous round's unfilled ratio is only recorded.

    Step 5: Orders (oxs.execution), then the pre-trade order checks.
        Drop members whose contract cannot be traded, then compare target and
        current contracts and plan whole-contract buy and sell orders; an
        older contract of a member is closed as a roll. For limit orders, put
        the strategy's limit price on each order (scaled from the continuous
        future to the contract, on the tick grid). Ask IBKR for the margin
        of the orders with what-if orders. Block the run if an order has no
        limit price, the orders break the limits (count, notional,
        turnover), IBKR refuses an order, or the margin after the orders is
        above paper.limits.max_margin * capital or the equity. With
        config.yaml costs, the estimated cost of the orders is recorded; it
        blocks nothing.

    Step 6: Dry run or blocked: write records/{exec_session}T{HHMM}-rebalance.json
        (mode dry_run or submit, status dry_run or blocked) and stop.

    Step 7: Submit the orders (oxs.execution, --submit only).
        Check that config.yaml `paper.enabled` is true, the market is open,
        and, for moc orders, there are more than `moc_cutoff_minutes` before
        the close. Skip orders already sent for this slot (same
        client_order_id, or an order on the same contract still open), so
        running twice never trades twice; an order the broker rejected or
        cancelled unfilled is sent again. Send the rest
        as paper.order_type orders; retry a temporary error up to
        paper.submit_retries times, after checking the order did not arrive.
        Write records/{exec_session}T{HHMM}-rebalance.json. The after-close
        `performance` command reads it.

Post-trade (oxs.risk.post_trade) is not part of rebalance: limit orders may
still be working after this run ends. Schedule `performance` after the close.
'''

# %%
# Imports

import json
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from oxs import risk
from oxs.execution import (execution_contract_info, execution_estimate_costs, execution_limit_prices,
                           execution_pick_slot, execution_plan_orders, execution_rebalance_label, execution_rebalance_sessions,
                           execution_remove_invalid_assets, execution_schedule, execution_session_slots,
                           execution_submit, execution_submit_gate, execution_trade_contracts,
                           execution_turnover)
from oxs.live.backtest_returns import read_backtest_returns
from oxs.live.brokers import make_broker
from oxs.broker_interface.base import is_strategy_order, order_id_parts, session_closed, session_hours
from oxs.live.deployments import (HOLDING, SCHEDULED, SETTLEMENT, bind_deployment, claim_account, config_version,
                                  fence_failures, load_registry, release_account, trading_failures)
from oxs.live.simulation_results import read_simulation
from oxs.risk.post_trade.performance_metrics import BARS_PER_YEAR
from oxs.runtime import storage
from oxs.runtime.task import print_event, print_metric
from oxs.runtime.timing import timed
from oxs.strategy_loader import loader
from oxs.strategy_loader.loader import load_strategy

# %%
# Constants

# Time zone of run_at in the run record
NY = ZoneInfo("America/New_York")

# Days of orders the previous-round reconciliation reads; covers a monthly rebalance
PREVIOUS_ROUND_DAYS = 40

# Run record statuses of a run that sent orders
SENT_STATUSES = ("submitted", "partial")

# Files performance writes to records/, recomputed on every run
STRATEGY_PNL = "strategy-pnl.csv"
ATTRIBUTION = "performance-attribution.csv"

# Closing prices performance keeps in records/, extended on every run
CLOSES = "ibkr-closes.csv"

# OXS P&L against the IBKR account equity, rewritten by every performance run
RECONCILIATION = "ibkr-reconciliation.csv"

# Lifetime P&L of a strategy over all its deployments, written by history to the strategy's records/
LIFETIME_PNL = "lifetime-pnl.csv"

# Days before a contract's last kept close that are asked again, in case
# IBKR revised a bar after it was kept
CLOSE_OVERLAP_DAYS = 5

# %%
# Helpers

# Command line date
def parse_date(text):
    """
    Parse a YYYY-MM-DD command line date.

    Parameters
    ----------
    text : str or None
        Date text.

    Returns
    -------
    day : date or None
        None if `text` is empty.

    Examples
    --------
    >>> parse_date("2024-12-31")
    datetime.date(2024, 12, 31)
    >>> parse_date(None) is None
    True
    """

    day = datetime.strptime(text, "%Y-%m-%d").date() if text else None

    return day

# Strategy of a command, bound to its deployment
def _load(name, deployment=None):
    """
    Load a strategy and bind it to its deployment (oxs.live.deployments.bind_deployment).

    Parameters
    ----------
    name : str
        Folder name under strategy/.
    deployment : str or None
        Deployment id; None for the strategy's only running deployment.

    Returns
    -------
    strategy : Strategy
        The bound strategy.
    """

    return bind_deployment(load_strategy(name), deployment)

# Ids every log line and record of a run carries
def _ids(strategy):
    """
    Strategy, deployment and account of a bound strategy.

    Parameters
    ----------
    strategy : Strategy
        The bound strategy.

    Returns
    -------
    ids : dict
        strategy, deployment, account.

    Examples
    --------
    >>> _ids(_load("strategy_example"))
    {'strategy': 'strategy_example', 'deployment': 'strategy_example', 'account': 'STRATEGY_EXAMPLE'}
    """

    return {"strategy": strategy.name, "deployment": strategy.owner, "account": strategy.paper.get("account")}

# Rebalance round of a record
def _round_key(record):
    """
    {exec_session}T{HHMM} of a run record: the prefix of its order ids and
    file names.

    Parameters
    ----------
    record : dict
        The run record: exec_session and slot.

    Returns
    -------
    key : str
        e.g. "2026-12-14T1445".

    Examples
    --------
    >>> _round_key({"exec_session": "2026-12-14", "slot": "14:45"})
    '2026-12-14T1445'
    """

    key = f"{record['exec_session']}T{record['slot'].replace(':', '')}"

    return key

# Run record
def _write_record(strategy, record):
    """
    Write the run record to records/{exec_session}T{HHMM}-rebalance.json. A
    dry run and a --submit run of the same slot use the same name; `mode`
    inside tells them apart. Only a run that sent orders overwrites the
    record of one that did: a later dry run or blocked --submit run of the
    same slot leaves it, since performance finds the first live trade from it.

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy.
    record : dict
        The run record.

    Returns
    -------
    path : Path or None
        The written file, None if a submitted record was kept.

    Examples
    --------
    >>> import tempfile
    >>> from dataclasses import replace
    >>> from pathlib import Path
    >>> folder = Path(tempfile.mkdtemp()) / "strategy" / "demo"
    >>> folder.mkdir(parents=True)
    >>> demo = replace(load_strategy("strategy_example"), name="demo", folder=folder)
    >>> record = {"mode": "submit", "signal_session": "2026-12-11",
    ...           "exec_session": "2026-12-14", "slot": "14:45", "run_at": "2026-12-14T15:45:00-05:00",
    ...           "status": "submitted", "failures": [], "notes": [],
    ...           "targets": {"CONTFUT:MES:CME": 0.3}, "orders": [], "submitted": []}
    >>> _write_record(demo, record).name
    record: strategy/demo/records/2026-12-14T1445-rebalance.json
    '2026-12-14T1445-rebalance.json'

    A later dry run for the same slot keeps the submitted record:

    >>> _write_record(demo, {**record, "mode": "dry_run", "status": "dry_run"}) is None
    record not written: strategy/demo/records/2026-12-14T1445-rebalance.json is a submitted run
    True

    So does a blocked --submit run:

    >>> _write_record(demo, {**record, "status": "blocked"}) is None
    record not written: strategy/demo/records/2026-12-14T1445-rebalance.json is a submitted run
    True
    """

    folder = strategy.records
    path = folder / f"{_round_key(record)}-rebalance.json"
    shown = path.relative_to(strategy.folder.parents[1])
    if record["status"] not in SENT_STATUSES and path.exists():
        if json.loads(path.read_text()).get("status") in SENT_STATUSES:
            print(f"record not written: {shown} is a submitted run")
            return None
    with timed("RB15 run record"):
        storage.save(path, json.dumps(record, indent=2, default=str), "oxs.live.runner")
    print(f"record: {shown}")
    ids = _ids(strategy)
    if record["mode"] == "submit":
        print_metric(strategy.name, "RebalanceFailed", record["status"] in ("blocked", "partial"),
                     ids["deployment"], ids["account"])
    previous = record.get("previous_round") or {}
    targets, submitted = record.get("targets") or {}, record.get("submitted") or []
    print_event("rebalance", {
        **ids, "mode": record["mode"], "status": record["status"], "exec_session": record["exec_session"],
        "slot": record["slot"], "targets": len(targets), "gross": sum(abs(v) for v in targets.values()),
        "orders": len(record.get("orders") or []), "submitted": len(submitted),
        "rejected": sum(str(x.get("status", "")).startswith("rejected") for x in submitted),
        "turnover": record.get("turnover"), "failures": record.get("failures") or [],
        "drawdown": (record.get("drawdown") or {}).get("drawdown"),
        "drawdown_scale": (record.get("drawdown") or {}).get("scale"),
        "margin_change": (record.get("margin") or {}).get("init_change"),
        "cost_estimate": record.get("cost_estimate"),
        "previous_unfilled": previous.get("unfilled_ratio"), "config_version": record.get("config_version")})

    return path

# %%
# Rebalance Steps

# Step 1: signal and execution sessions
def _pick_sessions(clock, sessions, asof, submit):
    """
    Signal session t and execution session t+1.

    Parameters
    ----------
    clock : MarketClock
        Market clock.
    sessions : list of date
        Trading sessions around today.
    asof : date or None
        Past signal session for a dry run. None for today's run.
    submit : bool
        True if orders will be sent.

    Returns
    -------
    signal, exec_session : date
        Signal session t and execution session t+1.

    Examples
    --------
    >>> from datetime import date
    >>> sessions = [date(2024, 12, 27), date(2024, 12, 30), date(2024, 12, 31), date(2025, 1, 2)]
    >>> from types import SimpleNamespace as Clock
    >>> open_clock = Clock(timestamp=datetime(2024, 12, 31, 10, 0, tzinfo=NY), is_open=True,
    ...                    next_open=datetime(2025, 1, 2, 9, 30, tzinfo=NY),
    ...                    next_close=datetime(2024, 12, 31, 16, 0, tzinfo=NY))

    Market open on 2024-12-31: execute today, signal is the session before.

    >>> _pick_sessions(open_clock, sessions, None, submit=False)
    (datetime.date(2024, 12, 30), datetime.date(2024, 12, 31))

    Dry run for a past signal session:

    >>> _pick_sessions(open_clock, sessions, date(2024, 12, 27), submit=False)
    (datetime.date(2024, 12, 27), datetime.date(2024, 12, 30))
    """

    # Dry run for a past signal session
    if asof is not None:
        if submit:
            raise ValueError("--asof is for dry runs only; --submit always trades today's session")
        if asof not in sessions:
            raise ValueError(f"{asof} is not a trading session")
        exec_session = next(d for d in sessions if d > asof)
        return asof, exec_session

    # The session trading now, else the next one; signal is the session before
    now = clock.timestamp.astimezone(NY)
    exec_session = getattr(clock, "session", None) or (now.date() if clock.is_open
                                                       else clock.next_open.astimezone(NY).date())
    signal = max(d for d in sessions if d < exec_session)

    return signal, exec_session

# Step 1: the rebalance slot of this run
def _pick_slot(strategy, clock, exec_session, scheduled):
    """
    The rebalance slot of this run in the execution session.

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy: config rebalance, calendar and timezone.
    clock : MarketClock
        Market clock.
    exec_session : date
        Execution session.
    scheduled : bool
        True for a --submit run without --force: only a slot due now counts.

    Returns
    -------
    slot : str or None
        "HH:MM"; None if no slot is due (scheduled) or the session has none.

    Examples
    --------
    >>> from datetime import date
    >>> from types import SimpleNamespace as Clock
    >>> s = load_strategy("strategy_example")
    >>> ct = ZoneInfo("America/Chicago")
    >>> clock = Clock(timestamp=datetime(2026, 12, 14, 14, 35, tzinfo=ct))
    >>> _pick_slot(s, clock, date(2026, 12, 14), scheduled=True)
    '14:30'
    >>> clock = Clock(timestamp=datetime(2026, 12, 14, 15, 30, tzinfo=ct))
    >>> _pick_slot(s, clock, date(2026, 12, 14), scheduled=True) is None
    True
    >>> _pick_slot(s, clock, date(2026, 12, 14), scheduled=False)
    '15:00'
    """

    rebalance = strategy.config["rebalance"]
    open_, close = session_hours(exec_session, strategy.calendar)
    slots = execution_session_slots(rebalance, exec_session, open_, close, strategy.timezone)
    picked = execution_pick_slot(slots, clock.timestamp, rebalance["window_minutes"], scheduled)
    slot = picked[0] if picked else None

    return slot

# Step 3: data -> weights of every session
def _strategy_weights(strategy, sessions, signal, end):
    """
    Fetch the data and compute the weights of every session.

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy.
    sessions : list of date
        Trading sessions around the signal session.
    signal : date
        Signal session; lookback_sessions counts back from it.
    end : date
        Last session to read: the execution session, whose bar so far is
        used if the gold has one (--asof: the signal session).

    Returns
    -------
    data : pd.DataFrame
        Output of data.fetch.
    frame : pd.DataFrame or None
        Output of weights.compute, None if there is no data.

    Examples
    --------
    >>> from datetime import date
    >>> from dataclasses import replace
    >>> from types import SimpleNamespace as Module
    >>> sessions = [date(2026, 12, 10), date(2026, 12, 11), date(2026, 12, 14)]
    >>> prices = pd.DataFrame({"CONTFUT:MES:CME": [7053.0, 7068.75]},
    ...                       index=pd.to_datetime(["2026-12-10", "2026-12-11"]))
    >>> s = load_strategy("strategy_example")
    >>> demo = replace(s, config={**s.config, "lookback_sessions": 2},
    ...                data=Module(fetch=lambda config, start, end: prices),
    ...                weights=Module(compute=lambda data, params: data * 0 + 0.3))
    >>> data, frame = _strategy_weights(demo, sessions, date(2026, 12, 11), date(2026, 12, 14))
    >>> frame.shape
    (2, 1)
    """

    # Data for the last lookback_sessions sessions up to the signal session, and the execution session so far
    lookback = int(strategy.config["lookback_sessions"])
    start = sessions[max(0, sessions.index(signal) - lookback + 1)]
    with timed("RB3–RB4 data"):
        data = strategy.data.fetch(strategy.config, start, end)
    if data is None or len(data) == 0:
        return data, None

    with timed("RB5 weights"):
        frame = strategy.weights.compute(data, strategy.config["params"])

    return data, frame

# Step 4: pre-trade checks on the data and the last row's weights
def _signal_weights(strategy, data, frame, signal, exec_session=None, scale=1.0):
    """
    Check the data, take the last row's non-zero weights and check them. The
    last row is the signal session, or the execution session's bar so far.

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy.
    data : pd.DataFrame
        Output of data.fetch.
    frame : pd.DataFrame or None
        Output of weights.compute.
    signal : date
        Signal session, the session before the execution session.
    exec_session : date or None
        Execution session; None allows only the signal session as last row.
    scale : float
        Factor on every weight before the check (_drawdown_scale).

    Returns
    -------
    weights : pd.Series
        Non-zero target weights of the last row.
    failures : list of str
        Data and weights check failures.

    Examples
    --------
    >>> from datetime import date
    >>> from dataclasses import replace
    >>> prices = pd.DataFrame({"CONTFUT:MES:CME": [7053.0, 7068.75], "CONTFUT:MGC:COMEX": [3745.8, 3743.7]},
    ...                       index=pd.to_datetime(["2026-12-10", "2026-12-11"]))
    >>> s = load_strategy("strategy_example")
    >>> weights, failures = _signal_weights(s, prices, prices * 0 + 0.3, date(2026, 12, 11))
    >>> weights.to_dict(), failures
    ({'CONTFUT:MES:CME': 0.3, 'CONTFUT:MGC:COMEX': 0.3}, [])

    Data that stops before the signal session blocks the run:

    >>> _signal_weights(s, prices, prices * 0 + 0.3, date(2026, 12, 14))[1]
    ['stale data: last session 2026-12-11, expected 2026-12-14']
    """

    failures = risk.risk_input_data(data, signal, exec_session)
    if failures:
        return pd.Series(dtype=float), failures

    last = pd.Timestamp(data.index.max())
    if frame is None or last not in frame.index:
        return pd.Series(dtype=float), [f"weights have no row for {last.date()}"]
    weights = frame.loc[last].dropna() * scale
    weights = weights[weights != 0]
    failures = risk.risk_weights(weights, strategy.paper["limits"])

    return weights, failures

# Step 4: live returns up to the signal session
def _live_returns(path, signal, capital):
    """
    Live daily returns of records/strategy-pnl.csv up to the signal session:
    each session's P&L over the equity before it (risk_strategy_returns).

    Parameters
    ----------
    path : Path
        records/strategy-pnl.csv.
    signal : date
        Signal session.
    capital : float
        Capital in USD before the first session (paper.capital).

    Returns
    -------
    returns : pd.Series or None
        Return per session up to `signal`. None if the file does not reach it.
    gap : str or None
        Why the file does not reach the signal session.
    """

    if not path.exists():
        return None, f"no records/{STRATEGY_PNL}"
    pnl = pd.read_csv(path, index_col="session", parse_dates=["session"])["pnl"].astype(float).sort_index()
    returns = risk.risk_strategy_returns(pnl, capital)
    returns = returns[returns.index <= pd.Timestamp(signal)]
    if pd.Timestamp(signal) not in returns.index:
        last = returns.index[-1].date() if len(returns) else "before it"
        return None, f"records/{STRATEGY_PNL} ends {last}, expected {signal}"

    return returns, None

# Step 4: live returns, running performance once if the file is behind
def _live_returns_caught_up(strategy, broker, signal, catch_up, use):
    """
    Live daily returns up to the signal session for the drawdown rule or the
    reinvested capital. If records/strategy-pnl.csv does not reach the
    signal session and `catch_up` is set, `performance` runs once first
    (PF1–PF9), e.g. after the scheduled one failed.

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy: paper.capital and records/strategy-pnl.csv.
    broker : Broker
        The strategy's broker, asked for fills only if the file is missing.
    signal : date
        Signal session.
    catch_up : bool
        True to run `performance` when the file is behind (--submit runs;
        a dry run changes nothing, and performance cancels open orders).
    use : str
        What the returns are for, e.g. "drawdown"; starts each failure.

    Returns
    -------
    returns : pd.Series or None
        Return per session up to `signal`; empty if nothing traded up to it.
        None if the returns are not known.
    rounds : list of date
        Execution sessions of the rounds sent so far.
    failures : list of str
        Why the returns are not known.
    """

    # Nothing traded up to the signal session: no returns
    flat = pd.Series(dtype=float)
    rounds = _submitted_sessions(strategy)
    if not rounds or min(rounds) > signal:
        return flat, rounds, []
    path = strategy.records / STRATEGY_PNL
    if not path.exists():
        orders = broker.orders_with_prefix(f"{strategy.owner}-", datetime(2000, 1, 1, tzinfo=NY))
        if not any(o.filled_qty for o in orders if is_strategy_order(o.client_order_id, strategy.owner)):
            return flat, rounds, []

    # Every session up to the signal session has to be in the file; if not, run performance once
    capital = float(strategy.paper["capital"])
    returns, gap = _live_returns(path, signal, capital)
    if gap is not None and not catch_up:
        return None, rounds, [f"{use}: {gap}; run performance first"]
    if gap is not None:
        print(f"{strategy.name}: {gap}; running performance first")
        try:
            performance(strategy.name, deployment=strategy.owner if strategy.deployment is not None else None)
        except Exception as exc:
            return None, rounds, [f"{use}: {gap}; performance failed: {type(exc).__name__}: {exc}"]
        returns, gap = _live_returns(path, signal, capital)
        if gap is not None:
            return None, rounds, [f"{use}: {gap} after running performance"]

    return returns, rounds, []

# Step 4: live drawdown
def _drawdown_scale(strategy, broker, signal, catch_up=False):
    """
    Live drawdown up to the signal session and the factor it puts on the
    target weights, by config.yaml drawdown; the returns as in
    _live_returns_caught_up.

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy: config drawdown and records/strategy-pnl.csv.
    broker : Broker
        The strategy's broker, asked for fills only if the file is missing.
    signal : date
        Signal session.
    catch_up : bool
        True to run `performance` when the file is behind.

    Returns
    -------
    result : dict or None
        drawdown and scale. None if config.yaml has no drawdown or the
        drawdown is not known.
    failures : list of str
        Why the live drawdown is not known.

    Examples
    --------
    >>> from dataclasses import replace
    >>> from datetime import date
    >>> s = load_strategy("strategy_example")
    >>> _drawdown_scale(replace(s, config={**s.config, "drawdown": None}), None, date(2026, 12, 11))
    (None, [])
    """

    rule = strategy.config.get("drawdown")
    if rule is None:
        return None, []
    returns, rounds, failures = _live_returns_caught_up(strategy, broker, signal, catch_up, "drawdown")
    if returns is None:
        return None, failures
    if returns.empty:
        return {"drawdown": 0.0, "scale": 1.0}, []
    try:
        drawdown, scale = risk.risk_live_drawdown(returns, rounds, **rule)
    except ValueError as exc:
        return None, [f"drawdown: {exc}"]

    return {"drawdown": round(drawdown, 6), "scale": scale}, []

# Step 4: capital the orders are sized on
def _sizing_capital(strategy, broker, signal, catch_up=False):
    """
    Capital the round's orders, turnover and margin are measured on:
    paper.capital, or with config.yaml paper.reinvest the strategy equity
    after the signal session, paper.capital plus all live P&L up to it
    (the returns as in _live_returns_caught_up).

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy: paper.capital, paper.reinvest and records/strategy-pnl.csv.
    broker : Broker
        The strategy's broker, asked for fills only if the file is missing.
    signal : date
        Signal session.
    catch_up : bool
        True to run `performance` when the file is behind.

    Returns
    -------
    capital : float or None
        Capital in USD. None if the equity is not known.
    failures : list of str
        Why the equity is not known.

    Examples
    --------
    >>> from datetime import date
    >>> _sizing_capital(load_strategy("strategy_example"), None, date(2026, 12, 11))
    (300000.0, [])
    """

    capital = float(strategy.paper["capital"])
    if not strategy.paper.get("reinvest"):
        return capital, []
    returns, _, failures = _live_returns_caught_up(strategy, broker, signal, catch_up, "reinvest")
    if returns is None:
        return None, failures

    return round(capital * float((1 + returns).prod()), 2), []

# Step 4: the gold instrument table
def _instruments():
    """
    The gold instrument table (dated contracts and continuous futures),
    refreshed by the strategy's data.fetch in step 3.

    Parameters
    ----------
    None

    Returns
    -------
    instruments : pd.DataFrame
        Columns as oxs.etl.provider.ibkr.instruments.INSTRUMENT_COLUMNS.
    gold_inputs : list of dict
        Gold files read: key, version_id.
    """

    from oxs.etl.gold import read_instruments

    return read_instruments()

# Contracts of a position snapshot
def _snapshot_multipliers(strategy, instruments, positions, session):
    """
    Multiplier of every contract a position snapshot lists: the dated
    contract each universe member trades on the session, with or without a
    target, and the contracts held.

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy: universe, calendar and paper.roll_days.
    instruments : pd.DataFrame
        Gold instrument table, from _instruments.
    positions : dict of str to int
        Contracts held per instrument_id.
    session : date
        Session, for the roll rule.

    Returns
    -------
    multipliers : dict of str to float
        Multiplier per instrument_id; contracts held that gold does not know
        are left out.
    missing : list of str
        One line per member without a contract to trade.

    Examples
    --------
    >>> from datetime import date
    >>> from types import SimpleNamespace as Strategy
    >>> instruments = pd.DataFrame({
    ...     "instrument_id": ["1", "2"], "sec_type": ["FUT", "FUT"], "symbol": ["MES", "MES"],
    ...     "local_symbol": ["MESZ6", "MESH7"], "exchange": ["CME", "CME"], "multiplier": [5.0, 5.0],
    ...     "min_tick": [0.25, 0.25], "last_trade_date": [date(2026, 12, 18), date(2027, 3, 19)]})
    >>> demo = Strategy(config={"universe": ["CONTFUT:MES:CME"]}, calendar="CMES", paper={"roll_days": 5})
    >>> _snapshot_multipliers(demo, instruments, {"1": 3}, date(2026, 12, 14))
    ({'2': 5.0, '1': 5.0}, [])
    """

    contracts, missing = execution_trade_contracts(strategy.config["universe"], instruments, session,
                                                   strategy.calendar, strategy.paper["roll_days"])
    held = execution_contract_info(instruments, list(positions))
    multipliers = {c["instrument_id"]: c["multiplier"] for c in [*contracts.values(), *held.values()]}

    return multipliers, missing

# Step 4: contracts and account snapshot after the previous round is reconciled
def _account_snapshot(strategy, broker, weights, exec_session):
    """
    Pick each target member's dated contract, then read the account,
    positions, trading permissions and latest prices of those contracts and
    of the ones held. Prices also cover the members without a target, for
    the position snapshot.

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy: calendar and paper.roll_days.
    broker : Broker
        The strategy's broker.
    weights : pd.Series
        Target weight per universe member.
    exec_session : date
        Execution session, for the roll rule.

    Returns
    -------
    snapshot : dict
        account : AccountState
        positions : dict of str to int, contracts per instrument_id
        taken_at : datetime, when the positions were read (UTC)
        multipliers : dict of str to float, contracts of the position snapshot
        contracts : dict of str to dict, member -> trade contract
        held : dict of str to dict, instrument_id -> info of the contracts held
        assets : dict of str to AssetInfo, per member (its trade contract)
        prices : dict of str to float, per instrument_id
        failures : list of str, members without a contract to trade
        notes : list of str, contracts held that gold does not know and
            members without a target or a contract to trade
        gold_inputs : list of dict, gold files read for the contracts

    Examples
    --------
    >>> from datetime import date
    >>> from types import SimpleNamespace as Broker
    >>> from oxs.live.brokers import AccountState, AssetInfo
    >>> broker = Broker(
    ...     account=lambda: AccountState(1_000_000, 4_000_000, True, False, False, "ACTIVE"),
    ...     positions=lambda: {"9": 1},
    ...     assets=lambda ids: {i: AssetInfo(True, True, True) for i in ids},
    ...     latest_prices=lambda ids: {i: 100.0 for i in ids})
    >>> snapshot = _account_snapshot(load_strategy("strategy_example"), broker,
    ...                              pd.Series({"CONTFUT:MES:CME": 0.3}), date(2026, 12, 14))  # doctest: +SKIP
    >>> snapshot["contracts"]["CONTFUT:MES:CME"]["symbol"]  # doctest: +SKIP
    'MESH7'
    """

    instruments, gold_inputs = _instruments()
    contracts, failures = execution_trade_contracts(list(weights.index), instruments, exec_session,
                                                    strategy.calendar, strategy.paper["roll_days"])
    account = broker.account()
    positions = broker.positions()
    taken_at = datetime.now(timezone.utc)
    held = execution_contract_info(instruments, list(positions))
    multipliers, missing = _snapshot_multipliers(strategy, instruments, positions, exec_session)
    notes = [f"conId {cid}: held but not in the gold instrument table" for cid in positions if cid not in held]
    notes += [m for m in missing if m not in failures]

    ids = sorted({c["instrument_id"] for c in contracts.values()} | set(positions))
    assets = broker.assets(ids)
    snapshot = {"account": account, "positions": positions, "contracts": contracts, "held": held,
                "assets": {m: assets[c["instrument_id"]] for m, c in contracts.items()},
                "prices": broker.latest_prices(sorted({*ids, *multipliers})), "failures": failures, "notes": notes,
                "taken_at": taken_at, "multipliers": multipliers, "gold_inputs": gold_inputs}

    return snapshot

# Step 5: the strategy's limit prices, moved to the contracts traded
def _limit_prices(strategy, data, snapshot):
    """
    Limit price per contract: weights.limit_prices gives one per member on
    the continuous future; the same ratio to the continuous future's price
    is applied to the contract's latest price (the two differ after a roll).

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy; its weights.py defines limit_prices(data, params).
    data : pd.DataFrame
        Output of data.fetch; the close of its last row is the base of the
        ratio.
    snapshot : dict
        Output of _account_snapshot.

    Returns
    -------
    limit_prices : dict of str to float
        Limit price per instrument_id, before tick rounding.

    Examples
    --------
    >>> from types import SimpleNamespace as Strategy
    >>> idx = pd.to_datetime(["2026-12-10", "2026-12-11"])
    >>> data = pd.concat({"close": pd.DataFrame({"CONTFUT:MES:CME": [7053.0, 7000.0]}, index=idx)}, axis=1)
    >>> demo = Strategy(config={"params": {}},
    ...                 weights=Strategy(limit_prices=lambda data, params: data["close"] * 0.99))
    >>> mesh7 = {"instrument_id": "2", "product": "CONTFUT:MES:CME"}
    >>> snapshot = {"contracts": {"CONTFUT:MES:CME": mesh7}, "held": {}, "prices": {"2": 7100.0}}
    >>> _limit_prices(demo, data, snapshot)
    {'2': 7029.0}
    """

    frame = strategy.weights.limit_prices(data, strategy.config["params"])
    last = pd.Timestamp(data.index.max())
    if last not in frame.index:
        return {}
    ratio = (frame.loc[last] / data["close"].loc[last]).dropna()

    limits = {}
    for c in [*snapshot["contracts"].values(), *snapshot["held"].values()]:
        price = snapshot["prices"].get(c["instrument_id"])
        if c["product"] in ratio.index and price:
            limits[c["instrument_id"]] = round(float(price * ratio[c["product"]]), 10)

    return limits

# Step 5: estimated cost of the orders
def _cost_estimate(strategy, orders, prices, ticks, order_type):
    """
    Cost of the planned orders by config.yaml costs, for the run record. A
    limit order has no slippage.

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy: config costs.
    orders : list of OrderIntent
        Planned orders.
    prices : dict of str to float
        Latest price per instrument_id.
    ticks : dict of str to float
        Minimum price increment per instrument_id.
    order_type : {"market", "moc", "limit"}
        config.yaml paper.order_type.

    Returns
    -------
    estimate : dict or None
        commission, slippage and cost in USD, cost_bps of the notional, and
        orders, the cost per client_order_id. None if config.yaml has no
        costs, there are no orders, or a price or tick is missing.
    notes : list of str
        What is missing.

    Examples
    --------
    >>> from types import SimpleNamespace as Strategy
    >>> from oxs.live.brokers import OrderIntent
    >>> demo = Strategy(config={"costs": {"commission_per_contract": 0.5, "slippage_ticks": 1}})
    >>> orders = [OrderIntent("2", "MESH7", "buy", 4, "demo-2026-12-14T1445-MESH7-open", 0.6, "open", 5.0)]
    >>> estimate, _ = _cost_estimate(demo, orders, {"2": 7000.0}, {"2": 0.25}, "market")
    >>> estimate["commission"], estimate["slippage"], estimate["cost"]
    (2.0, 5.0, 7.0)
    """

    assumed = strategy.config.get("costs")
    if assumed is None or not orders:
        return None, []
    try:
        costs = execution_estimate_costs(orders, prices, ticks, assumed["commission_per_contract"],
                                         0 if order_type == "limit" else assumed["slippage_ticks"])
    except ValueError as exc:
        return None, [f"no cost estimate: {exc}"]
    total = costs[["commission", "slippage", "cost"]].sum()
    estimate = {k: round(float(v), 2) for k, v in total.items()}
    estimate["cost_bps"] = round(float(total["cost"] / costs["notional"].sum() * 1e4), 4)
    estimate["orders"] = {i: round(float(c), 2) for i, c in zip(costs["client_order_id"], costs["cost"])}

    return estimate, []

# Step 5: account snapshot -> orders
def _plan(strategy, snapshot, weights, round_key, capital=None):
    """
    Plan the whole-contract orders that move the account to the target
    weights.

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy.
    snapshot : dict
        Output of _account_snapshot.
    weights : pd.Series
        Target weight per universe member.
    round_key : str
        {exec_session}T{HHMM}.
    capital : float or None
        Capital the weights are of (_sizing_capital); None for paper.capital.

    Returns
    -------
    orders : list of OrderIntent
        Planned orders.
    notes : list of str
        Dropped members, skipped trades and positions left unchanged.

    Examples
    --------
    >>> from dataclasses import replace
    >>> from datetime import date
    >>> from oxs.live.brokers import AccountState, AssetInfo
    >>> mesh7 = {"instrument_id": "2", "symbol": "MESH7", "product": "CONTFUT:MES:CME",
    ...          "multiplier": 5.0, "min_tick": 0.25, "last_trade_date": date(2027, 3, 19)}
    >>> snapshot = {"account": AccountState(1_000_000, 4_000_000, True, False, False, "ACTIVE"),
    ...             "positions": {}, "held": {}, "contracts": {"CONTFUT:MES:CME": mesh7},
    ...             "assets": {"CONTFUT:MES:CME": AssetInfo(True, True, True)}, "prices": {"2": 7050.0}}
    >>> s = load_strategy("strategy_example")
    >>> orders, notes = _plan(replace(s, name="demo"), snapshot, pd.Series({"CONTFUT:MES:CME": 0.3}),
    ...                       "2026-12-14T1445")
    >>> [(o.side, o.symbol, o.qty, o.client_order_id) for o in orders]
    [('buy', 'MESH7', 3, 'demo-2026-12-14T1445-MESH7-open')]
    """

    limits = strategy.paper["limits"]
    capital = float(strategy.paper["capital"]) if capital is None else capital

    # Targets whose contract can be traded at the broker
    targets, notes = execution_remove_invalid_assets(weights, snapshot["assets"], limits["allow_shorts"])

    # Whole-contract orders at the latest prices
    orders, plan_notes = execution_plan_orders(targets, snapshot["contracts"], snapshot["positions"],
                                               snapshot["held"], snapshot["prices"], capital,
                                               float(limits["min_order_notional"]), strategy.owner, round_key)
    notes += plan_notes

    return orders, notes

# %%
# Performance Steps

# PF6 Closing prices of the traded contracts, kept between runs
def _live_closes(strategy, broker, orders, begin, last):
    """
    Closing prices of every contract the strategy traded, from
    records/ibkr-closes.csv plus what IBKR has after it. A contract is asked
    from CLOSE_OVERLAP_DAYS before its last kept close, from its first order
    session if none is kept, and not at all once it is flat and its last
    order session has a kept close. The file is rewritten when it changed.

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy.
    broker : Broker
        The strategy's broker.
    orders : list of OrderRecord
        All of the strategy's orders since its first trade.
    begin, last : date
        First and last session wanted.

    Returns
    -------
    closes : pd.DataFrame
        Closing prices from `begin` to `last`. Index = session, Columns =
        instrument_id.
    """

    path = strategy.records / CLOSES
    kept = pd.DataFrame()
    if path.exists():
        rows = pd.read_csv(path, dtype={"instrument_id": str}, parse_dates=["session"])
        kept = rows.pivot(index="session", columns="instrument_id", values="close")

    # Contracts still held or traded after their last kept close are asked again
    held, traded = {}, {}
    for o in orders:
        if not o.instrument_id:
            continue
        session = parse_date(order_id_parts(o.client_order_id)[0])
        traded[o.instrument_id] = max(traded.get(o.instrument_id, session), session)
        qty = float(o.filled_qty or 0)
        held[o.instrument_id] = held.get(o.instrument_id, 0.0) + (qty if str(o.side).lower() == "buy" else -qty)
    asks = {}
    for i in sorted(traded):
        known = kept[i].dropna().index if i in kept else pd.DatetimeIndex([])
        if not len(known):
            first = min(parse_date(order_id_parts(o.client_order_id)[0]) for o in orders if o.instrument_id == i)
            asks.setdefault(max(begin, first), []).append(i)
        elif abs(held[i]) > 1e-9 or traded[i] > known[-1].date():
            asks.setdefault(max(begin, known[-1].date() - timedelta(days=CLOSE_OVERLAP_DAYS)), []).append(i)

    # New closes replace the kept ones of the same session
    fresh = [broker.daily_closes(ids, start, last) for start, ids in sorted(asks.items())]
    closes = kept
    for f in fresh:
        closes = f.combine_first(closes) if len(closes) else f
    if len(closes):
        closes = closes.sort_index()
        closes.index.name, closes.columns.name = "session", "instrument_id"
        body = (closes.stack().dropna().rename("close").reset_index().sort_values(["session", "instrument_id"])
                .to_csv(index=False, date_format="%Y-%m-%d"))
        if not path.exists() or path.read_text() != body:
            storage.save(path, body, "oxs.live.runner")
        closes = closes[(closes.index >= pd.Timestamp(begin)) & (closes.index <= pd.Timestamp(last))]
    closes.index.name, closes.columns.name = "day", "instrument_id"

    return closes

# PF7–PF8 Live minus simulated return, by cause
def _attribution(strategy, orders, closes, pnl):
    """
    Split the gap between live and the saved daily simulation, and write it
    to records/performance-attribution.csv. No simulation is run.

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy.
    orders : list of OrderRecord
        All of the strategy's orders since its first trade.
    closes : pd.DataFrame
        Closing prices. Index = session, Columns = instrument_id.
    pnl : pd.DataFrame
        Output of risk_strategy_pnl.

    Returns
    -------
    table : pd.DataFrame or None
        Output of risk_attribution. None if no session has been simulated.
    gaps : list of str
        What could not be attributed, and a rolling difference beyond the
        threshold of config.yaml attribution.
    """

    sim_pnl, sim_positions = read_simulation(strategy.folder / "records")
    if sim_pnl is None or pnl.index.intersection(sim_pnl.index).empty:
        return None, []

    folder = strategy.records
    path = folder / "ibkr-positions.csv"
    snapshots = (pd.read_csv(path, dtype={"instrument_id": str, "session": str, "slot": str}) if path.exists()
                 else pd.DataFrame(columns=["session", "slot", "instrument_id", "price"]))
    chosen = strategy.config.get("attribution") or {}
    contracts = execution_contract_info(_instruments()[0], sorted({o.instrument_id for o in orders if o.instrument_id}))
    table, gaps = risk.risk_attribution(orders, closes, pnl, sim_pnl, sim_positions, snapshots,
                                        {i: c["product"] for i, c in contracts.items()},
                                        float(strategy.paper["capital"]), calendar=strategy.calendar,
                                       timezone=strategy.timezone, **chosen)
    if len(table) and table["within_threshold"].iloc[-1] is False:
        gaps.append(f"live minus simulated over the last {chosen['rolling_sessions']} sessions is "
                    f"{table['rolling_diff'].iloc[-1]:.2%}, beyond the threshold of {chosen['threshold']:.2%}")
    storage.save(folder / ATTRIBUTION, table.to_csv(index_label="session", date_format="%Y-%m-%d"),
                 "oxs.live.runner")

    return table, gaps

# %%
# Commands

# Rebalance
def rebalance(name, submit=False, asof=None, force=False, deployment=None):
    """
    Plan, and optionally submit, one rebalance slot of a strategy's deployment.

    Parameters
    ----------
    name : str
        Folder name under strategy/.
    submit : bool
        Send the orders. Dry run if False.
    asof : date or None
        Past signal session for a dry run. None for today's run.
    force : bool
        Run even if no slot is due now or the signal session is not a
        rebalance session.
    deployment : str or None
        Deployment id; None for the strategy's only running deployment.

    Returns
    -------
    code : int
        Process exit code: 0 for a dry run, a submitted run, nothing to do or
        a paused deployment, 1 for a blocked or partly rejected run or a
        deployment that may not trade.

    Examples
    --------
    Needs the broker connection, so these calls are not run here:

    >>> rebalance("strategy_example")  # doctest: +SKIP
    strategy_example: signal session 2026-12-11, execution session 2026-12-14, slot 14:45 America/Chicago
    ...
    0
    >>> rebalance("strategy_example", asof=date(2026, 11, 30), force=True)  # doctest: +SKIP
    strategy_example: signal session 2026-11-30, execution session 2026-12-01, slot 14:45 America/Chicago
    ...
    0
    """

    with timed("RB1–RB2 clock and calendar"):
        s = _load(name, deployment)
        d = s.deployment
        print_event("deployment", {**_ids(s), "status": d.status, "start": d.start, "end": d.end,
                                   "config_version": d.config_version})

        # A --submit run of a deployment that may not trade stops before it connects; paused is planned
        if submit:
            refused = trading_failures(d, datetime.now(timezone.utc))
            if refused:
                print(f"{name}: " + "; ".join(refused) + ": nothing sent")
                return 0 if d.status == "paused" else 1
        broker = make_broker(s)
        clock = broker.clock()
        now = clock.timestamp.astimezone(NY)
        rule = s.config["rebalance"]

        # Sessions around today, enough to cover lookback_sessions
        lookback = int(s.config["lookback_sessions"])
        sessions = broker.sessions(now.date() - timedelta(days=int(lookback * 1.6) + 30),
                                   now.date() + timedelta(days=10))

    # 1. Signal and execution sessions, and the slot of this run
    signal, exec_session = _pick_sessions(clock, sessions, asof, submit)
    if asof is not None:
        slots = execution_session_slots(rule, exec_session, *session_hours(exec_session, s.calendar), s.timezone)
        slot = slots[0][0] if slots else None
    else:
        slot = _pick_slot(s, clock, exec_session, scheduled=submit and not force)
    if slot is None:
        if submit and not force:
            print(f"no rebalance time due now ({execution_rebalance_label(rule, s.timezone)}): nothing to do")
            return 0
        print(f"execution session {exec_session} has no rebalance time ({execution_rebalance_label(rule, s.timezone)})")
        return 1
    print(f"{name} ({s.owner} on {s.paper['account']}): signal session {signal}, execution session {exec_session}, "
          f"slot {slot} {s.timezone}")
    record = {
        "strategy": name, "deployment_id": s.owner, "account": s.paper["account"],
        "trading_mode": s.paper.get("mode", "paper"), "config_version": config_version(s.folder), "mode": "submit" if submit else "dry_run",
        "signal_session": signal.isoformat(), "exec_session": exec_session.isoformat(), "slot": slot,
        "run_at": now.isoformat(), "status": None,
        "failures": [], "notes": [], "targets": {}, "orders": [], "submitted": [],
    }
    round_key = _round_key(record)

    # 2. Stop unless the signal session is a rebalance session
    if signal not in execution_rebalance_sessions(sessions, rule["days"]) and not force:
        print(f"not a rebalance session for rebalance.days '{rule['days']}': nothing to do")
        return 0

    # 3. Data -> weights of every session (bars up to now; --asof: up to the signal session)
    data, frame = _strategy_weights(s, sessions, signal, signal if asof is not None else exec_session)
    attrs = getattr(data, "attrs", {})
    record.update({k: attrs[k] for k in ("data_as_of", "gold_inputs", "feature_inputs") if k in attrs})
    record["notes"] += attrs.get("notes", [])

    # 4. Pre-trade: reconcile the previous round (cancel only when orders may be sent),
    #    pick the contracts, read the account, then check data, weights, contracts,
    #    account and previous round together
    with timed("RB6 live drawdown"):
        drawdown, drawdown_failures = _drawdown_scale(s, broker, signal, catch_up=submit)
    if drawdown is not None:
        record["drawdown"] = drawdown
        if drawdown["scale"] != 1:
            print(f"live drawdown {drawdown['drawdown']:.2%}: all target weights x {drawdown['scale']:g}")
    weights, failures = _signal_weights(s, data, frame, signal, None if asof is not None else exec_session,
                                        drawdown["scale"] if drawdown is not None else 1.0)
    if not failures:
        record["signal_session"] = pd.Timestamp(data.index.max()).date().isoformat()
    failures += drawdown_failures
    record["targets"] = {k: round(float(v), 6) for k, v in weights.items()}
    # RB9 Capital the orders are sized on: paper.capital, or the equity with paper.reinvest
    capital, capital_failures = _sizing_capital(s, broker, signal, catch_up=submit)
    record["capital"] = capital
    failures += capital_failures
    since = clock.timestamp - timedelta(days=PREVIOUS_ROUND_DAYS)
    # RB7 The account fence before anything is cancelled or sent; a dry run only reads
    if submit:
        failures += claim_account(d)
    with timed("RB7 previous round"):
        previous = risk.risk_previous_round(broker, s.owner, round_key, since,
                                            cancel=submit and bool(s.paper["enabled"]) and not failures,
                                            calendar=s.calendar, timezone=s.timezone)
    record["previous_round"] = previous
    if previous["cancelled"]:
        print("cancelled previous-round orders: " + ", ".join(previous["cancelled"]))
    if previous["open"] and not previous["cancel"]:
        record["notes"].append("previous round still open (not cancelled in a dry run): "
                               + ", ".join(previous["open"]))
    if not failures:
        with timed("RB8 account snapshot"):
            snapshot = _account_snapshot(s, broker, weights, exec_session)
            record["gold_inputs"] = record.get("gold_inputs", []) + snapshot["gold_inputs"]
            # RB8 Position snapshot before the orders; a dry run writes none
            if submit:
                left_out = broker.record_positions(snapshot["taken_at"], exec_session, slot, snapshot["positions"],
                                                   snapshot["multipliers"], snapshot["prices"])
                record["notes"] += [f"conId {i}: not in the position snapshot, no price or multiplier" for i in left_out]
        record["notes"] += snapshot["notes"]
        failures += snapshot["failures"]
        failures += risk.risk_account(snapshot["account"], capital)
    failures += risk.risk_previous_round_check(previous)

    # 5. Execution: account snapshot -> orders; then pre-trade: the orders and their margin
    if not failures:
        with timed("RB10–RB11 orders and checks"):
            orders, notes = _plan(s, snapshot, weights, round_key, capital)
            order_type = s.paper.get("order_type") or "market"
            ticks = {c["instrument_id"]: c["min_tick"]
                     for c in [*snapshot["contracts"].values(), *snapshot["held"].values()]}
            if order_type == "limit":
                orders, limit_failures = execution_limit_prices(orders, _limit_prices(s, data, snapshot), ticks)
                failures += limit_failures
            prices = snapshot["prices"]
            to = execution_turnover(orders, prices, capital)
            record["turnover"] = round(to, 4)
            record["orders"] = [asdict(o) for o in orders]
            estimate, cost_notes = _cost_estimate(s, orders, prices, ticks, order_type)
            if estimate is not None:
                record["cost_estimate"] = estimate
            record["notes"] += notes + cost_notes
            failures += risk.risk_orders(orders, prices, to, s.paper["limits"])
            if orders:
                impact = broker.margin(orders, order_type)
                record["margin"] = {"init_before": round(impact.init_before, 2),
                                    "init_change": round(impact.init_change, 2),
                                    "equity_with_loan": round(impact.equity_with_loan, 2)}
                failures += risk.risk_margin(impact, capital, s.paper["limits"])
    record["failures"] = failures

    # 6. Dry run or blocked: write the record, stop
    if failures or not submit:
        record["status"] = "blocked" if failures else "dry_run"
        if failures:
            print("BLOCKED: " + "; ".join(failures))
        _write_record(s, record)
        return 1 if failures else 0

    # 7. Execution: submit if enabled, inside the window, still this deployment's account, and never twice
    gate = execution_submit_gate(s.paper, clock) + fence_failures(d)
    if gate:
        record["status"] = "blocked"
        record["failures"] = gate
        print("NOT SUBMITTED: " + "; ".join(gate))
        _write_record(s, record)
        return 1
    with timed("RB12–RB14 submit orders"):
        record["submitted"] = execution_submit(broker, orders, f"{s.owner}-{round_key}-",
                                               clock.timestamp - timedelta(days=3), order_type,
                                               int(s.paper.get("submit_retries") or 0),
                                               float(s.paper.get("submit_retry_seconds") or 0))
    rejected = [x for x in record["submitted"] if x["status"].startswith("rejected")]
    record["status"] = "partial" if rejected else "submitted"
    _write_record(s, record)

    return 1 if rejected else 0

# EventBridge schedule
def schedule(name):
    """
    Print the EventBridge Scheduler expressions that start the --submit runs
    of the strategy's running deployments, one per rebalance time and deployment.

    Parameters
    ----------
    name : str
        Folder name under strategy/.

    Returns
    -------
    code : int
        Always 0.

    Examples
    --------
    >>> schedule("strategy_example")  # doctest: +ELLIPSIS
    strategy_example: rebalance D every 30 min 08:30-15:00 America/Chicago on calendar CMES
      cron(30 8 ? * MON-FRI *)  timezone America/Chicago  ->  python -m oxs.live rebalance strategy_example --deployment strategy_example --submit
    ...
    0
    """

    s = load_strategy(name)
    rule = s.config["rebalance"]
    print(f"{name}: rebalance {execution_rebalance_label(rule, s.timezone)} on calendar {s.calendar}")
    running = [d.id for d in load_registry() if d.strategy == name and d.status in SCHEDULED] or ["ID"]
    for x in execution_schedule(rule, s.calendar, s.timezone):
        for d_id in running:
            print(f"  {x['expression']}  timezone {x['timezone']}  ->  python -m oxs.live rebalance {name} "
                  f"--deployment {d_id} --submit")

    return 0

# Status
def status(name, deployment=None):
    """
    Print the account, positions and the last week's orders of a strategy's deployment.

    Parameters
    ----------
    name : str
        Folder name under strategy/.
    deployment : str or None
        Deployment id; None for the strategy's only running deployment.

    Returns
    -------
    code : int
        Always 0.

    Examples
    --------
    Needs the account's broker connection:

    >>> status("strategy_example")  # doctest: +SKIP
    strategy_example · ibkr account STRATEGY_EXAMPLE · equity 100,412.37 · buying power 191,204.11 · status ACTIVE
    positions (2): QQQ 125, SPY 100
      strategy_example-2024-12-31-QQQ-adjust: filled filled 125.0 @ 511.2
    0
    """

    s = _load(name, deployment)
    broker = make_broker(s, command="status")

    # Account
    acct = broker.account()
    print(f"{name} · deployment {s.owner} ({s.deployment.status}) · {s.paper.get('broker', 'ibkr')} account "
          f"{s.paper['account']} · equity {acct.equity:,.2f} · buying power {acct.buying_power:,.2f}"
          f" · status {acct.status}")

    # Positions
    positions = broker.positions()
    print(f"positions ({len(positions)}): " + ", ".join(f"{k} {v}" for k, v in sorted(positions.items())))

    # This strategy's orders of the last 7 days
    since = broker.clock().timestamp - timedelta(days=7)
    for o in [o for o in broker.orders_with_prefix(f"{s.owner}-", since) if is_strategy_order(o.client_order_id, s.owner)]:
        print(f"  {o.client_order_id}: {o.status} filled {o.filled_qty} @ {o.filled_avg_price}")

    return 0

# Rounds sent
def _submitted_sessions(strategy):
    """
    Execution sessions of the rebalances that sent orders, from the records.

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy.

    Returns
    -------
    days : list of date
        One per record, not sorted.
    """

    records = [json.loads(p.read_text()) for p in strategy.records.glob("*-rebalance.json")]

    return [parse_date(r["exec_session"]) for r in records if r.get("status") in SENT_STATUSES]

# First live trade
def _first_exec(strategy):
    """
    Execution session of the first rebalance that sent orders, from the
    records.

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy.

    Returns
    -------
    day : date or None
        None if no rebalance has been submitted yet.

    Examples
    --------
    >>> import tempfile
    >>> from dataclasses import replace
    >>> from pathlib import Path
    >>> folder = Path(tempfile.mkdtemp()) / "strategy" / "demo"
    >>> folder.mkdir(parents=True)
    >>> demo = replace(load_strategy("strategy_example"), name="demo", folder=folder)
    >>> _first_exec(demo) is None
    True
    >>> (folder / "records").mkdir()
    >>> _ = (folder / "records" / "2024-12-31-rebalance.json").write_text(
    ...     json.dumps({"status": "submitted", "exec_session": "2024-12-31"}))
    >>> _ = (folder / "records" / "2025-01-31-rebalance.json").write_text(
    ...     json.dumps({"status": "blocked", "exec_session": "2025-01-31"}))
    >>> _first_exec(demo)
    datetime.date(2024, 12, 31)
    """

    days = _submitted_sessions(strategy)
    day = min(days) if days else None

    return day

# PF4 Position snapshot after the close
def _record_close_positions(strategy, broker, now):
    """
    Add today's positions at today's closing prices to the position
    snapshots. Does nothing on a day without a session or before its close.

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy.
    broker : Broker
        The strategy's broker.
    now : datetime
        Broker clock, New York time.

    Returns
    -------
    None
    """

    if not session_closed(now, strategy.calendar):
        return
    today = now.date()

    positions = broker.positions()
    taken_at = datetime.now(timezone.utc)
    multipliers, missing = _snapshot_multipliers(strategy, _instruments()[0], positions, today)

    # A few days of bars: a one-day request can return the next session's bar only
    closes = broker.daily_closes(sorted({*multipliers, *positions}), today - timedelta(days=5), today)
    day = pd.Timestamp(today)
    prices = closes.loc[day].dropna().to_dict() if day in closes.index else {}
    left_out = broker.record_positions(taken_at, today, None, positions, multipliers, prices)
    for line in [*missing, *(f"conId {i}: no close or multiplier for {today}" for i in left_out)]:
        print(f"{strategy.name}: WARNING not in the position snapshot: {line}")

# PF5–PF8 OXS P&L beside the IBKR account equity
def _reconcile(strategy, broker, pnl, first):
    """
    Write records/ibkr-reconciliation.csv: per session the OXS P&L of the
    deployment and the change of the IBKR account equity. Both are kept as
    they are; the difference holds whatever OXS does not compute (cash flows,
    interest, fees outside the orders) and is N/A where IBKR has no equity.

    Parameters
    ----------
    strategy : Strategy
        The bound strategy.
    broker : Broker
        The deployment's broker.
    pnl : pd.DataFrame
        Output of risk_strategy_pnl from the first trade. Index = session, Columns = position_pnl,
        trade_pnl, commission, pnl.
    first : date or None
        First live session.

    Returns
    -------
    table : pd.DataFrame
        The written table. Index = session, Columns = oxs_pnl, ibkr_equity, ibkr_change, difference.
    """

    if first is None or not len(pnl):
        return pd.DataFrame(columns=["oxs_pnl", "ibkr_equity", "ibkr_change", "difference"])
    equity = broker.equity_history(first - timedelta(days=10))
    equity.index = pd.to_datetime(equity.index)
    table = pd.DataFrame({"oxs_pnl": pnl["pnl"]})
    table["ibkr_equity"] = equity.reindex(table.index.union(equity.index)).sort_index().reindex(table.index)
    previous = equity.reindex(equity.index.union(table.index)).sort_index().shift(1).reindex(table.index)
    table["ibkr_change"] = table["ibkr_equity"] - previous
    table["difference"] = table["ibkr_change"] - table["oxs_pnl"]
    storage.save(strategy.records / RECONCILIATION,
                 table.to_csv(index_label="session", date_format="%Y-%m-%d", na_rep="N/A"), "oxs.live.runner")
    last = table.iloc[-1]
    print_event("reconciliation", {**_ids(strategy), "session": table.index[-1].date(),
                                   "oxs_pnl": float(last["oxs_pnl"]),
                                   "ibkr_change": None if pd.isna(last["ibkr_change"]) else float(last["ibkr_change"]),
                                   "difference": None if pd.isna(last["difference"]) else float(last["difference"]),
                                   "sessions_without_equity": int(table["ibkr_equity"].isna().sum())})

    return table

# Flat-switch check of a deployment
def _settle(strategy, broker, now, previous, orders, fills, fenced):
    """
    Check that a stopped deployment can be closed and write records/settlement.json;
    release the account fence if it can.

    Parameters
    ----------
    strategy : Strategy
        The bound strategy.
    broker : Broker
        The deployment's broker.
    now : datetime
        Broker clock, New York time.
    previous : dict
        Output of risk_previous_round, after its cancels.
    orders : list of OrderRecord
        The deployment's orders.
    fills : list of dict
        The deployment's fill ledger rows.
    fenced : list of str
        Account fence failures of this run.

    Returns
    -------
    code : int
        0 if the deployment can be closed, 1 if not.
    """

    d = strategy.deployment
    positions = broker.positions()
    filled = {o.client_order_id for o in orders if o.filled_qty}
    missing = sorted({f["client_order_id"] for f in fills if f["client_order_id"] in filled and f.get("commission") is None})
    failures = list(fenced)
    if d.status != "stopped":
        failures.append(f"deployment {d.id} is {d.status}; stop it first")
    if not session_closed(now, strategy.calendar):
        failures.append("the session is not closed; settle after the close")
    if positions:
        failures.append(f"account {d.account} still holds {positions}; flatten first")
    if previous.get("open"):
        failures.append(f"orders still open: {previous['open']}")
    if missing:
        failures.append(f"commission not in yet for {missing}; settle again later")
    settlement = {"deployment": d.id, "strategy": d.strategy, "account": d.account, "trading_mode": d.mode,
                  "settled_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "ok": not failures,
                  "failures": failures, "positions": positions, "open_orders": previous.get("open", []),
                  "commissions_missing": missing, "orders": len(orders), "fills": len(fills)}
    storage.save(strategy.records / SETTLEMENT, json.dumps(settlement, indent=2, default=str), "oxs.live.runner")
    print_event("settlement", {**_ids(strategy), "ok": settlement["ok"], "failures": failures})
    if failures:
        print(f"{strategy.name}: NOT SETTLED: " + "; ".join(failures))
        return 1
    release_account(d)
    print(f"{strategy.name}: deployment {d.id} settled; run python -m oxs.live deployment close {d.id}")

    return 0

# Performance
def performance(name, start=None, deployment=None, settle=False):
    """
    Live results of one deployment since its first submitted rebalance, from
    its own fills and positions (not the account equity): print a summary and
    write records/{last_session}-live-trading.pdf. A paper account is also
    compared with the returns the last `python -m oxs.simulation backtest` run saved,
    on the sessions both have; no backtest is run here. The OXS P&L is also
    set beside the IBKR account equity in records/ibkr-reconciliation.csv;
    neither overwrites the other.

    Parameters
    ----------
    name : str
        Folder name under strategy/.
    start : date or None
        Execution session of the first live trade. None to take it from the
        records.
    deployment : str or None
        Deployment id; None for the strategy's only running deployment.
    settle : bool
        True to check, after the P&L, that the deployment can be closed (flat,
        no open orders, every commission in, the session closed) and write
        records/settlement.json; if it can, the account fence is released.

    Returns
    -------
    code : int
        0, also before the first live trade and with fewer than 2 sessions of
        live returns, when only the reason is printed and no PDF is written:
        the daily run is not a failure then. 1 for a deployment that is not
        running, or a settlement that found something still open.

    Examples
    --------
    Needs the broker connection, so these calls are not run here:

    >>> performance("strategy_example")  # doctest: +SKIP
    strategy_example: live 0.41% over 2 sessions
    P&L 1,230 USD = positions 1,100 + trades 137 - commissions 7.44
    against the backtest over 2 sessions: live 0.41%, backtest 0.38%, equal-weight 0.12%; tracking error 0.52%
    orders 2, not fully filled 0, slippage 0.6 bps (3 USD)
    report: strategy/strategy_example/records/2024-12-31-live-trading.pdf
    0
    >>> performance("strategy_example", start=date(2024, 12, 2))  # doctest: +SKIP
    0
    """

    from oxs.risk.post_trade.live_report import write_live_report

    s = _load(name, deployment)
    d = s.deployment
    if d.status not in SCHEDULED:
        print(f"{name}: deployment {d.id} is {d.status}; performance runs for {SCHEDULED}")
        return 1
    broker = make_broker(s, command="performance")
    clock = broker.clock()
    now = clock.timestamp.astimezone(NY)
    capital = float(s.paper["capital"])
    code = 0

    # Only the deployment named by the account fence may cancel orders there
    fenced = claim_account(d)
    for line in fenced:
        print(f"{name}: WARNING {line}; nothing is cancelled")

    # Previous round (PF1–PF3): latest status of this strategy's orders, cancel the ones still
    # open; while the market is open, today's orders are left alone
    with timed("PF1–PF3 previous round"):
        after = now.date() if clock.is_open else now.date() + timedelta(days=1)
        previous = risk.risk_previous_round(broker, s.owner, after, clock.timestamp - timedelta(days=PREVIOUS_ROUND_DAYS),
                                            cancel=bool(s.paper["enabled"]) and not fenced, calendar=s.calendar,
                                            timezone=s.timezone)
    if previous["cancelled"]:
        print(f"{name}: cancelled previous-round orders: " + ", ".join(previous["cancelled"]))

    # PF4 Before the early returns below, so the first days are recorded too
    with timed("PF4 close positions"):
        _record_close_positions(s, broker, now)

    # Live period: first trade to the last completed session. The P&L needs every order since the
    # strategy's first one, also with a later --start, to know the positions it already held
    with timed("PF5–PF8 strategy P&L and attribution"):
        first = start or _first_exec(s)
        if first is None:
            print(f"{name}: no submitted rebalance in records/; pass --start YYYY-MM-DD")
            return _settle(s, broker, now, previous, [], [], fenced) if settle else 0
        orders = broker.orders_with_prefix(f"{s.owner}-", datetime(2000, 1, 1, tzinfo=NY))
        orders = [o for o in orders if is_strategy_order(o.client_order_id, s.owner)]
        begin = min([parse_date(order_id_parts(o.client_order_id)[0]) for o in orders] + [first])
        sessions = broker.sessions(begin - timedelta(days=10), now.date())
        last = now.date() if session_closed(now, s.calendar) else max(d for d in sessions if d < now.date())

        # Live daily returns = the strategy's own P&L in USD, after commissions, over the equity before it
        # (paper.capital plus the earlier P&L), from the first trade
        closes = _live_closes(s, broker, orders, begin, last)
        fills = [f for f in broker.fills_with_prefix(f"{s.owner}-") if is_strategy_order(f["client_order_id"], s.owner)]
        pnl = risk.risk_strategy_pnl(orders, fills, closes, [d for d in sessions if begin <= d <= last])
        attribution, attribution_gaps = None, []
        live = pnl["pnl"].iloc[0:0]
        if any(o.filled_qty for o in orders):
            # PF6 Every session since the first trade, also with a later --start
            returns = risk.risk_strategy_returns(pnl["pnl"], capital)
            storage.save(s.records / STRATEGY_PNL, pnl.assign(**{"return": returns}).to_csv(
                index_label="session", date_format="%Y-%m-%d"), "oxs.live.runner")
            attribution, attribution_gaps = _attribution(s, orders, closes, pnl)
            live = returns[returns.index >= pd.Timestamp(first)]
        # Strategy equity now: capital plus all P&L since the first trade, also before a later --start
        equity_usd = capital + float(pnl["pnl"].sum())
        pnl = pnl[pnl.index >= pd.Timestamp(first)]

    # Account level: OXS P&L beside the IBKR equity (cash flows, interest and fees outside OXS stay in the difference)
    with timed("PF8 reconciliation"):
        _reconcile(s, broker, pnl if len(live) else pnl.iloc[0:0], first)

    # Flat switch: can this deployment be closed now?
    if settle:
        code = _settle(s, broker, now, previous, orders, fills, fenced)

    # Strategy metrics of the dashboard OXS-Strategy; equity = the compounded returns, as for the drawdown rule
    ids = _ids(s)
    event = {**ids, "capital": capital, "sessions": len(live), "first": first, "last": last, "pnl": None,
             "cumulative_return": None, "nav": None, "drawdown": None, "sharpe": None, "volatility": None,
             "tracking_error": None, "slippage_bps": None, "not_filled": None, "orders": None,
             "attribution_diff": None, "attribution_residual": None}
    if len(live):
        equity = pd.concat([pd.Series([1.0]), (1 + live).cumprod()], ignore_index=True)
        print_metric(name, "DailyPnl", pnl["pnl"].iloc[-1], ids["deployment"], ids["account"])
        print_metric(name, "CumulativeReturn", equity.iloc[-1] - 1, ids["deployment"], ids["account"])
        print_metric(name, "Drawdown", 1 - equity.iloc[-1] / equity.max(), ids["deployment"], ids["account"])
        event.update(pnl=float(pnl["pnl"].iloc[-1]), cumulative_return=float(equity.iloc[-1] - 1),
                     nav=float(capital * equity.iloc[-1]), drawdown=float(1 - equity.iloc[-1] / equity.max()))
        if len(live) >= 2 and live.std() > 0:
            event.update(sharpe=float(live.mean() / live.std() * BARS_PER_YEAR ** 0.5),
                         volatility=float(live.std() * BARS_PER_YEAR ** 0.5))

    if len(live) < 2:
        print(f"{name}: fewer than 2 sessions of live returns since {first}; nothing to report")
        print_event("performance", event)
        return code

    # Paper account: backtest and benchmark returns saved by the last backtest run, NaN after its last session
    with timed("PF9 report"):
        cmp = pd.DataFrame({"live": live, "backtest": float("nan"), "benchmark": float("nan")})
        saved = read_backtest_returns(s.folder / "records") if s.paper.get("mode", "paper") == "paper" else None
        if saved is not None:
            cmp["backtest"], cmp["benchmark"] = saved["strategy"], saved["benchmark"]
        both = cmp.dropna()

        # Post-trade: fills against the close
        ex = risk.risk_fills([o for o in orders if parse_date(order_id_parts(o.client_order_id)[0]) >= first],
                             closes, s.owner, fills)
        # What the strategy holds now, for researchers who do not log in to IBKR
        positions = risk.risk_strategy_positions(orders, fills, closes, equity_usd)
        summary = risk.risk_fill_summary(ex)
        event.update(slippage_bps=summary["slippage_bps"], not_filled=summary["not_filled"], orders=summary["orders"])

        # Terminal summary
        acct = broker.account()
        total = pnl.sum()
        info = [
            f"Live since: {first}    Through: {cmp.index[-1].date()}    Sessions: {len(cmp)}",
            f"Deployment {s.owner}    Account {s.paper['account']}    Equity {acct.equity:,.0f} USD    Capital {capital:,.0f} USD",
            f"Rebalance {execution_rebalance_label(s.config['rebalance'], s.timezone)}",
            f"Run at: {now.isoformat()[:19]}",
            f"P&L {total['pnl']:,.0f} USD = positions {total['position_pnl']:,.0f} + trades {total['trade_pnl']:,.0f}"
            f" - commissions {total['commission']:,.2f}",
        ]
        print(f"{name}: live {(1 + live).prod() - 1:.2%} over {len(live)} sessions")
        print(info[-1])
        if len(both) >= 2:
            cum = (1 + both).prod() - 1
            gap = both["live"] - both["backtest"]
            event["tracking_error"] = float(gap.std() * BARS_PER_YEAR ** 0.5)
            info.append(f"Backtest comparison: {len(both)} sessions through {both.index[-1].date()}")
            print(f"against the backtest over {len(both)} sessions: live {cum['live']:.2%}, backtest {cum['backtest']:.2%},"
                  f" equal-weight {cum['benchmark']:.2%}; tracking error {gap.std() * BARS_PER_YEAR ** 0.5:.2%}")
            if both.index[-1] < cmp.index[-1]:
                print(f"the last backtest ends {both.index[-1].date()}; run python -m oxs.simulation backtest {name} to extend it")
        else:
            info.append("No backtest comparison")
            print("no backtest returns for these sessions: fills and live returns only")
        print(f"orders {summary['orders']}, not fully filled {summary['not_filled']}, "
              f"slippage {summary['slippage_bps']:.1f} bps ({summary['slippage_usd']:,.0f} USD)")

        # What makes the P&L incomplete: in full here, shortened in the PDF
        if attribution is not None:
            attribution = attribution[attribution.index >= pd.Timestamp(first)]
            print(f"against the daily simulation over {len(attribution)} sessions: live minus simulated "
                  f"{attribution['diff'].sum():.2%}, unexplained {attribution['residual'].sum():.2%}")
            event.update(attribution_diff=float(attribution["diff"].sum()),
                         attribution_residual=float(attribution["residual"].sum()))
        for gap in [*risk.risk_pnl_gaps(orders, fills, closes, broker.positions()), *attribution_gaps]:
            print(f"{name}: WARNING {gap}")
            info.append("WARNING " + (gap if len(gap) <= 90 else gap[:87] + "..."))

        # PDF
        folder = s.records
        folder.mkdir(parents=True, exist_ok=True)
        path = write_live_report(folder / f"{cmp.index[-1].date()}-live-trading.pdf", s, info, cmp, ex, attribution,
                                 positions=positions, pnl=pnl.assign(**{"return": live}), equity=equity_usd)
        print(f"report: {path.relative_to(s.folder.parents[1])}")
    print_event("performance", event)

    return code

# Halt
def halt(name, flatten=False, deployment=None):
    """
    Cancel the open orders of the deployment's account, and with `flatten`
    also close all its positions. The closing orders go through the order
    ledger with the deployment's id, so their fills and commissions, also
    late ones, belong to the deployment's P&L.

    Parameters
    ----------
    name : str
        Folder name under strategy/.
    flatten : bool
        Also close every position.
    deployment : str or None
        Deployment id; None for the strategy's only running deployment.

    Returns
    -------
    code : int
        Always 0.

    Examples
    --------
    Needs the account's broker connection:

    >>> halt("strategy_example")  # doctest: +SKIP
    strategy_example: cancelled the open orders of account STRATEGY_EXAMPLE; ...
    0
    >>> halt("strategy_example", flatten=True)  # doctest: +SKIP
    strategy_example: cancelled open orders and sent orders to close all positions of account STRATEGY_EXAMPLE
    0
    """

    s = _load(name, deployment)
    broker = make_broker(s, command="flatten" if flatten else "halt")
    account = s.paper["account"]
    if flatten:
        broker.close_all_positions(prefix=f"{s.owner}-")
        print(f"{name}: cancelled open orders and sent orders to close all positions of account {account}")
    else:
        broker.cancel_all()
        print(f"{name}: cancelled the open orders of account {account}; "
              f"python -m oxs.live deployment pause {s.owner} (then deploy oxs-compute) stops future runs")

    return 0

# Strategy lifetime
def history(name):
    """
    Live P&L of a strategy over every deployment it had, each only over its
    own period: print one line per deployment and the lifetime, and write
    strategy/{name}/records/lifetime-pnl.csv. Every return is the P&L over
    the equity before the session (risk_strategy_returns), compounded.
    Deployments running at the same time on different accounts are added up
    per session (P&L over the sum of their equity before it); sessions
    without a deployment are not filled in.

    Parameters
    ----------
    name : str
        Folder name under strategy/.

    Returns
    -------
    code : int
        0; 1 if no deployment of the strategy has live P&L yet.

    Examples
    --------
    >>> history("no_deployments_here")
    no_deployments_here: no deployment with records/strategy-pnl.csv
    1
    """

    s = load_strategy(name) if (loader.STRATEGY_ROOT / name).is_dir() else None
    rows = []
    for d in load_registry():
        path = Path(d.folder) / "records" / STRATEGY_PNL
        if d.strategy != name or d.status not in (*HOLDING, "closed") or not path.exists():
            continue
        capital = d.capital or float(s.paper["capital"])
        pnl = pd.read_csv(path, parse_dates=["session"]).set_index("session").sort_index()
        pnl["return"] = risk.risk_strategy_returns(pnl["pnl"].astype(float), capital)
        pnl["equity_before"] = capital * (1 + pnl["return"]).cumprod().shift(1, fill_value=1.0)
        if d.start is not None:
            pnl = pnl[pnl.index >= pd.Timestamp(d.start.date())]
        if d.end is not None:
            pnl = pnl[pnl.index <= pd.Timestamp(d.end.date())]
        rows.append(pd.DataFrame({"deployment_id": d.id, "account": d.account, "pnl": pnl["pnl"],
                                  "capital": capital, "equity_before": pnl["equity_before"],
                                  "return": pnl["return"]}, index=pnl.index))
    if not rows:
        print(f"{name}: no deployment with records/{STRATEGY_PNL}")
        return 1

    table = pd.concat(rows).sort_index()
    for d_id, part in table.groupby("deployment_id", sort=False):
        print(f"{name} · {d_id} on {part['account'].iloc[0]}: {part.index.min().date()} to {part.index.max().date()}, "
              f"{len(part)} sessions, {(1 + part['return']).prod() - 1:.2%}")
    daily = table.groupby(level=0)[["pnl", "equity_before"]].sum()
    lifetime = daily["pnl"] / daily["equity_before"]
    sharpe = lifetime.mean() / lifetime.std() * BARS_PER_YEAR ** 0.5 if len(lifetime) >= 2 and lifetime.std() > 0 else None
    print(f"{name} lifetime: {len(lifetime)} sessions in {table['deployment_id'].nunique()} deployments, "
          f"{(1 + lifetime).prod() - 1:.2%}, Sharpe " + (f"{sharpe:.2f}" if sharpe is not None else "N/A"))
    storage.save(loader.STRATEGY_ROOT / name / "records" / LIFETIME_PNL,
                 table.to_csv(index_label="session", date_format="%Y-%m-%d"), "oxs.live.runner")

    return 0
