"""
test_cli.py - Functional tests of the command lines as a user runs them,
in a separate Python process. Only commands that need no broker run here.
"""

# %%
# Imports
import subprocess
import sys

import pytest

from tests.schema_check import ROOT

# %%
# Helpers

# python -m <module> <args> from the repository root
def _run(*args):
    """
    Run `python *args` in the repository root.

    Returns
    -------
    result : subprocess.CompletedProcess
        Exit code and captured text output.
    """

    return subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True, timeout=120)

# %%
# oxs.live

def test_schedule_prints_cron_expressions():
    """
    schedule prints strategy_example's rebalance rule and one EventBridge
    cron expression per rebalance time.
    """

    result = _run("-m", "oxs.live", "schedule", "strategy_example")
    assert result.returncode == 0, result.stderr
    assert "strategy_example: rebalance" in result.stdout and "calendar CMES" in result.stdout
    assert "every 30 min 08:30-15:00" in result.stdout
    assert "cron(30 8 ? * MON-FRI *)  timezone America/Chicago" in result.stdout
    assert "cron(0 15 ? * MON-FRI *)  timezone America/Chicago" in result.stdout
    assert "python -m oxs.live rebalance strategy_example --deployment strategy_example --submit" in result.stdout

def test_unknown_strategy_fails():
    """
    A strategy folder that does not exist fails with an error naming it.
    """

    result = _run("-m", "oxs.live", "schedule", "no_such_strategy")
    assert result.returncode != 0
    assert "no_such_strategy" in result.stderr

def test_help():
    """
    --help prints the usage.
    """

    result = _run("-m", "oxs.live", "--help")
    assert result.returncode == 0 and "usage: python -m oxs.live" in result.stdout

# %%
# oxs.simulation

def test_simulation_help():
    """
    The simulation has its own command line, with a backtest command.
    """

    result = _run("-m", "oxs.simulation", "--help")
    assert result.returncode == 0 and "usage: python -m oxs.simulation" in result.stdout and "backtest" in result.stdout

def test_live_and_simulation_do_not_import_each_other():
    """
    Importing the live commands and the live report loads no oxs.simulation
    module; the backtest run loads neither the live workflows nor IBKR.
    """

    code = ("import sys; import oxs.live.__main__, oxs.risk.post_trade.live_report; "
            "print([m for m in sys.modules if m.startswith('oxs.simulation')])")
    result = _run("-c", code)
    assert result.stdout.strip() == "[]", result.stderr
    code = ("import sys; import oxs.simulation.__main__, oxs.simulation.simulation_report; "
            "print([m for m in sys.modules if m.startswith('oxs.live.workflow') "
            "or m in ('oxs.live.operations', 'oxs.live.brokers.ibkr')])")
    result = _run("-c", code)
    assert result.stdout.strip() == "[]", result.stderr

# %%
# Data Update

def test_data_update_needs_account():
    """
    The IBKR data update command line needs --account.
    """

    pytest.importorskip("ib_async")
    result = _run("-m", "oxs.etl.workflow.workflow_md")
    assert result.returncode == 2 and "--account" in result.stderr
