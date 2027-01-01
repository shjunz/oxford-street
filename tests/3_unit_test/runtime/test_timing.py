"""
test_timing.py - Unit tests of oxs.runtime.timing: steps of one run, nested
steps and steps that raise.
"""

# %%
# Imports
import time

import pytest

from oxs.runtime.timing import start_timing, timed, timing_steps

# %%
# Steps

def test_steps_in_start_order_with_depth():
    """
    Steps come back in the order they started; a step inside another has a
    larger depth and starts no earlier than its parent.
    """

    start_timing()
    with timed("RB1–RB2 clock"):
        pass
    with timed("RB3–RB5 weights"):
        with timed("RB3 download"):
            time.sleep(0.01)
    steps = timing_steps()
    assert [(s["step"], s["depth"]) for s in steps] == [("RB1–RB2 clock", 0), ("RB3–RB5 weights", 0),
                                                        ("RB3 download", 1)]
    parent, child = steps[1], steps[2]
    assert child["offset"] >= parent["offset"] and parent["seconds"] >= child["seconds"] >= 0.01

def test_step_that_raises_is_kept():
    """
    A step that raises is still timed, and the error goes on.
    """

    start_timing()
    with pytest.raises(ZeroDivisionError, match="division by zero"):
        with timed("RB8 snapshot"):
            1 / 0
    assert [s["step"] for s in timing_steps()] == ["RB8 snapshot"]

def test_start_forgets_the_earlier_run():
    """
    start_timing starts a new run with no steps.
    """

    with timed("old"):
        pass
    start_timing()
    assert timing_steps() == []

def test_every_step_number_has_one_component():
    """
    Each scene, and each step of RB (the only scene split over several components), belongs to exactly one
    component of the dashboards; a sub-step goes with its step; a name without a step number is N/A.
    """

    from oxs.runtime.timing import COMPONENTS, step_component

    keys = [k for keys in COMPONENTS.values() for k in keys]
    assert sorted(keys) == sorted(["LC", "TK", "PF", "MD", "FN", "HY", "BT", "DS"] + [f"RB{n}" for n in range(1, 16)])
    assert step_component("RB3–RB4 data") == "ETL" and step_component("FN1 download") == "ETL"
    assert step_component("TK5 download records") == "Runtime"
    assert step_component("RB7.1 previous round") == "Pre-trade Risk" and step_component("RB10 orders") == "Execution"
    assert step_component("save") == "N/A"
