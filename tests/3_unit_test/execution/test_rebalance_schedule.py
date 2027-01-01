"""
test_rebalance_schedule.py - Unit tests of oxs.execution.rebalance_schedule:
rebalance times, slots of a session, the slot of a run and EventBridge
expressions.
"""

# %%
# Imports
from datetime import date, datetime, time, timedelta

import pytest

from oxs.broker_interface.base import session_hours
from oxs.execution import (execution_pick_slot, execution_rebalance_label, execution_rebalance_times,
                           execution_schedule, execution_session_slots)
from oxs.execution.rebalance_schedule import _time
from tests.fakes import CT

# %%
# Times

@pytest.mark.parametrize("value", ["25:00", "noon", "14.45", True, None])
def test_time_rejects_non_times(value):
    """
    Anything but HH:MM (or YAML's minutes integer) is refused.
    """

    with pytest.raises(ValueError, match="HH:MM"):
        _time(value)

def test_times_sorted_without_duplicates():
    """
    Listed times come back sorted, each once; YAML integers count too.
    """

    assert execution_rebalance_times({"times": ["14:45", "09:00", 885]}) == [time(9, 0), time(14, 45)]

def test_shortest_interval_allowed():
    """
    Slots 5 minutes apart are the shortest allowed, listed or every_minutes.
    """

    assert execution_rebalance_times({"times": ["09:00", "09:05"]}) == [time(9, 0), time(9, 5)]
    assert execution_rebalance_times({"every_minutes": 5, "start": "08:30", "end": "08:40"}) == [
        time(8, 30), time(8, 35), time(8, 40)]

def test_every_minutes_default_window():
    """
    every_minutes without start and end covers the whole day.
    """

    assert execution_rebalance_times({"every_minutes": 720}) == [time(0, 0), time(12, 0)]

@pytest.mark.parametrize("rebalance,message", [
    ({}, "either times or every_minutes"),
    ({"times": ["09:00"], "every_minutes": 30}, "either times or every_minutes"),
    ({"times": []}, "non-empty list"),
    ({"times": "09:00"}, "non-empty list"),
    ({"every_minutes": 0}, "integer from 5 to 1439"),
    ({"every_minutes": 4}, "integer from 5 to 1439"),
    ({"every_minutes": True}, "integer from 5 to 1439"),
    ({"every_minutes": 30.0}, "integer from 5 to 1439"),
    ({"times": ["09:00", "09:04"]}, "09:00 and 09:04 are less than 5 minutes apart"),
    ({"times": ["00:02", "23:58"]}, "23:58 and 00:02 are less than 5 minutes apart"),
    ({"every_minutes": 30, "start": "15:00", "end": "08:30"}, "end must not be before start"),
])
def test_times_errors(rebalance, message):
    """
    A rebalance block needs exactly one of times or every_minutes, each valid.
    """

    with pytest.raises(ValueError, match=message):
        execution_rebalance_times(rebalance)

# %%
# Slots

def test_session_slots_evening_and_maintenance_break():
    """
    On CME Globex, 17:30 belongs to the evening before the session date;
    16:30 falls in the daily break and has no slot.
    """

    session = date(2026, 12, 14)
    open_, close = session_hours(session, "CMES")
    slots = execution_session_slots({"times": ["09:00", "16:30", "17:30"]}, session, open_, close, "America/Chicago")
    assert [(k, m.isoformat()) for k, m in slots] == [("17:30", "2026-12-13T17:30:00-06:00"),
                                                      ("09:00", "2026-12-14T09:00:00-06:00")]

def test_session_slots_other_time_zone():
    """
    Times in another zone map onto the same session: 15:45 New York is
    14:45 Chicago.
    """

    session = date(2026, 12, 14)
    open_, close = session_hours(session, "CMES")
    [(key, moment)] = execution_session_slots({"times": ["15:45"]}, session, open_, close, "America/New_York")
    assert key == "15:45" and moment.astimezone(CT).strftime("%H:%M") == "14:45"

# %%
# Slot of a Run

# Two slots of 2026-12-14
SLOTS = [("09:00", datetime(2026, 12, 14, 9, 0, tzinfo=CT)), ("14:45", datetime(2026, 12, 14, 14, 45, tzinfo=CT))]

@pytest.mark.parametrize("now,window,slot", [
    (datetime(2026, 12, 14, 14, 45, tzinfo=CT), 10, "14:45"),
    (datetime(2026, 12, 14, 14, 54, 59, tzinfo=CT), 10, "14:45"),
    (datetime(2026, 12, 14, 14, 55, tzinfo=CT), 10, None),
    (datetime(2026, 12, 14, 9, 25, tzinfo=CT), 30, "09:00"),
    (datetime(2026, 12, 14, 8, 59, tzinfo=CT), 10, None),
])
def test_pick_slot_scheduled_window(now, window, slot):
    """
    A scheduled run belongs to a slot only within window_minutes after it
    (start included, end excluded).
    """

    picked = execution_pick_slot(SLOTS, now, window)
    assert (picked[0] if picked else None) == slot

def test_pick_slot_no_slots():
    """
    A session without slots gives None, scheduled or not.
    """

    now = datetime(2026, 12, 14, 10, 0, tzinfo=CT)
    assert execution_pick_slot([], now) is None
    assert execution_pick_slot([], now, scheduled=False) is None

def test_pick_slot_unscheduled_takes_latest_started():
    """
    A dry run takes the latest slot already started, however long ago.
    """

    now = SLOTS[1][1] + timedelta(hours=1)
    assert execution_pick_slot(SLOTS, now, scheduled=False)[0] == "14:45"

# %%
# EventBridge

def test_schedule_one_expression_per_time():
    """
    every_minutes gives one cron per time, all on weekdays during the day.
    """

    schedules = execution_schedule({"every_minutes": 60, "start": "09:00", "end": "11:00"}, "CMES", "America/Chicago")
    assert [s["expression"] for s in schedules] == ["cron(0 9 ? * MON-FRI *)", "cron(0 10 ? * MON-FRI *)",
                                                    "cron(0 11 ? * MON-FRI *)"]
    assert {s["timezone"] for s in schedules} == {"America/Chicago"}

def test_schedule_evening_slot_fires_the_evening_before():
    """
    A slot after the close fires Sunday to Thursday, the evening before its session.
    """

    [schedule] = execution_schedule({"times": ["19:30"]}, "CMES", "America/Chicago")
    assert schedule["expression"] == "cron(30 19 ? * SUN-THU *)"

def test_rebalance_label():
    """
    The label lists the rule, the times and the zone.
    """

    assert execution_rebalance_label({"days": "W", "times": ["14:45"]}, "America/Chicago") == "W 14:45 America/Chicago"
