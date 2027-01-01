'''
__main__.py - Command line: python -m oxs.live {rebalance,schedule,status,performance,halt,flatten,history,deployment} ...
'''

# %%
# Imports

import argparse
import sys

from oxs.live import deployments, operations, shared
from oxs.live.workflow import workflow_pf, workflow_rb
from oxs.runtime.task import run_read_only, run_task

# %%
# Command Line

# Lifecycle sub-commands of `deployment`, besides list and create
LIFECYCLE = tuple(deployments.TRANSITIONS)

# The deployment lifecycle
def _deployment_command(args):
    """
    Run one `deployment` sub-command: list, create, or a lifecycle change.
    They only change strategy/deployments.yaml; deploy oxs-compute afterwards.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed command line.

    Returns
    -------
    code : int
        0 on success, 1 if the registry refuses the change.
    """

    try:
        if args.action == "list":
            for d in deployments.load_registry():
                print(f"{d.id:<32} {d.strategy:<24} {d.account:<20} {d.mode:<6} {d.status:<8} "
                      f"{d.start.isoformat() if d.start else '-':<26} {d.end.isoformat() if d.end else '-'}")
            return 0
        if args.action == "create":
            d = deployments.create_deployment(args.id, args.strategy, args.account, args.mode, args.capital,
                                                 args.start)
        elif args.action == "close":
            # The settlement record comes from S3 when the deployment settled there
            d = next((x for x in deployments.load_registry() if x.id == args.id), None)
            if d is not None:
                run_read_only(lambda: 0, d.strategy, folders=[d.folder])
            d = deployments.change_status(args.id, "close")
        else:
            d = deployments.change_status(args.id, args.action)
    except ValueError as exc:
        print(f"deployment {args.action}: {exc}")
        return 1
    print(f"{d.id}: {d.status}; commit strategy/{deployments.REGISTRY} and deploy oxs-compute")

    return 0

# Command line entry point
def main(argv=None):
    """
    Parse the command line and run one command on one strategy's deployment.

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
    flatten closes every position in this deployment's account; re-run with --yes
    1

    A dry-run rebalance of the strategy's running deployment:

    >>> main(["rebalance", "strategy_example"])  # doctest: +SKIP
    0
    """

    # One sub-command per action, each taking the strategy folder name and, optionally, the deployment
    parser = argparse.ArgumentParser(prog="python -m oxs.live", description="Paper trading runner")
    sub = parser.add_subparsers(dest="command", required=True)

    # Subcommand with the strategy and --deployment arguments
    def command(name, help_text):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("strategy")
        p.add_argument("--deployment", help="deployment id in strategy/deployments.yaml; "
                                            "default: the strategy's only running deployment")
        return p

    p = command("rebalance", "plan orders (dry run by default); --submit sends them")
    p.add_argument("--submit", action="store_true", help="send orders to the paper account")
    p.add_argument("--asof", help="dry run for a past signal session, YYYY-MM-DD")
    p.add_argument("--force", action="store_true",
                   help="run even if no rebalance time is due now or the session is not a rebalance session")

    p = sub.add_parser("schedule", help="EventBridge Scheduler expressions of the rebalance times")
    p.add_argument("strategy")

    command("status", "account, positions and recent orders")

    p = command("performance", "live results and fills, as a PDF in records/; paper: also against the saved backtest")
    p.add_argument("--start", help="execution session of the first live trade, YYYY-MM-DD; default from records/")
    p.add_argument("--settle", action="store_true",
                   help="also check the stopped deployment can be closed (flat switch) and release its account")

    command("halt", "cancel all open orders of the deployment's account")

    p = command("flatten", "cancel open orders and close all positions of the deployment's account")
    p.add_argument("--yes", action="store_true", help="required confirmation")

    p = sub.add_parser("history", help="live P&L of every deployment of a strategy and its lifetime")
    p.add_argument("strategy")

    p = sub.add_parser("deployment", help="list, create or change the lifecycle of a deployment")
    actions = p.add_subparsers(dest="action", required=True)
    actions.add_parser("list", help="every deployment")
    c = actions.add_parser("create", help="new deployment in state created")
    c.add_argument("id")
    c.add_argument("strategy")
    c.add_argument("account", help="account name, its connection settings are IBKR_{ACCOUNT}_*")
    c.add_argument("--mode", required=True, choices=deployments.MODES,
                   help="paper or live: the kind of the IBKR account (no default)")
    c.add_argument("--capital", type=float, help="capital in USD; default config.yaml paper.capital")
    c.add_argument("--start", help="planned start, ISO time with time zone; default when activated")
    for action in LIFECYCLE:
        actions.add_parser(action, help=f"{action} a deployment").add_argument("id")

    argv = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(argv)
    line = " ".join(["python -m oxs.live", *argv])

    # Commands without a deployment
    if args.command == "schedule":
        return workflow_rb.schedule(args.strategy)
    if args.command == "deployment":
        return _deployment_command(args)
    if args.command == "history":
        folders = [d.folder for d in deployments.load_registry() if d.strategy == args.strategy]
        return run_read_only(lambda: operations.history(args.strategy), args.strategy, folders=folders)
    if args.command == "flatten" and not args.yes:
        print("flatten closes every position in this deployment's account; re-run with --yes")
        return 1

    # Every other command runs for one deployment, named or the strategy's only running one
    try:
        d = deployments.find_deployment(args.strategy, args.deployment)
    except ValueError as exc:
        print(f"{args.strategy}: {exc}")
        return 1

    # rebalance and performance as a task under the account lock (steps TK5, TK6); status, halt and
    # flatten neither wait for a running task nor save files
    if args.command == "rebalance":
        asof = shared.parse_date(args.asof)
        code = run_task(lambda: workflow_rb.rebalance(args.strategy, submit=args.submit, asof=asof, force=args.force,
                                                 deployment=d.id), line, deployment=d)
    elif args.command == "status":
        code = run_read_only(lambda: operations.status(args.strategy, deployment=d.id), args.strategy, folders=[d.folder])
    elif args.command == "performance":
        start = shared.parse_date(args.start)
        code = run_task(lambda: workflow_pf.performance(args.strategy, start=start, deployment=d.id, settle=args.settle),
                        line, deployment=d)
    elif args.command == "halt":
        code = run_read_only(lambda: operations.halt(args.strategy, deployment=d.id), args.strategy, folders=[d.folder])
    else:
        code = run_read_only(lambda: operations.halt(args.strategy, flatten=True, deployment=d.id), args.strategy,
                             folders=[d.folder])

    return code


if __name__ == "__main__":
    sys.exit(main())
