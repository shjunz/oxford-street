'''
__main__.py - Command line: python -m oxs.live {rebalance,schedule,status,performance,halt,flatten} STRATEGY [options].
'''

# %%
# Imports

import argparse
import sys

from oxs.live import runner
from oxs.runtime.task import run_read_only, run_task

# %%
# Command Line

# Command line entry point
def main(argv=None):
    """
    Parse the command line and run one command on one strategy.

    Parameters
    ----------
    argv : list of str
        Command line arguments. sys.argv[1:] if None.

    Returns
    -------
    code : int
        Process exit code: 0 on success, 1 on a failed or blocked run, 2 on
        an error with S3 storage.

    Examples
    --------
    flatten without --yes only prints a warning:

    >>> main(["flatten", "strategy_example"])
    flatten closes every position in this strategy's paper account; re-run with --yes
    1

    A dry-run rebalance, the same as python -m oxs.live rebalance strategy_example:

    >>> main(["rebalance", "strategy_example"])  # doctest: +SKIP
    0
    """

    # One sub-command per action, each taking the strategy folder name
    parser = argparse.ArgumentParser(prog="python -m oxs.live", description="Paper trading runner")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("rebalance", help="plan orders (dry run by default); --submit sends them")
    p.add_argument("strategy")
    p.add_argument("--submit", action="store_true", help="send orders to the paper account")
    p.add_argument("--asof", help="dry run for a past signal session, YYYY-MM-DD")
    p.add_argument("--force", action="store_true",
                   help="run even if no rebalance time is due now or the session is not a rebalance session")

    p = sub.add_parser("schedule", help="EventBridge Scheduler expressions of the rebalance times")
    p.add_argument("strategy")

    p = sub.add_parser("status", help="account, positions and recent orders")
    p.add_argument("strategy")

    p = sub.add_parser("performance", help="live results and fills, as a PDF in records/; paper: also against the saved backtest")
    p.add_argument("strategy")
    p.add_argument("--start", help="execution session of the first live trade, YYYY-MM-DD; default from records/")

    p = sub.add_parser("halt", help="cancel all open orders")
    p.add_argument("strategy")

    p = sub.add_parser("flatten", help="cancel open orders and close all positions")
    p.add_argument("strategy")
    p.add_argument("--yes", action="store_true", help="required confirmation")

    argv = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(argv)
    command = " ".join(["python -m oxs.live", *argv])

    # Run the chosen command: rebalance and performance as a task on the strategy's files
    # (steps ㉘, ㉙); status, halt and flatten neither wait for a running task nor save files
    if args.command == "rebalance":
        asof = runner.parse_date(args.asof)
        code = run_task(lambda: runner.rebalance(args.strategy, submit=args.submit, asof=asof, force=args.force),
                        command, strategy=args.strategy)
    elif args.command == "schedule":
        code = runner.schedule(args.strategy)
    elif args.command == "status":
        code = run_read_only(lambda: runner.status(args.strategy), args.strategy)
    elif args.command == "performance":
        start = runner.parse_date(args.start)
        code = run_task(lambda: runner.performance(args.strategy, start=start), command, strategy=args.strategy)
    elif args.command == "halt":
        code = run_read_only(lambda: runner.halt(args.strategy), args.strategy)
    elif args.yes:
        code = run_read_only(lambda: runner.halt(args.strategy, flatten=True), args.strategy)
    else:
        print("flatten closes every position in this strategy's paper account; re-run with --yes")
        code = 1

    return code


if __name__ == "__main__":
    sys.exit(main())
