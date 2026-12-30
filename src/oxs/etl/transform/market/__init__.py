'''
oxs.etl.transform.market - Market-data cleaning through the MarketTransform
interface.

Files:
    transform_market.py       MarketTransform, build_gold   MD4-MD6: bronze to gold rows, merged into gold under the write lock
    ibkr/transform_ibkr.py    IBKRTransform                 IBKR bars and contract details to the standard fields
'''
