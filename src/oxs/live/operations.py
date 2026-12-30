'''
operations.py - Commands of oxs.live outside the two task flows, run by hand
from __main__.py: look at a deployment's account, stop its trading, and the
lifetime P&L of a strategy.

Commands:
    status       print the account, positions and the last week's orders
    halt         cancel all open orders; with flatten=True also close every
                 position (the CLI's `flatten` command)
    history      strategy lifetime: the live P&L of every deployment of a
                 strategy, only over the periods each one ran

Every command runs for one deployment (oxs.live.deployments): the account and
capital come from strategy/deployments.yaml, the records are the deployment's
records/, the client_order_ids start with the deployment id. A --submit run
sends nothing unless the deployment is active, inside its period, and the
account fence names it (stale deployment protection).
'''

# %%
# Imports

from datetime import timedelta
from pathlib import Path

import pandas as pd

from oxs import risk
from oxs.broker_interface.base import is_strategy_order
from oxs.live import shared
from oxs.live.brokers import make_broker
from oxs.live.deployments import HOLDING, load_registry
from oxs.live.shared import STRATEGY_PNL
from oxs.risk.post_trade.performance_metrics import BARS_PER_YEAR
from oxs.runtime import storage
from oxs.strategy_loader import loader
from oxs.strategy_loader.loader import load_strategy

# %%
# Constants

# Lifetime P&L of a strategy over all its deployments, written by history to the strategy's records/
LIFETIME_PNL = "lifetime-pnl.csv"

# %%
# Commands

# Status
def status(name, deployment=None):
    """
    Print the account, positions and the last week's orders of a strategy's deployment.

    Parameters
    ----------
    name : str
        Folder name under strategy/.
    deployment : str or None
        Deployment id; None for the strategy's only running deployment.

    Returns
    -------
    code : int
        Always 0.

    Examples
    --------
    Needs the account's broker connection:

    >>> status("strategy_example")  # doctest: +SKIP
    strategy_example · ibkr account STRATEGY_EXAMPLE · equity 100,412.37 · buying power 191,204.11 · status ACTIVE
    positions (2): QQQ 125, SPY 100
      strategy_example-2024-12-31-QQQ-adjust: filled filled 125.0 @ 511.2
    0
    """

    s = shared.load_deployment(name, deployment)
    broker = make_broker(s, command="status")

    # Account
    acct = broker.account()
    print(f"{name} · deployment {s.owner} ({s.deployment.status}) · {s.paper.get('broker', 'ibkr')} account "
          f"{s.paper['account']} · equity {acct.equity:,.2f} · buying power {acct.buying_power:,.2f}"
          f" · status {acct.status}")

    # Positions
    positions = broker.positions()
    print(f"positions ({len(positions)}): " + ", ".join(f"{k} {v}" for k, v in sorted(positions.items())))

    # This strategy's orders of the last 7 days
    since = broker.clock().timestamp - timedelta(days=7)
    for o in [o for o in broker.orders_with_prefix(f"{s.owner}-", since) if is_strategy_order(o.client_order_id, s.owner)]:
        print(f"  {o.client_order_id}: {o.status} filled {o.filled_qty} @ {o.filled_avg_price}")

    return 0

