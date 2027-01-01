"""
test_simulation_engine.py - Unit tests of oxs.simulation.simulation_engine:
daily returns with fills by order type.
"""

# %%
# Imports
import numpy as np
import pandas as pd
import pytest

from oxs.simulation.simulation_engine import simulate, simulate_detail, simulation_costs

# %%
# Helpers

# Daily bars of some members
def _bars(index, **members):
    """
    Bars with open, high, low, close per member.

    Parameters
    ----------
    index : pd.DatetimeIndex
        Session dates.
    **members : dict
        Member -> {"open": [...], "high": [...], "low": [...], "close": [...]}.

    Returns
    -------
    bars : pd.DataFrame
        Index = session dates, Columns = two levels (field, member).
    """

    return pd.concat({f: pd.DataFrame({m: v[f] for m, v in members.items()}, index=index, dtype=float)
                      for f in ("open", "high", "low", "close")}, axis=1)

# Four sessions of one member
IDX = pd.bdate_range("2024-01-01", periods=4)
ES = {"open": [100, 102, 104, 103], "high": [101, 103, 105, 106], "low": [99, 100, 102, 101],
      "close": [100, 101, 103, 105]}

# %%
# Arguments

def test_unknown_order_type():
    """
    An order type other than market, moc or limit is refused.
    """

    with pytest.raises(ValueError, match="order_type must be one of"):
        simulate(_bars(IDX, ES=ES), pd.DataFrame({"ES": 1.0}, index=IDX), "D", "stop")

def test_limit_needs_limit_prices():
    """
    A limit-order simulation without limit prices is refused.
    """

    with pytest.raises(ValueError, match="limit_prices"):
        simulate(_bars(IDX, ES=ES), pd.DataFrame({"ES": 1.0}, index=IDX), "D", "limit")

# %%
# Returns

def test_no_position_gives_empty_result():
    """
    Weights that never hold anything give no sessions.
    """

    bt = simulate(_bars(IDX, ES=ES), pd.DataFrame({"ES": 0.0}, index=IDX), "D", "moc")
    assert bt.empty and bt.columns.tolist() == ["strategy", "benchmark", "turnover"]

def test_moc_earns_close_to_close_after_fill():
    """
    Bought at the close of t+1, the position earns close-to-close returns
    from t+2.
    """

    bt = simulate(_bars(IDX, ES=ES), pd.DataFrame({"ES": 0.5}, index=IDX), "D", "moc")
    assert bt["strategy"].tolist() == pytest.approx([0.0, 0.5 * (103 / 101 - 1), 0.5 * (105 / 103 - 1)])
    assert bt["turnover"].tolist() == [0.25, 0.0, 0.0]

def test_benchmark_is_equal_weight():
    """
    The benchmark is the mean close-to-close return of the members.
    """

    nq = {f: [2 * x for x in v] for f, v in ES.items()}
    nq["close"] = [200, 200, 220, 220]
    bt = simulate(_bars(IDX, ES=ES, NQ=nq), pd.DataFrame({"ES": 1.0, "NQ": 0.0}, index=IDX), "D", "moc")
    assert bt.loc[IDX[2], "benchmark"] == pytest.approx(((103 / 101 - 1) + 0.1) / 2)

def test_weights_held_between_rebalance_sessions():
    """
    With rule M, weights change only after the last session of a month;
    the weights of other sessions are ignored.
    """

    idx = pd.bdate_range("2024-01-29", "2024-02-06")
    close = np.linspace(100, 110, len(idx))
    bars = _bars(idx, ES={"open": close, "high": close, "low": close, "close": close})
    weights = pd.DataFrame({"ES": [0.9, 0.9, 1.0, 0.2, 0.2, 0.2, 0.2]}, index=idx)
    bt = simulate(bars, weights, "M", "moc")
    assert bt.index[0] == pd.Timestamp("2024-02-01")
    assert bt["turnover"].tolist() == [0.5, 0.0, 0.0, 0.0]

def test_market_fill_at_next_open():
    """
    A market order fills at the next open: that session earns open-to-close
    on the new weight.
    """

    bt = simulate(_bars(IDX, ES=ES), pd.DataFrame({"ES": 1.0}, index=IDX), "D", "market")
    assert bt["strategy"].iloc[0] == pytest.approx(101 / 102 - 1)

def test_missing_fill_price_is_not_traded():
    """
    No open price on a session: a market order cannot fill there and fills
    the next session.
    """

    es = {**ES, "open": [100, np.nan, 104, 103]}
    bt = simulate(_bars(IDX, ES=es), pd.DataFrame({"ES": 1.0}, index=IDX), "D", "market")
    assert bt.index[0] == IDX[2] and bt["strategy"].iloc[0] == pytest.approx(103 / 104 - 1)

