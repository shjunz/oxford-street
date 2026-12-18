"""
test_main.py - Unit tests of oxs.live.__main__: command line parsing and
dispatch to the runner.
"""

# %%
# Imports
from datetime import date

import pytest

from oxs.live import __main__ as cli
from oxs.live import runner

# %%
# Helpers

# Runner commands that record their calls
@pytest.fixture
def calls(monkeypatch):
    """
    Replace every runner command with one that records (command, args,
    kwargs) and returns 0.

    Returns
    -------
    calls : list of tuple
        Calls in order.
    """

    seen = []
    for command in ("rebalance", "schedule", "status", "performance", "halt"):
        monkeypatch.setattr(runner, command,
                            lambda *args, _c=command, **kwargs: seen.append((_c, args, kwargs)) or 0)
    return seen

# %%
# Dispatch

@pytest.mark.parametrize("argv, expected", [
    (["rebalance", "demo"], ("rebalance", ("demo",), {"submit": False, "asof": None, "force": False})),
    (["rebalance", "demo", "--submit", "--force"],
     ("rebalance", ("demo",), {"submit": True, "asof": None, "force": True})),
    (["rebalance", "demo", "--asof", "2026-12-11"],
     ("rebalance", ("demo",), {"submit": False, "asof": date(2026, 12, 11), "force": False})),
    (["schedule", "demo"], ("schedule", ("demo",), {})),
    (["status", "demo"], ("status", ("demo",), {})),
    (["performance", "demo"], ("performance", ("demo",), {"start": None})),
    (["performance", "demo", "--start", "2026-12-01"], ("performance", ("demo",), {"start": date(2026, 12, 1)})),
    (["halt", "demo"], ("halt", ("demo",), {})),
    (["flatten", "demo", "--yes"], ("halt", ("demo",), {"flatten": True})),
])
def test_commands_reach_runner(calls, argv, expected):
    """
    Each sub-command calls its runner function with the parsed options.
    """

    assert cli.main(argv) == 0
    assert calls == [expected]

def test_flatten_needs_yes(calls, capsys):
    """
    flatten without --yes does nothing and exits 1.
    """

    assert cli.main(["flatten", "demo"]) == 1
    assert calls == [] and "re-run with --yes" in capsys.readouterr().out

def test_runner_exit_code_is_returned(monkeypatch):
    """
    main returns the runner's exit code.
    """

    monkeypatch.setattr(runner, "rebalance", lambda *args, **kwargs: 1)
    assert cli.main(["rebalance", "demo"]) == 1

@pytest.mark.parametrize("argv", [[], ["rebalance"], ["trade", "demo"], ["schedule", "demo", "--submit"]])
def test_bad_command_lines_exit(calls, argv):
    """
    A missing command or strategy, an unknown command and an option of
    another command exit through argparse.
    """

    with pytest.raises(SystemExit) as exc:
        cli.main(argv)
    assert exc.value.code == 2 and calls == []

def test_bad_date_raises(calls):
    """
    A --asof that is not YYYY-MM-DD raises ValueError before the runner runs.
    """

    with pytest.raises(ValueError):
        cli.main(["rebalance", "demo", "--asof", "11/12/2026"])
    assert calls == []
