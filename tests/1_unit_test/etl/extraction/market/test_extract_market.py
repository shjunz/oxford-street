"""
test_extract_market.py - Unit tests of oxs.etl.extraction.market.extract_market:
products and download planning, through IBKRMarket and a fake IB Gateway.
"""

# %%
# Imports
from datetime import date, datetime, timezone

import pytest

from oxs.etl.extraction.market.extract_market import (ALL_DATASETS, REBALANCE_DATASETS, _download_start, download,
                                                     strategy_intraday, strategy_products)
from oxs.etl.extraction.market.ibkr.extract_ibkr import IBKRMarket
from tests.fakes import SMALL, TODAY, FakeIB

# The downloads build ib_async contracts
pytest.importorskip("ib_async")

# %%
# Products

def test_strategy_products(data_dir, tmp_path):
    """
    Products come from every strategy's universe, CONTFUT members only,
    written as text or as {instrument_id: ...}; an empty config is skipped.
    """

    root = tmp_path / "strategy"
    for name, text in {"a": "universe: [CONTFUT:MES:CME, CONTFUT:MGC:COMEX]\n",
                       "b": "universe:\n  - instrument_id: CONTFUT:MES:CME\n  - '1002'\n",
                       "c": ""}.items():
        (root / name).mkdir(parents=True)
        (root / name / "config.yaml").write_text(text)
    assert strategy_products() == [("MES", "CME"), ("MGC", "COMEX")]

def test_strategy_intraday(data_dir, tmp_path):
    """
    Intraday bar lengths come from every strategy that sets data.bar_minutes,
    for its CONTFUT members only; a strategy without it is skipped.
    """

    root = tmp_path / "strategy"
    for name, text in {"a": "universe: [CONTFUT:MES:CME, '1002']\ndata: {bar_minutes: 30}\n",
                       "b": "universe: [CONTFUT:MES:CME, CONTFUT:MGC:COMEX]\ndata: {bar_minutes: 15}\n",
                       "c": "universe: [CONTFUT:MGC:COMEX]\ndata: {}\n"}.items():
        (root / name).mkdir(parents=True)
        (root / name / "config.yaml").write_text(text)
    assert strategy_intraday() == {("MES", "CME"): [15, 30], ("MGC", "COMEX"): [15]}

# %%
# Download Planning

@pytest.mark.parametrize("last,covered,first", [
    (None, None, date(2024, 1, 1)),
    (date(2026, 12, 11), date(2024, 1, 1), date(2026, 12, 8)),
    (date(2026, 12, 11), date(2023, 6, 1), date(2026, 12, 8)),
    (date(2024, 1, 2), date(2024, 1, 1), date(2024, 1, 1)),
    (date(2026, 12, 11), date(2026, 5, 1), date(2024, 1, 1)),
    (date(2026, 12, 11), None, date(2024, 1, 1)),
])
def test_download_start(last, covered, first):
    """
    From `start` if never downloaded or if `start` is before everything
    downloaded so far, else OVERLAP_DAYS before the last download, never
    before `start`.
    """

    assert _download_start(date(2024, 1, 1), last, covered) == first

def test_download_start_after_the_last_download_leaves_no_gap():
    """
    A `start` after the last download continues from the last download, so
    the days in between are not skipped for good.
    """

    assert _download_start(date(2026, 12, 1), date(2026, 10, 1), date(2018, 1, 1)) == date(2026, 9, 28)

def test_download_skips_old_and_expired_contracts(data_dir):
    """
    Contracts that expired before `start` are skipped; ADJUSTED_LAST is only
    asked for live contracts.
    """

    ib = FakeIB(SMALL)
    download(IBKRMarket(ib), [("MES", "CME")], date(2026, 10, 1), today=TODAY)
    asked = {(what, key) for what, key, _ in ib.requests}
    assert asked == {("TRADES", 1002), ("TRADES", 1003), ("ADJUSTED_LAST", 1002), ("ADJUSTED_LAST", 1003),
                     ("TRADES", "CONTFUT:MES")}

def test_download_expired_contract_only_until_downloaded_after_expiry(data_dir, download_clock):
    """
    An expired contract is downloaded until one download happens after its
    last trade date; later runs leave it alone.
    """

    ib = FakeIB(SMALL)
    download_clock(datetime(2026, 12, 11, 23, 0, tzinfo=timezone.utc))
    download(IBKRMarket(ib), [("MES", "CME")], date(2026, 9, 1), datasets=("CONTRACT_DETAILS", "TRADES"), today=TODAY)
    assert ("TRADES", 1001) in {(w, k) for w, k, _ in ib.requests}
    ib.requests.clear()
    download(IBKRMarket(ib), [("MES", "CME")], date(2026, 9, 1), datasets=("CONTRACT_DETAILS", "TRADES"), today=TODAY)
    assert ("TRADES", 1001) not in {(w, k) for w, k, _ in ib.requests}

