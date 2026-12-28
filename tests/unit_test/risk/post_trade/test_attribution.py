"""
test_attribution.py - Unit tests of oxs.risk.post_trade.attribution.
"""

# %%
# Imports
import pandas as pd
import pytest

from oxs.broker_interface.base import OrderRecord
from oxs.risk import risk_attribution, risk_strategy_pnl
from oxs.risk.post_trade.attribution import PARTS

# %%
# Constants

DAYS = pd.to_datetime(["2026-12-14", "2026-12-15", "2026-12-16"])
MEMBER = "CONTFUT:MES:CME"
CAPITAL = 100_000
CLOSES = pd.DataFrame({"2": [7010.0, 7020.0, 7000.0]}, index=DAYS)

# %%
# Helpers

# Order of MESH7
def order(session, qty, filled, price, slot="1445", side="buy"):
    """
    One order of contract "2".
    """

    return OrderRecord(client_order_id=f"demo-{session}T{slot}-MESH7-open", symbol="MESH7", side=side,
                       qty=float(qty), filled_qty=float(filled), filled_avg_price=price, status="filled",
                       submitted_at=None, exec_session=session, reason="open", instrument_id="2", multiplier=5.0)

# Price snapshot before a round
def snapshot(session, price, slot="14:45"):
    """
    One row of ibkr-positions.csv.
    """

    return {"session": session, "slot": slot, "instrument_id": "2", "price": price}

# risk_attribution on a simulation holding `sim_qty` contracts from the first close on
def attribute(orders, snapshots, sim_qty=2.0, cont=(6000.0, 6010.0, 5990.0), sim_days=DAYS, slippage=0.0, **settings):
    """
    Table in USD (each row times the live equity before the session) and
    the gaps. The simulated return is on the same equity, so only trading
    differences are left.
    """

    pnl = risk_strategy_pnl(orders, [], CLOSES, [d.date() for d in DAYS])
    equity = CAPITAL + pnl["pnl"].cumsum().shift(1, fill_value=0.0)
    prices = pd.Series(cont, index=DAYS)
    position = (prices.diff().fillna(0.0) * sim_qty * 5)
    sim_pnl = pd.DataFrame({"position_pnl": position, "commission": 0.0, "return": position / equity}).loc[sim_days]
    sim_pnl["slippage"] = [slippage] + [0.0] * (len(sim_days) - 1)
    sim_positions = pd.DataFrame({"session": [str(d.date()) for d in sim_days], "instrument_id": MEMBER,
                                  "qty": sim_qty, "price": prices.loc[sim_days].to_numpy(), "multiplier": 5.0})
    table, gaps = risk_attribution(orders, CLOSES, pnl, sim_pnl, sim_positions,
                                   pd.DataFrame(snapshots, columns=["session", "slot", "instrument_id", "price"]),
                                   {"2": MEMBER}, CAPITAL, **settings)

    return table.drop(columns="within_threshold").astype(float).mul(equity, axis=0).dropna(how="all"), gaps

# %%
# Attribution

def test_overnight_difference_is_fully_explained():
    """
    After the trade day, rounding and roll basis add up to the difference.
    """

    table, gaps = attribute([order("2026-12-14", 2, 2, 7000.0)], [snapshot("2026-12-14", 7000.0)], sim_qty=1.5)
    assert gaps == []
    assert table["rounding"].tolist() == pytest.approx([0, 25, -50])
    assert table["roll_basis"].tolist() == pytest.approx([0, 0, 0])
    assert table["residual"].iloc[1:].tolist() == pytest.approx([0, 0])
    # The trade day: the live trade earned 7000 -> 7010, the simulation nothing
    assert table["residual"].iloc[0] == pytest.approx(100)

def test_parts_always_add_up():
    """
    diff = the parts + residual, also with a contract moving differently.
    """

    orders = [order("2026-12-14", 3, 2, 7003.0), order("2026-12-15", 1, 1, 7021.0)]
    table, _ = attribute(orders, [snapshot("2026-12-14", 7000.0), snapshot("2026-12-15", 7015.0)],
                         sim_qty=2.6, cont=(6000.0, 6007.0, 5991.0))
    assert table[[*PARTS, "residual"]].sum(axis=1).tolist() == pytest.approx(table["diff"].tolist())
    assert table["roll_basis"].iloc[1] == pytest.approx(2 * 5 * (10 - 7))

def test_unfilled_lasts_until_the_next_round():
    """
    1 of 3 contracts does not fill at 7000: it misses the move to the next
    round's price, 7015, and nothing after it.
    """

    orders = [order("2026-12-14", 3, 2, 7000.0), order("2026-12-15", 1, 1, 7015.0)]
    table, gaps = attribute(orders, [snapshot("2026-12-14", 7000.0), snapshot("2026-12-15", 7015.0)], sim_qty=3.0)
    assert gaps == []
    assert table["unfilled"].tolist() == pytest.approx([-50, -25, 0])
    assert table["rounding"].tolist() == pytest.approx([0, 0, 0])

def test_round_without_orders_ends_the_shortfall():
    """
    The strategy no longer wants the missing contract: the snapshot of that
    round is enough to know.
    """

    table, _ = attribute([order("2026-12-14", 3, 2, 7000.0)],
                         [snapshot("2026-12-14", 7000.0), snapshot("2026-12-15", 7015.0)])
    assert table["unfilled"].tolist() == pytest.approx([-50, -25, 0])

