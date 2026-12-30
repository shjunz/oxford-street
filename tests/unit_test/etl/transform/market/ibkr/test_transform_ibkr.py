"""
test_transform_ibkr.py - Unit tests of oxs.etl.transform.market.ibkr.transform_ibkr:
exchange close timestamps and the standard rows of IBKR bar files.
"""

# %%
# Imports
from datetime import date

import pandas as pd
import pytest

from oxs.etl.extraction.market.extract_market import download
from oxs.etl.extraction.market.ibkr.extract_ibkr import IBKRMarket
from oxs.etl.transform.market.ibkr.transform_ibkr import _downloads, _timestamps, clean_bars
from tests.fakes import SMALL, TODAY, FakeIB

# The downloads build ib_async contracts
pytest.importorskip("ib_async")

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