def test_earlier_start_backfills(data_dir, download_clock):
    """
    A download asking for an earlier start than every download so far gets
    the history from that start again, the continuous future and the
    expired contract included; the same start again continues from the
    last download.
    """

    ib = FakeIB(SMALL)
    download_clock(datetime(2026, 12, 11, 23, 0, tzinfo=timezone.utc))
    download(IBKRMarket(ib), [("MES", "CME")], date(2026, 11, 2), today=TODAY)
    ib.requests.clear()
    download(IBKRMarket(ib), [("MES", "CME")], date(2026, 9, 1), today=TODAY)
    asked = {(w, k) for w, k, _ in ib.requests}
    assert {("TRADES", "CONTFUT:MES"), ("TRADES", 1001)} <= asked
    bronze = data_dir / "providers" / "ibkr" / "bronze" / "CONTFUT"
    assert any("date=20260901-" in p.name for p in bronze.glob("*.csv"))
    ib.requests.clear()
    download_clock(datetime(2026, 12, 14, 23, 0, tzinfo=timezone.utc))
    download(IBKRMarket(ib), [("MES", "CME")], date(2026, 9, 1), today=date(2026, 12, 14))
    assert ("TRADES", 1001) not in {(w, k) for w, k, _ in ib.requests}
    assert any("date=20261208-" in p.name for p in bronze.glob("*.csv"))

def test_rebalance_download_asks_only_continuous_futures(data_dir):
    """
    A rebalance's own update downloads contract details and continuous futures only.
    """

    ib = FakeIB(SMALL)
    paths = download(IBKRMarket(ib), SMALL, date(2026, 12, 1), REBALANCE_DATASETS, today=TODAY)
    assert {w for w, _, _ in ib.requests} == {"TRADES"}
    assert {k for _, k, _ in ib.requests} == {"CONTFUT:MES", "CONTFUT:MGC"}
    assert sorted(p.parent.name for p in paths) == ["CONTFUT", "CONTFUT", "CONTRACT_DETAILS", "CONTRACT_DETAILS"]
    assert set(REBALANCE_DATASETS) < set(ALL_DATASETS)

def test_contract_details_downloaded_once_a_day(data_dir, monkeypatch):
    """
    A second download on the same day reuses that day's contract details:
    no request, and the file is not returned for loading again. The next
    day asks again.
    """

    ib = FakeIB(SMALL)
    asked = []
    real = ib.reqContractDetails
    monkeypatch.setattr(ib, "reqContractDetails", lambda c: asked.append(c.symbol) or real(c))
    download(IBKRMarket(ib), [("MES", "CME")], date(2026, 12, 1), REBALANCE_DATASETS, today=TODAY)
    paths = download(IBKRMarket(ib), [("MES", "CME")], date(2026, 12, 1), REBALANCE_DATASETS, today=TODAY)
    assert asked == ["MES"]
    assert [p.parent.name for p in paths] == ["CONTFUT"]
    download(IBKRMarket(ib), [("MES", "CME")], date(2026, 12, 1), REBALANCE_DATASETS, today=date(2026, 12, 14))
    assert asked == ["MES", "MES"]

def test_expired_contract_downloaded_once_more_the_day_after_expiry(data_dir):
    """
    A download dated the day after the last trade date may have run before
    the last session closed on the exchange, so the next run asks again.
    """

    ib = FakeIB(SMALL)
    download(IBKRMarket(ib), [("MES", "CME")], date(2026, 9, 1), ("CONTRACT_DETAILS", "TRADES"), today=date(2026, 9, 19))
    ib.requests.clear()
    download(IBKRMarket(ib), [("MES", "CME")], date(2026, 9, 1), ("CONTRACT_DETAILS", "TRADES"), today=date(2026, 9, 21))
    assert ("TRADES", 1001) in {(w, k) for w, k, _ in ib.requests}
    ib.requests.clear()
    download(IBKRMarket(ib), [("MES", "CME")], date(2026, 9, 1), ("CONTRACT_DETAILS", "TRADES"), today=date(2026, 9, 22))
    assert ("TRADES", 1001) not in {(w, k) for w, k, _ in ib.requests}
