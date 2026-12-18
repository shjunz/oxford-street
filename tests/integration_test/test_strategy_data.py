"""
test_strategy_data.py - Integration tests of strategy_example's data.py and
weights.py on a temporary public gold filled through FakeIB.
"""

# %%
# Imports
from datetime import date

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("ib_async")

from oxs.live.loader import load_strategy
from tests.fakes import TODAY, FakeIB

# %%
# Constants

# First date read; enough sessions for the 126 + 21 session momentum window
START = date(2026, 1, 2)

# %%
# Helpers

# strategy_example whose data.py downloads from FakeIB
@pytest.fixture
def strategy(data_dir, monkeypatch):
    """
    strategy_example with IB Gateway replaced by FakeIB over every CATALOG
    product, and an empty temporary gold.
    """

    from oxs.live.brokers import ibkr
    monkeypatch.setattr(ibkr, "settings", lambda account: {"account": account})
    monkeypatch.setattr(ibkr, "connect", lambda s: FakeIB())
    return load_strategy("strategy_example")

# %%
# Data

def test_fetch_downloads_then_reads_gold(strategy, data_dir):
    """
    fetch fills the empty gold through IB Gateway and returns open, high,
    low and close per universe member up to the last bar, with data_as_of
    and the gold files read on attrs.
    """

    frame = strategy.data.fetch(strategy.config, START, TODAY)
    universe = strategy.config["universe"]
    assert frame.columns.tolist() == [(f, m) for f in ("open", "high", "low", "close") for m in universe]
    assert frame.index.max() == pd.Timestamp(TODAY) and frame.index.min() >= pd.Timestamp(START)
    assert frame["close"].notna().all().all()
    assert frame.attrs["data_as_of"]
    assert {g["key"] for g in frame.attrs["gold_inputs"]} == {"gold/daily_bar/year=2026/daily_bar.parquet"}
    assert (data_dir / "gold" / "daily_bar" / "year=2026" / "daily_bar.parquet").exists()

def test_fetch_without_download_needs_gold(strategy):
    """
    With data.download false nothing is downloaded, so an empty gold raises.
    """

    config = {**strategy.config, "data": {"download": False}}
    with pytest.raises(ValueError, match="public gold has no daily bars"):
        strategy.data.fetch(config, START, TODAY)

def test_fetch_without_download_reads_existing_gold(strategy):
    """
    After one download, data.download false reads the same frame offline.
    """

    online = strategy.data.fetch(strategy.config, START, TODAY)
    offline = strategy.data.fetch({**strategy.config, "data": {"download": False}}, START, TODAY)
    pd.testing.assert_frame_equal(online, offline)

# %%
# Weights

def test_weights_respect_config(strategy):
    """
    The last session's weights hold top_n members at gross / top_n each,
    long only, within the paper limits.
    """

    frame = strategy.data.fetch(strategy.config, START, TODAY)
    params, limits = strategy.config["params"], strategy.paper["limits"]
    weights = strategy.weights.compute(frame, params)
    assert weights.index.equals(frame.index)
    last = weights.iloc[-1].fillna(0.0)
    held = last[last != 0]
    assert len(held) == params["top_n"]
    assert held.to_numpy() == pytest.approx(np.full(params["top_n"], params["gross"] / params["top_n"]))
    assert (last >= 0).all() and last.abs().max() <= limits["max_weight"]
    assert last.abs().sum() <= limits["max_gross"]
