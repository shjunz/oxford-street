'''
oxs.backtesting - Backtest of a strategy's target weights. The first step of
every rebalance run: the run stops if the backtest cannot be computed.

Files:
    backtest_engine.py      backtest               daily returns, fills at t+1 by paper.order_type
    performance_metrics.py  metrics                annual return / vol / Sharpe / max drawdown
    sample_split.py         split_segments         IS / Embargo / OOS labels
    backtest_report.py      write_backtest_report  the backtest report PDF (needs matplotlib,
                                                   so import it from its module)
'''

from oxs.backtesting.backtest_engine import backtest
from oxs.backtesting.performance_metrics import BARS_PER_YEAR, metrics
from oxs.backtesting.sample_split import split_segments

__all__ = ["backtest", "metrics", "split_segments", "BARS_PER_YEAR"]