# Halt
def halt(name, flatten=False, deployment=None):
    """
    Cancel the open orders of the deployment's account, and with `flatten`
    also close all its positions. The closing orders go through the order
    ledger with the deployment's id, so their fills and commissions, also
    late ones, belong to the deployment's P&L.

    Parameters
    ----------
    name : str
        Folder name under strategy/.
    flatten : bool
        Also close every position.
    deployment : str or None
        Deployment id; None for the strategy's only running deployment.

    Returns
    -------
    code : int
        Always 0.

    Examples
    --------
    Needs the account's broker connection:

    >>> halt("strategy_example")  # doctest: +SKIP
    strategy_example: cancelled the open orders of account STRATEGY_EXAMPLE; ...
    0
    >>> halt("strategy_example", flatten=True)  # doctest: +SKIP
    strategy_example: cancelled open orders and sent orders to close all positions of account STRATEGY_EXAMPLE
    0
    """

    s = shared.load_deployment(name, deployment)
    broker = make_broker(s, command="flatten" if flatten else "halt")
    account = s.paper["account"]
    if flatten:
        broker.close_all_positions(prefix=f"{s.owner}-")
        print(f"{name}: cancelled open orders and sent orders to close all positions of account {account}")
    else:
        broker.cancel_all()
        print(f"{name}: cancelled the open orders of account {account}; "
              f"python -m oxs.live deployment pause {s.owner} (then deploy oxs-compute) stops future runs")

    return 0

# Strategy lifetime
def history(name):
    """
    Live P&L of a strategy over every deployment it had, each only over its
    own period: print one line per deployment and the lifetime, and write
    strategy/{name}/records/lifetime-pnl.csv. Every return is the P&L over
    the equity before the session (risk_strategy_returns), compounded.
    Deployments running at the same time on different accounts are added up
    per session (P&L over the sum of their equity before it); sessions
    without a deployment are not filled in.

    Parameters
    ----------
    name : str
        Folder name under strategy/.

    Returns
    -------
    code : int
        0; 1 if no deployment of the strategy has live P&L yet.

    Examples
    --------
    >>> history("no_deployments_here")
    no_deployments_here: no deployment with records/strategy-pnl.csv
    1
    """

    s = load_strategy(name) if (loader.STRATEGY_ROOT / name).is_dir() else None
    rows = []
    for d in load_registry():
        path = Path(d.folder) / "records" / STRATEGY_PNL
        if d.strategy != name or d.status not in (*HOLDING, "closed") or not path.exists():
            continue
        capital = d.capital or float(s.paper["capital"])
        pnl = pd.read_csv(path, parse_dates=["session"]).set_index("session").sort_index()
        pnl["return"] = risk.risk_strategy_returns(pnl["pnl"].astype(float), capital)
        pnl["equity_before"] = capital * (1 + pnl["return"]).cumprod().shift(1, fill_value=1.0)
        if d.start is not None:
            pnl = pnl[pnl.index >= pd.Timestamp(d.start.date())]
        if d.end is not None:
            pnl = pnl[pnl.index <= pd.Timestamp(d.end.date())]
        rows.append(pd.DataFrame({"deployment_id": d.id, "account": d.account, "pnl": pnl["pnl"],
                                  "capital": capital, "equity_before": pnl["equity_before"],
                                  "return": pnl["return"]}, index=pnl.index))
    if not rows:
        print(f"{name}: no deployment with records/{STRATEGY_PNL}")
        return 1

    table = pd.concat(rows).sort_index()
    for d_id, part in table.groupby("deployment_id", sort=False):
        print(f"{name} · {d_id} on {part['account'].iloc[0]}: {part.index.min().date()} to {part.index.max().date()}, "
              f"{len(part)} sessions, {(1 + part['return']).prod() - 1:.2%}")
    daily = table.groupby(level=0)[["pnl", "equity_before"]].sum()
    lifetime = daily["pnl"] / daily["equity_before"]
    sharpe = lifetime.mean() / lifetime.std() * BARS_PER_YEAR ** 0.5 if len(lifetime) >= 2 and lifetime.std() > 0 else None
    print(f"{name} lifetime: {len(lifetime)} sessions in {table['deployment_id'].nunique()} deployments, "
          f"{(1 + lifetime).prod() - 1:.2%}, Sharpe " + (f"{sharpe:.2f}" if sharpe is not None else "N/A"))
    storage.save(loader.STRATEGY_ROOT / name / "records" / LIFETIME_PNL,
                 table.to_csv(index_label="session", date_format="%Y-%m-%d"), "oxs.live.operations")

    return 0
