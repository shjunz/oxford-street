'''
oxs.backtesting - Backtest of a strategy's target weights. A command of its
own, started by hand while a strategy is on an IBKR paper account; oxs.live
never calls it.

Usage (from the repo root):
    python -m oxs.backtesting strategy_example   # report PDF + backtest-returns.csv in records/

Files:
    __main__.py             command line
    loader.py               load_strategy          read and check a strategy folder (same file in oxs/live)
    backtest_returns.py     write_backtest_returns daily returns for live performance
    performance_metrics.py  metrics                annual return / vol / Sharpe / max drawdown
    report_table.py         pdf_table              tables of the report PDF
    backtest_run.py         run_backtest           one run: gold -> weights -> backtest -> records/
    backtest_engine.py      backtest               daily returns, fills at t+1 by paper.order_type
    sample_split.py         split_segments         IS / Embargo / OOS labels
    backtest_report.py      write_backtest_report  the backtest report PDF (needs matplotlib,
                                                   so import it from its module)
'''

from oxs.backtesting.backtest_engine import backtest
from oxs.backtesting.sample_split import split_segments

__all__ = ["backtest", "split_segments"]
