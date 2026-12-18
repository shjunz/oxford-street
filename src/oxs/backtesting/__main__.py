'''
__main__.py - Command line: python -m oxs.backtesting STRATEGY.
'''

# %%
# Imports

import argparse
import sys

from oxs.backtesting import backtest_run

# %%
# Command Line

# Command line entry point
def main(argv=None):
    """
    Parse the command line and backtest one strategy.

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
    The same as python -m oxs.backtesting strategy_example:

    >>> main(["strategy_example"])  # doctest: +SKIP
    0
    """

    parser = argparse.ArgumentParser(prog="python -m oxs.backtesting",
                                     description="Backtest a strategy on the public gold (paper stage, run by hand)")
    parser.add_argument("strategy", help="folder name under strategy/")
    args = parser.parse_args(argv)

    return backtest_run.run_backtest(args.strategy)


if __name__ == "__main__":
    sys.exit(main())
