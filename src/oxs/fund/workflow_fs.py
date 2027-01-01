"""
workflow_fs.py - Workflow_FS: from the strategies' P&L and the investors' flows to the scorecard and the statements.
"""

# Commands (steps FS1-FS5 of workflow_registry.md), started by hand by __main__.py. Everything is computed again from the
# first day on every run, so any past day can be reported; no IBKR connection, no order. A report that was given to someone
# is kept by --issue and never replaced.

# %%
# Imports
from dataclasses import dataclass
from datetime import datetime, timezone

import pandas as pd

from oxs.etl.gold import read_daily_bars
from oxs.fund import fund_files
from oxs.fund.accounting import example_costs, fee_on, fund_ledger, investor_history
from oxs.fund.scorecard import write_scorecard
from oxs.fund.statement import write_statement
from oxs.fund.strategy_pages import EXAMPLE, StrategyView
from oxs.fund.strategy_results import allocation, position_changes, read_positions, read_results
from oxs.live import deployments
from oxs.runtime import storage
from oxs.simulation.sample_split import split_segments
from oxs.strategy_loader import loader

# %%
# Ledger

# Everything a report needs
@dataclass(frozen=True)
class Books:
    """
    One fund up to one session.

    Attributes
    ----------
    settings : Fund
        The fund.
    investors : pd.DataFrame
        Output of read_investors.
    flows : pd.DataFrame
        Output of read_flows.
    daily, lots : pd.DataFrame
        Output of fund_ledger; Index of daily = pd.DatetimeIndex.
    results : dict of str to pd.DataFrame
        Output of read_results; Index = pd.DatetimeIndex.
    shares : pd.DataFrame
        Output of allocation; Index = pd.DatetimeIndex.
    benchmark : pd.Series or None
        Benchmark closes on the sessions of daily.
    notes : list of str
        What is missing.
    """

    settings: fund_files.Fund
    investors: pd.DataFrame
    flows: pd.DataFrame
    daily: pd.DataFrame
    lots: pd.DataFrame
    results: dict
    shares: pd.DataFrame
    benchmark: pd.Series | None
    notes: list


# FS2 Benchmark closes
def _benchmark(settings, sessions):
    """
    Closes of the benchmark on the fund's sessions, the last known one on a day without a bar.

    Parameters
    ----------
    settings : Fund
        The fund.
    sessions : list of date
        Sessions of the fund, ascending.

    Returns
    -------
    closes : pd.Series or None
        Index = sessions. None if the gold has no bar on or before the first one.
    """
    if not settings.benchmark:
        return None
    first = sessions[0]
    bars, _ = read_daily_bars([settings.benchmark["instrument_id"]], first - pd.Timedelta(days=10), sessions[-1],
                              pd.Timestamp(datetime.now(timezone.utc)))
    if bars.empty:
        return None
    closes = bars.assign(day=bars["timestamp"].dt.date).set_index("day")["close"].astype(float).sort_index()
    closes = closes.reindex(sorted({*closes.index, *sessions})).ffill().reindex(sessions)

    return None if closes.isna().any() else closes


# FS2-FS3 The books
def make_books(fund, asof=None):
    """
    Read the inputs, compute the fund up to a day and save records/fund-daily.csv, investor-lots.csv, allocation.csv.

    Parameters
    ----------
    fund : str
        Folder name under docs/6_fund_record/fund/.
    asof : date or None
        Last day; the last session with P&L if None. The saved tables are written only then.

    Returns
    -------
    books : Books
        The fund.

    Raises
    ------
    ValueError
        If an input is missing or wrong, or no strategy has P&L in the period.
    """
    settings, investors, flows = (fund_files.load_fund(fund), fund_files.read_investors(fund), fund_files.read_flows(fund))
    unknown = sorted(set(flows["investor"]) - set(investors.index))
    if unknown:
        raise ValueError(f"docs/6_fund_record/fund/{fund}: flows of unknown investors {', '.join(unknown)}")
    if flows.empty:
        raise ValueError(f"docs/6_fund_record/fund/{fund}: no contribution recorded yet")
    results, notes = read_results(settings, flows["date"].min(), asof or datetime.now(timezone.utc).date())
    if not results:
        raise ValueError(f"docs/6_fund_record/fund/{fund}: no {settings.mode} strategy has P&L after {flows['date'].min()}")

    pnl = pd.DataFrame({name: t["pnl"] for name, t in results.items()}).sum(axis=1).sort_index()
    known = flows if asof is None else flows[flows["date"] <= asof]
    exempt = () if settings.manager_pays_fees else tuple(investors.index[investors["is_manager"]])
    daily, lots, pending = fund_ledger(pnl, known, settings.fees, exempt)
    shares = allocation(results, daily)
    if pending:
        notes.append(f"还没生效的入金、赎回：{'、'.join(pending)}（等下一个交易日收盘）")
    if shares["cash"].min() < -1e-6:
        notes.append(f"{shares['cash'].idxmin()} 各策略的资金合计超过基金净值，现金是负数，请核对策略的资金")
    benchmark = _benchmark(settings, list(daily.index))

    # Saved tables cover the whole history; a past day only makes its report
    if asof is None:
        for name, table in [(fund_files.DAILY, daily.reset_index()), (fund_files.LOTS, lots),
                            (fund_files.ALLOCATION, shares.rename_axis("session").reset_index())]:
            changed = fund_files.save_table(fund, name, table)
            if changed:
                print(f"{fund}: WARNING {name} differs from the saved one from {changed} on; reports issued before stay "
                      f"as they are")

    dated = [t.set_axis(pd.DatetimeIndex(t.index)) for t in (daily, shares)]
    return Books(settings, investors, flows, dated[0], lots, {n: t.set_axis(pd.DatetimeIndex(t.index)) for n, t in results.items()},
                 dated[1], None if benchmark is None else benchmark.set_axis(dated[0].index), notes)


