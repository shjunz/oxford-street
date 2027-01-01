"""
test_instruments.py - Unit tests of oxs.etl.transform.market.ibkr.instruments:
continuous future ids, universe calendars and Instrument rows.
"""

# %%
# Imports
from datetime import date

import pandas as pd
import pytest

from oxs.etl.transform.market.ibkr.instruments import (INSTRUMENT_COLUMNS, build_instruments, contfut_id,
                                                       contfut_product, universe_calendar)

# %%
# Helpers

# CONTRACT_DETAILS rows of some dated contracts
def _details(*contracts):
    """
    CONTRACT_DETAILS bronze rows, IBKR field names.

    Parameters
    ----------
    *contracts : tuple
        (conId, symbol, exchange, localSymbol, multiplier, last trade date
        YYYYMMDD) per contract.

    Returns
    -------
    rows : pd.DataFrame
        Index = row number, Columns = IBKR CONTRACT_DETAILS fields.
    """

    return pd.DataFrame([{"conId": cid, "secType": "FUT", "symbol": sym, "localSymbol": local,
                          "tradingClass": sym, "longName": f"{sym} future", "exchange": exch, "currency": "USD",
                          "multiplier": mult, "minTick": 0.25, "contractMonth": last[:6],
                          "lastTradeDateOrContractMonth": last}
                         for cid, sym, exch, local, mult, last in contracts])

# %%
# Continuous Future IDs

def test_contfut_id_round_trip():
    """
    contfut_product undoes contfut_id, also for exchanges with a dot.
    """

    assert contfut_product(contfut_id("N225M", "OSE.JPN")) == ("N225M", "OSE.JPN")

@pytest.mark.parametrize("bad", ["ES:CME", "CONTFUT:ES", "CONTFUT::CME", "FUT:ES:CME", "1002"])
def test_contfut_product_rejects_other_ids(bad):
    """
    Anything but CONTFUT:{symbol}:{exchange} is refused.
    """

    with pytest.raises(ValueError, match="not a continuous future id"):
        contfut_product(bad)

# %%
# Universe Calendar

def test_universe_calendar_one_exchange():
    """
    A universe on one exchange family gets its calendar.
    """

    assert universe_calendar(["CONTFUT:MES:CME"]) == "CMES"
    assert universe_calendar(["CONTFUT:FDAX:EUREX"]) == "XEUR"

@pytest.mark.parametrize("members,message", [
    ([], "universe is empty"),
    (["CONTFUT:XX:NOWHERE"], "no exchange calendar for NOWHERE"),
    (["MES"], "not a continuous future id"),
])
def test_universe_calendar_errors(members, message):
    """
    An empty universe, an unknown exchange or a non-CONTFUT member is refused.
    """

    with pytest.raises(ValueError, match=message):
        universe_calendar(members)

# %%
# Instruments

def test_build_instruments_columns_and_types():
    """
    Instrument rows have the data dictionary's columns, string conIds, float
    multipliers and dates as last trade dates.
    """

    rows = _details(("1002", "MES", "CME", "MESZ6", "5", "20261218"))
    instruments, _ = build_instruments([(rows, pd.Timestamp("2026-12-11", tz="UTC"))])
    assert instruments.columns.tolist() == INSTRUMENT_COLUMNS
    dated = instruments.iloc[0]
    assert dated["instrument_id"] == "1002" and dated["multiplier"] == 5.0
    assert dated["last_trade_date"] == date(2026, 12, 18)

def test_build_instruments_latest_download_wins():
    """
    A contract downloaded twice takes its attributes from the latest
    download, and its identifier's known_from from the first.
    """

    t0, t1 = pd.Timestamp("2026-11-01", tz="UTC"), pd.Timestamp("2026-12-01", tz="UTC")
    old = _details(("1002", "MES", "CME", "MESZ6", "5", "20261218"))
    new = _details(("1002", "MES", "CME", "MESZ6", "50", "20261218"), ("1003", "MES", "CME", "MESH7", "5", "20270319"))
    instruments, identifiers = build_instruments([(old, t0), (new, t1)])
    dated = instruments[instruments["sec_type"] == "FUT"].set_index("instrument_id")
    assert dated.loc["1002", "multiplier"] == 50.0
    assert identifiers.set_index("instrument_id")["known_from"].to_dict() == {"1002": t0, "1003": t1}

def test_build_instruments_one_continuous_future_per_product():
    """
    Each product gets one CONTFUT row, described by its latest dated
    contract, without local symbol, contract month or last trade date.
    """

    rows = _details(("1003", "MES", "CME", "MESH7", "5", "20270319"), ("1002", "MES", "CME", "MESZ6", "5", "20261218"),
                    ("1402", "MGC", "COMEX", "MGCG7", "10", "20270224"))
    instruments, identifiers = build_instruments([(rows, pd.Timestamp("2026-12-11", tz="UTC"))])
    cont = instruments[instruments["sec_type"] == "CONTFUT"].set_index("instrument_id")
    assert sorted(cont.index) == ["CONTFUT:MES:CME", "CONTFUT:MGC:COMEX"]
    assert cont.loc["CONTFUT:MGC:COMEX", "multiplier"] == 10.0
    assert cont[["local_symbol", "contract_month", "last_trade_date"]].isna().all().all()
    assert len(identifiers) == 3

def test_build_instruments_code_validity():
    """
    A local symbol points to its contract for the ten years up to its last
    trade date, since futures codes are reused after that.
    """

    rows = _details(("1003", "MES", "CME", "MESH7", "5", "20270319"))
    _, identifiers = build_instruments([(rows, pd.Timestamp("2026-12-11", tz="UTC"))])
    row = identifiers.iloc[0]
    assert (row["id_type"], row["id_value"]) == ("local_symbol", "MESH7")
    assert (row["valid_from"], row["valid_to"]) == (date(2017, 3, 20), date(2027, 3, 19))
