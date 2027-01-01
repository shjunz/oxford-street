"""
test_drawdown.py - Unit tests of oxs.risk.post_trade.drawdown.
"""

# %%
# Imports
import pandas as pd
import pytest

from oxs.risk import risk_drawdown_scale, risk_live_drawdown

# %%
# Constants

DAYS = pd.to_datetime(["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11"])

# %%
# Drawdown Scale

def test_changes_only_on_rebalance_sessions():
    """
    The drawdown starts on the 8th but scales only from the 10th, the next
    rebalance session.
    """

    equity = pd.Series([100.0, 85.0, 85.0, 85.0, 99.0], index=DAYS)
    factor = risk_drawdown_scale(equity, [DAYS[0].date(), DAYS[3].date()], 0.10, 0.5, 0.05)
    assert factor.tolist() == [1.0, 1.0, 1.0, 0.5, 0.5]

def test_levels_between_resume_and_threshold_keep_the_state():
    """
    A drawdown of 7% neither scales down nor resumes; exactly the threshold
    scales down.
    """

    equity = pd.Series([100.0, 93.0, 75.0, 93.0, 96.0], index=DAYS)
    factor = risk_drawdown_scale(equity, [d.date() for d in DAYS], 0.25, 0.0, 0.05)
    assert factor.tolist() == [1.0, 1.0, 0.0, 0.0, 1.0]

@pytest.mark.parametrize("equity, threshold, scale, resume, message", [
    (100.0, 0.1, 0.5, 0.2, "resume <= threshold"), (100.0, 0.1, 1.5, 0.05, "scale must be"),
    (0.0, 0.1, 0.5, 0.05, "equity must be positive"), (float("nan"), 0.1, 0.5, 0.05, "equity must be positive")])
def test_bad_input_raises(equity, threshold, scale, resume, message):
    """
    resume above threshold, scale above 1, equity 0 or missing.
    """

    with pytest.raises(ValueError, match=message):
        risk_drawdown_scale(pd.Series(equity, index=DAYS), [], threshold, scale, resume)

# %%
# Live Drawdown

LIVE = pd.to_datetime(["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10"])

@pytest.mark.parametrize("returns, rounds, expected", [
    # A loss from the first day counts from the starting capital
    ([-0.12], [LIVE[0]], (0.12, 0.5)),
    # Returns are over the equity before the session: +5% then -2% of the capital
    ([0.05, -0.02 / 1.05], [LIVE[0]], (0.02 / 1.05, 1.0)),
    # Scaled down by the round of the 9th (close of the 8th), 7% is not below resume yet
    ([0.0, -0.12, 0.05 / 0.88], [LIVE[0], LIVE[2]], (0.07, 0.5)),
    # No round used the 12%: the strategy was never scaled down
    ([0.0, -0.12, 0.05 / 0.88], [LIVE[0]], (0.07, 1.0)),
    ([0.0, -0.12, 0.05 / 0.88, 0.04 / 0.93], [LIVE[0], LIVE[2]], (0.03, 1.0))])
def test_live_drawdown(returns, rounds, expected):
    """
    Drawdown after the last session, and the factor of the next round.
    """

    down, factor = risk_live_drawdown(pd.Series(returns, index=LIVE[:len(returns)]), [d.date() for d in rounds],
                                      0.10, 0.5, 0.05)
    assert down == pytest.approx(expected[0]) and factor == expected[1]

def test_live_drawdown_below_zero_equity():
    """
    Losses beyond the capital raise instead of giving a number.
    """

    with pytest.raises(ValueError, match="positive"):
        risk_live_drawdown(pd.Series([-1.1], index=LIVE[:1]), [], 0.10, 0.5, 0.05)
