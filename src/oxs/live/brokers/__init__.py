'''
oxs.live.brokers - Broker adapters. config.yaml paper.broker picks one;
everything else in the repo only sees the records and methods in base.py.

Files:
    base.py    records (OrderIntent, AccountState, MarginImpact, AssetInfo,
               MarketClock, OrderRecord) and the Broker interface
    ibkr.py    IBKRBroker: Interactive Brokers paper futures, via TWS / IB Gateway and ib_async
'''

from oxs.live.brokers.base import (ORDER_TYPES, AccountState, AssetInfo, Broker, MarginImpact, MarketClock,
                                   OrderIntent, OrderRecord, is_strategy_order)

# config.yaml paper.broker values
BROKERS = ("ibkr",)

# Broker of one strategy
def make_broker(strategy, command="rebalance"):
    """
    Connect the broker named by config.yaml paper.broker (default "ibkr").

    Parameters
    ----------
    strategy : Strategy
        The loaded strategy.
    command : str
        Command that connects (rebalance, performance, status, halt, flatten); with ibkr it
        picks the client id (ibkr.CLIENT_ID_OFFSETS).

    Returns
    -------
    broker : Broker
        IBKRBroker.

    Raises
    ------
    ValueError
        If paper.broker is not one of BROKERS.

    Examples
    --------
    >>> from types import SimpleNamespace as Strategy
    >>> make_broker(Strategy(paper={"broker": "schwab", "account": "X"}))
    Traceback (most recent call last):
    ...
    ValueError: config.yaml paper.broker must be one of ('ibkr',), got 'schwab'
    """

    paper = strategy.paper
    name = paper.get("broker", "ibkr")
    mode = paper.get("mode", "paper")

    if name == "ibkr":
        from oxs.live.brokers.ibkr import IBKRBroker
        return IBKRBroker(paper["account"], mode, state_dir=strategy.folder / "records",
                          calendar=getattr(strategy, "calendar", "XNYS"), command=command)
    raise ValueError(f"config.yaml paper.broker must be one of {BROKERS}, got {name!r}")


__all__ = ["BROKERS", "ORDER_TYPES", "make_broker", "Broker", "OrderIntent", "AccountState", "MarginImpact",
           "AssetInfo", "MarketClock", "OrderRecord", "is_strategy_order"]
