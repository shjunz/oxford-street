'''
workflow_pf.py - Workflow_PF: the after-close performance of one strategy's
deployment (steps PF1–PF9), called by __main__.py. A --submit rebalance runs
it first when strategy-pnl.csv does not reach the signal session.

Commands:
    performance  post-trade, after the close: reconcile the previous round
                 (latest order status, cancel what is still open), then fills
                 of the submitted orders and live results, as the live report
                 PDF in records/; a paper account is also compared with the
                 returns saved by the last `python -m oxs.simulation backtest` run.
                 Also writes strategy-pnl.csv and, for the sessions the daily
                 simulation has saved, performance-attribution.csv; keeps the
                 closing prices in ibkr-closes.csv, so IBKR is asked only for
                 recent sessions

Every command runs for one deployment (oxs.live.deployments): the account and
capital come from strategy/deployments.yaml, the records are the deployment's
records/, the client_order_ids start with the deployment id. A --submit run
sends nothing unless the deployment is active, inside its period, and the
account fence names it (stale deployment protection).
'''

# %%
# Imports

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from oxs import risk
from oxs.broker_interface.base import is_strategy_order, order_id_parts, session_closed
from oxs.execution import execution_contract_info, execution_rebalance_label
from oxs.live import shared
from oxs.live.backtest_returns import read_backtest_returns
from oxs.live.brokers import make_broker
from oxs.live.deployments import SCHEDULED, SETTLEMENT, claim_account, release_account
from oxs.live.shared import NY, PREVIOUS_ROUND_DAYS, STRATEGY_PNL
from oxs.live.simulation_results import read_simulation
from oxs.risk.post_trade.attribution import PARTS
from oxs.risk.post_trade.performance_metrics import BARS_PER_YEAR
from oxs.runtime import storage
from oxs.runtime.task import print_event, print_metric
from oxs.runtime.timing import timed
from oxs.strategy_loader.loader import load_strategy

# %%
# Constants

# Closing prices performance keeps in records/, extended on every run
CLOSES = "ibkr-closes.csv"

ATTRIBUTION = "performance-attribution.csv"

# OXS P&L against the IBKR account equity, rewritten by every performance run
RECONCILIATION = "ibkr-reconciliation.csv"

# Days before a contract's last kept close that are asked again, in case
# IBKR revised a bar after it was kept
CLOSE_OVERLAP_DAYS = 5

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
        session = shared.parse_date(order_id_parts(o.client_order_id)[0])
        traded[o.instrument_id] = max(traded.get(o.instrument_id, session), session)
        qty = float(o.filled_qty or 0)
        held[o.instrument_id] = held.get(o.instrument_id, 0.0) + (qty if str(o.side).lower() == "buy" else -qty)
    asks = {}
    for i in sorted(traded):
        known = kept[i].dropna().index if i in kept else pd.DatetimeIndex([])
        if not len(known):
            first = min(shared.parse_date(order_id_parts(o.client_order_id)[0]) for o in orders if o.instrument_id == i)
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
            storage.save(path, body, "oxs.live.workflow.workflow_pf")
        closes = closes[(closes.index >= pd.Timestamp(begin)) & (closes.index <= pd.Timestamp(last))]
    closes.index.name, closes.columns.name = "day", "instrument_id"

    return closes

# Live and simulated contracts at the close of a session
def _position_gaps(snapshots, sim_positions, products, session):
    """
    Contracts held live and in the daily simulation at one close, per product.

    Parameters
    ----------
    snapshots : pd.DataFrame
        Rows of records/ibkr-positions.csv; the closing ones have no slot.
    sim_positions : pd.DataFrame
        Rows of records/sim-positions.csv.
    products : dict of str to str
        Universe member (CONTFUT:{symbol}:{exchange}) per instrument_id.
    session : pd.Timestamp
        Session.

    Returns
    -------
    rows : list of dict
        product, live_qty, sim_qty (contracts, not rounded) and qty_gap = live -
        simulated, for every product held on either side. Empty without a live
        snapshot of that close: no snapshot is not the same as no position.

    Examples
    --------
    >>> snapshots = pd.DataFrame({"session": ["2026-12-14"], "slot": [None], "instrument_id": ["2"], "qty": [2.0]})
    >>> simulated = pd.DataFrame({"session": ["2026-12-14"], "instrument_id": ["CONTFUT:MES:CME"], "qty": [1.5]})
    >>> _position_gaps(snapshots, simulated, {"2": "CONTFUT:MES:CME"}, pd.Timestamp("2026-12-14"))
    [{'product': 'CONTFUT:MES:CME', 'live_qty': 2.0, 'sim_qty': 1.5, 'qty_gap': 0.5}]
    """

    day = f"{session:%Y-%m-%d}"
    closing = snapshots[(snapshots["session"] == day) & snapshots["slot"].isna()].drop_duplicates(
        "instrument_id", keep="last")
    if closing.empty:
        return []
    live = closing["qty"].astype(float).groupby(closing["instrument_id"].map(lambda i: products.get(i, i))).sum()
    simulated = sim_positions[sim_positions["session"] == day]
    sim = simulated["qty"].astype(float).groupby(simulated["instrument_id"]).sum()
    both = pd.DataFrame({"live_qty": live, "sim_qty": sim}).fillna(0.0)
    both = both[(both != 0).any(axis=1)].sort_index()

    return [{"product": p, "live_qty": float(r["live_qty"]), "sim_qty": round(float(r["sim_qty"]), 4),
             "qty_gap": round(float(r["live_qty"] - r["sim_qty"]), 4)} for p, r in both.iterrows()]

