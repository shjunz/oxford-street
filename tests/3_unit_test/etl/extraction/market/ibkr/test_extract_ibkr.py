"""
test_extract_ibkr.py - Unit tests of oxs.etl.extraction.market.ibkr.extract_ibkr: bronze files,
download records and the IBKR downloads, against a fake IB Gateway.
"""

# %%
# Imports
import json
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pandas as pd
import pytest

from oxs.etl.extraction.market.ibkr import extract_ibkr as extract
from oxs.etl.extraction.market.ibkr.extract_ibkr import (_duration, download_contfut_bars, download_contract_bars,
                                                         download_contracts, downloads, first_download,
                                                         last_download, read_bronze)
from tests.fakes import SMALL, TODAY, FakeIB

# The downloads build ib_async contracts
pytest.importorskip("ib_async")

# %%
# Constants

# Download time of every test download
DOWNLOADED_AT = datetime(2026, 12, 11, 22, 30, tzinfo=timezone.utc)

# %%
# Fixtures

# Fake gateway with a fixed download time
@pytest.fixture
def ib(data_dir, download_clock):
    """
    FakeIB with MES and MGC, downloads stamped DOWNLOADED_AT.
    """

    download_clock(DOWNLOADED_AT)

    return FakeIB(SMALL)

# CONTRACT_DETAILS row of one contract
def _row(ib, local):
    """
    The CONTRACT_DETAILS bronze row of one MES contract.

    Parameters
    ----------
    ib : FakeIB
        Fake gateway.
    local : str
        localSymbol, e.g. "MESZ6".

    Returns
    -------
    row : pd.Series
        The contract's row, IBKR field names.
    """

    rows, _ = read_bronze(download_contracts(ib, "MES", "CME", TODAY))

    return rows.loc[rows["localSymbol"] == local].iloc[0]

# %%
# Durations

@pytest.mark.parametrize("start,end,text", [
    (date(2026, 12, 11), date(2026, 12, 11), "1 D"),
    (date(2025, 12, 12), date(2026, 12, 11), "365 D"),
    (date(2025, 12, 11), date(2026, 12, 11), "2 Y"),
])
def test_duration(start, end, text):
    """
    Days up to a year, whole years beyond.
    """

    assert _duration(start, end) == text

# %%
# Contract Details

def test_download_contracts_writes_csv_and_record(ib, data_dir):
    """
    Contract details go to one CSV, sorted by last trade date, with a
    DownloadRecord naming the provider, dataset and filters.
    """

    path = download_contracts(ib, "MES", "CME", TODAY)
    assert path.relative_to(data_dir).as_posix() == \
        "providers/ibkr/bronze/CONTRACT_DETAILS/20261211_exchange=CME_symbol=MES.csv"
    rows, downloaded_at = read_bronze(path)
    assert rows["localSymbol"].tolist() == ["MESU6", "MESZ6", "MESH7"]
    assert rows["conId"].dtype == "string" and rows["conId"].tolist() == ["1001", "1002", "1003"]
    assert downloaded_at == pd.Timestamp(DOWNLOADED_AT)
    record = json.loads(path.with_suffix(".json").read_text())
    assert record == {"provider": "ibkr", "table": "CONTRACT_DETAILS", "filters": {"exchange": "CME", "symbol": "MES"},
                      "columns": None, "downloaded_at": "2026-12-11T22:30:00+00:00"}
    assert not list(path.parent.glob("*.part"))

def test_download_contracts_drops_time_of_last_trade_date(data_dir, download_clock):
    """
    A last trade date with a time keeps only YYYYMMDD.
    """

    download_clock(DOWNLOADED_AT)
    contract = SimpleNamespace(conId=1, secType="FUT", symbol="ES", localSymbol="ESZ6", tradingClass="ES",
                               exchange="CME", currency="USD", multiplier="50",
                               lastTradeDateOrContractMonth="20261218 08:30 US/Central")
    ib = SimpleNamespace(reqContractDetails=lambda c: [
        SimpleNamespace(contract=contract, longName="E-mini", minTick=0.25, contractMonth="202612",
                        timeZoneId="US/Central", lastTradeTime="08:30", tradingHours="", liquidHours="")])
    rows, _ = read_bronze(download_contracts(ib, "ES", "CME", TODAY))
    assert rows["lastTradeDateOrContractMonth"].tolist() == ["20261218"]

def test_download_contracts_unknown_product(ib):
    """
    A product IBKR does not know raises, and nothing is written.
    """

    with pytest.raises(ValueError, match="no futures contract XX on CME"):
        download_contracts(ib, "XX", "CME", TODAY)
    assert downloads("CONTRACT_DETAILS") == []

# %%
# Bars

def test_download_contract_bars_trades_end_at_last_trade(ib):
    """
    TRADES of an expired contract end at its last trade date and keep only
    rows from `start`.
    """

    path = download_contract_bars(ib, "TRADES", _row(ib, "MESU6"), date(2026, 9, 1), TODAY)
    rows, _ = read_bronze(path)
    assert rows.columns.tolist() == ["conId", "date", "open", "high", "low", "close", "volume"]
    assert rows["date"].min() >= "2026-09-01" and rows["date"].max() == "2026-09-18"
    assert ib.requests[-1] == ("TRADES", 1001, "20260918 23:59:59")
    assert json.loads(path.with_suffix(".json").read_text())["filters"] == {"conId": "1001",
                                                                            "date": {"gte": "2026-09-01"}}

