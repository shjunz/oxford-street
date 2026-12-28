"""
attribution.py - Split each session's live minus simulated return into causes.
"""

# The parts are defined in docs/architecture/Data_architecture/D2_logical/data-dictionary.csv
# (PerformanceAttribution); how each one is computed is written in
# risk_attribution and in this folder's README.

# %%
# Imports
import numpy as np
import pandas as pd

from oxs.broker_interface.base import CALENDAR, NY, order_round, round_sort_key

# %%
# Constants

# Explained parts of the difference, in column order; the rest is `residual`
PARTS = ["fill_price", "commission", "unfilled", "rounding", "roll_basis"]

# Columns of records/performance-attribution.csv after the session
ATTRIBUTION_COLUMNS = ["live_return", "sim_return", "diff", *PARTS, "residual", "rolling_diff", "within_threshold"]

# %%
# Inputs

# Orders by session and round
def _rounds(orders, snapshots, calendar, timezone):
    """
    Every submitted round: its orders and the prices read before them. A
    round without orders is known from its position snapshot.

    Parameters
    ----------
    orders : list of OrderRecord
        One strategy's orders.
    snapshots : pd.DataFrame
        Rows of records/ibkr-positions.csv.
    calendar, timezone : str
        As in round_sort_key.

    Returns
    -------
    rounds : dict of pd.Timestamp to list of tuple
        Session -> (orders, price per instrument_id) per round, by time.
    """

    before = snapshots[snapshots["slot"].notna()]
    found = {}
    for (session, slot), rows in before.groupby(["session", "slot"]):
        found[session, slot] = ([], dict(zip(rows["instrument_id"], rows["price"].astype(float))))
    for o in orders:
        session, _, slot = order_round(o.client_order_id).partition("T")
        slot = f"{slot[:2]}:{slot[2:]}" if slot else ""
        found.setdefault((session, slot), ([], {}))[0].append(o)

    rounds = {}
    # An evening slot comes before the session's daytime slots
    def when(key):
        session, slot = key
        return round_sort_key(f"{session}T{slot.replace(':', '')}" if slot else session, calendar, timezone)

    for session, slot in sorted(found, key=when):
        rounds.setdefault(pd.Timestamp(session), []).append(found[session, slot])

    return rounds

# %%
# Attribution

