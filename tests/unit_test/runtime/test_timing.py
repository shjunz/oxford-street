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
    with timed("⑦–⑧ clock"):
        pass
    with timed("⑨–⑬ weights"):
        with timed("⑨–⑪.1 download"):
            time.sleep(0.01)
    steps = timing_steps()
    assert [(s["step"], s["depth"]) for s in steps] == [("⑦–⑧ clock", 0), ("⑨–⑬ weights", 0),
                                                        ("⑨–⑪.1 download", 1)]
    parent, child = steps[1], steps[2]
    assert child["offset"] >= parent["offset"] and parent["seconds"] >= child["seconds"] >= 0.01

def test_step_that_raises_is_kept():
    """
    A step that raises is still timed, and the error goes on.
    """

    start_timing()
    with pytest.raises(ZeroDivisionError):
        with timed("⑰ snapshot"):
            1 / 0
    assert [s["step"] for s in timing_steps()] == ["⑰ snapshot"]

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
    Each C4 step number ①–㉚ belongs to exactly one component of the dashboards; a name without one is N/A.
    """

    from oxs.runtime.timing import COMPONENTS, STEP_NUMBERS, step_component

    numbers = [n for numbers in COMPONENTS.values() for n in numbers]
    assert sorted(numbers) == sorted(STEP_NUMBERS) and len(numbers) == len(set(numbers)) == 30
    assert step_component("⑨–⑫ data") == "ETL" and step_component("㉘.5 download records") == "Runtime"
    assert step_component("save") == "N/A"