# %%
# Commands

# Where a report goes, and its kept copy
def _finish(books, path, issue, report, investor=None):
    """
    Save a written report, and keep an issued copy if asked.

    Parameters
    ----------
    books : Books
        The fund's books the report was made from.
    path : Path
        PDF just written.
    issue : bool
        True to keep a copy that later runs do not change.
    report : str
        Kind of report, for the copy's record.
    investor : str or None
        Investor id of a statement.

    Returns
    -------
    None
    """
    body = path.read_bytes()
    fund_files.save_file(path, body, "oxs.fund.workflow_fs")
    print(f"{books.settings.id}: wrote {path.relative_to(fund_files.FUND_ROOT.parent)}")
    if issue:
        details = {"report": report, "investor": investor, "asof": str(books.daily.index[-1].date()),
                   "nav": round(float(books.daily["nav"].iloc[-1]), 2)}
        kept = fund_files.issue_report(books.settings.id, path, body, details, storage.code_version())
        print(f"{books.settings.id}: issued as {kept.relative_to(fund_files.FUND_ROOT.parent)}")


# FS1 Contribution, redemption or correction
def record_flow(fund, **flow):
    """
    Append one row to flows.csv.

    Parameters
    ----------
    fund : str
        Folder name under docs/6_fund_record/fund/.
    **flow
        Arguments of add_flow.

    Returns
    -------
    code : int
        0.
    """
    print(f"{fund}: recorded {fund_files.add_flow(fund, **flow)}")
    return 0


# FS4 Scorecard
def run_scorecard(fund, asof=None, issue=False):
    """
    Write docs/6_fund_record/fund/{fund}/records/{last session}-scorecard.pdf.

    Parameters
    ----------
    fund : str
        Folder name under docs/6_fund_record/fund/.
    asof : date or None
        Last day of the report; the last session with P&L if None.
    issue : bool
        True to keep a copy that is never replaced, because it is given to someone.

    Returns
    -------
    code : int
        0.
    """
    books = make_books(fund, asof)
    last = books.daily.index[-1].date()
    path = fund_files.FUND_ROOT / fund / "records" / f"{last}-scorecard.pdf"
    write_scorecard(path, books.settings, fee_on(books.settings.fees, last), books.daily, books.results, books.shares,
                    books.benchmark, books.notes, _strategy_views(books),
                    example_costs(books.daily, books.settings.fees, EXAMPLE))
    _finish(books, path, issue, "scorecard")

    return 0


# FS4, FS5 Rise per product that a momentum strategy ranked before it chose its positions
def _momentum(strategy, held):
    """
    Rise of every product of the strategy's universe up to the day before its last change of positions.

    Parameters
    ----------
    strategy : str
        Folder name under strategy/; its config has params lookback and skip.
    held : pd.DataFrame
        Its entry of read_positions.

    Returns
    -------
    signal : pd.Series or None
        Rise per product symbol, highest first. None if the gold has too few bars.
    """
    config, changes = loader.load_strategy(strategy).config, position_changes(held)
    end = ((changes[0][0] if changes else held.index[0]) - pd.Timedelta(days=1)).date()
    lookback, skip = config["params"]["lookback"], config["params"]["skip"]
    bars, _ = read_daily_bars(config["universe"], end - pd.Timedelta(days=2 * lookback), end,
                              pd.Timestamp(datetime.now(timezone.utc)))
    if bars.empty:
        return None
    closes = bars.assign(day=bars["timestamp"].dt.date).pivot(index="day", columns="instrument_id", values="close").astype(float)
    if len(closes) <= lookback:
        return None
    signal = (closes.shift(skip) / closes.shift(lookback) - 1).iloc[-1].dropna()

    return signal.rename(lambda i: i.split(":")[1]).sort_values(ascending=False)


