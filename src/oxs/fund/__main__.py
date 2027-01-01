"""
__main__.py - Command line: python -m oxs.fund {flow,scorecard,statement} FUND ...
"""

# %%
# Imports
import argparse
import sys
from datetime import date

from oxs.fund import workflow_fs
from oxs.fund.accounting import FLOW_TYPES
from oxs.fund.fund_files import load_fund
from oxs.live import deployments
from oxs.runtime.task import run_read_only

# %%
# Command Line

# Records of the strategies the fund reads, from S3 if it is used
def _with_records(fund, run):
    """
    Run a command with the records of the fund's strategies downloaded first.

    Parameters
    ----------
    fund : str
        Folder name under docs/6_fund_record/fund/.
    run : callable
        Command to run, without arguments.

    Returns
    -------
    result : object
        What the command returns.
    """
    settings = load_fund(fund)
    if settings.mode == "backtest":
        names = {s["strategy"]: None for s in settings.strategies}
    else:
        names = {}
        for d in deployments.load_registry():
            if d.mode == settings.mode:
                names.setdefault(d.strategy, []).append(d.folder)
    command = run
    for name, folders in names.items():
        command = lambda run=command, name=name, folders=folders: run_read_only(run, name, folders=folders)  # noqa: E731

    return command()


# Command line entry point
def main(argv=None):
    """
    Parse the command line and run one command on one fund.

    Parameters
    ----------
    argv : list of str
        Command line arguments. sys.argv[1:] if None.

    Returns
    -------
    code : int
        Process exit code: 0 on success, 1 if an input is missing or wrong.

    Examples
    --------
    >>> main(["scorecard", "no_such_fund"])
    no_such_fund: no docs/6_fund_record/fund/no_such_fund/fund.yaml
    1
    """
    parser = argparse.ArgumentParser(prog="python -m oxs.fund", description="Scorecard and statements of a fund")
    commands = parser.add_subparsers(dest="command", required=True)

    flow = commands.add_parser("flow", help="record a contribution, a redemption or a correction")
    flow.add_argument("fund", help="folder name under docs/6_fund_record/fund/")
    flow.add_argument("--date", type=date.fromisoformat, help="day of the flow, YYYY-MM-DD; effective after its close")
    flow.add_argument("--investor", help="investor id in investors.csv")
    flow.add_argument("--type", choices=FLOW_TYPES)
    flow.add_argument("--amount", help="USD, or all to redeem everything")
    flow.add_argument("--void", metavar="FLOW_ID", help="take back a flow recorded by mistake")
    flow.add_argument("--note", default="")
    for name, text in [("scorecard", "fund scorecard, without any investor"), ("statement", "statement of one investor")]:
        p = commands.add_parser(name, help=text)
        p.add_argument("fund", help="folder name under docs/6_fund_record/fund/")
        if name == "statement":
            p.add_argument("investor", help="investor id in investors.csv")
        p.add_argument("--asof", type=date.fromisoformat, help="last day, YYYY-MM-DD; default the last session with P&L")
        p.add_argument("--issue", action="store_true", help="keep a copy that is never replaced")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    if args.command == "flow":
        whole = args.void is None and None in (args.date, args.investor, args.type, args.amount)
        if whole or args.void is not None and (args.date, args.investor, args.type, args.amount) != (None,) * 4:
            flow.error("give --date, --investor, --type and --amount, or only --void")
    try:
        if args.command == "flow":
            if args.void is not None:
                return workflow_fs.record_flow(args.fund, voids=args.void, note=args.note)
            amount = None if args.amount == "all" else float(args.amount)
            return workflow_fs.record_flow(args.fund, day=args.date, investor=args.investor, flow_type=args.type,
                                           amount=amount, note=args.note)
        if args.command == "scorecard":
            return _with_records(args.fund, lambda: workflow_fs.run_scorecard(args.fund, args.asof, args.issue))
        return _with_records(args.fund, lambda: workflow_fs.run_statement(args.fund, args.investor, args.asof, args.issue))
    except ValueError as exc:
        print(f"{args.fund}: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
