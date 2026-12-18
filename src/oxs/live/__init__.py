'''
oxs.live - Paper trading runner: trades a strategy folder under strategy/ on
the paper account of config.yaml paper.broker (IBKR).

Usage (from the repo root):
    python -m oxs.live rebalance strategy_example            # dry run: record + dry-run PDF in records/
    python -m oxs.live rebalance strategy_example --submit   # send paper.order_type orders (EventBridge runs this)
    python -m oxs.live schedule strategy_example             # EventBridge cron of each rebalance time
    python -m oxs.live status strategy_example
    python -m oxs.live performance strategy_example          # live report: live vs backtest PDF in records/
    python -m oxs.live halt strategy_example                 # cancel open orders
    python -m oxs.live flatten strategy_example --yes        # cancel orders + close all positions

Reading order:
    __main__.py  command line
    runner.py    one run, step by step: rebalance, status, performance, halt
    loader.py    read and check the strategy folder
    brokers/     broker adapters: base.py (records + interface), ibkr.py

Shared with other packages:
    oxs.backtesting  backtest gate and backtest report PDF (first step of rebalance)
    oxs.risk       pre_trade (data, weights, account, orders, margin); post_trade (fills, live report PDF)
    oxs.execution  rebalance sessions and times, dated contracts and rolls, target weights -> whole-contract orders
'''
