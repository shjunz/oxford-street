"""
__main__.py - Command line of the oxs_hypothesis workflow: run (HY1–HY3), list (HY4), review (HY5) and compare.
"""

# Run:
#     python -m oxs.agent_hypothesis run [--date YYYY-MM-DD]
#     python -m oxs.agent_hypothesis list [--days 30] [--status pending]
#     python -m oxs.agent_hypothesis review 2026-12-28-01 --status rejected --reason "..."
#     python -m oxs.agent_hypothesis compare --date YYYY-MM-DD

# %%
# Imports
import argparse
import sys
from datetime import date, datetime

from oxs.agent_hypothesis.review import STATUSES, review
from oxs.agent_hypothesis.workflow_hy import RESEARCH, TIMEZONE, past_hypotheses, research_hypothesis
from oxs.runtime.task import run_task

# %%
# Command Line

# HY4 Print the hypotheses of the last days
def _print_list(days, status):
    """
    HY4 Print the hypotheses of the last days with their status.

    Parameters
    ----------
    days : int
        Calendar days back from today (Chicago).
    status : str or None
        Only hypotheses with this status; all if None.

    Returns
    -------
    count : int
        Hypotheses printed.
    """

    found = [h for h in past_hypotheses(datetime.now(TIMEZONE).date(), days) if status in (None, h["status"])]
    for h in found:
        reason = f" ({h['reason']})" if h["reason"] else ""
        print(f"{h['hypothesis_id']}  [{h['status']}{reason}]  {', '.join(h['instruments'])} {h['expected_direction']}, "
              f"{h['horizon_days']} days\n    logic: {h['economic_logic']}\n    mechanism: {h['mechanism']}\n"
              f"    news: {', '.join(h['cited_news_ids'])}")
        if "critique" in h:
            print(f"    critic: {h['critique']['verdict']}, {h['critique']['reason']}")
    print(f"{len(found)} hypotheses")

    return len(found)

# Command line
def main(argv=None):
    """
    Run the hypothesis workflow, list or review hypotheses.

    Parameters
    ----------
    argv : list of str
        Arguments. sys.argv[1:] if None.

    Returns
    -------
    code : int
        Process exit code: 0 on success.
    """

    parser = argparse.ArgumentParser(prog="python -m oxs.agent_hypothesis",
                                     description="News summaries and economic hypotheses (steps HY1–HY5)")
    commands = parser.add_subparsers(dest="command", required=True)
    run_parser = commands.add_parser("run", help="HY1–HY3 summarise the day's news and propose hypotheses")
    run_parser.add_argument("--date", type=date.fromisoformat, help="trading day, YYYY-MM-DD; today in Chicago if left out")
    list_parser = commands.add_parser("list", help="HY4 hypotheses of the last days with their status")
    list_parser.add_argument("--days", type=int, default=30, help="calendar days back (default 30)")
    list_parser.add_argument("--status", choices=STATUSES, help="only this status")
    review_parser = commands.add_parser("review", help="HY5 record the status of one hypothesis")
    review_parser.add_argument("hypothesis_id", help="e.g. 2026-12-28-01")
    review_parser.add_argument("--status", choices=STATUSES, required=True)
    review_parser.add_argument("--reason", help="why it is rejected; required with --status rejected")
    review_parser.add_argument("--reviewer", help="who reviews; the login name if left out")
    compare_parser = commands.add_parser("compare", help="run both engines on one day's summaries, for a blind review")
    compare_parser.add_argument("--date", type=date.fromisoformat, required=True, help="trading day with summaries")
    argv = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(argv)

    if args.command == "list":
        _print_list(args.days, args.status)
        return 0
    if args.command == "review":
        try:
            record = review(args.hypothesis_id, args.status, args.reason, args.reviewer)
        except (KeyError, ValueError) as exc:
            print(exc.args[0], file=sys.stderr)
            return 1
        print(f"HY5 {record['hypothesis_id']}: {record['status']} at {record['reviewed_at']}")
        return 0

    if args.command == "compare":
        from oxs.agent_hypothesis.compare import compare

        compare(args.date)
        return 0

    # Command the task runs
    def run():
        research_hypothesis(args.date)

    return run_task(run, " ".join(["python -m oxs.agent_hypothesis", *argv]), research=RESEARCH)

if __name__ == "__main__":
    sys.exit(main())
