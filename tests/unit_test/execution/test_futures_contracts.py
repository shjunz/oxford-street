"""
test_futures_contracts.py - Unit tests of oxs.execution.futures_contracts:
the dated contract each member trades and the roll rule.
"""

# %%
# Imports
from datetime import date

import exchange_calendars as xcals
import pandas as pd
import pytest

from oxs.execution import ROLL_DAYS, execution_contract_info, execution_trade_contracts
from oxs.execution.futures_contracts import _roll_by
from oxs.strategy_loader.loader import load_strategy

# %%
# Constants

# Gold instrument table: MES and MGC dated contracts and their continuous futures
INSTRUMENTS = pd.DataFrame({
    "instrument_id": ["1002", "1003", "1402", "1403", "CONTFUT:MES:CME", "CONTFUT:MGC:COMEX"],
    "sec_type": ["FUT", "FUT", "FUT", "FUT", "CONTFUT", "CONTFUT"],
    "symbol": ["MES", "MES", "MGC", "MGC", "MES", "MGC"],
    "local_symbol": ["MESZ6", "MESH7", "MGCG7", "MGCJ7", None, None],
    "exchange": ["CME", "CME", "COMEX", "COMEX", "CME", "COMEX"],
    "multiplier": [5.0, 5.0, 10.0, 10.0, 5.0, 10.0],
    "min_tick": [0.25, 0.25, 0.1, 0.1, 0.25, 0.1],
    "contract_month": ["202612", "202703", "202702", "202704", None, None],
    "last_trade_date": [date(2026, 12, 18), date(2027, 3, 19), date(2027, 2, 24), date(2027, 4, 28), None, None],
})

# Universe members
MES, MGC = "CONTFUT:MES:CME", "CONTFUT:MGC:COMEX"

# %%
# Roll Date

def test_roll_by_without_contract_month():
    """
    A physically delivered product without a contract month falls back to
    its last trade date.
    """

    row = pd.Series({"symbol": "MGC", "exchange": "COMEX", "contract_month": None,
                     "last_trade_date": date(2027, 2, 24)})
    assert _roll_by(row, xcals.get_calendar("CMES")) == date(2027, 2, 24)

@pytest.mark.parametrize("symbol, exchange", [("MGC", "COMEX"), ("PL", "NYMEX"), ("ZN", "CBOT"), ("ZC", "CBOT")])
def test_roll_by_first_notice_day(symbol, exchange):
    """
    Metals, Treasuries and grains roll by the last session before the
    contract month, not by the last trade date.
    """

    row = pd.Series({"symbol": symbol, "exchange": exchange, "contract_month": "202703",
                     "last_trade_date": date(2027, 3, 19)})
    assert _roll_by(row, xcals.get_calendar("CMES")) == date(2027, 2, 26)

def test_product_without_a_roll_rule_is_not_traded():
    """
    A physically delivered product whose first notice day rule is not
    written gives a failure, not a contract rolled too late.
    """

    coffee = INSTRUMENTS.iloc[[0]].assign(symbol="KC", exchange="NYBOT", last_trade_date=date(2027, 12, 17))
    contracts, failures = execution_trade_contracts(["CONTFUT:KC:NYBOT"], coffee, date(2026, 12, 14), "IEPA")
    assert contracts == {} and len(failures) == 1 and "first notice day" in failures[0]

# %%
# Trade Contracts

def test_trade_contracts_several_members():
    """
    Each member gets its own nearest contract with room before its roll date.
    """

    contracts, failures = execution_trade_contracts([MES, MGC], INSTRUMENTS, date(2026, 12, 1), "CMES")
    assert failures == []
    assert {m: c["symbol"] for m, c in contracts.items()} == {MES: "MESZ6", MGC: "MGCG7"}
    assert contracts[MGC] == {"instrument_id": "1402", "symbol": "MGCG7", "product": MGC, "multiplier": 10.0,
                              "min_tick": 0.1, "last_trade_date": date(2027, 2, 24)}

