'''
data_freshness.py - risk_input_data: the strategy's data is not empty and
reaches the session before the execution session. A run during the
execution session may also see that session's bar so far (IBKR updates the
day's bar intraday).
'''

# %%
# Imports

import pandas as pd

# %%
# Checks

# Data check
def risk_input_data(data, signal_session, exec_session=None):
    """
    Check the data is not empty and its last row is the signal session (the
    session before the execution session) or the execution session itself.

    Parameters
    ----------
    data : pd.DataFrame or None
        Output of the strategy's data.fetch. Index = session dates.
    signal_session : date
        The session before the execution session.
    exec_session : date or None
        The execution session; None allows only signal_session.

    Returns
    -------
    failures : list of str
        Empty if the data is usable.

    Examples
    --------
    >>> from datetime import date
    >>> data = pd.DataFrame({"SPY": [470.0, 472.0]},
    ...                     index=pd.to_datetime(["2024-01-02", "2024-01-03"]))
    >>> risk_input_data(data, date(2024, 1, 3))
    []
    >>> risk_input_data(data, date(2024, 1, 4))
    ['stale data: last session 2024-01-03, expected 2024-01-04']

    Intraday, the execution session's bar so far counts:

    >>> risk_input_data(data, date(2024, 1, 2), date(2024, 1, 3))
    []
    """

    # No rows at all
    if data is None or data.empty:
        return ["data is empty"]

    # Last row must be the signal session, else the source has not published it yet
    last = pd.Timestamp(data.index.max()).date()
    if last != signal_session and last != exec_session:
        return [f"stale data: last session {last}, expected {signal_session}"]

    return []
