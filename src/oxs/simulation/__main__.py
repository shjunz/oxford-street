'''
__main__.py - Command line: python -m oxs.simulation COMMAND STRATEGY.
'''

# %%
# Imports

import argparse
import sys

from oxs.simulation import backtest_run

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
        Process exit code: 0 on success, 1 if there is too little data.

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
    args = parser.parse_args(argv)

    return backtest_run.run_backtest(args.strategy)


if __name__ == "__main__":
    sys.exit(main())
