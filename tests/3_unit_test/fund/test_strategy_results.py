"""
test_strategy_results.py - Unit tests of oxs.fund.strategy_results: which strategies count, on which money and days.
"""

# %%
# Imports
from dataclasses import replace
from datetime import date, datetime, timezone

import pandas as pd
import pytest

from oxs.fund import strategy_results
from oxs.fund.fund_files import load_fund
from oxs.fund.strategy_results import allocation, read_positions, read_results
from oxs.live.deployments import Deployment

# %%
# Helpers

# Deployment with ten days of P&L of 10 USD
def _deployment(folder, id, mode="live", status="active", capital=1000.0, start=None, end=None, pnl=True):
    """
    Deployment whose records hold ten days of P&L of 10 USD, or none.
    """

    d = Deployment(id=id, strategy="strategy_example", account="ACCT", mode=mode, status=status, start=start, end=end,
                   capital=capital, config_version="UNKNOWN", folder=folder / id)
    if pnl:
        (d.folder / "records").mkdir(parents=True)
        pd.DataFrame({"session": pd.bdate_range("2026-03-02", periods=10), "pnl": 10.0}).to_csv(
            d.folder / "records" / "strategy-pnl.csv", index=False)
    return d

# %%
# Tests

def test_backtest_money_follows_the_settings(fund_root):
    """
    A backtest strategy starts with the capital of fund.yaml and gets more on the
    day the settings say.
    """

    results, notes = read_results(load_fund("fund_example"), date(2024, 6, 28), date(2026, 12, 31))
    table = results["strategy_example"]
    before = table["equity"] - table["pnl"]
    assert notes == [] and before.iloc[0] == 300000
    assert (table["pnl"] / table["return"]).iloc[0] == pytest.approx(300000)
    # 130,000 more after the close of 2025-07-31
    step = table.loc[date(2025, 7, 31), "equity"] - table.loc[date(2025, 7, 30), "equity"] - table.loc[date(2025, 7, 31), "pnl"]
    assert step == pytest.approx(130000)


def test_backtest_that_was_never_run(fund_root, tmp_path):
    """
    A strategy without backtest results is refused with the command to run.
    """

    settings = load_fund("fund_example")
    missing = replace(settings, strategies=[{**settings.strategies[0], "strategy": "other"}])
    with pytest.raises(ValueError, match="simulation backtest other"):
        read_results(missing, date(2024, 6, 28), date(2026, 12, 31))


def test_live_fund_reads_only_live_deployments(fund_root, tmp_path, monkeypatch):
    """
    A live fund counts live deployments, closed ones included, within their own days;
    paper ones are left out and one without P&L is noted.
    """

    listed = [_deployment(tmp_path, "real"), _deployment(tmp_path, "test", mode="paper"),
              _deployment(tmp_path, "new", pnl=False),
              _deployment(tmp_path, "old", status="closed", start=datetime(2026, 3, 4, tzinfo=timezone.utc),
                          end=datetime(2026, 3, 6, 22, tzinfo=timezone.utc))]
    monkeypatch.setattr(strategy_results.deployments, "load_registry", lambda: listed)
    live = replace(load_fund("fund_example"), mode="live", strategies=[])
    results, notes = read_results(live, date(2026, 3, 2), date(2026, 3, 10))
    assert set(results) == {"real", "old"} and notes == ["new 还没有每日盈亏"]
    # The first day of the fund has no P&L of its investors; nothing after the last day wanted
    assert (results["real"].index[0], results["real"].index[-1]) == (date(2026, 3, 3), date(2026, 3, 10))
    assert (results["old"].index[0], results["old"].index[-1]) == (date(2026, 3, 4), date(2026, 3, 6))


def test_live_deployment_needs_a_capital(fund_root, tmp_path, monkeypatch):
    """
    A live deployment without a capital is refused.
    """

    monkeypatch.setattr(strategy_results.deployments, "load_registry", lambda: [_deployment(tmp_path, "real", capital=None)])
    with pytest.raises(ValueError, match="real has no capital"):
        read_results(replace(load_fund("fund_example"), mode="live", strategies=[]), date(2026, 3, 2), date(2026, 3, 10))


def test_allocation_adds_up_to_one():
    """
    The shares of all strategies add up to 1 every day; a day without P&L keeps the
    strategy's money and an ended strategy has 0.
    """

    days = [date(2026, 3, d) for d in (2, 3, 4, 5)]
    daily = pd.DataFrame({"nav": [100.0, 110.0, 120.0, 100.0]}, index=days)
    results = {"a": pd.DataFrame({"equity": [55.0, 60.0]}, index=[days[1], days[3]]),
               "b": pd.DataFrame({"equity": [55.0]}, index=[days[1]])}
    shares = allocation(results, daily)
    assert shares.sum(axis=1).tolist() == pytest.approx([1] * 4)
    # a has no P&L on the third day but still its money; b is over after the second day
    assert shares["a"].tolist() == pytest.approx([0, 0.5, 55 / 120, 0.6])
    assert shares["b"].tolist() == pytest.approx([0, 0.5, 0, 0])


# %%
# Positions

def test_live_positions_after_the_close(fund_root, tmp_path, monkeypatch):
    """
    Live weights come from the last snapshot after the close; snapshots before a
    rebalance or after the last report day are left out.
    """

    d = _deployment(tmp_path, "real")
    rows = [["2026-03-03T19:30:00Z", "11", "2026-03-03", "14:30", 900.0],   # before a rebalance
            ["2026-03-03T22:15:00Z", "11", "2026-03-03", None, 100.0],      # replaced by the later snapshot
            ["2026-03-03T22:30:00Z", "11", "2026-03-03", None, 306.0],
            ["2026-03-03T22:30:00Z", "12", "2026-03-03", None, -102.0],
            ["2026-03-20T22:30:00Z", "11", "2026-03-20", None, 500.0]]      # after the last day of the report
    pd.DataFrame(rows, columns=["taken_at", "instrument_id", "session", "slot", "market_value"]).to_csv(
        d.folder / "records" / "ibkr-positions.csv", index=False)
    monkeypatch.setattr(strategy_results.deployments, "load_registry", lambda: [d])
    monkeypatch.setattr(strategy_results, "read_instruments",
                        lambda: (pd.DataFrame({"instrument_id": [11, 12], "symbol": ["MES", "MCL"]}), []))
    results = {"real": pd.DataFrame({"equity": [1020.0, 1030.0]}, index=pd.to_datetime(["2026-03-03", "2026-03-04"]))}
    held = read_positions(replace(load_fund("fund_example"), mode="live", strategies=[]), results)["real"]
    assert len(held) == 1 and held.iloc[0].to_dict() == pytest.approx({"MES": 0.3, "MCL": -0.1})


def test_no_saved_positions(fund_root):
    """
    A strategy without saved positions gives an empty dict.
    """

    settings = load_fund("fund_example")
    results, _ = read_results(settings, date(2024, 6, 28), date(2026, 12, 31))
    assert read_positions(settings, results) == {}
