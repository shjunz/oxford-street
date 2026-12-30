'''
oxs.live - Paper trading runner: trades a strategy folder under strategy/ on
the paper account of config.yaml paper.broker (IBKR).

Usage (from the repo root):
    python -m oxs.live rebalance strategy_example            # dry run: record in records/
    python -m oxs.live rebalance strategy_example --submit   # send paper.order_type orders (EventBridge runs this)
    python -m oxs.live schedule strategy_example             # EventBridge cron of each rebalance time
    python -m oxs.live status strategy_example
    python -m oxs.live performance strategy_example          # live report PDF in records/
    python -m oxs.live halt strategy_example                 # cancel open orders
    python -m oxs.live flatten strategy_example --yes        # cancel orders + close all positions

Reading order:
    __main__.py  command line
    backtest_returns.py  read the returns saved by the last backtest
    shared.py    helpers both workflows use: dates, deployment, run ids, instruments
    workflow/    one file per task: workflow_rb.py (rebalance, schedule), workflow_pf.py (performance)
    operations.py  manual commands: status, halt, history
    brokers/     broker adapters: base.py (records + interface), ibkr.py

Shared with other packages:
    oxs.risk       pre_trade (data, weights, account, orders, margin); post_trade (fills, live report PDF)
    oxs.execution  rebalance sessions and times, dated contracts and rolls, target weights -> whole-contract orders
'''
