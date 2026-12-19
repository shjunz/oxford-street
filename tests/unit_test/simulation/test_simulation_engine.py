"""
test_simulation_engine.py - Unit tests of oxs.simulation.simulation_engine:
daily returns with fills by order type.
"""

# %%
# Imports
import numpy as np
import pandas as pd
import pytest

from oxs.simulation import simulate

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
