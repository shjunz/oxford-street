'''
workflow_rb.py - Workflow_RB: the rebalance of one strategy's deployment
(steps RB1–RB15), called by __main__.py; schedule prints the EventBridge times
that start it.

Commands:
    rebalance    check and plan the orders that move the account to
                 the target weights; dry run by default, --submit sends them.
                 The first run on an empty account is the initial build.
    schedule     the EventBridge Scheduler expressions of the rebalance times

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
from oxs.broker_interface.base import is_strategy_order, session_hours
from oxs.execution import (execution_contract_info, execution_estimate_costs, execution_limit_prices,
                           execution_pick_slot, execution_plan_orders, execution_rebalance_label,
                           execution_rebalance_sessions, execution_remove_invalid_assets, execution_schedule,
                           execution_session_slots, execution_submit, execution_submit_gate, execution_trade_contracts,
                           execution_turnover)
from oxs.live import shared
from oxs.live.brokers import make_broker
from oxs.live.deployments import (SCHEDULED, claim_account, config_version, fence_failures, load_registry,
                                  trading_failures)
from oxs.live.shared import NY, PREVIOUS_ROUND_DAYS, SENT_STATUSES, STRATEGY_PNL
from oxs.live.workflow import workflow_pf
from oxs.runtime import storage
from oxs.runtime.task import print_event, print_metric
from oxs.runtime.timing import timed
from oxs.strategy_loader.loader import load_strategy

# %%
# Rebalance Steps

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
        storage.save(path, json.dumps(record, indent=2, default=str), "oxs.live.workflow.workflow_rb")
    print(f"record: {shown}")
    ids = shared.run_ids(strategy)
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
    rounds = shared.submitted_sessions(strategy)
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
            workflow_pf.performance(strategy.name, deployment=strategy.owner if strategy.deployment is not None else None)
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

    instruments, gold_inputs = shared.gold_instruments()
    contracts, failures = execution_trade_contracts(list(weights.index), instruments, exec_session,
                                                    strategy.calendar, strategy.paper["roll_days"])
    account = broker.account()
    positions = broker.positions()
    taken_at = datetime.now(timezone.utc)
    held = execution_contract_info(instruments, list(positions))
    multipliers, missing = shared.snapshot_multipliers(strategy, instruments, positions, exec_session)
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
        s = shared.load_deployment(name, deployment)
        d = s.deployment
        print_event("deployment", {**shared.run_ids(s), "status": d.status, "start": d.start, "end": d.end,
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
            impact = broker.margin(orders, order_type) if orders else None
            if impact is not None:
                record["margin"] = {"init_before": round(impact.init_before, 2),
                                    "init_change": round(impact.init_change, 2),
                                    "equity_with_loan": round(impact.equity_with_loan, 2)}
            checked, order_failures = risk.risk_approve_orders(orders, order_type, prices, to, impact, capital,
                                                               s.paper["limits"], failures)
            failures += order_failures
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
        record["submitted"] = execution_submit(broker, checked, f"{s.owner}-{round_key}-",
                                               clock.timestamp - timedelta(days=3),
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
