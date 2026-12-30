'''
oxs.broker_interface - What a broker adapter returns and must implement, shared by
oxs.live, oxs.execution, oxs.risk and oxs.strategy_loader, so that none of them imports
oxs.live to read a record type, an order-id rule or the trading calendar. The adapters
themselves (IBKR) stay in oxs.live.brokers.

Files:
    base.py    records (OrderIntent, CheckedOrders, AccountState, MarginImpact, AssetInfo,
               MarketClock, OrderRecord), the Broker interface, order-id rules and the trading calendar
'''

from oxs.broker_interface.base import (ORDER_TYPES, AccountState, AssetInfo, Broker, CheckedOrders, MarginImpact,
                                       MarketClock, OrderIntent, OrderRecord, is_strategy_order)

# config.yaml paper.broker values: brokers with an adapter in oxs.live.brokers (make_broker)
BROKERS = ("ibkr",)

__all__ = ["BROKERS", "ORDER_TYPES", "Broker", "OrderIntent", "CheckedOrders", "AccountState", "MarginImpact",
           "AssetInfo", "MarketClock", "OrderRecord", "is_strategy_order"]
