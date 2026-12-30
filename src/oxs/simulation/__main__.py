'''
__main__.py - Command line: python -m oxs.simulation COMMAND STRATEGY.
'''

# %%
# Imports

import argparse
import sys
from datetime import date

from oxs.runtime.task import run_task
from oxs.simulation.workflow import workflow_bt, workflow_ds

# %%
# Command Line

# Command line entry point
def main(argv=None):
    """
    Parse the command line and run one command.

    Parameters
    ----------
    argv : list of str
        Command line arguments. sys.argv[1:] if None.

    Returns
    -------
    code : int
        Process exit code: 0 on success, 1 if there is too little data or
        another task of the strategy is running, 2 on an error with S3
        storage.

    Examples
    --------
    The same as python -m oxs.simulation backtest strategy_example:

    >>> main(["backtest", "strategy_example"])  # doctest: +SKIP
    0
    """

    parser = argparse.ArgumentParser(prog="python -m oxs.simulation",
                                     description="Simulate a strategy on the public gold; no account needed")
    commands = parser.add_subparsers(dest="command", required=True)
    backtest = commands.add_parser("backtest", help="backtest the whole history and write the report (run by hand)")
    backtest.add_argument("strategy", help="folder name under strategy/")
    daily = commands.add_parser("daily-sim", help="simulate the last completed session of a live strategy")
    daily.add_argument("strategy", help="folder name under strategy/")
    daily.add_argument("--session", type=date.fromisoformat, help="missed session to catch up, YYYY-MM-DD")
    argv = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(argv)

    if args.command == "backtest":
        return workflow_bt.run_backtest(args.strategy)

    # A task on the strategy's files (steps TK5, TK6), like the live commands
    return run_task(lambda: workflow_ds.run_daily_sim(args.strategy, session=args.session),
                    " ".join(["python -m oxs.simulation", *argv]), strategy=args.strategy)


if __name__ == "__main__":
    sys.exit(main())
