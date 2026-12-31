"""
oxs.fund - The fund above the strategies: money of every investor, fees, and the reports for both kinds of reader. It only
reads the strategies' records; it never connects to IBKR and never sends an order.

Usage (from the repo root):
    python -m oxs.fund scorecard fund_example            # for people who have not invested
    python -m oxs.fund statement fund_example A          # for investor A
    python -m oxs.fund flow my_fund --date 2027-01-04 --investor A --type contribution --amount 1000

Files:
    __main__.py          command line
    workflow_fs.py       make_books, run_scorecard, run_statement   Workflow_FS
    fund_files.py        load_fund, read_flows, add_flow            files of docs/6_fund_record/fund/{fund}/
    strategy_results.py  read_results, allocation, read_positions   P&L, money and positions of every strategy
    accounting.py        fund_ledger, investor_history              value and fees per contribution
    figures.py           performance_figures, ...                   return and risk figures
    scorecard.py         write_scorecard                            the scorecard PDF
    strategy_pages.py    StrategyView, operation_page, reason_page  pages about one strategy, in both PDFs
    statement.py         write_statement                            the statement PDF
    report_page.py       open_report, table, chart                  pages both PDFs share
"""

from oxs.fund.accounting import Fee, fund_ledger, investor_history

__all__ = ["Fee", "fund_ledger", "investor_history"]