def test_limit_sell_fills_on_high():
    """
    Leaving a position with a limit sell fills only when the high reaches
    the limit; until then the old weight keeps earning.
    """

    weights = pd.DataFrame({"ES": [1.0, 0.0, 0.0, 0.0]}, index=IDX)
    limits = pd.DataFrame({"ES": [100.0, 110.0, 105.0, 105.0]}, index=IDX)
    bt = simulate(_bars(IDX, ES=ES), weights, "D", "limit", limits)
    assert bt["turnover"].tolist() == [0.5, 0.0, 0.5]
    assert bt["strategy"].iloc[1] == pytest.approx(103 / 101 - 1)
    assert bt["strategy"].iloc[2] == pytest.approx(105 / 103 - 1)

def test_member_missing_from_weights_holds_nothing():
    """
    A member with bars but no weights column is never held.
    """

    nq = {f: [2 * x for x in v] for f, v in ES.items()}
    bt = simulate(_bars(IDX, ES=ES, NQ=nq), pd.DataFrame({"ES": 1.0}, index=IDX), "D", "moc")
    assert bt["turnover"].iloc[0] == 0.5

# %%
# Detail

def test_detail_splits_the_same_returns():
    """
    position + trade is simulate's return, and the weights held are the
    targets of the session before.
    """

    index = pd.bdate_range("2026-11-02", periods=6)
    close = pd.DataFrame({"A": [100.0, 102, 101, 105, 104, 108], "B": [50.0, 49, 51, 50, 52, 51]}, index=index)
    bars = pd.concat({"open": close * 0.997, "high": close * 1.01, "low": close * 0.99, "close": close}, axis=1)
    weights = pd.DataFrame({"A": [0.5, 0.2, 0.6, 0.1, 0.4, 0.3], "B": [0.1, 0.7, 0.2, 0.5, 0.3, 0.2]}, index=index)
    bt, split, held = simulate_detail(bars, weights, "D", "market")
    pd.testing.assert_frame_equal(bt, simulate(bars, weights, "D", "market"))
    assert split.sum(axis=1).tolist() == pytest.approx(bt["strategy"].tolist())
    assert held.to_numpy() == pytest.approx(weights.iloc[:-1].to_numpy())

def test_start_needs_a_session_before_it():
    """
    The weights traded on `start` are those of the session before.
    """

    index = pd.bdate_range("2026-11-02", periods=2)
    close = pd.DataFrame({"A": [100.0, 102.0]}, index=index)
    bars = pd.concat({f: close for f in ("open", "high", "low", "close")}, axis=1)
    with pytest.raises(ValueError, match="no bars before"):
        simulate_detail(bars, close * 0 + 0.5, "D", "market", start=index[0].date())

# %%
# Costs

def test_costs_per_trade():
    """
    Both sides pay; holding costs nothing. 1.0 of capital at 100 with a
    multiplier of 10 is 0.001 contracts per USD.
    """

    index = pd.bdate_range("2026-11-02", periods=5)
    flat = pd.DataFrame({"A": 100.0}, index=index)
    bars = pd.concat({f: flat for f in ("open", "high", "low", "close")}, axis=1)
    weights = pd.DataFrame({"A": [1.0, 1.0, 0.0, 0.0, 0.0]}, index=index)
    costs = {"commission_per_contract": 2.0, "slippage_ticks": 3, "multiplier": pd.Series({"A": 10.0}),
             "min_tick": pd.Series({"A": 0.5})}
    bt, split, _ = simulate_detail(bars, weights, "D", "market", costs=costs)
    assert split["commission"].tolist() == pytest.approx([0.002, 0, 0.002, 0])
    assert split["slippage"].tolist() == pytest.approx([0.015, 0, 0.015, 0])
    assert bt["strategy"].tolist() == pytest.approx([-0.017, 0, -0.017, 0])
    assert bt["strategy"].tolist() == pytest.approx((split["position"] + split["trade"] - split["commission"]).tolist())

def test_costs_need_the_contract():
    """
    A member the gold does not describe cannot be charged.
    """

    instruments = pd.DataFrame({"instrument_id": ["A"], "multiplier": [10.0], "min_tick": [0.5]})
    config = {"universe": ["A", "B"], "costs": {"commission_per_contract": 2.0, "slippage_ticks": 3}}
    with pytest.raises(ValueError, match="min_tick in the gold instrument table: B"):
        simulation_costs(config, "market", instruments)
