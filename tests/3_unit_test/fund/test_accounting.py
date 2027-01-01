"""
test_accounting.py - Unit tests of oxs.fund.accounting: fees per contribution, flows and the balance of the ledger.
"""

# %%
# Imports
from datetime import date

import numpy as np
import pandas as pd
import pytest

from oxs.fund.accounting import Fee, fee_on, fund_ledger, investor_history

# %%
# Helpers

FREE = [Fee(date(2025, 1, 1), None, 0.0, 0.0)]
FEES = [Fee(date(2025, 1, 1), None, 0.01, 0.05)]

# Flows from (id, day, investor, type, amount)
def _flows(*rows):
    """
    Flows table from (flow_id, date, investor, type, amount) tuples.
    """

    return pd.DataFrame(rows, columns=["flow_id", "date", "investor", "type", "amount"])

# Two years of invented P&L, about 1% a day of 100,000
def _pnl():
    """
    Daily P&L from 2025-01-03 to 2026-12-11, seed 3.
    """

    days = [d.date() for d in pd.bdate_range("2025-01-03", "2026-12-11")]
    return pd.Series(np.random.default_rng(3).normal(60, 900, len(days)), index=days)

BUSY = [("F1", date(2025, 1, 2), "A", "contribution", 100000.0), ("F2", date(2025, 6, 2), "B", "contribution", 50000.0),
        ("F3", date(2025, 11, 3), "A", "contribution", 20000.0), ("F4", date(2026, 3, 2), "A", "redemption", 110000.0),
        ("F5", date(2026, 9, 1), "B", "redemption", np.nan)]

# %%
# Balance

def test_value_moves_only_by_pnl_fees_and_flows():
    """
    Each day the NAV moves by P&L, fees and flows only, and the lots add up to the
    NAV.
    """

    pnl = _pnl()
    daily, lots, pending = fund_ledger(pnl, _flows(*BUSY), FEES)
    moved = (daily["nav"].shift(1, fill_value=0) + daily["pnl"] - daily["management_fee"] - daily["performance_fee"]
             + daily["contributions"] - daily["redemptions"])
    assert pending == []
    assert (moved - daily["nav"]).abs().max() < 0.01
    assert (lots.groupby("session")["net_value"].sum() - daily["nav"]).abs().max() < 0.01
    assert daily["pnl"].iloc[1:].sum() == pytest.approx(pnl.sum())
    assert daily["management_fee"].sum() > 0 and daily["performance_fee"].sum() > 0


def test_a_flow_never_changes_the_return():
    """
    The fund's return is the same with and without another investor's money.
    """

    # The same returns with and without B's money
    returns = pd.Series([0.02, -0.01, 0.03], index=[date(2026, 3, d) for d in (3, 4, 5)])
    alone = _flows(("F1", date(2026, 3, 2), "A", "contribution", 1000.0))
    both = _flows(("F1", date(2026, 3, 2), "A", "contribution", 1000.0), ("F2", date(2026, 3, 3), "B", "contribution", 5000.0))
    a, _, _ = fund_ledger(pd.Series([20.0, -10.2, 30.294], index=returns.index), alone, FREE)
    b, _, _ = fund_ledger(pd.Series([20.0, -60.2, 178.794], index=returns.index), both, FREE)
    assert a["return"].iloc[1:].tolist() == pytest.approx(returns.tolist())
    assert b["return"].iloc[1:].tolist() == pytest.approx(returns.tolist())


# %%
# Fees

def test_management_fee_counts_calendar_days():
    """
    From Friday to Monday the management fee is charged for three days.
    """

    # Friday to Monday: three days
    daily, _, _ = fund_ledger(pd.Series([0.0], index=[date(2026, 3, 9)]),
                              _flows(("F1", date(2026, 3, 6), "A", "contribution", 365000.0)),
                              [Fee(date(2026, 1, 1), None, 0.01, 0.0)])
    assert daily["management_fee"].iloc[-1] == pytest.approx(30.0)


def test_new_fee_rate_leaves_the_days_before_unchanged():
    """
    A new fee rate changes the fees from its first day on, and nothing before it.
    """

    changed = [Fee(date(2025, 1, 1), date(2026, 6, 30), 0.01, 0.05), Fee(date(2026, 7, 1), None, 0.02, 0.05)]
    old, _, _ = fund_ledger(_pnl(), _flows(*BUSY[:1]), FEES)
    new, _, _ = fund_ledger(_pnl(), _flows(*BUSY[:1]), changed)
    before = [d <= date(2026, 6, 30) for d in old.index]
    pd.testing.assert_frame_equal(old[before], new[before])
    assert new["management_fee"].iloc[-1] > old["management_fee"].iloc[-1]


