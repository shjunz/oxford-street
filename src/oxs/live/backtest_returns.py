'''
backtest_returns.py - Reads the daily returns that the last
`python -m oxs.simulation backtest` run saved to records/backtest-returns.csv; the
file is the only link between the backtest and live trading.
'''

# %%
# Imports

import pandas as pd

# %%
# Constants

# File name under strategy/{name}/records/; the same name is in oxs/simulation/backtest_returns.py
BACKTEST_RETURNS = "backtest-returns.csv"

# %%
# Read

# Returns of the last backtest
def read_backtest_returns(folder):
    """
    Daily returns saved by the strategy's last backtest.

    Parameters
    ----------
    folder : Path
        The strategy's records/ folder.

    Returns
    -------
    bt : pd.DataFrame or None
        Index = session dates, Columns = strategy, benchmark, turnover.
        None if no backtest has been run.

    Examples
    --------
    >>> import tempfile
    >>> from pathlib import Path
    >>> read_backtest_returns(Path(tempfile.mkdtemp())) is None
    True
    """

    path = folder / BACKTEST_RETURNS
    if not path.exists():
        return None
    bt = pd.read_csv(path, index_col="session", parse_dates=["session"]).rename_axis(index=None)

    return bt
