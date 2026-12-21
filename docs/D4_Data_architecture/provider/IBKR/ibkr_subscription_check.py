"""
ibkr_subscription_check.py - Check whether this account has real-time futures
quote subscriptions, and how far back continuous-future daily bars go.

Run with IB Gateway or TWS logged into the paper account:
    uv run --extra live python ibkr_subscription_check.py --port 7497
Writes ibkr_subscription_check.csv next to this file.
"""

# %%
# Imports
import argparse
import csv
from pathlib import Path

from ib_async import IB, ContFuture, Future

# %%
# Constants

# One product per exchange group: (IBKR symbol, exchange, currency)
PRODUCTS = [("ES", "CME", "USD"), ("ZN", "CBOT", "USD"), ("CL", "NYMEX", "USD"), ("GC", "COMEX", "USD"),
            ("VIX", "CFE", "USD"), ("KC", "NYBOT", "USD"), ("DAX", "EUREX", "EUR"), ("HSI", "HKFE", "HKD")]

# Error codes that are only connection notices; 2186 (real-time data needs a
# subscription, delayed data sent instead) is kept, it answers the question
NOTICE_CODES = set(range(2100, 2200)) - {2186}

# Report next to this file
OUT_FILE = Path(__file__).with_suffix(".csv")

# %%
# Check

# Real-time quote and continuous-future depth of one product
def check_product(ib, errors, symbol, exchange, currency):
    """
    Ask for a real-time quote of the front contract, then for 20 years of
    continuous-future daily bars.

    Parameters
    ----------
    ib : IB
        Connected client.
    errors : list of tuple
        Filled by the errorEvent handler with (code, message).
    symbol : str
        IBKR futures symbol.
    exchange : str
        IBKR exchange.
    currency : str
        Contract currency.

    Returns
    -------
    row : dict
        symbol, exchange, realtime_quote ("ok" only for a real-time quote
        with a price; otherwise "no: <error>"),
        contfut_bars, contfut_first (YYYYMMDD).
    """

    row = {"symbol": symbol, "exchange": exchange}

    # Real-time quote of the front contract
    details = sorted(ib.reqContractDetails(Future(symbol=symbol, exchange=exchange, currency=currency)),
                     key=lambda d: d.contract.lastTradeDateOrContractMonth)
    front = details[0].contract
    errors.clear()
    ib.reqMarketDataType(1)
    ticker = ib.reqMktData(front, "", snapshot=False)
    ib.sleep(6)
    ib.cancelMktData(front)
    quoted = ticker.marketDataType == 1 and max(ticker.bid, ticker.last) > 0
    if quoted:
        row["realtime_quote"] = "ok"
    elif errors:
        row["realtime_quote"] = f"no: {errors[0][0]} {errors[0][1]}"
    else:
        row["realtime_quote"] = "no: no quote (market closed?)"

    # Continuous future, as far back as IBKR has it
    cont = ib.qualifyContracts(ContFuture(symbol=symbol, exchange=exchange, currency=currency))
    bars = ib.reqHistoricalData(cont[0], "", "20 Y", "1 day", "TRADES", False, 1, timeout=120) if cont else []
    row["contfut_bars"] = len(bars)
    row["contfut_first"] = f"{bars[0].date:%Y%m%d}" if bars else ""

    return row

# %%
# Main

# Check every product and write the report
def main():
    """
    Connect read-only, check every product in PRODUCTS, print and write OUT_FILE.
    """

    parser = argparse.ArgumentParser(description="IBKR futures quote subscriptions and continuous-future depth")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=7497, help="7497 = TWS paper, 4002 = IB Gateway paper")
    parser.add_argument("--client-id", type=int, default=98)
    args = parser.parse_args()

    # Read-only connection; request errors go to `errors`
    ib = IB()
    errors = []

    def on_error(req_id, code, message, contract=None):
        if code not in NOTICE_CODES:
            errors.append((code, message[:80]))

    ib.errorEvent += on_error
    ib.connect(args.host, args.port, clientId=args.client_id, readonly=True, timeout=15)

    # One row per product
    rows = []
    try:
        for symbol, exchange, currency in PRODUCTS:
            row = check_product(ib, errors, symbol, exchange, currency)
            rows.append(row)
            print(row)
    finally:
        ib.disconnect()

    # Report
    with OUT_FILE.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["symbol", "exchange", "realtime_quote", "contfut_bars", "contfut_first"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {OUT_FILE}")

if __name__ == "__main__":
    main()
