"""
timing.py - Time the steps of one run, for the audit log (㉙).
"""

# A run calls start_timing once when it starts (oxs.runtime.task, at the
# audit log's started_at), wraps each step in `with timed("⑩ ..."):`, and the
# audit log keeps timing_steps(). A step inside another step is kept with a
# larger depth, so a chart can draw it inside its parent. Without
# start_timing (a local run) the first step starts the clock.

# %%
# Imports
import time
from contextlib import contextmanager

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
        Step name, starting with its C4 step number, e.g. "⑦–⑧ clock and calendar".

    Yields
    ------
    None

    Examples
    --------
    >>> start_timing()
    >>> with timed("⑫–⑬ weights"):
    ...     with timed("⑨–⑪ download"):
    ...         pass
    >>> [(s["step"], s["depth"]) for s in timing_steps()]
    [('⑫–⑬ weights', 0), ('⑨–⑪ download', 1)]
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
