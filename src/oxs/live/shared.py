'''
shared.py - Helpers and constants of oxs.live that the two task flows
(workflow/workflow_rb.py, workflow/workflow_pf.py) and operations.py share:
the deployment a command runs for, the ids of its log lines and records, the
gold instrument table and the sessions a deployment has traded.
'''

# %%
# Imports

import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from oxs.execution import execution_contract_info, execution_trade_contracts
from oxs.live.deployments import bind_deployment
from oxs.strategy_loader.loader import load_strategy

# %%
# Constants

# Time zone of run_at in the run record
NY = ZoneInfo("America/New_York")

# Days of orders the previous-round reconciliation reads; covers a monthly rebalance
PREVIOUS_ROUND_DAYS = 40

# Run record statuses of a run that sent orders
SENT_STATUSES = ("submitted", "partial")

# Files performance writes to records/, recomputed on every run
STRATEGY_PNL = "strategy-pnl.csv"

# %%
# Helpers

# Command line date
def parse_date(text):
    """
    Parse a YYYY-MM-DD command line date.

    Parameters
    ----------
    text : str or None
        Date text.

    Returns
    -------
    day : date or None
        None if `text` is empty.

    Examples
    --------
    >>> parse_date("2024-12-31")
    datetime.date(2024, 12, 31)
    >>> parse_date(None) is None
    True
    """

    day = datetime.strptime(text, "%Y-%m-%d").date() if text else None

    return day

# Strategy of a command, bound to its deployment
def load_deployment(name, deployment=None):
    """
    Load a strategy and bind it to its deployment (oxs.live.deployments.bind_deployment).

    Parameters
    ----------
    name : str
        Folder name under strategy/.
    deployment : str or None
        Deployment id; None for the strategy's only running deployment.

    Returns
    -------
    strategy : Strategy
        The bound strategy.
    """

    return bind_deployment(load_strategy(name), deployment)

# Ids every log line and record of a run carries
def run_ids(strategy):
    """
    Strategy, deployment, account and trading mode of a bound strategy.

    Parameters
    ----------
    strategy : Strategy
        The bound strategy.

    Returns
    -------
    ids : dict
        strategy, deployment, account, trading_mode (paper or live).

    Examples
    --------
    >>> run_ids(load_deployment("strategy_example"))
    {'strategy': 'strategy_example', 'deployment': 'strategy_example', 'account': 'STRATEGY_EXAMPLE', 'trading_mode': 'paper'}
    """

    return {"strategy": strategy.name, "deployment": strategy.owner, "account": strategy.paper.get("account"),
            "trading_mode": strategy.paper.get("mode", "paper")}

# Step 4: the gold instrument table
def gold_instruments():
    """
    The gold instrument table (dated contracts and continuous futures),
    refreshed by the strategy's data.fetch in step 3.

    Parameters
    ----------
    None

    Returns
    -------
    instruments : pd.DataFrame
        Columns as oxs.etl.transform.market.ibkr.instruments.INSTRUMENT_COLUMNS.
    gold_inputs : list of dict
        Gold files read: key, version_id.
    """

    from oxs.etl.gold import read_instruments

    return read_instruments()

# Contracts of a position snapshot
def snapshot_multipliers(strategy, instruments, positions, session):
    """
    Multiplier of every contract a position snapshot lists: the dated
    contract each universe member trades on the session, with or without a
    target, and the contracts held.

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy: universe, calendar and paper.roll_days.
    instruments : pd.DataFrame
        Gold instrument table, from _instruments.
    positions : dict of str to int
        Contracts held per instrument_id.
    session : date
        Session, for the roll rule.

    Returns
    -------
    multipliers : dict of str to float
        Multiplier per instrument_id; contracts held that gold does not know
        are left out.
    missing : list of str
        One line per member without a contract to trade.

    Examples
    --------
    >>> from datetime import date
    >>> from types import SimpleNamespace as Strategy
    >>> instruments = pd.DataFrame({
    ...     "instrument_id": ["1", "2"], "sec_type": ["FUT", "FUT"], "symbol": ["MES", "MES"],
    ...     "local_symbol": ["MESZ6", "MESH7"], "exchange": ["CME", "CME"], "multiplier": [5.0, 5.0],
    ...     "min_tick": [0.25, 0.25], "last_trade_date": [date(2026, 12, 18), date(2027, 3, 19)]})
    >>> demo = Strategy(config={"universe": ["CONTFUT:MES:CME"]}, calendar="CMES", paper={"roll_days": 5})
    >>> snapshot_multipliers(demo, instruments, {"1": 3}, date(2026, 12, 14))
    ({'2': 5.0, '1': 5.0}, [])
    """

    contracts, missing = execution_trade_contracts(strategy.config["universe"], instruments, session,
                                                   strategy.calendar, strategy.paper["roll_days"])
    held = execution_contract_info(instruments, list(positions))
    multipliers = {c["instrument_id"]: c["multiplier"] for c in [*contracts.values(), *held.values()]}

    return multipliers, missing

# Rounds sent
def submitted_sessions(strategy):
    """
    Execution sessions of the rebalances that sent orders, from the records.

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy.

    Returns
    -------
    days : list of date
        One per record, not sorted.
    """

    records = [json.loads(p.read_text()) for p in strategy.records.glob("*-rebalance.json")]

    return [parse_date(r["exec_session"]) for r in records if r.get("status") in SENT_STATUSES]