def test_sell_below_the_reference_is_a_cost():
    """
    fill_price is negative when live sold lower than the price before.
    """

    orders = [order("2026-12-14", 2, 2, 6998.0, side="sell")]
    table, _ = attribute(orders, [snapshot("2026-12-14", 7000.0)], sim_qty=-2.0)
    assert table["fill_price"].iloc[0] == pytest.approx(-20)

# %%
# Missing Inputs

def test_missing_price_is_reported_not_guessed():
    """
    Without the snapshot the slippage stays in the residual, with a note.
    """

    table, gaps = attribute([order("2026-12-14", 2, 2, 7003.0)], [])
    assert table["fill_price"].iloc[0] == 0
    assert gaps == ["attribution 2026-12-14: MESH7: no price from before the order"]

def test_session_after_a_missed_simulation():
    """
    Only simulated sessions have a row; the one after a gap has no overnight
    parts and says so.
    """

    table, gaps = attribute([order("2026-12-14", 2, 2, 7000.0)], [snapshot("2026-12-14", 7000.0)],
                            sim_days=DAYS[[0, 2]])
    assert list(table.index) == [DAYS[0], DAYS[2]]
    assert table["rounding"].iloc[1] == 0 and table["residual"].iloc[1] == pytest.approx(table["diff"].iloc[1])
    assert len(gaps) == 1 and gaps[0].startswith("attribution 2026-12-16: no simulated positions")

# %%
# Strategy Settings

def test_parts_not_chosen_go_to_the_residual():
    """
    Their columns are empty and the rest still adds up.
    """

    orders = [order("2026-12-14", 3, 2, 7003.0), order("2026-12-15", 1, 1, 7021.0)]
    snapshots = [snapshot("2026-12-14", 7000.0), snapshot("2026-12-15", 7015.0)]
    every, _ = attribute(orders, snapshots, sim_qty=2.6)
    some, _ = attribute(orders, snapshots, sim_qty=2.6, parts=["rounding"])
    assert some[[p for p in PARTS if p != "rounding"]].isna().all().all()
    assert some["rounding"].tolist() == pytest.approx(every["rounding"].tolist())
    assert (some["rounding"] + some["residual"]).tolist() == pytest.approx(some["diff"].tolist())

def test_rolling_difference_and_threshold():
    """
    Empty before the window is full, then the sum and whether it is within.
    """

    pnl = pd.DataFrame({"position_pnl": 0.0, "commission": 0.0, "pnl": [100.0, 200.0, -900.0]}, index=DAYS)
    sim_pnl = pd.DataFrame({"position_pnl": 0.0, "commission": 0.0, "return": 0.0}, index=DAYS)
    sim_positions = pd.DataFrame(columns=["session", "instrument_id", "qty", "price", "multiplier"])
    snapshots = pd.DataFrame(columns=["session", "slot", "instrument_id", "price"])
    table, _ = risk_attribution([], CLOSES, pnl, sim_pnl, sim_positions, snapshots, {}, CAPITAL,
                                rolling_sessions=2, threshold=0.005)
    assert pd.isna(table["rolling_diff"].iloc[0])
    # Returns 100 / 100,000, 200 / 100,100 and -900 / 100,300
    returns = [100 / 100_000, 200 / 100_100, -900 / 100_300]
    assert table["rolling_diff"].iloc[1:].tolist() == pytest.approx([returns[0] + returns[1], returns[1] + returns[2]])
    assert table["within_threshold"].tolist() == [None, True, False]

def test_live_return_is_over_the_live_equity():
    """
    After a 1,000 USD loss the next session's P&L is over 99,000 USD; the
    simulation measured on its own 100,000 USD leaves the difference of the
    two equities in the residual.
    """

    pnl = pd.DataFrame({"position_pnl": 0.0, "commission": 0.0, "pnl": [-1_000.0, 990.0, 0.0]}, index=DAYS)
    sim_pnl = pd.DataFrame({"position_pnl": 0.0, "commission": 0.0, "return": [-0.01, 0.0099, 0.0]}, index=DAYS)
    sim_positions = pd.DataFrame(columns=["session", "instrument_id", "qty", "price", "multiplier"])
    snapshots = pd.DataFrame(columns=["session", "slot", "instrument_id", "price"])
    table, _ = risk_attribution([], CLOSES, pnl, sim_pnl, sim_positions, snapshots, {}, CAPITAL)
    assert table["live_return"].tolist() == pytest.approx([-0.01, 0.01, 0.0])
    assert table["residual"].iloc[1] == pytest.approx(0.01 - 0.0099)

def test_simulated_slippage_is_not_a_difference():
    """
    Live slips 1 point on 2 contracts (10 USD) and the simulation assumed the same.
    """

    table, _ = attribute([order("2026-12-14", 2, 2, 7001.0)], [snapshot("2026-12-14", 7000.0)], slippage=10.0)
    assert table["fill_price"].tolist() == pytest.approx([0, 0, 0])

def test_evening_round_comes_before_the_daytime_round():
    """
    The 18:00 round of a CME session is the first one: contracts it left
    unfilled stop counting once the 09:00 round filled them.
    """

    orders = [order("2026-12-14", 2, 0, None, slot="1800"), order("2026-12-14", 2, 2, 7000.0, slot="0900")]
    snapshots = [snapshot("2026-12-14", 6990.0, "18:00"), snapshot("2026-12-14", 7000.0, "09:00")]
    table, gaps = attribute(orders, snapshots, sim_qty=0.0, calendar="CMES", timezone="America/Chicago")
    # Missed from 6990 to 7000: 2 x 10 points x 5 USD
    assert table["unfilled"].tolist() == pytest.approx([-100.0, 0.0, 0.0]) and gaps == []
