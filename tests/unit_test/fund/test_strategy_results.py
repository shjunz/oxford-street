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
from oxs.fund.strategy_results import allocation, read_results
from oxs.live.deployments import Deployment

# %%
# Helpers

# Deployment with ten days of P&L of 10 USD
def _deployment(folder, id, mode="live", status="active", capital=1000.0, start=None, end=None, pnl=True):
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
    results, notes = read_results(load_fund("example"), date(2024, 6, 28), date(2026, 12, 31))
    table = results["strategy_example"]
    before = table["equity"] - table["pnl"]
    assert notes == [] and before.iloc[0] == 300000
    assert (table["pnl"] / table["return"]).iloc[0] == pytest.approx(300000)
    # 130,000 more after the close of 2025-07-31
    step = table.loc[date(2025, 7, 31), "equity"] - table.loc[date(2025, 7, 30), "equity"] - table.loc[date(2025, 7, 31), "pnl"]
    assert step == pytest.approx(130000)


def test_backtest_that_was_never_run(fund_root, tmp_path):
    settings = load_fund("example")
    missing = replace(settings, strategies=[{**settings.strategies[0], "strategy": "other"}])
    with pytest.raises(ValueError, match="simulation backtest other"):
        read_results(missing, date(2024, 6, 28), date(2026, 12, 31))


def test_live_fund_reads_only_live_deployments(fund_root, tmp_path, monkeypatch):
    listed = [_deployment(tmp_path, "real"), _deployment(tmp_path, "test", mode="paper"),
              _deployment(tmp_path, "new", pnl=False),
              _deployment(tmp_path, "old", status="closed", start=datetime(2026, 3, 4, tzinfo=timezone.utc),
                          end=datetime(2026, 3, 6, 22, tzinfo=timezone.utc))]
    monkeypatch.setattr(strategy_results.deployments, "load_registry", lambda: listed)
    live = replace(load_fund("example"), mode="live", strategies=[])
    results, notes = read_results(live, date(2026, 3, 2), date(2026, 3, 10))
    assert set(results) == {"real", "old"} and notes == ["new 还没有每日盈亏"]
    # The first day of the fund has no P&L of its investors; nothing after the last day wanted
    assert (results["real"].index[0], results["real"].index[-1]) == (date(2026, 3, 3), date(2026, 3, 10))
    assert (results["old"].index[0], results["old"].index[-1]) == (date(2026, 3, 4), date(2026, 3, 6))


def test_live_deployment_needs_a_capital(fund_root, tmp_path, monkeypatch):
    monkeypatch.setattr(strategy_results.deployments, "load_registry", lambda: [_deployment(tmp_path, "real", capital=None)])
    with pytest.raises(ValueError, match="real has no capital"):
        read_results(replace(load_fund("example"), mode="live", strategies=[]), date(2026, 3, 2), date(2026, 3, 10))


def test_allocation_adds_up_to_one():
    days = [date(2026, 3, d) for d in (2, 3, 4, 5)]
    daily = pd.DataFrame({"nav": [100.0, 110.0, 120.0, 100.0]}, index=days)
    results = {"a": pd.DataFrame({"equity": [55.0, 60.0]}, index=[days[1], days[3]]),
               "b": pd.DataFrame({"equity": [55.0]}, index=[days[1]])}
    shares = allocation(results, daily)
    assert shares.sum(axis=1).tolist() == pytest.approx([1] * 4)
    # a has no P&L on the third day but still its money; b is over after the second day
    assert shares["a"].tolist() == pytest.approx([0, 0.5, 55 / 120, 0.6])
    assert shares["b"].tolist() == pytest.approx([0, 0.5, 0, 0])
