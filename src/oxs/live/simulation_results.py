'''
simulation_results.py - Reads what the daily simulation
(`python -m oxs.simulation daily-sim`) saved to records/sim-pnl.csv and
records/sim-positions.csv; the files are the only link between the two.
'''

# %%
# Imports

import pandas as pd

# %%
# Constants

# File names under strategy/{name}/records/; the same names are in oxs/simulation/workflow/workflow_ds.py
SIM_PNL = "sim-pnl.csv"
SIM_POSITIONS = "sim-positions.csv"

# %%
# Read

# Saved daily simulation
def read_simulation(folder):
    """
    Simulated P&L and positions saved so far.

    Parameters
    ----------
    folder : Path
        The strategy's records/ folder.

    Returns
    -------
    pnl : pd.DataFrame or None
        Index = session, ascending, Columns = the rest of sim-pnl.csv. None
        if a file is missing.
    positions : pd.DataFrame or None
        Rows of sim-positions.csv.

    Examples
    --------
    >>> import tempfile
    >>> from pathlib import Path
    >>> read_simulation(Path(tempfile.mkdtemp()))
    (None, None)
    """

    if not (folder / SIM_PNL).exists() or not (folder / SIM_POSITIONS).exists():
        return None, None
    pnl = pd.read_csv(folder / SIM_PNL, index_col="session", parse_dates=["session"]).rename_axis(index=None)
    positions = pd.read_csv(folder / SIM_POSITIONS, dtype={"instrument_id": str, "session": str, "slot": str})

    return pnl.sort_index(), positions
