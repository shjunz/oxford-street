"""
timing.py - Time the steps of one run, for the audit log (TK6).
"""

# A run calls start_timing once when it starts (oxs.runtime.task, at the
# audit log's started_at), wraps each step in `with timed("MD2 ..."):`, and the
# audit log keeps timing_steps(). A step inside another step is kept with a
# larger depth, so a chart can draw it inside its parent. Without
# start_timing (a local run) the first step starts the clock.

# %%
# Imports
import re
import time
from contextlib import contextmanager

# %%
# Components

# C4 container of each step (docs/architecture/System_architecture/render/step-mapping.csv): the first step
# number of a step name picks its component, for the step log lines and the sections of the dashboards
# OXS-Infra and OXS-Strategy. A scene prefix alone ("MD") stands for every step of the scene, "RB3" for
# RB3 and its sub-steps.
STEP = re.compile(r"(?<![A-Za-z0-9_])(LC|TK|RB|PF|MD|FN|HY|BT|DS)(\d+)")
COMPONENTS = {
    "Research": ("LC", "FN", "HY"),
    "Live": ("RB1", "RB2"),
    "ETL": ("RB3", "MD"),
    "Strategy": ("RB4", "RB5"),
    "Simulation": ("BT", "DS"),
    "Pre-trade Risk": ("RB7", "RB8", "RB9"),
    "Execution": ("RB10", "RB11", "RB12", "RB13", "RB14", "RB15"),
    "Post-trade Risk": ("PF", "RB6"),
    "Runtime": ("TK",),
}

# Component of one step
def step_component(step):
    """
    C4 component of a step, from the first step number in its name.

    Parameters
    ----------
    step : str
        Step name, e.g. "RB10–RB11 orders and checks".

    Returns
    -------
    component : str
        A key of COMPONENTS; "N/A" if the name has no step number.

    Examples
    --------
    >>> step_component("RB3–RB4 data"), step_component("TK6 save files"), step_component("warm-up")
    ('ETL', 'Runtime', 'N/A')
    """

    m = STEP.search(step)
    component = next((name for name, keys in COMPONENTS.items()
                      if m is not None and (m.group(1) in keys or m.group(1) + m.group(2) in keys)), "N/A")

    return component

# %%
# Clock

# Clock of the current run: monotonic start, the steps so far, the steps still open
_RUN = {"start": None, "steps": [], "open": []}

# Start of one run
def start_timing():
    """
    Start the clock of a run and forget the steps of any earlier run.

    Returns
    -------
    None
    """

    _RUN.update(start=time.monotonic(), steps=[], open=[])

# One timed step
@contextmanager
def timed(step):
    """
    Time the code inside the `with` block as one step of the run, also when
    it raises.

    Parameters
    ----------
    step : str
        Step name, starting with its step number, e.g. "RB1–RB2 clock and calendar".

    Yields
    ------
    None

    Examples
    --------
    >>> start_timing()
    >>> with timed("RB4–RB5 weights"):
    ...     with timed("RB3 download"):
    ...         pass
    >>> [(s["step"], s["depth"]) for s in timing_steps()]
    [('RB4–RB5 weights', 0), ('RB3 download', 1)]
    """

    if _RUN["start"] is None:
        start_timing()
    begin = time.monotonic()
    depth = len(_RUN["open"])
    _RUN["open"].append(step)
    try:
        yield
    finally:
        _RUN["open"].pop()
        _RUN["steps"].append({"step": step, "depth": depth, "offset": round(begin - _RUN["start"], 3),
                              "seconds": round(time.monotonic() - begin, 3)})

# Steps timed so far
def timing_steps():
    """
    The steps of the current run, in the order they started.

    Returns
    -------
    steps : list of dict
        step (name), depth (0 for a step not inside another), offset (seconds
        from the run's start to the step's start) and seconds (its length).
    """

    return sorted(_RUN["steps"], key=lambda s: (s["offset"], s["depth"]))