# Live minus simulated return, by cause
def risk_attribution(orders, closes, pnl, sim_pnl, sim_positions, snapshots, products, capital,
                     parts=None, rolling_sessions=None, threshold=None, calendar=CALENDAR, timezone=NY.key):
    """
    Split live_return - sim_return of each session both have. live_return
    is the session's P&L over the live strategy equity before it (capital
    plus the earlier live P&L), as risk_strategy_returns; every part is a
    fraction of that equity and positive if it made live better:

        fill_price  - contracts filled x (fill - price before the orders)
                      + slippage the simulation assumed
        commission  - (live - simulated commission)
        unfilled    - contracts ordered but not filled x the price move until
                      the next round, which plans again from the positions
        rounding    (whole contracts wanted - simulated contracts) held
                      overnight x the move of the continuous future
        roll_basis  contracts held overnight x (move of the dated contract -
                      move of the continuous future)
        residual    everything else, mostly live and simulation trading at
                      different times of the day, and the simulated return
                      being over the simulated equity, not the live one

    Moves are multiplied by the contract multiplier. Contracts wanted =
    held + unfilled. An order the broker refused is not in the ledger, so
    its contracts fall under rounding; so does a drawdown scale-down
    (config.yaml drawdown), which the simulation does not follow.

    Parameters
    ----------
    orders : list of OrderRecord
        All of the strategy's orders since its first trade.
    closes : pd.DataFrame
        Closing prices. Index = session, Columns = instrument_id.
    pnl : pd.DataFrame
        Output of risk_strategy_pnl.
    sim_pnl : pd.DataFrame
        records/sim-pnl.csv. Index = session.
    sim_positions : pd.DataFrame
        Rows of records/sim-positions.csv.
    snapshots : pd.DataFrame
        Rows of records/ibkr-positions.csv.
    products : dict of str to str
        Universe member (CONTFUT:{symbol}:{exchange}) per instrument_id.
    capital : float
        config.yaml paper.capital in USD, the equity before the first trade.
    parts : list of str or None
        Parts of PARTS to split off; the others stay in the residual. All if
        None.
    rolling_sessions : int or None
        Sessions summed in rolling_diff. None to leave it empty.
    threshold : float or None
        Largest absolute rolling_diff within the threshold. None to leave
        within_threshold empty.
    calendar, timezone : str
        Exchange calendar and slot time zone of the strategy, to put the
        rounds of a session in time order.

    Returns
    -------
    table : pd.DataFrame
        Attribution. Index = session, Columns = ATTRIBUTION_COLUMNS. A part
        not in `parts` is empty; rolling_diff and within_threshold are empty
        until there are rolling_sessions rows.
    gaps : list of str
        What could not be attributed and is in the residual, one line each.

    Examples
    --------
    Buy 2 MES at 7001, 1 point above the price before the order; the
    simulation holds 1.5. The next session the contract gains 10 points and
    the continuous future 8. The second session is measured on the 99,989
    USD left after the first:

    >>> from types import SimpleNamespace as Order
    >>> days = pd.to_datetime(["2026-12-14", "2026-12-15"])
    >>> orders = [Order(client_order_id="demo-2026-12-14T1445-MESH7-open", side="buy", symbol="MESH7",
    ...                 instrument_id="2", multiplier=5.0, qty=2, filled_qty=2, filled_avg_price=7001.0)]
    >>> pnl = pd.DataFrame({"position_pnl": [0.0, 100.0], "trade_pnl": [-10.0, 0.0], "commission": [1.0, 0.0],
    ...                     "pnl": [-11.0, 100.0]}, index=days)
    >>> sim_pnl = pd.DataFrame({"position_pnl": [0.0, 60.0], "commission": 0.0, "return": [0.0, 60 / 99_989]}, index=days)
    >>> sim_positions = pd.DataFrame({"session": ["2026-12-14", "2026-12-15"], "instrument_id": "CONTFUT:MES:CME",
    ...                               "qty": 1.5, "price": [6000.0, 6008.0], "multiplier": 5.0})
    >>> snapshots = pd.DataFrame({"session": ["2026-12-14"], "slot": ["14:45"], "instrument_id": ["2"],
    ...                           "price": [7000.0]})
    >>> closes = pd.DataFrame({"2": [7000.0, 7010.0]}, index=days)
    >>> table, gaps = risk_attribution(orders, closes, pnl, sim_pnl, sim_positions, snapshots,
    ...                                {"2": "CONTFUT:MES:CME"}, 100_000)
    >>> equity = pd.Series([100_000, 99_989], index=days)
    >>> table[["diff", "fill_price", "commission", "rounding", "roll_basis"]].mul(equity, axis=0).round(2)
                diff  fill_price  commission  rounding  roll_basis
    2026-12-14 -11.0       -10.0        -1.0       0.0         0.0
    2026-12-15  40.0         0.0         0.0      20.0        20.0
    >>> gaps
    []
    """

    chosen = PARTS if parts is None else parts
    rounds = _rounds(orders, snapshots, calendar, timezone)
    sim_rows = sim_positions.assign(session=pd.to_datetime(sim_positions["session"]))
    sim_price = sim_rows.pivot(index="session", columns="instrument_id", values="price").astype(float)
    sim_size = (sim_rows["qty"].astype(float) * sim_rows["multiplier"].astype(float)).groupby(
        [sim_rows["session"], sim_rows["instrument_id"]]).sum().unstack()

    # Live strategy equity before each session
    before = capital + pnl["pnl"].cumsum().shift(1, fill_value=0.0)
    held, missed, rows, gaps = {}, {}, {}, []
    previous = None
    for session in pnl.index:
        live = pnl.loc[session]
        amounts = dict.fromkeys(PARTS, 0.0)
        notes = []

        # Overnight: contracts wanted, held and simulated, all on the move of the continuous future
        overnight = {}
        for source in (held, missed):
            for key, size in source.items():
                if size:
                    overnight.setdefault(products.get(key), [0.0, 0.0])[0 if source is held else 1] += size
        simulated = sim_size.loc[previous].dropna() if previous in sim_size.index else pd.Series(dtype=float)
        simulated = simulated[simulated != 0]
        sim_held = session in sim_pnl.index and sim_pnl.loc[session, "position_pnl"] != 0
        if overnight or len(simulated) or sim_held:
            known = previous in sim_price.index and session in sim_price.index
            move = sim_price.loc[session] - sim_price.loc[previous] if known else pd.Series(dtype=float)
            members = set(overnight) | set(simulated.index)
            if known and all(m in move.index and np.isfinite(move[m]) for m in members):
                on_continuous = 0.0
                for m in members:
                    own, short = overnight.get(m, (0.0, 0.0))
                    on_continuous += own * move[m]
                    amounts["unfilled"] -= short * move[m]
                    amounts["rounding"] += (own + short - simulated.get(m, 0.0)) * move[m]
                amounts["roll_basis"] = live["position_pnl"] - on_continuous
            else:
                notes.append("no simulated positions or prices to compare the overnight positions with")

        # Rounds of the session: a new round replaces what the last one left unfilled
        for round_orders, reference in rounds.get(session, []):
            left = {}
            for o in round_orders:
                key = getattr(o, "instrument_id", None) or o.symbol
                size = (1 if str(o.side).lower() == "buy" else -1) * float(getattr(o, "multiplier", 1.0) or 1.0)
                filled = float(o.filled_qty or 0)
                if filled and o.filled_avg_price:
                    held[key] = held.get(key, 0.0) + size * filled
                    if key in reference:
                        amounts["fill_price"] -= size * filled * (float(o.filled_avg_price) - reference[key])
                    else:
                        notes.append(f"{o.symbol}: no price from before the order")
                left[key] = left.get(key, 0.0) + size * (float(o.qty) - filled)
            for key in {*left, *missed}:
                change = left.get(key, 0.0) - missed.get(key, 0.0)
                close = closes.at[session, key] if key in closes and session in closes.index else np.nan
                if change and key in reference and np.isfinite(close):
                    amounts["unfilled"] -= change * (close - reference[key])
                elif change:
                    notes.append(f"{key}: no price for the unfilled contracts")
            missed = left

        # Sessions both have
        if session in sim_pnl.index:
            sim = sim_pnl.loc[session]
            amounts["commission"] = float(sim["commission"]) - live["commission"]
            amounts["fill_price"] += float(sim.get("slippage", 0.0))
            equity = float(before[session])
            live_return, sim_return = live["pnl"] / equity, float(sim["return"])
            explained = {k: v / equity if k in chosen else np.nan for k, v in amounts.items()}
            diff = live_return - sim_return
            rows[session] = {"live_return": live_return, "sim_return": sim_return, "diff": diff, **explained,
                             "residual": diff - sum(explained[k] for k in chosen), "rolling_diff": np.nan,
                             "within_threshold": None}
            gaps += [f"attribution {session.date()}: {n}" for n in dict.fromkeys(notes)]
        previous = session

    table = pd.DataFrame.from_dict(rows, orient="index", columns=ATTRIBUTION_COLUMNS)
    if rolling_sessions is not None:
        table["rolling_diff"] = table["diff"].rolling(rolling_sessions, min_periods=rolling_sessions).sum()
        if threshold is not None:
            table["within_threshold"] = [None if np.isnan(d) else bool(abs(d) <= threshold)
                                         for d in table["rolling_diff"]]

    return table, gaps