@pytest.mark.parametrize("roll_days,symbol", [(0, "MESZ6"), (5, "MESH7"), (20, "MESH7")])
def test_trade_contracts_roll_days(roll_days, symbol):
    """
    On 2026-12-14 MESZ6 has 4 sessions left to its last trade date: it is
    still traded with roll_days 0, rolled with 5 or more.
    """

    contracts, _ = execution_trade_contracts([MES], INSTRUMENTS, date(2026, 12, 14), "CMES", roll_days)
    assert contracts[MES]["symbol"] == symbol

def test_trade_contracts_ignore_expired_and_continuous():
    """
    Contracts whose last trade date is not after the execution session, and
    CONTFUT rows, are never traded.
    """

    contracts, failures = execution_trade_contracts([MES], INSTRUMENTS, date(2027, 3, 19), "CMES")
    assert contracts == {}
    assert failures == [f"{MES}: no dated contract in gold with more than {ROLL_DAYS} sessions to its roll date"]

def test_trade_contracts_accept_text_dates():
    """
    Last trade dates read back from Parquet as text or timestamps work the same.
    """

    gold = INSTRUMENTS.assign(last_trade_date=pd.to_datetime(INSTRUMENTS["last_trade_date"]).dt.strftime("%Y-%m-%d"))
    contracts, _ = execution_trade_contracts([MES], gold, date(2026, 12, 1), "CMES")
    assert contracts[MES]["last_trade_date"] == date(2026, 12, 18)

def test_trade_contracts_far_contract_beyond_calendar():
    """
    A contract expiring after the calendar's last session counts sessions up
    to that last session.
    """

    far = INSTRUMENTS.iloc[[0]].assign(instrument_id="9", local_symbol="MESZ9", last_trade_date=date(2029, 12, 21))
    contracts, failures = execution_trade_contracts([MES], far, date(2026, 12, 14), "CMES")
    assert failures == [] and contracts[MES]["symbol"] == "MESZ9"

# %%
# Contract Info

def test_contract_info_only_dated_contracts():
    """
    Info is given for dated contracts in gold, by text conId; unknown ids
    and CONTFUT rows are left out.
    """

    gold = INSTRUMENTS.assign(instrument_id=INSTRUMENTS["instrument_id"].astype(object))
    gold.loc[0, "instrument_id"] = 1002
    info = execution_contract_info(gold, ["1002", "1403", "CONTFUT:MES:CME", "777"])
    assert sorted(info) == ["1002", "1403"]
    assert info["1002"]["product"] == MES and info["1403"]["symbol"] == "MGCJ7"

def test_example_contracts_outlive_the_month():
    """
    With strategy_example's roll_days, a contract bought at one monthly
    rebalance is still trading at the next one.
    """

    roll_days = load_strategy("strategy_example").paper["roll_days"]
    calendar = xcals.get_calendar("CMES")
    expiries = [calendar.date_to_session(pd.Timestamp(year, month, 18), "previous").date()
                for year in (2025, 2026, 2027) for month in range(1, 13)]
    instruments = pd.DataFrame({
        "instrument_id": [str(i) for i in range(len(expiries))], "sec_type": "FUT", "symbol": "MCL",
        "local_symbol": [f"MCL{d:%y%m}" for d in expiries], "exchange": "NYMEX", "multiplier": 100.0,
        "min_tick": 0.01, "last_trade_date": expiries})
    sessions = pd.DatetimeIndex(calendar.sessions_in_range("2025-01-01", "2027-06-30")).to_series()
    rebalances = sessions.groupby(sessions.dt.to_period("M")).first().dt.date.tolist()
    last_trade = dict(zip(instruments["local_symbol"], expiries))
    for day, following in zip(rebalances, rebalances[1:]):
        contracts, _ = execution_trade_contracts(["CONTFUT:MCL:NYMEX"], instruments, day, "CMES", roll_days)
        assert last_trade[contracts["CONTFUT:MCL:NYMEX"]["symbol"]] > following
