"""
test_transform_ibkr.py - Unit tests of oxs.etl.transform.market.ibkr.transform_ibkr:
exchange close timestamps and the standard rows of IBKR bar files.
"""

# %%
# Imports
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from oxs.etl.extraction.market.extract_market import download
from oxs.etl.extraction.market.ibkr.extract_ibkr import IBKRMarket
from oxs.etl.transform.market.ibkr.transform_ibkr import _downloads, _timestamps, clean_bars, instruments
from tests.fakes import SMALL, TODAY, FakeIB

# The downloads build ib_async contracts
pytest.importorskip("ib_async")

# %%
# Constants

# Bronze files IB Gateway really sent, kept on this machine only (README.md there)
SAMPLES = Path(__file__).resolve().parents[5] / "samples" / "ibkr"

# %%
# Helpers

# Sample files of some datasets
def _samples(*datasets):
    """
    Bronze CSV files of the samples, by name; skips the test if a dataset has
    none.
    """

    found = {dataset: sorted((SAMPLES / dataset).glob("*.csv")) for dataset in datasets}
    missing = [dataset for dataset, paths in found.items() if not paths]
    if missing:
        pytest.skip(f"no real IBKR files of {', '.join(missing)}: see tests/samples/ibkr/README.md")

    return [path for paths in found.values() for path in paths]

# Instruments of the sample contract details
def _instruments():
    """
    Instrument rows by instrument_id.
    """

    return instruments(_samples("CONTRACT_DETAILS"))[0].set_index("instrument_id")

# %%
# Standardization

def test_timestamps_unknown_exchange():
    """
    A bar on an exchange without a calendar is an error.
    """

    with pytest.raises(KeyError, match="NOWHERE"):
        _timestamps(pd.Series(pd.to_datetime(["2026-12-11"])), pd.Series(["NOWHERE"]))

def test_timestamps_per_exchange():
    """
    Each row gets the close of its own exchange's calendar.
    """

    dates = pd.Series(pd.to_datetime(["2026-12-11", "2026-12-11"]))
    out = _timestamps(dates, pd.Series(["CME", "EUREX"]))
    assert out.iloc[0] == pd.Timestamp("2026-12-11 22:00", tz="UTC")
    assert out.iloc[1] != out.iloc[0]

def test_downloads_are_all_kept_in_time_order():
    """
    The same (instrument_id, timestamp) is kept once per download, oldest
    first; no frame gives an empty table with the columns.
    """

    t0, t1 = pd.Timestamp("2026-12-10", tz="UTC"), pd.Timestamp("2026-12-11", tz="UTC")
    a = pd.DataFrame({"instrument_id": ["1"], "timestamp": [t0], "close": [1.0], "known_from": [t1]})
    b = pd.DataFrame({"instrument_id": ["1"], "timestamp": [t0], "close": [2.0], "known_from": [t0]})
    assert _downloads([a, b, a], ["close"])["close"].tolist() == [2.0, 1.0]
    assert _downloads([], ["close"]).columns.tolist() == ["instrument_id", "timestamp", "close", "known_from"]

def test_clean_bars_splits_trade_and_adjusted(data_dir):
    """
    TRADES and CONTFUT give OHLC with close_raw = close; ADJUSTED_LAST gives
    close_adj; continuous futures get CONTFUT ids.
    """

    ib = FakeIB(SMALL)
    paths = download(IBKRMarket(ib), [("MES", "CME")], date(2026, 12, 7), today=TODAY)
    exchanges = pd.Series({"1002": "CME", "1003": "CME"})
    trades, adjusted = clean_bars([p for p in paths if p.parent.name != "CONTRACT_DETAILS"], exchanges)
    assert set(trades["instrument_id"]) == {"1002", "1003", "CONTFUT:MES:CME"}
    assert (trades["close_raw"] == trades["close"]).all()
    assert set(adjusted["instrument_id"]) == {"1002", "1003"}
    assert adjusted.columns.tolist() == ["instrument_id", "timestamp", "close_adj", "known_from"]
    assert str(trades["timestamp"].dt.tz) == "UTC"

# %%
# Real IBKR Samples

def test_real_days_without_volume_are_kept():
    """
    IBKR sends a continuous future's days without a trade as one price and volume
    0; every row sent becomes a DailyBar row with the same close and volume.
    """

    paths = _samples("CONTFUT")
    sent = pd.concat([pd.read_csv(path) for path in paths])
    trades, _ = clean_bars(paths, pd.Series(dtype="string"))
    assert len(trades) == len(sent)
    assert sorted(zip(trades["close"], trades["volume"])) == sorted(zip(sent["close"], sent["volume"]))

def test_real_adjusted_close_equals_the_trade_close():
    """
    ADJUSTED_LAST of a dated contract has the same closes as TRADES: a future
    pays no dividend.
    """

    trades, adjusted = clean_bars(_samples("TRADES", "ADJUSTED_LAST"), _instruments()["exchange"])
    days = ["instrument_id", "timestamp"]
    both = trades.drop_duplicates(days, keep="last").merge(adjusted.drop_duplicates(days, keep="last"), on=days)
    assert len(both) > 0
    assert both["close_adj"].tolist() == both["close_raw"].tolist()

def test_real_prices_are_on_the_tick_of_their_contract():
    """
    Every real price is a whole number of the min_tick read from the real
    contract details.
    """

    details = _instruments()
    trades, _ = clean_bars(_samples("CONTFUT", "TRADES"), details["exchange"])
    tick = trades["instrument_id"].map(details["min_tick"]).astype(float)
    steps = trades[["open", "high", "low", "close"]].div(tick, axis=0)
    assert ((steps - steps.round()).abs() < 1e-6).all(axis=None)

@pytest.mark.parametrize("dataset", ["CONTFUT", "TRADES", "ADJUSTED_LAST", "CONTRACT_DETAILS"])
def test_fake_gateway_files_have_the_columns_of_real_ones(data_dir, dataset):
    """
    A file downloaded from FakeIB has every column of the real file, in the same
    order; contract details may have newer columns after them.
    """

    real = pd.read_csv(_samples(dataset)[0]).columns.tolist()
    paths = download(IBKRMarket(FakeIB(SMALL)), [("MES", "CME")], date(2026, 12, 7), today=TODAY)
    fake = pd.read_csv(next(path for path in paths if path.parent.name == dataset)).columns.tolist()
    assert fake[:len(real)] == real
    assert dataset == "CONTRACT_DETAILS" or fake == real
