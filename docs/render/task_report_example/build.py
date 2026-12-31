"""
build.py - Write the sample task reports in docs/6_fund_record/fund/fund_example/S01_futures_momentum/: the backtest report,
the daily simulation and the live report of strategy_example.

The samples are a replay: the repository's own backtest, rebalance, daily-sim and performance commands run day by day from
FIRST to LAST on the local gold (data/gold; `python -m oxs.etl.copy_local` or a data update fills it). Only three things are not real:

    broker    ReplayBroker: every order fills in full at the day's close, one tick worse; it never connects to IBKR
    prices    the gold has no bars of the dated micro contracts, so a contract has the price of its continuous future
    config    config.yaml with CONFIG_CHANGES: no download, one rebalance a month

Everything runs in a temporary folder, so strategy/strategy_example/records/, data/ and S3 are never written. Run from the
repository root by `make task-report-examples`:

    uv run --no-sync python docs/render/task_report_example/build.py <repo root> [--out <folder>]
"""

# %%
# Imports
import argparse
import os
import shutil
import sys
import tempfile
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import exchange_calendars as xcals
import pandas as pd
import yaml

# %%
# Constants

NAME = "strategy_example"
OUT_DIR = Path("docs/6_fund_record/fund/fund_example/S01_futures_momentum")

# First and last session replayed, the calendar and the time zone of the strategy
FIRST, LAST = date(2026, 10, 1), date(2026, 12, 11)
CALENDAR, CT = "CMES", ZoneInfo("America/Chicago")

# Settings of config.yaml that the replay changes. One rebalance a month: the replay has one price a day, so the
# strategy's 14 rebalances a day would all see the same one
CONFIG_CHANGES = {"data": {"download": False},
                  "rebalance": {"days": "M", "times": ["14:30"], "timezone": "America/Chicago", "window_minutes": 10}}

# Account at the start, commission per contract and initial margin per contract, in USD
START_EQUITY, COMMISSION, MARGIN = 350_000.0, 0.62, 1500.0

# Folder of OUT_DIR -> files of records/ it holds
FILES = {"backtest_report": [f"{LAST}-backtest_*.pdf", "backtest-returns.csv"],
         "daily_sim_report": ["sim-pnl.csv", "sim-positions.csv"],
         "live_report": [f"{LAST}-live-trading.pdf", "strategy-pnl.csv", "performance-attribution.csv", "ibkr-positions.csv"]}


# %%
# Temporary Copy

# Point every loaded oxs module at the temporary folder
def redirect(work):
    data = work / "data"
    values = {"DATA_DIR": data, "PROVIDERS_DIR": data / "providers", "GOLD_DIR": data / "gold",
              "GOLD_LOCK": data / "gold" / "_meta" / "lock", "FEATURE_DIR": data / "feature",
              "STRATEGY_ROOT": work / "strategy", "REPO_ROOT": work, "BUCKET": None}
    for module in [m for name, m in list(sys.modules.items()) if name.startswith("oxs")]:
        for name, value in values.items():
            if hasattr(module, name):
                setattr(module, name, value)
        if hasattr(module, "account_folder"):
            module.account_folder = lambda account: work / "accounts" / account


def copy_strategy(root, work, now_file):
    """
    Copy the strategy and the gold; the copy has CONFIG_CHANGES and reads the replayed time instead of the clock.

    Parameters
    ----------
    root : Path
        Repository root.
    work : Path
        Temporary folder.
    now_file : Path
        File that holds the replayed time.

    Returns
    -------
    records : Path
        records/ of the copy.
    """
    source, folder = root / "strategy" / NAME, work / "strategy" / NAME
    folder.mkdir(parents=True)
    config = yaml.safe_load((source / "config.yaml").read_text(encoding="utf-8"))
    config["data"] |= CONFIG_CHANGES["data"]
    config["rebalance"] = CONFIG_CHANGES["rebalance"]
    (folder / "config.yaml").write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
    shutil.copy(source / "weights.py", folder)
    shutil.copy(root / "strategy" / "deployments.yaml", work / "strategy")

    # data.today_bar: false drops the bars that are not closed yet at the replayed time
    text, cut = (source / "data.py").read_text(encoding="utf-8"), 'bars[bars["timestamp"] <= data_as_of]'
    if text.count(cut) != 1:
        raise ValueError(f"{source / 'data.py'} no longer has {cut}; change copy_strategy with it")
    text = text.replace(cut, f'bars[bars["timestamp"] <= pd.Timestamp(open({str(now_file)!r}).read())]')
    (folder / "data.py").write_text(text, encoding="utf-8")
    shutil.copytree(root / "data" / "gold", work / "data" / "gold")

    return folder / "records"


