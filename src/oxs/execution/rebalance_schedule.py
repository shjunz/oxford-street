'''
rebalance_schedule.py - When in a session a strategy rebalances: the times
of config.yaml rebalance, the slot a run belongs to, and the EventBridge
Scheduler expressions that start the runs.

config.yaml rebalance:
    days            D / W / M: which sessions trade (execution_rebalance_sessions,
                    applied to the session before the execution session)
    times           ["HH:MM", ...] in `timezone`, one rebalance (slot) each
    every_minutes   instead of times: one slot every N minutes from `start` to
    start, end      `end` (inclusive), e.g. 30 from "08:30" to "15:00"; slots
                    are at least MIN_INTERVAL_MINUTES apart, listed times too
    timezone        time zone of the times; default the exchange calendar's
    window_minutes  a scheduled run belongs to a slot if it starts within
                    this many minutes after it (default 10)

A slot is one rebalance: its orders carry {exec_session}T{HHMM} in their
client_order_id, so a re-run of the same slot never trades twice and the
next slot starts a new round. A time falls in the session whose trading
hours contain it: on CME Globex (CMES) 18:00 Chicago time belongs to the
next day's session, which opens at 17:00.
'''

# %%
# Imports
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

# %%
# Constants

# Default minutes after a slot in which a scheduled run still belongs to it
WINDOW_MINUTES = 10

# Fewest minutes between two slots: each slot starts its own ECS task, about 1 minute from
# the schedule to the end of the run, and the shortest IBKR intraday bar used is 5 minutes
MIN_INTERVAL_MINUTES = 5

# EventBridge Scheduler days of week: sessions in the day, or the evening before
WEEKDAYS = "MON-FRI"
EVENINGS = "SUN-THU"

# %%
# Times

# "HH:MM" (or YAML's sexagesimal integer) -> time
def _time(value):
    """
    A config.yaml time as a datetime.time.

    Parameters
    ----------
    value : str or int
        "HH:MM", or the integer YAML 1.1 reads from an unquoted 14:45 (885).

    Returns
    -------
    t : datetime.time
        Hour and minute.

    Raises
    ------
    ValueError
        If the value is not a time of day.

    Examples
    --------
    >>> _time("14:45"), _time(885)
    (datetime.time(14, 45), datetime.time(14, 45))
    """

    if isinstance(value, int) and not isinstance(value, bool):
        value = f"{value // 60}:{value % 60:02d}"
    try:
        t = datetime.strptime(str(value), "%H:%M").time()
    except ValueError:
        raise ValueError(f"config.yaml rebalance time must be HH:MM, got {value!r}") from None

    return t

