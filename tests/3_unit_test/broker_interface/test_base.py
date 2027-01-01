"""
test_base.py - Unit tests of oxs.broker_interface.base: client_order_id parsing,
records and the calendar clock.
"""

# %%
# Imports
import dataclasses
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from oxs.broker_interface.base import (OrderIntent, calendar_clock, calendar_sessions, is_strategy_order, order_id_parts,
                                   order_round, session_hours)

# %%
# Constants

# Chicago time, the CMES calendar's time zone
CT = ZoneInfo("America/Chicago")

# %%
# Client Order Id

@pytest.mark.parametrize("client_order_id, parts, key", [
    ("demo-2026-12-14T1445-MESZ6-open", ("2026-12-14", "open"), "2026-12-14T1445"),
    ("demo-2026-12-14T0900-MGCG7-roll", ("2026-12-14", "roll"), "2026-12-14T0900"),
    ("demo-2024-12-31-SPY-close", ("2024-12-31", "close"), "2024-12-31"),
    ("my-strategy-2026-12-14T1445-MESZ6-adjust", ("2026-12-14", "adjust"), "2026-12-14T1445"),
    ("demo-2026-12-14T1445-MESZ6-flatten", (None, None), None),
    ("demo-20261214-MESZ6-open", (None, None), None),
    ("", (None, None), None),
])
def test_order_id_parts_and_round(client_order_id, parts, key):
    """
    Session, reason and round come out of well-formed ids, a strategy name
    with hyphens included; an unknown reason or date format gives None.
    """

    assert order_id_parts(client_order_id) == parts
    assert order_round(client_order_id) == key

def test_rounds_sort_in_time_order():
    """
    Rounds of the same session sort by slot, and an old slot-less round
    sorts before every slot of its session.
    """

    ids = ["d-2026-12-14T1445-A-open", "d-2026-12-14-A-open", "d-2026-12-14T0900-A-open", "d-2026-12-11T1445-A-open"]
    assert sorted(order_round(i) for i in ids) == ["2026-12-11T1445", "2026-12-14", "2026-12-14T0900",
                                                   "2026-12-14T1445"]

@pytest.mark.parametrize("client_order_id, strategy, expected", [
    ("demo-2026-12-14T1445-MESZ6-open", "demo", True),
    ("demo-2024-12-31-SPY-adjust", "demo", True),
    ("demo-x-2026-12-14T1445-MESZ6-open", "demo", False),
    ("demo-x-2026-12-14T1445-MESZ6-open", "demo-x", True),
    ("demo-2026-12-14T1445-MESZ6-open", "demo-x", False),
    ("demo-2026-12-14T1445-MESZ6-flatten", "demo", False),
    ("demo2-2026-12-14T1445-MESZ6-open", "demo", False),
])
def test_is_strategy_order(client_order_id, strategy, expected):
    """
    An id belongs to a strategy only if the execution session follows its
    name directly, so "demo" does not claim the orders of "demo-x".
    """

    assert is_strategy_order(client_order_id, strategy) is expected

# %%
# Records

def test_order_intent_is_frozen_with_defaults():
    """
    OrderIntent defaults to multiplier 1 and no limit price, and cannot be
    changed after it is made.
    """

    intent = OrderIntent("1002", "MESZ6", "buy", 2, "demo-2026-12-14T1445-MESZ6-open", 0.3, "open")
    assert intent.multiplier == 1.0 and intent.limit_price is None
    with pytest.raises(dataclasses.FrozenInstanceError, match="qty"):
        intent.qty = 3

# %%
# Calendar Helpers

def test_cme_daily_break_is_closed():
    """
    CME Globex pauses 16:00-17:00 Chicago time; the clock is closed then and
    the session is already the next one.
    """

    clock = calendar_clock(datetime(2026, 12, 14, 16, 30, tzinfo=CT), "CMES")
    assert not clock.is_open
    assert clock.session == date(2026, 12, 15)
    assert clock.next_open.astimezone(CT) == datetime(2026, 12, 14, 17, 0, tzinfo=CT)

def test_cme_open_mid_session():
    """
    At 14:45 Chicago time on a Monday the market is open, closing at 16:00.
    """

    clock = calendar_clock(datetime(2026, 12, 14, 14, 45, tzinfo=CT), "CMES")
    assert clock.is_open and clock.session == date(2026, 12, 14)
    assert clock.next_close.astimezone(CT) == datetime(2026, 12, 14, 16, 0, tzinfo=CT)

def test_weekend_clock_points_to_monday():
    """
    On Saturday the CME is closed and the next session is Monday.
    """

    clock = calendar_clock(datetime(2026, 12, 12, 12, 0, tzinfo=CT), "CMES")
    assert not clock.is_open and clock.session == date(2026, 12, 14)

def test_sessions_skip_cme_holidays():
    """
    Christmas and New Year's Day are not CMES sessions; an empty range gives
    no sessions.
    """

    sessions = calendar_sessions(date(2026, 12, 24), date(2027, 1, 4), "CMES")
    assert date(2026, 12, 25) not in sessions and date(2027, 1, 1) not in sessions
    assert sessions[0] == date(2026, 12, 24) and sessions[-1] == date(2027, 1, 4)
    assert calendar_sessions(date(2026, 12, 12), date(2026, 12, 13), "CMES") == []

def test_session_hours_are_utc_and_ordered():
    """
    Session hours are time zone aware, and the open comes before the close.
    """

    opens, closes = session_hours(date(2026, 12, 15), "CMES")
    assert opens.utcoffset().total_seconds() == 0 and opens < closes
    assert closes.astimezone(CT).hour == 16