# %%
# Broker

def make_replay_broker(close, info, records):
    """
    Broker class of the replay; its orders and fills last over all instances.

    Parameters
    ----------
    close : pd.DataFrame
        Closing prices. Index = session, Columns = continuous future.
    info : pd.DataFrame
        Dated contracts of the gold instrument table, Index = instrument_id.
    records : Path
        records/ of the strategy copy, for the position snapshots.

    Returns
    -------
    broker : type
        Subclass of tests.fakes.FakeBroker.
    """
    from oxs.broker_interface.base import AccountState, MarginImpact, OrderRecord, order_id_parts
    from oxs.simulation.workflow.workflow_ds import SIM_POSITION_COLUMNS
    from tests.fakes import FakeBroker

    member = {i: f"CONTFUT:{r.symbol}:{r.exchange}" for i, r in info.iterrows()}

    class ReplayBroker(FakeBroker):
        orders, fills = [], []

        def positions(self):
            held = Counter()
            for o in self.orders:
                held[o.instrument_id] += int(o.filled_qty) * (1 if o.side == "buy" else -1)
            return {i: qty for i, qty in held.items() if qty}

        def latest_prices(self, instrument_ids):
            row = close.loc[pd.Timestamp(self.now.date())]
            return {i: float(row[member[i]]) for i in instrument_ids}

        def account(self):
            # The start equity plus the P&L of the replayed fills at the day's close
            price = self.latest_prices(sorted({o.instrument_id for o in self.orders}))
            equity = START_EQUITY - sum(f["commission"] for f in self.fills)
            equity += sum((1 if o.side == "buy" else -1) * o.filled_qty * o.multiplier
                          * (price[o.instrument_id] - o.filled_avg_price) for o in self.orders)
            return AccountState(equity, 4 * equity, True, False, False, "ACTIVE")

        def margin(self, intents, order_type):
            return MarginImpact(0.0, MARGIN * sum(o.qty for o in intents), START_EQUITY, ())

        def orders_with_prefix(self, prefix, since):
            return [o for o in self.orders if o.client_order_id.startswith(prefix)]

        def fills_with_prefix(self, prefix):
            return [f for f in self.fills if f["client_order_id"].startswith(prefix)]

        def submit(self, intent, order_type):
            tick = float(info.loc[intent.instrument_id, "min_tick"])
            price = self.latest_prices([intent.instrument_id])[intent.instrument_id]
            price += tick if intent.side == "buy" else -tick
            day, reason = order_id_parts(intent.client_order_id)
            self.orders.append(OrderRecord(intent.client_order_id, intent.symbol, intent.side, intent.qty, intent.qty,
                                           price, "filled", self.now, day, reason, self.now, intent.instrument_id,
                                           intent.multiplier))
            self.fills.append({"client_order_id": intent.client_order_id, "qty": intent.qty,
                               "commission": COMMISSION * intent.qty})
            return "filled"

        def daily_closes(self, instrument_ids, start, end):
            rows = close[(close.index >= pd.Timestamp(start)) & (close.index <= pd.Timestamp(end))]
            return pd.DataFrame({i: rows[member[i]] for i in instrument_ids}, index=rows.index).rename_axis("day")

        def record_positions(self, taken_at, session, slot, positions, multipliers, prices):
            taken_at = self.now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            listed = sorted({*multipliers, *positions})
            rows = [[taken_at, i, session.isoformat(), slot, positions.get(i, 0), prices[i], multipliers[i],
                     round(positions.get(i, 0) * prices[i] * multipliers[i], 2)] for i in listed if i in prices]
            path = records / "ibkr-positions.csv"
            path.parent.mkdir(exist_ok=True)
            pd.DataFrame(rows, columns=SIM_POSITION_COLUMNS).to_csv(path, mode="a", header=not path.exists(), index=False)
            return [i for i in listed if i not in prices]

    return ReplayBroker