# Rebalance times of a config
def execution_rebalance_times(rebalance):
    """
    The times of day of a config.yaml rebalance block, ascending.

    Parameters
    ----------
    rebalance : dict
        config.yaml rebalance: times, or every_minutes with start and end.

    Returns
    -------
    times : list of datetime.time
        One per slot, no duplicates.

    Raises
    ------
    ValueError
        If neither or both of times and every_minutes are given, or a value
        is not allowed.
        If two times are less than MIN_INTERVAL_MINUTES apart, also across midnight.

    Examples
    --------
    >>> execution_rebalance_times({"times": ["15:30", "09:45"]})
    [datetime.time(9, 45), datetime.time(15, 30)]
    >>> [t.strftime("%H:%M") for t in execution_rebalance_times(
    ...     {"every_minutes": 90, "start": "08:30", "end": "13:00"})]
    ['08:30', '10:00', '11:30', '13:00']
    """

    times, every = rebalance.get("times"), rebalance.get("every_minutes")
    if (times is None) == (every is None):
        raise ValueError("config.yaml rebalance needs either times or every_minutes (with start and end)")

    # Listed times, at least MIN_INTERVAL_MINUTES apart, also from the last to the next day's first
    if times is not None:
        if not isinstance(times, list) or not times:
            raise ValueError("config.yaml rebalance.times must be a non-empty list of HH:MM")
        out = sorted({_time(t) for t in times})
        minutes = [t.hour * 60 + t.minute for t in out]
        pairs = list(zip(out, out[1:], [b - a for a, b in zip(minutes, minutes[1:])]))
        if len(out) > 1:
            pairs.append((out[-1], out[0], minutes[0] + 24 * 60 - minutes[-1]))
        for a, b, gap in pairs:
            if gap < MIN_INTERVAL_MINUTES:
                raise ValueError(f"config.yaml rebalance times {a:%H:%M} and {b:%H:%M} are less than "
                                 f"{MIN_INTERVAL_MINUTES} minutes apart")
        return out

    # Every N minutes from start to end
    if isinstance(every, bool) or not isinstance(every, int) or not MIN_INTERVAL_MINUTES <= every < 24 * 60:
        raise ValueError(f"config.yaml rebalance.every_minutes must be an integer from {MIN_INTERVAL_MINUTES} "
                         f"to 1439")
    start, end = _time(rebalance.get("start", "00:00")), _time(rebalance.get("end", "23:59"))
    minute, last = start.hour * 60 + start.minute, end.hour * 60 + end.minute
    if last < minute:
        raise ValueError("config.yaml rebalance.end must not be before start")
    out = []
    while minute <= last:
        out.append(time(minute // 60, minute % 60))
        minute += every

    return out

# %%
# Slots

# Slots of one session
def execution_session_slots(rebalance, session, open_, close, tz):
    """
    The moment of each rebalance time in one session: the time on the
    session date, or on the day before if that is after the close (an
    evening slot of a session that opens the evening before). Times outside
    the session's trading hours (an early close, say) have no slot.

    Parameters
    ----------
    rebalance : dict
        config.yaml rebalance.
    session : date
        Session date.
    open_, close : datetime
        The session's trading hours, time zone aware.
    tz : str
        Time zone of the times.

    Returns
    -------
    slots : list of tuple
        (slot "HH:MM", moment as aware datetime), in time order.

    Examples
    --------
    >>> from datetime import date
    >>> from oxs.broker_interface.base import session_hours
    >>> o, c = session_hours(date(2026, 12, 24), "CMES")   # closes 12:00 Chicago time
    >>> [(k, m.isoformat()) for k, m in execution_session_slots(
    ...     {"times": ["09:00", "14:45", "18:00"]}, date(2026, 12, 24), o, c, "America/Chicago")]
    [('18:00', '2026-12-23T18:00:00-06:00'), ('09:00', '2026-12-24T09:00:00-06:00')]
    """

    zone = ZoneInfo(tz)
    slots = []
    for t in execution_rebalance_times(rebalance):
        moment = datetime.combine(session, t, tzinfo=zone)
        if moment >= close:
            moment -= timedelta(days=1)
        if open_ <= moment < close:
            slots.append((t.strftime("%H:%M"), moment))
    slots.sort(key=lambda x: x[1])

    return slots

# The slot a run belongs to
def execution_pick_slot(slots, now, window_minutes=WINDOW_MINUTES, scheduled=True):
    """
    The rebalance slot of a run starting at `now`.

    Parameters
    ----------
    slots : list of tuple
        Output of execution_session_slots for the execution session.
    now : datetime
        Run start, time zone aware.
    window_minutes : float
        config.yaml rebalance.window_minutes.
    scheduled : bool
        True for a scheduled --submit run: only a slot that started at most
        window_minutes ago counts. False (dry run, --force): the latest slot
        already started, else the session's first slot.

    Returns
    -------
    slot : tuple or None
        (slot "HH:MM", moment); None if a scheduled run is not in any
        slot's window or the session has no slot.

    Examples
    --------
    >>> from zoneinfo import ZoneInfo
    >>> ct = ZoneInfo("America/Chicago")
    >>> slots = [("09:00", datetime(2026, 12, 14, 9, 0, tzinfo=ct)),
    ...          ("14:45", datetime(2026, 12, 14, 14, 45, tzinfo=ct))]
    >>> execution_pick_slot(slots, datetime(2026, 12, 14, 14, 52, tzinfo=ct))[0]
    '14:45'
    >>> execution_pick_slot(slots, datetime(2026, 12, 14, 12, 0, tzinfo=ct)) is None
    True
    >>> execution_pick_slot(slots, datetime(2026, 12, 14, 12, 0, tzinfo=ct), scheduled=False)[0]
    '09:00'
    >>> execution_pick_slot(slots, datetime(2026, 12, 14, 7, 0, tzinfo=ct), scheduled=False)[0]
    '09:00'
    """

    started = [x for x in slots if x[1] <= now]
    if scheduled:
        due = [x for x in started if now - x[1] < timedelta(minutes=float(window_minutes))]
        return due[-1] if due else None
    if started:
        return started[-1]

    return slots[0] if slots else None

# %%
# EventBridge

# EventBridge Scheduler expressions of a strategy
def execution_schedule(rebalance, calendar, tz):
    """
    EventBridge Scheduler cron expressions that start one --submit run per
    rebalance time. Runs fire on every weekday (or the evening before, for an
    evening slot); the runner itself skips holidays and the sessions the
    `days` rule leaves out.

    Parameters
    ----------
    rebalance : dict
        config.yaml rebalance.
    calendar : str
        exchange_calendars name of the strategy.
    tz : str
        Time zone of the times; the schedule's ScheduleExpressionTimezone.

    Returns
    -------
    schedules : list of dict
        expression (cron(...)) and timezone, one per time.

    Examples
    --------
    >>> for x in execution_schedule({"times": ["14:45", "18:00"]}, "CMES", "America/Chicago"):
    ...     print(x["expression"], x["timezone"])
    cron(45 14 ? * MON-FRI *) America/Chicago
    cron(0 18 ? * SUN-THU *) America/Chicago
    """

    import exchange_calendars as xcals

    # A regular mid-week session tells day slots from evening slots
    cal = xcals.get_calendar(calendar)
    sessions = cal.sessions_in_range(cal.last_session - timedelta(days=30), cal.last_session)
    sample = next(d for d in reversed(sessions) if d.weekday() == 2)
    close = cal.session_close(sample).to_pydatetime()

    schedules = []
    for t in execution_rebalance_times(rebalance):
        moment = datetime.combine(sample.date(), t, tzinfo=ZoneInfo(tz))
        days = EVENINGS if moment >= close else WEEKDAYS
        schedules.append({"expression": f"cron({t.minute} {t.hour} ? * {days} *)", "timezone": tz})

    return schedules

# Short description of a rebalance block
def execution_rebalance_label(rebalance, tz):
    """
    One line describing a rebalance block, for reports and the terminal.

    Parameters
    ----------
    rebalance : dict
        config.yaml rebalance.
    tz : str
        Time zone of the times.

    Returns
    -------
    label : str
        e.g. "M 14:45 America/Chicago".

    Examples
    --------
    >>> execution_rebalance_label({"days": "D", "times": ["09:45", "14:45"]}, "America/Chicago")
    'D 09:45, 14:45 America/Chicago'
    >>> execution_rebalance_label({"days": "D", "every_minutes": 30, "start": "08:30", "end": "15:00"},
    ...                           "America/Chicago")
    'D every 30 min 08:30-15:00 America/Chicago'
    """

    if rebalance.get("every_minutes") is not None:
        times = execution_rebalance_times(rebalance)
        when = f"every {rebalance['every_minutes']} min {times[0]:%H:%M}-{times[-1]:%H:%M}"
    else:
        when = ", ".join(t.strftime("%H:%M") for t in execution_rebalance_times(rebalance))
    label = f"{rebalance['days']} {when} {tz}"

    return label
