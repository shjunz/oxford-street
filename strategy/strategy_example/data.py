'''
data.py - Daily bars of this strategy's universe from the public gold, in
the shape weights.compute expects.

The universe in config.yaml lists continuous futures as
CONTFUT:{symbol}:{exchange} (e.g. CONTFUT:MES:CME). The runner calls
fetch(config, start, end) with end = signal session; if IBKR has no bar for
that session yet, the last row is earlier and the runner blocks the run as
stale data.

fetch follows the trading round's data steps:
    RB3 Download and store what is missing with oxs.etl.workflow.workflow_md for the
       universe's products (contract details and continuous futures) through
       IB Gateway, with the paper.account connection settings. Skipped when
       config data.download is false (offline research on the gold already
       there).
    RB4.2 Read the universe's DailyBar rows from the public gold as of now
       (data_as_of): open, high, low and close, one column per (field,
       member). weights.py uses data["close"]; the backtest fills orders at
       the open, close or limit price (config paper.order_type). With config
       features, also the saved shared features, one column per (feature
       name, member); fetch never computes them. With data.today_bar false
       the bar of a session still trading is left out, so a live run and the
       backtest pick the same weights.
The strategy folder keeps no copy of the data. data_as_of and the gold files
read are put on the result's attrs for the run record.
'''

# %%
# Imports
from datetime import datetime, timezone

import pandas as pd

from oxs.etl.extraction.market.extract_market import REBALANCE_DATASETS
from oxs.etl.feature import read_features
from oxs.etl.gold import read_daily_bars
from oxs.etl.transform.market.ibkr.instruments import contfut_product
from oxs.etl.workflow.workflow_md import update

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
    Step RB3 (MD2–MD6 of the data update) for the universe's products, contract details and
    continuous futures only, intraday bars too with config.yaml
    data.bar_minutes. The socket stays open for the broker of the same
    run (oxs.live.brokers.ibkr closes it at exit).

    Parameters
    ----------
    config : dict
        config.yaml: universe, data.bar_minutes and paper.account are used.
    start : datetime.date
        Earliest date wanted for a product never downloaded.

    Returns
    -------
    None
    """

    from oxs.live.brokers.ibkr import connect, settings

    products = [contfut_product(m) for m in config["universe"]]
    minutes = (config.get("data") or {}).get("bar_minutes")
    intraday = {product: [minutes] for product in products} if minutes else None
    update(connect(settings(config["paper"]["account"])), products, start, REBALANCE_DATASETS, intraday=intraday)

# Daily bars of the universe
def fetch(config, start, end):
    """
    Daily bars of the universe between two sessions, one column per
    (field, member).

    Parameters
    ----------
    config : dict
        config.yaml: universe, data.download, data.today_bar, paper.account and
        features are used.
    start, end : date
        First and last session, inclusive.

    Returns
    -------
    bars : pd.DataFrame
        Index = session dates (tz-naive, ascending), Columns = two levels
        (field in FIELDS or feature name, universe member), e.g.
        bars["close"] has one column per member. attrs["data_as_of"] = UTC time of the gold read (ISO),
        attrs["gold_inputs"] = gold files read; with features also
        attrs["feature_inputs"] and attrs["notes"], features out of date.

    Raises
    ------
    ValueError
        If the gold has no row of the universe between start and end, or the
        shared features are not saved as config.yaml defines them.
    """

    universe = list(config["universe"])
    start, end = pd.Timestamp(start).date(), pd.Timestamp(end).date()

    # RB3 Download what the public gold lacks
    if config["data"].get("download", True):
        _download(config, start)

    # RB4.2 The universe's rows as of now, one column per member, indexed by session date
    data_as_of = pd.Timestamp(datetime.now(timezone.utc))
    bars, gold_inputs = read_daily_bars(universe, start, end, data_as_of)

    # Closed sessions only: a bar's timestamp is its session's close
    if config["data"].get("today_bar") is False:
        bars = bars[bars["timestamp"] <= data_as_of]
    if bars.empty:
        raise ValueError(f"public gold has no daily bars of {universe} from {start} to {end}")

    # Shared features saved by the data update
    fields, attrs, features = list(FIELDS), {}, config.get("features")
    if features:
        values, feature_inputs, notes = read_features(features, bars, data_as_of)
        bars = bars.merge(values, on=["instrument_id", "timestamp"], how="left")
        fields += list(features["values"])
        attrs = {"feature_inputs": feature_inputs, "notes": notes}

    bars = bars.assign(date=bars["timestamp"].dt.tz_convert("UTC").dt.normalize().dt.tz_localize(None))
    frame = bars.pivot(index="date", columns="instrument_id", values=fields)
    frame = frame.reindex(columns=pd.MultiIndex.from_product([fields, universe])).astype(float)
    frame = frame.rename_axis(index=None, columns=[None, None]).sort_index()
    frame.attrs = {"data_as_of": data_as_of.isoformat(timespec="seconds"), "gold_inputs": gold_inputs,
                   **attrs}

    return frame