def test_download_contract_bars_adjusted_ends_now(ib):
    """
    ADJUSTED_LAST is asked without an end date (IBKR requires it).
    """

    path = download_contract_bars(ib, "ADJUSTED_LAST", _row(ib, "MESZ6"), date(2026, 12, 1), TODAY)
    assert ib.requests[-1] == ("ADJUSTED_LAST", 1002, "")
    assert read_bronze(path)[0]["date"].max() == TODAY.isoformat()

def test_download_contract_bars_none_when_empty(ib, data_dir):
    """
    No bar from `start` on: nothing is written and None is returned.
    """

    assert download_contract_bars(ib, "TRADES", _row(ib, "MESU6"), date(2026, 10, 1), TODAY) is None
    assert downloads("TRADES") == []

def test_download_contfut_bars(ib):
    """
    Continuous future bars carry their product in the first two columns.
    """

    rows, _ = read_bronze(download_contfut_bars(ib, "MGC", "COMEX", date(2026, 12, 1), TODAY))
    assert rows.columns.tolist()[:3] == ["symbol", "exchange", "date"]
    assert set(rows["symbol"]) == {"MGC"} and set(rows["exchange"]) == {"COMEX"}
    assert rows["date"].min() == "2026-12-01"

def test_download_contfut_bars_unknown_product(ib):
    """
    A continuous future IBKR cannot resolve raises.
    """

    with pytest.raises(ValueError, match="no continuous future MNQ on CME"):
        download_contfut_bars(ib, "MNQ", "CME", date(2026, 12, 1), TODAY)

# %%
# Download Records

def test_last_download_matches_identity(ib, download_clock):
    """
    last_download gives the date in the file name of the latest download of
    the matching contract or product, not the UTC date it was downloaded at,
    None if it was never downloaded; filter values compare as text.
    """

    download_contfut_bars(ib, "MES", "CME", date(2026, 12, 1), date(2026, 12, 9))
    download_clock(datetime(2026, 12, 14, 1, 0, tzinfo=timezone.utc))
    download_contfut_bars(ib, "MES", "CME", date(2026, 12, 1), date(2026, 12, 14))
    download_contract_bars(ib, "TRADES", _row(ib, "MESZ6"), date(2026, 12, 1), TODAY)
    assert last_download("CONTFUT", symbol="MES", exchange="CME") == date(2026, 12, 14)
    assert last_download("CONTFUT", symbol="MGC", exchange="COMEX") is None
    assert last_download("TRADES", conId=1002) == TODAY
    assert [r["path"].name for r in downloads("CONTFUT")] == [
        "20261209_date=20261201-_exchange=CME_symbol=MES.csv", "20261214_date=20261201-_exchange=CME_symbol=MES.csv"]

def test_downloads_read_filters_from_file_names(data_dir):
    """
    downloads reads every filter from the file name, values with dots and
    dashes included, and leaves out a CSV without its DownloadRecord.
    """

    folder = data_dir / "providers" / "ibkr" / "bronze" / "CONTFUT"
    folder.mkdir(parents=True)
    for name in ("20261211_date=20261201-_exchange=OSE.JPN_symbol=N225M.json",
                 "20261211_date=20261201-_exchange=OSE.JPN_symbol=N225M.csv",
                 "20261212_date=20261201-_exchange=CME_symbol=MES.csv"):
        (folder / name).write_text("")
    found = downloads("CONTFUT")
    assert [d["filters"] for d in found] == [{"date": "20261201-", "exchange": "OSE.JPN", "symbol": "N225M"}]
    assert found[0]["download_date"] == TODAY
    assert last_download("CONTFUT", symbol="N225M", exchange="OSE.JPN") == TODAY
    assert first_download("CONTFUT", symbol="N225M", exchange="OSE.JPN") == date(2026, 12, 1)

def test_first_download_is_earliest_start(ib, download_clock):
    """
    first_download gives the earliest start asked for of the matching
    contract or product, None if it was never downloaded.
    """

    download_contfut_bars(ib, "MES", "CME", date(2026, 12, 1), date(2026, 12, 9))
    download_contfut_bars(ib, "MES", "CME", date(2026, 11, 2), date(2026, 12, 10))
    download_contract_bars(ib, "TRADES", _row(ib, "MESZ6"), date(2026, 12, 1), TODAY)
    assert first_download("CONTFUT", symbol="MES", exchange="CME") == date(2026, 11, 2)
    assert first_download("CONTFUT", symbol="MGC", exchange="COMEX") is None
    assert first_download("TRADES", conId=1002) == date(2026, 12, 1)

def test_paths_follow_providers_dir(ib, data_dir):
    """
    The data_dir fixture keeps every download inside the temporary folder.
    """

    assert extract.PROVIDERS_DIR == data_dir / "providers"
    path = download_contfut_bars(ib, "MES", "CME", date(2026, 12, 1), TODAY)
    assert data_dir in path.parents
