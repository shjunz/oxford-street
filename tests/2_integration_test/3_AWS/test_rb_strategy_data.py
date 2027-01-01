"""
test_rb_strategy_data.py - Integration tests of strategy_example's data.py and
weights.py on a temporary public gold filled through FakeIB.
"""

# %%
# Imports
from dataclasses import replace
from datetime import date

import numpy as np
import pandas as pd
import pytest
import yaml

pytest.importorskip("ib_async")

from oxs.etl.feature import update_features
from oxs.strategy_loader import loader
from oxs.strategy_loader.loader import load_strategy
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
    product, an empty temporary gold and no shared features.
    """

    from oxs.live.brokers import ibkr
    monkeypatch.setattr(ibkr, "settings", lambda account: {"account": account})
    monkeypatch.setattr(ibkr, "connect", lambda s: FakeIB())
    s = load_strategy("strategy_example")
    return replace(s, config={**s.config, "features": None})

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

def test_today_bar_is_left_out_until_the_close(strategy, monkeypatch):
    """
    With data.today_bar false the bar of a session that has not closed yet is
    not returned; true keeps it.
    """

    now = pd.Timestamp.now("UTC")
    member = strategy.config["universe"][0]
    bars = pd.DataFrame({"instrument_id": member, "timestamp": [now - pd.Timedelta(days=1), now + pd.Timedelta(hours=1)],
                         "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0})
    monkeypatch.setattr(strategy.data, "read_daily_bars", lambda *args: (bars, []))
    counts = [len(strategy.data.fetch({**strategy.config, "data": {"download": False, "today_bar": flag}}, START, TODAY))
              for flag in (False, True)]
    assert counts == [1, 2]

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

# %%
# Shared Features

@pytest.mark.parametrize("name", ["strategy_example", "strategy_template"])
def test_fetch_adds_the_saved_features(strategy, data_dir, name):
    """
    One more column per (feature, member) and the files read; without saved
    features fetch fails instead of computing them.
    """

    ret = {"function": "return", "field": "close", "window": 5}
    features = {"set": "basic", "version": 1, "values": {"ret_5": ret}}
    config = {**strategy.config, "features": features}
    source = loader.STRATEGY_ROOT / name / "data.py"
    fetch = loader._import(source, f"features_{name}").fetch
    with pytest.raises(ValueError, match="run the data update"):
        fetch(config, START, TODAY)
    folder = data_dir.parent / "strategy" / "demo"
    folder.mkdir(parents=True)
    (folder / "config.yaml").write_text(yaml.safe_dump({"universe": config["universe"], "features": features}))
    update_features(folder.parent)
    frame = fetch({**config, "data": {"download": False}}, START, TODAY)
    expected = frame["close"] / frame["close"].shift(5) - 1
    pd.testing.assert_frame_equal(frame["ret_5"].iloc[5:], expected.iloc[5:])
    assert frame.attrs["feature_inputs"][0]["key"] == "feature/basic/v1/year=2026/feature.parquet"
    assert frame.attrs["notes"] == []