def test_performance_fee_is_charged_once_per_gain():
    """
    A gain that is lost and made again pays the performance fee once (high-water
    mark).
    """

    # +10% in 2025, back to the start, up to the old peak again: only the first gain pays
    days = [date(2025, 12, 31), date(2026, 1, 2), date(2026, 1, 5), date(2026, 1, 6)]
    fees = [Fee(date(2025, 1, 1), None, 0.0, 0.05)]
    daily, lots, _ = fund_ledger(pd.Series([100.0, 0.0, -90.0, 80.0], index=days),
                                 _flows(("F1", date(2025, 12, 30), "A", "contribution", 1000.0)), fees)
    assert daily["performance_fee"].sum() == pytest.approx(5.0)
    assert daily["accrued_fee"].tolist() == pytest.approx([0, 5, 0, 0, 0])
    assert lots["high_water_mark"].iloc[-1] == pytest.approx(1095.0)


def test_exempt_investor_pays_nothing():
    """
    An exempt investor pays no fee, the other investor pays both.
    """

    flows = _flows(("F1", date(2025, 1, 2), "M", "contribution", 100000.0), ("F2", date(2025, 1, 2), "A", "contribution", 100000.0))
    _, lots, _ = fund_ledger(_pnl(), flows, FEES, exempt=("M",))
    paid = lots.groupby("investor")[["management_fee", "performance_fee"]].sum()
    assert paid.loc["M"].tolist() == [0, 0] and paid.loc["A"].min() > 0


def test_fee_schedule_must_cover_each_day_once():
    """
    A day with no fee row or with two is refused.
    """

    with pytest.raises(ValueError, match="0 fee rows"):
        fee_on(FEES, date(2024, 12, 31))
    with pytest.raises(ValueError, match="2 fee rows"):
        fee_on([*FEES, *FEES], date(2026, 1, 1))


# %%
# Redemptions

def test_redemption_takes_the_oldest_contribution_first():
    """
    A redemption empties the oldest contribution before it takes from the next one.
    """

    d = [date(2026, 3, i) for i in (2, 3, 4)]
    flows = _flows(("F1", d[0], "A", "contribution", 100.0), ("F2", d[1], "A", "contribution", 50.0),
                   ("F3", d[2], "A", "redemption", 120.0))
    _, lots, _ = fund_ledger(pd.Series([0.0, 0.0], index=d[1:]), flows, FREE)
    last = lots[lots["session"] == d[2]].set_index("lot")
    assert last["redemption"].tolist() == pytest.approx([100, 20])
    assert last["net_value"].tolist() == pytest.approx([0, 30])


def test_whole_redemption_leaves_nothing_and_too_much_is_refused():
    """
    Redeeming everything ends at 0; redeeming more than is held is refused.
    """

    history = investor_history(fund_ledger(_pnl(), _flows(*BUSY), FEES)[1], "B")
    assert history.index[-1] == date(2026, 9, 1) and history["net_value"].iloc[-1] == pytest.approx(0)
    too_much = _flows(*BUSY[:1], ("F9", date(2025, 2, 3), "A", "redemption", 900000.0))
    with pytest.raises(ValueError, match="F9: A redeems 900,000.00 but holds"):
        fund_ledger(_pnl(), too_much, FEES)


# %%
# Sessions

def test_flow_on_a_day_without_session_waits_for_the_next_one():
    """
    A flow on a day without session counts on the next session; one after the last
    session stays pending.
    """

    flows = _flows(("F1", date(2026, 3, 5), "A", "contribution", 1000.0), ("F2", date(2026, 3, 7), "B", "contribution", 500.0),
                   ("F3", date(2026, 3, 20), "B", "contribution", 500.0))
    _, lots, pending = fund_ledger(pd.Series([0.0, 0.0], index=[date(2026, 3, 6), date(2026, 3, 9)]), flows, FREE)
    assert lots[lots["lot"] == "F2"]["opened"].iloc[0] == date(2026, 3, 9)
    assert pending == ["F3"]


@pytest.mark.parametrize("flows, pnl, message", [
    (_flows(), 0.0, "first flow"),
    (_flows(("F1", date(2026, 3, 2), "A", "redemption", 1.0)), 0.0, "first flow"),
    (_flows(("F1", date(2026, 3, 2), "A", "contribution", 100.0)), -100.0, "lost everything")])
def test_impossible_ledgers_are_refused(flows, pnl, message):
    """
    A ledger without a first contribution, and a loss of all the money, are refused.
    """

    with pytest.raises(ValueError, match=message):
        fund_ledger(pd.Series([pnl], index=[date(2026, 3, 3)]), flows, FREE)
