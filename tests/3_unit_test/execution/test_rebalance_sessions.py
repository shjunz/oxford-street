"""
test_rebalance_sessions.py - Unit tests of
oxs.execution.rebalance_sessions: which signal sessions rebalance.
"""

# %%
# Imports
from datetime import date

import exchange_calendars as xcals

from oxs.execution import execution_rebalance_sessions

# %%
# Constants

# CMES sessions of December 2026 and January 2027
SESSIONS = [d.date() for d in xcals.get_calendar("CMES").sessions_in_range("2026-12-01", "2027-01-29")]

# %%
# Rules

def test_daily_rule_takes_every_session():
    """
    D rebalances on every session, the last one included.
    """

    assert execution_rebalance_sessions(SESSIONS, "D") == set(SESSIONS)

def test_monthly_rule_takes_last_session_of_month():
    """
    M picks the last session of December (2026-12-31), across the holidays.
    """

    assert execution_rebalance_sessions(SESSIONS, "M") == {date(2026, 12, 31)}

def test_weekly_rule_takes_last_session_of_each_week():
    """
    W picks the last session of every ISO week, so a week ending on a
    holiday Friday picks its Thursday.
    """

    weekly = execution_rebalance_sessions(SESSIONS, "W")
    assert date(2026, 12, 24) in weekly and date(2026, 12, 25) not in SESSIONS
    assert all(d.isocalendar()[:2] != n.isocalendar()[:2] for d, n in zip(SESSIONS, SESSIONS[1:]) if d in weekly)
    assert len(weekly) == len({d.isocalendar()[:2] for d in SESSIONS}) - 1

def test_week_across_new_year():
    """
    ISO weeks span the year end: 2027-01-01 (a holiday) shares a week with
    2026-12-31, which is then the last session of both its week and its month.
    """

    sessions = [date(2026, 12, 30), date(2026, 12, 31), date(2027, 1, 4)]
    assert execution_rebalance_sessions(sessions, "W") == {date(2026, 12, 31)}
    assert execution_rebalance_sessions(sessions, "M") == {date(2026, 12, 31)}

def test_no_or_one_session():
    """
    W and M need the next session, so one session or none gives nothing.
    """

    assert execution_rebalance_sessions([], "M") == set()
    assert execution_rebalance_sessions([date(2026, 12, 31)], "M") == set()

def test_unknown_rule_gives_nothing():
    """
    A rule other than D, W or M rebalances on no session (the loader rejects it earlier).
    """

    assert execution_rebalance_sessions(SESSIONS, "Q") == set()