# Live beside the daily simulation, for the dashboard OXS-Strategy
def _comparison(table):
    """
    The last session both have, and both sides since the first one.

    Parameters
    ----------
    table : pd.DataFrame
        Output of risk_attribution, at least one row.

    Returns
    -------
    event : dict
        session, sessions, live_return, sim_return, diff and its parts, live_cumulative
        and sim_cumulative (compounded), live_drawdown and sim_drawdown (fall from the
        peak, positive) and tracking_error (annualized, None below 2 sessions).

    Examples
    --------
    >>> days = pd.to_datetime(["2026-12-14", "2026-12-15"])
    >>> table = pd.DataFrame({"live_return": [0.02, -0.01], "sim_return": [0.01, 0.01], "diff": [0.01, -0.02],
    ...                       **{part: 0.0 for part in PARTS}, "residual": [0.01, -0.02]}, index=days)
    >>> event = _comparison(table)
    >>> event["session"], event["sessions"], round(event["live_cumulative"], 4), round(event["live_drawdown"], 4)
    (datetime.date(2026, 12, 15), 2, 0.0098, 0.01)
    """

    event = {"session": table.index[-1].date(), "sessions": len(table),
             **{k: float(table[k].iloc[-1]) for k in ("live_return", "sim_return", "diff", *PARTS, "residual")}}
    for side in ("live", "sim"):
        equity = pd.concat([pd.Series([1.0]), (1 + table[f"{side}_return"]).cumprod()], ignore_index=True)
        event[f"{side}_cumulative"] = float(equity.iloc[-1] - 1)
        event[f"{side}_drawdown"] = float(1 - equity.iloc[-1] / equity.max())
    event["tracking_error"] = float(table["diff"].std() * BARS_PER_YEAR ** 0.5) if len(table) >= 2 else None

    return event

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

    sim_pnl, sim_positions = read_simulation(strategy.records)
    if sim_pnl is None or pnl.index.intersection(sim_pnl.index).empty:
        return None, []

    folder = strategy.records
    path = folder / "ibkr-positions.csv"
    snapshots = (pd.read_csv(path, dtype={"instrument_id": str, "session": str, "slot": str}) if path.exists()
                 else pd.DataFrame(columns=["session", "slot", "instrument_id", "price"]))
    chosen = strategy.config.get("attribution") or {}
    contracts = execution_contract_info(shared.gold_instruments()[0], sorted({o.instrument_id for o in orders if o.instrument_id}))
    products = {i: c["product"] for i, c in contracts.items()}
    table, gaps = risk.risk_attribution(orders, closes, pnl, sim_pnl, sim_positions, snapshots, products,
                                        float(strategy.paper["capital"]), calendar=strategy.calendar,
                                       timezone=strategy.timezone, **chosen)
    if len(table) and table["within_threshold"].iloc[-1] is False:
        gaps.append(f"live minus simulated over the last {chosen['rolling_sessions']} sessions is "
                    f"{table['rolling_diff'].iloc[-1]:.2%}, beyond the threshold of {chosen['threshold']:.2%}")
    storage.save(folder / ATTRIBUTION, table.to_csv(index_label="session", date_format="%Y-%m-%d"),
                 "oxs.live.workflow.workflow_pf")

    # One line for the returns and one per product held, which the dashboard OXS-Strategy compares
    if len(table):
        ids = shared.run_ids(strategy)
        print_event("comparison", {**ids, **_comparison(table)})
        for row in _position_gaps(snapshots, sim_positions, products, table.index[-1]):
            print_event("position_gap", {**ids, "session": table.index[-1].date(), **row})

    return table, gaps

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

    days = shared.submitted_sessions(strategy)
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
    multipliers, missing = shared.snapshot_multipliers(strategy, shared.gold_instruments()[0], positions, today)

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
                 table.to_csv(index_label="session", date_format="%Y-%m-%d", na_rep="N/A"), "oxs.live.workflow.workflow_pf")
    last = table.iloc[-1]
    print_event("reconciliation", {**shared.run_ids(strategy), "session": table.index[-1].date(),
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
    storage.save(strategy.records / SETTLEMENT, json.dumps(settlement, indent=2, default=str), "oxs.live.workflow.workflow_pf")
    print_event("settlement", {**shared.run_ids(strategy), "ok": settlement["ok"], "failures": failures})
    if failures:
        print(f"{strategy.name}: NOT SETTLED: " + "; ".join(failures))
        return 1
    release_account(d)
    print(f"{strategy.name}: deployment {d.id} settled; run python -m oxs.live deployment close {d.id}")

    return 0

# %%
# Commands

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

    s = shared.load_deployment(name, deployment)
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
        begin = min([shared.parse_date(order_id_parts(o.client_order_id)[0]) for o in orders] + [first])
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
                index_label="session", date_format="%Y-%m-%d"), "oxs.live.workflow.workflow_pf")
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
    ids = shared.run_ids(s)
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
        ex = risk.risk_fills([o for o in orders if shared.parse_date(order_id_parts(o.client_order_id)[0]) >= first],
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
            # Against the daily simulation, not the backtest printed above
            event.update(tracking_error=_comparison(attribution)["tracking_error"] if len(attribution) else None,
                         attribution_diff=float(attribution["diff"].sum()),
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
