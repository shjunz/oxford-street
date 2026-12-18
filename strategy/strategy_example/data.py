'''
data.py - Daily bars of this strategy's universe from the public gold, in
the shape weights.compute expects.

The universe in config.yaml lists continuous futures as
CONTFUT:{symbol}:{exchange} (e.g. CONTFUT:MES:CME). The runner calls
fetch(config, start, end) with end = signal session; if IBKR has no bar for
that session yet, the last row is earlier and the runner blocks the run as
stale data.

fetch follows the trading round's data steps:
    ⑩ Download what is missing: steps Ⅰ-Ⅳ of oxs.etl.provider.ibkr for the
       universe's products (contract details and continuous futures) through
       IB Gateway, with the paper.account connection settings. Skipped when
       config data.download is false (offline research on the gold already
       there).
    ⑫ Read the universe's DailyBar rows from the public gold as of now
       (data_as_of): open, high, low and close, one column per (field,
       member). weights.py uses data["close"]; the backtest fills orders at
       the open, close or limit price (config paper.order_type).
The strategy folder keeps no copy of the data. data_as_of and the gold files
read are put on the result's attrs for the run record.
'''

# %%
# Imports
from datetime import datetime, timezone

import pandas as pd

from oxs.etl.gold import read_daily_bars
from oxs.etl.provider.ibkr.instruments import contfut_product
from oxs.etl.provider.ibkr.pipeline import REBALANCE_DATASETS, update

# %%
# Constants

# DailyBar fields returned, the first column level. Continuous futures have
# no close_adj (IBKR adjusts only dated contracts)
FIELDS = ["open", "high", "low", "close"]

# %%
# Fetch

# Missing data of the universe downloaded into the public gold
def _download(config, start):
    """
    Step ⑩: steps Ⅰ-Ⅳ for the universe's products, contract details and
    continuous futures only. The socket stays open for the broker of the same
    run (oxs.live.brokers.ibkr closes it at exit).

    Parameters
    ----------
    config : dict
        config.yaml: universe and paper.account are used.
    start : datetime.date
        Earliest date wanted for a product never downloaded.

    Returns
    -------
    None
    """

    from oxs.live.brokers.ibkr import connect, settings

    products = [contfut_product(m) for m in config["universe"]]
    update(connect(settings(config["paper"]["account"])), products, start, REBALANCE_DATASETS)

# Daily bars of the universe
def fetch(config, start, end):
    """
    Daily bars of the universe between two sessions, one column per
    (field, member).

    Parameters
    ----------
    config : dict
        config.yaml: universe, data.download and paper.account are used.
    start, end : date
        First and last session, inclusive.

    Returns
    -------
    bars : pd.DataFrame
        Index = session dates (tz-naive, ascending), Columns = two levels
        (field in FIELDS, universe member), e.g. bars["close"] has one column
        per member. attrs["data_as_of"] = UTC time of the gold read (ISO),
        attrs["gold_inputs"] = gold files read.

    Raises
    ------
    ValueError
        If the gold has no row of the universe between start and end.
    """

    universe = list(config["universe"])
    start, end = pd.Timestamp(start).date(), pd.Timestamp(end).date()

    # ⑩ Download what the public gold lacks
    if config["data"].get("download", True):
        _download(config, start)

    # ⑫ The universe's rows as of now, one column per member, indexed by session date
    data_as_of = pd.Timestamp(datetime.now(timezone.utc))
    bars, gold_inputs = read_daily_bars(universe, start, end, data_as_of)
    if bars.empty:
        raise ValueError(f"public gold has no daily bars of {universe} from {start} to {end}")
    bars = bars.assign(date=bars["timestamp"].dt.tz_convert("UTC").dt.normalize().dt.tz_localize(None))
    frame = bars.pivot(index="date", columns="instrument_id", values=FIELDS)
    frame = frame.reindex(columns=pd.MultiIndex.from_product([FIELDS, universe])).astype(float)
    frame = frame.rename_axis(index=None, columns=[None, None]).sort_index()
    frame.attrs = {"data_as_of": data_as_of.isoformat(timespec="seconds"), "gold_inputs": gold_inputs}

    return frame
