"""
test_main.py - Unit tests of oxs.live.__main__: command line parsing and
dispatch to the runner.
"""

# %%
# Imports
from datetime import date
from pathlib import Path

import pytest

from oxs.live import __main__ as cli
from oxs.live import deployments, operations
from oxs.live.workflow import workflow_pf, workflow_rb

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
    for module, command in ((workflow_rb, "rebalance"), (workflow_rb, "schedule"), (operations, "status"),
                            (workflow_pf, "performance"), (operations, "halt")):
        monkeypatch.setattr(module, command,
                            lambda *args, _c=command, **kwargs: seen.append((_c, args, kwargs)) or 0)
    demo = deployments.Deployment("demo_d1", "demo", "DEMO", "paper", "active", None, None, None, "UNKNOWN", Path("/x/demo"))

    # The demo deployment; any other name or id is refused
    def find(strategy, deployment_id=None, registry=None):
        if strategy != "demo" or deployment_id not in (None, "demo_d1"):
            raise ValueError(f"no deployment {deployment_id}")
        return demo

    monkeypatch.setattr(deployments, "find_deployment", find)
    return seen

# %%
# Dispatch

D1 = {"deployment": "demo_d1"}

@pytest.mark.parametrize("argv, expected", [
    (["rebalance", "demo"], ("rebalance", ("demo",), {"submit": False, "asof": None, "force": False, **D1})),
    (["rebalance", "demo", "--submit", "--force", "--deployment", "demo_d1"],
     ("rebalance", ("demo",), {"submit": True, "asof": None, "force": True, **D1})),
    (["rebalance", "demo", "--asof", "2026-12-11"],
     ("rebalance", ("demo",), {"submit": False, "asof": date(2026, 12, 11), "force": False, **D1})),
    (["schedule", "demo"], ("schedule", ("demo",), {})),
    (["status", "demo"], ("status", ("demo",), D1)),
    (["performance", "demo"], ("performance", ("demo",), {"start": None, "settle": False, **D1})),
    (["performance", "demo", "--start", "2026-12-01", "--settle"],
     ("performance", ("demo",), {"start": date(2026, 12, 1), "settle": True, **D1})),
    (["halt", "demo"], ("halt", ("demo",), D1)),
    (["flatten", "demo", "--yes"], ("halt", ("demo",), {"flatten": True, **D1})),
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

def test_unknown_deployment_runs_nothing(calls, capsys):
    """
    A command without a deployment it can find exits 1 before anything runs:
    there is no default account.
    """

    assert cli.main(["rebalance", "demo", "--deployment", "other"]) == 1
    assert calls == [] and "no deployment other" in capsys.readouterr().out

def test_runner_exit_code_is_returned(calls, monkeypatch):
    """
    main returns the runner's exit code.
    """

    monkeypatch.setattr(workflow_rb, "rebalance", lambda *args, **kwargs: 1)
    assert cli.main(["rebalance", "demo"]) == 1

@pytest.mark.parametrize("argv", [[], ["rebalance"], ["trade", "demo"], ["schedule", "demo", "--submit"]])
def test_bad_command_lines_exit(calls, argv):
    """
    A missing command or strategy, an unknown command and an option of
    another command exit through argparse.
    """

    with pytest.raises(SystemExit, match="2"):
        cli.main(argv)
    assert calls == []

def test_bad_date_raises(calls):
    """
    A --asof that is not YYYY-MM-DD raises ValueError before the runner runs.
    """

    with pytest.raises(ValueError, match="11/12/2026"):
        cli.main(["rebalance", "demo", "--asof", "11/12/2026"])
    assert calls == []
