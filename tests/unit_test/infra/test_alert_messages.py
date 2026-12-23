"""
test_alert_messages.py - Unit tests of infra/alert_messages.py: the alert e-mail texts.
"""

# %%
# Imports
import re

import pytest

from alert_messages import (ALARM_DESCRIPTIONS, EXIT_CODE, SAMPLE_EVENT, TASKS, drawdown_alarm, lookup, preview,
                            task_stopped)

# %%
# Texts

# Every JSON path a text uses
def _paths(task):
    """
    JSON paths that the e-mail text of a task reads from the event.
    """

    paths = []
    task_stopped(task, lambda path: paths.append(path) or "")

    return paths

@pytest.mark.parametrize("task", TASKS)
def test_every_path_is_in_the_ecs_event(task):
    """
    No path has a typo: each one finds a value in the sample ECS event.
    """

    assert [p for p in _paths(task) if lookup(SAMPLE_EVENT, p) is None] == []

@pytest.mark.parametrize("task", TASKS)
def test_text_names_the_task_its_exit_code_and_its_logs(task):
    """
    The first line gives the task and exit code; the text gives its log group and the dashboard.
    """

    text = task_stopped(task, lambda path: str(lookup(SAMPLE_EVENT, path)))
    first = text.splitlines()[0]
    assert task in first and str(lookup(SAMPLE_EVENT, EXIT_CODE)) in first
    assert f"aws logs tail /ecs/{task} " in text and f"$252Fecs$252F{task}" in text
    assert "#dashboards/dashboard/oxs-infra" in text

def test_alarm_descriptions_fit_cloudwatch():
    """
    Alarm names follow AD-27 and each description fits CloudWatch's 1024 characters.
    """

    assert all(re.fullmatch(r"oxs-[a-z-]+", name) for name in ALARM_DESCRIPTIONS)
    assert all(len(text) <= 1024 for text in ALARM_DESCRIPTIONS.values())

def test_preview_marks_a_missing_field():
    """
    A task that never started has no exit code: the preview says so instead of failing.
    """

    event = {**SAMPLE_EVENT, "detail": {**SAMPLE_EVENT["detail"], "containers": [{"name": "oxs-live"}]}}
    assert "退出码 (事件里没有)" in preview(event)

def test_drawdown_alarm_text():
    """
    The drawdown alarm names the strategy, the threshold and the strategy dashboard, within 1024 characters.
    """

    text = drawdown_alarm("strategy_example", 0.08)
    assert "strategy_example" in text and "8%" in text and "#dashboards/dashboard/oxs-strategies" in text
    assert len(text) <= 1024
