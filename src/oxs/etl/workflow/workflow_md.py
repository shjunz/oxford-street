'''
workflow_md.py - Workflow_MD: the IBKR data update (data_update_ibkr), steps
MD1–MD7 for futures. The steps themselves are in oxs.etl.extraction and
oxs.etl.transform, each through IBKR's implementation:

    MD1–MD3 download   extraction.market.extract_market.download with
                       IBKRMarket: contract details, dated contracts' daily
                       bars, continuous futures' daily bars and, for
                       strategies with data.bar_minutes, continuous futures'
                       intraday bars into providers/ibkr/bronze/
    MD4–MD6 gold       transform.market.transform_market.build_gold with
                       IBKRTransform: instruments, standardized bars, merged
                       into gold/ under the write lock (oxs.etl.gold)
    MD7 features       shared features of every strategy's config.yaml into
                       feature/ (oxs.etl.feature), only in data_update_ibkr

The nightly data update downloads every dataset for the products in all
strategies' universes; a rebalance (step RB3) calls update from the
strategy's data.py for only contract details and continuous futures of its
own universe, intraday bars at its own data.bar_minutes.

Run (IB Gateway or TWS logged into the paper account of IBKR_{ACCOUNT}_*):
    python -m oxs.etl.workflow.workflow_md --account STRATEGY_EXAMPLE
    python -m oxs.etl.workflow.workflow_md --account STRATEGY_EXAMPLE --products ES:CME,GC:COMEX --start 2020-01-01

Without IBKR, e.g. after a new gold table or column:
    python -m oxs.etl.workflow.workflow_md --no-download
'''

# %%
# Imports
import argparse
import sys
from datetime import date

from oxs.etl.extraction.market import extract_market
from oxs.etl.extraction.market.extract_market import ALL_DATASETS, DEFAULT_START
from oxs.etl.extraction.market.ibkr.extract_ibkr import PROVIDER, IBKRMarket
from oxs.etl.feature import update_features
from oxs.etl.transform.market import transform_market
from oxs.etl.transform.market.ibkr.transform_ibkr import IBKRTransform
from oxs.runtime.task import run_task
from oxs.runtime.timing import timed

# %%
# Data Update

# Download and load the products' data
def update(ib, products, start=DEFAULT_START, datasets=ALL_DATASETS, rebuild=False, catch_up=False,
           intraday=None):
    """
    Steps MD1–MD6 for some products.

    Parameters
    ----------
    ib : ib_async.IB
        Connected client.
    products : list of tuple
        (symbol, exchange) per product.
    start : datetime.date
        Earliest date wanted; one before the first download backfills history.
    datasets : tuple of str
        Datasets to download.
    rebuild : bool
        True to load every bronze bar file into gold, not only this download's
        (a full reconcile).
    catch_up : bool
        True to also load the bronze bar files the gold has not loaded yet.
    intraday : dict or None
        (symbol, exchange) -> bar minutes of intraday bars to download, as
        extract_market.download takes it.

    Returns
    -------
    counts : dict
        Rows added or changed per gold table.
    """

    with timed("MD1–MD3 download"):
        paths = extract_market.download(IBKRMarket(ib), products, start, datasets, intraday=intraday)
    with timed("MD4–MD6 gold"):
        counts = transform_market.build_gold(IBKRTransform(), None if rebuild else paths, catch_up)
    print(f"MD4–MD6 gold rows added or changed: {counts}")

    return counts

# Nightly data update entry point
def data_update_ibkr(account, products=None, start=DEFAULT_START, rebuild=False):
    """
    The nightly IBKR data update: every dataset for every product in the
    strategies' universes, and intraday bars at every strategy's
    data.bar_minutes, loaded into gold incrementally (this download and
    any bronze file the gold has not loaded yet, so every file on the first
    update), then the shared features (step MD7). An error in the features
    leaves the gold written.

    Parameters
    ----------
    account : str
        Account name whose IBKR_{ACCOUNT}_* settings reach IB Gateway.
    products : list of tuple
        (symbol, exchange) per product. extract_market.strategy_products() if None.
    start : datetime.date
        Earliest date wanted; one before the first download backfills history.
    rebuild : bool
        True to load every bronze file into gold and recompute every feature
        year (a full reconcile).

    Returns
    -------
    counts : dict
        Rows added or changed per gold table.

    Raises
    ------
    ValueError
        If no product is given and no strategy universe has one.
        If a strategy's features block is not allowed (oxs.etl.feature).
    """

    from oxs.live.brokers.ibkr import connect, settings

    products = products if products is not None else extract_market.strategy_products()
    if not products:
        raise ValueError("no CONTFUT:{symbol}:{exchange} product in any strategy universe; pass --products")
    with timed("TK4 connect IBKR"):
        ib = connect(settings(account, "data_update"))

    counts = update(ib, products, start, ALL_DATASETS, rebuild, catch_up=True, intraday=extract_market.strategy_intraday())
    with timed("MD7 features"):
        years = update_features(extract_market.STRATEGY_ROOT, rebuild)
    print(f"MD7 feature years written: {years}" if years else "MD7 no strategy has features")

    return counts

# Gold and features from the bronze already downloaded
def replay_bronze():
    """
    Steps MD4–MD7 from every bronze file, without MD1–MD3 and without a
    connection to IBKR: fills a new gold table or column from what is
    already downloaded.

    Parameters
    ----------
    None

    Returns
    -------
    counts : dict
        Rows added or changed per gold table.
    """

    with timed("MD4–MD6 gold"):
        counts = transform_market.build_gold(IBKRTransform())
    print(f"MD4–MD6 gold rows added or changed: {counts}")
    with timed("MD7 features"):
        years = update_features(extract_market.STRATEGY_ROOT, True)
    print(f"MD7 feature years written: {years}" if years else "MD7 no strategy has features")

    return counts

# Command line
def main(argv=None):
    """
    Run data_update_ibkr, or replay_bronze with --no-download, from the command line.

    Parameters
    ----------
    argv : list of str
        Arguments. sys.argv[1:] if None.

    Returns
    -------
    code : int
        Process exit code: 0 on success.
    """

    parser = argparse.ArgumentParser(description="IBKR futures data update (steps MD1–MD7)")
    parser.add_argument("--account", help="account name of the IBKR_{ACCOUNT}_* settings; needed to download")
    parser.add_argument("--products", help="SYMBOL:EXCHANGE,... (default: every strategy universe)")
    parser.add_argument("--start", type=date.fromisoformat, default=DEFAULT_START,
                        help="earliest date wanted (YYYY-MM-DD); a date before the first download backfills history")
    parser.add_argument("--rebuild", action="store_true",
                        help="load every bronze file into gold (full reconcile), not only the new ones")
    parser.add_argument("--no-download", action="store_true",
                        help="skip MD1–MD3 and IBKR: load every bronze file into gold and recompute the features")
    argv = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(argv)
    if args.no_download and (args.products or args.start != DEFAULT_START):
        parser.error("--no-download loads every bronze file; leave out --products and --start")
    if not args.no_download and not args.account:
        parser.error("--account is needed to download from IBKR")

    products = None
    if args.products:
        products = [tuple(p.split(":", 1)) for p in args.products.split(",")]

    # Command the task runs: a replay of bronze, or an update from IBKR
    def run():
        if args.no_download:
            replay_bronze()
            return
        data_update_ibkr(args.account, products, args.start, rebuild=args.rebuild)

    return run_task(run, " ".join(["python -m oxs.etl.workflow.workflow_md", *argv]), provider=PROVIDER)

if __name__ == "__main__":
    sys.exit(main())