# FS4 Return of a backtest in the period its parameters were chosen in, and after it
def _segments(strategy, returns):
    """
    Return of a backtest in the period its parameters were chosen in, and after it.

    Parameters
    ----------
    strategy : str
        Folder name under strategy/.
    returns : pd.Series
        Daily return per session.

    Returns
    -------
    segments : list of tuple
        (IS or OOS, first day, last day, return); empty if the strategy has no config.yaml.
    """
    if not (loader.STRATEGY_ROOT / strategy / "config.yaml").exists():
        return []
    labels = split_segments(returns.to_frame(), loader.load_strategy(strategy).config.get("split"))
    return [(s, own.index[0].date(), own.index[-1].date(), float((1 + own).prod() - 1))
            for s in ("IS", "OOS") if len(own := returns[labels == s])]


# FS4, FS5 Strategies the money is in on the last session
def _strategy_views(books):
    """
    Strategies the money is in on the last session.

    Parameters
    ----------
    books : Books
        The fund's books.

    Returns
    -------
    views : list of StrategyView
        One per strategy with a share; positions are None if they are of an earlier day.
    """
    held, last = read_positions(books.settings, books.results), books.daily.index[-1]
    owner = {} if books.settings.mode == "backtest" else {d.id: d.strategy for d in deployments.load_registry()}
    views = []
    for name, result in books.results.items():
        share, strategy = float(books.shares[name].iloc[-1]), owner.get(name, name)
        if not share:
            continue
        profile, positions = books.settings.profiles.get(strategy), held.get(name)
        # Positions of an earlier day would be shown as today's
        if positions is not None and positions.index[-1] != last:
            positions = None
        ranked = positions is not None and profile is not None and profile.get("signal") == "momentum"
        views.append(StrategyView(name, profile["name"] if profile else name, profile, share, result["return"], positions,
                                  _momentum(strategy, positions) if ranked else None,
                                  _segments(strategy, result["return"]) if books.settings.mode == "backtest" else []))
    return views


# FS5 Statement
def run_statement(fund, investor, asof=None, issue=False):
    """
    Write docs/6_fund_record/fund/{fund}/records/{last session}-statement-{investor}.pdf.

    Parameters
    ----------
    fund : str
        Folder name under docs/6_fund_record/fund/.
    investor : str
        Investor id.
    asof : date or None
        Last day of the statement; the last session with P&L if None.
    issue : bool
        True to keep a copy that is never replaced, because it is given to the investor.

    Returns
    -------
    code : int
        0.

    Raises
    ------
    ValueError
        If the investor is unknown or has not paid in yet.
    """
    books = make_books(fund, asof)
    if investor not in books.investors.index:
        raise ValueError(f"investor {investor} is not in docs/6_fund_record/fund/{fund}/{fund_files.INVESTORS}")
    history = investor_history(books.lots, investor)
    history = history.set_axis(pd.DatetimeIndex(history.index))
    last = books.daily.index[-1]
    # An investor who left keeps a value of 0
    history = history.reindex(books.daily.index[books.daily.index >= history.index[0]], fill_value=0.0)

    own = books.lots[books.lots["investor"] == investor]
    paid_in = own[own["contribution"] > 0]
    flows = [[r.lot, r.session, "contribution", r.contribution] for r in paid_in.itertuples()]
    redeemed = own[own["redemption"] > 0].groupby("session")["redemption"].sum()
    # A redemption can come out of several lots: one row per session, with the ids of its flows
    for session, cash in redeemed.items():
        ids = books.flows[(books.flows["investor"] == investor) & (books.flows["type"] == "redemption")
                          & (books.flows["date"] <= session)]["flow_id"]
        shown = {i for f in flows if f[2] == "redemption" for i in f[0].split("、")}
        flows.append(["、".join(i for i in ids if i not in shown), session, "redemption", cash])
    table = pd.DataFrame(flows, columns=["flow_id", "date", "type", "paid"]).sort_values("date", kind="stable")

    path = fund_files.FUND_ROOT / fund / "records" / f"{last.date()}-statement-{investor}.pdf"
    write_statement(path, books.settings, fee_on(books.settings.fees, last.date()), books.investors.loc[investor, "name"],
                    history, own[own["session"] == last.date()], table, books.daily, books.benchmark,
                    _strategy_views(books) if history["net_value"].iloc[-1] > 0 else [])
    _finish(books, path, issue, "statement", investor)

    return 0
