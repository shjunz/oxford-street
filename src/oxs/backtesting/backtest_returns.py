'''
backtest_returns.py - Saves the daily returns of a backtest to
records/backtest-returns.csv. `python -m oxs.live performance` reads them
with its own oxs/live/backtest_returns.py; the file is the only link between
the two.
'''

# %%
# Constants

# File name under strategy/{name}/records/; the same name is in oxs/live/backtest_returns.py
BACKTEST_RETURNS = "backtest-returns.csv"

# %%
# Write

# Save the returns of a backtest
def write_backtest_returns(folder, bt):
    """
    Write the daily returns of a backtest, replacing the previous ones.

    Parameters
    ----------
    folder : Path
        The strategy's records/ folder.
    bt : pd.DataFrame
        Output of backtest: strategy, benchmark, turnover.

    Returns
    -------
    path : Path
        The written file.

    Examples
    --------
    >>> import tempfile
    >>> import pandas as pd
    >>> from pathlib import Path
    >>> folder = Path(tempfile.mkdtemp())
    >>> bt = pd.DataFrame({"strategy": [0.01, -0.02], "benchmark": [0.005, -0.01], "turnover": [0.5, 0.0]},
    ...                   index=pd.to_datetime(["2026-12-10", "2026-12-11"]))
    >>> write_backtest_returns(folder, bt).name
    'backtest-returns.csv'
    >>> print((folder / "backtest-returns.csv").read_text().strip())
    session,strategy,benchmark,turnover
    2026-12-10,0.01,0.005,0.5
    2026-12-11,-0.02,-0.01,0.0
    """

    path = folder / BACKTEST_RETURNS
    bt.to_csv(path, index_label="session", date_format="%Y-%m-%d")

    return path
