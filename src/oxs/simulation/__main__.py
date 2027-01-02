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
from oxs.strategy_loader import loader

# %%
# Deployment

# Deployment from the command line
def _deployment(parser, args):
    """
    The deployment of a daily-sim command line.

    Parameters
    ----------
    parser : argparse.ArgumentParser
        Parser that reports a wrong command line.
    args : argparse.Namespace
        Parsed arguments of daily-sim.

    Returns
    -------
    deployment : SimDeployment or None
        None without --deployment.

    Raises
    ------
    SystemExit
        If --deployment comes without --account or --mode, one of the deployment
        options comes without --deployment, or --folder leaves the strategy folder.
    """

    options = (args.account, args.mode, args.capital, args.folder)
    if args.deployment is None:
        if any(x is not None for x in options):
            parser.error("--account, --mode, --capital and --folder need --deployment")
        return None
    if args.account is None or args.mode is None:
        parser.error("--deployment needs --account and --mode")

    # As the registry (strategy/deployments.yaml): relative to the strategy folder, deployments/{id} by default
    root = (loader.STRATEGY_ROOT / args.strategy).resolve()
    folder = (root / (args.folder or f"deployments/{args.deployment}")).resolve()
    if not folder.is_relative_to(root):
        parser.error(f"--folder {args.folder} is outside the strategy folder")

    return workflow_ds.SimDeployment(id=args.deployment, strategy=args.strategy, account=args.account, mode=args.mode,
                                     folder=folder, capital=args.capital)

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
    daily.add_argument("--deployment", help="deployment id in strategy/deployments.yaml whose records/ are used; "
                                            "default: the strategy folder")
    daily.add_argument("--account", help="account name of the deployment")
    daily.add_argument("--mode", choices=("paper", "live"), help="kind of account of the deployment")
    daily.add_argument("--capital", type=float, help="capital of the deployment in USD; default config.yaml paper.capital")
    daily.add_argument("--folder", help="folder of the deployment, relative to the strategy folder; "
                                        "default deployments/{id}")
    argv = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(argv)

    if args.command == "backtest":
        return workflow_bt.run_backtest(args.strategy)

    # A task on the strategy's files (steps TK5, TK6), like the live commands
    deployment = _deployment(parser, args)
    line = " ".join(["python -m oxs.simulation", *argv])
    owner = {"strategy": args.strategy} if deployment is None else {"deployment": deployment}

    return run_task(lambda: workflow_ds.run_daily_sim(args.strategy, session=args.session, deployment=deployment),
                    line, **owner)


if __name__ == "__main__":
    sys.exit(main())
