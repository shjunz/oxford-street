'''
oxs.simulation - Simulated trading of a strategy's target weights on historical
data, the counterpart of oxs.live. No account is needed; oxs.live never calls it.

Usage (from the repo root):
    python -m oxs.simulation backtest strategy_example   # report PDF + backtest-returns.csv in records/
    python -m oxs.simulation daily-sim strategy_example  # one session of a live strategy, after the data update

Files:
    __main__.py             command line
    daily_sim.py            run_daily_sim          one session appended to sim-pnl.csv, sim-positions.csv
    loader.py               load_strategy          read and check a strategy folder (same file in oxs/live)
    backtest_returns.py     write_backtest_returns daily returns for live performance
    performance_metrics.py  metrics                annual return / vol / Sharpe / max drawdown
    report_table.py         pdf_table              tables of the report PDF
    backtest_run.py         run_backtest           one run: gold -> weights -> backtest -> records/
    simulation_engine.py    simulate               daily returns, fills at t+1 by paper.order_type
    sample_split.py         split_segments         IS / Embargo / OOS labels
    simulation_report.py    write_backtest_report  the backtest report PDF (needs matplotlib,
                                                   so import it from its module)
'''

from oxs.simulation.sample_split import split_segments
from oxs.simulation.simulation_engine import simulate

__all__ = ["simulate", "split_segments"]