# %%
# Replay

def replay(root, work):
    """
    Run the backtest, then rebalance, daily-sim and performance of every session from FIRST to LAST.

    Parameters
    ----------
    root : Path
        Repository root.
    work : Path
        Empty temporary folder.

    Returns
    -------
    records : Path
        Folder with the written reports.

    Raises
    ------
    RuntimeError
        If a command does not end with exit code 0.
    """
    from oxs.etl import feature
    from oxs.etl.gold import read_daily_bars, read_instruments
    from oxs.live.workflow import workflow_pf, workflow_rb
    from oxs.simulation.workflow import workflow_bt, workflow_ds

    now_file = work / "now.txt"
    records = copy_strategy(root, work, now_file)
    redirect(work)

    # Prices and contracts
    universe = yaml.safe_load((records.parent / "config.yaml").read_text(encoding="utf-8"))["universe"]
    instruments = read_instruments()[0]
    info = instruments[instruments["sec_type"] == "FUT"].astype({"instrument_id": str}).set_index("instrument_id")
    bars = read_daily_bars(universe, date(FIRST.year, FIRST.month - 1, 1), LAST, pd.Timestamp(datetime.now(timezone.utc)))[0]
    bars = bars.assign(day=bars["timestamp"].dt.tz_convert("UTC").dt.normalize().dt.tz_localize(None))
    close = bars.pivot(index="day", columns="instrument_id", values="close")

    broker, at = make_replay_broker(close, info, records), {}
    workflow_rb.make_broker = workflow_pf.make_broker = lambda *args, **kwargs: broker(at["now"], is_open=at["open"])

    def run(command, day, hour, minute, is_open, *args, **kwargs):
        at.update(now=datetime(day.year, day.month, day.day, hour, minute, tzinfo=CT), open=is_open)
        now_file.write_text(at["now"].isoformat())
        if "now" in kwargs:
            kwargs["now"] = at["now"]
        if code := command(NAME, *args, **kwargs):
            raise RuntimeError(f"{command.__name__} on {day} ended with exit code {code}")

    feature.update_features(work / "strategy")
    run(workflow_bt.run_backtest, LAST, 16, 30, False, now=None)
    for session in xcals.get_calendar(CALENDAR).sessions_in_range(FIRST, LAST):
        day = session.date()
        if session not in close.index:
            print(f"{day}: no bars in the gold, skipped")
            continue
        run(workflow_rb.rebalance, day, 14, 31, True, submit=True)
        run(workflow_ds.run_daily_sim, day, 16, 30, False, now=None)
        run(workflow_pf.performance, day, 16, 30, False)

    return records


# %%
# Command Line

def main(argv=None):
    """
    Replay and copy the reports.

    Parameters
    ----------
    argv : list of str or None
        Arguments. sys.argv[1:] if None.

    Returns
    -------
    code : int
        0 on success.
    """
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("root", type=Path, help="repository root")
    parser.add_argument("--out", type=Path, help=f"write here instead of {OUT_DIR}")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    out = args.out or root / OUT_DIR

    # Before oxs is imported: local files only
    os.environ.pop("OXS_S3_BUCKET", None)
    sys.path[:0] = [str(root), str(root / "src")]
    with tempfile.TemporaryDirectory() as work:
        records = replay(root, Path(work).resolve())
        for folder, patterns in FILES.items():
            (out / folder).mkdir(parents=True, exist_ok=True)
            for pattern in patterns:
                (file,) = records.glob(pattern)
                shutil.copy(file, out / folder)
                print(f"wrote {out / folder / file.name}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
