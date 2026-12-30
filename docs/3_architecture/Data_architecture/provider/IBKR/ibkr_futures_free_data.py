"""
ibkr_futures_free_data.py - Check which IBKR futures data this account can read
without paying: contract details, daily historical bars (TRADES, ADJUSTED_LAST),
expired contracts and continuous futures, per product.

Run with IB Gateway or TWS logged into the paper account:
    uv run --extra live python ibkr_futures_free_data.py --port 4002
Writes ibkr_futures_free_data.csv next to this file and prints a summary.
"""

# %%
# Imports
import argparse
import csv
import time
from datetime import datetime
from pathlib import Path

from ib_async import IB, ContFuture, Future

# %%
# Constants

# Futures products to check: (IBKR symbol, exchange, currency, description)
PRODUCTS = [
    # CME equity index
    ("ES", "CME", "USD", "E-mini S&P 500"),
    ("NQ", "CME", "USD", "E-mini Nasdaq-100"),
    ("RTY", "CME", "USD", "E-mini Russell 2000"),
    ("MES", "CME", "USD", "Micro E-mini S&P 500"),
    ("MNQ", "CME", "USD", "Micro E-mini Nasdaq-100"),
    ("M2K", "CME", "USD", "Micro E-mini Russell 2000"),
    ("EMD", "CME", "USD", "E-mini S&P MidCap 400"),
    # CME FX
    ("EUR", "CME", "USD", "Euro FX (6E)"),
    ("JPY", "CME", "USD", "Japanese Yen (6J)"),
    ("GBP", "CME", "USD", "British Pound (6B)"),
    ("AUD", "CME", "USD", "Australian Dollar (6A)"),
    ("CAD", "CME", "USD", "Canadian Dollar (6C)"),
    ("CHF", "CME", "USD", "Swiss Franc (6S)"),
    # CME rates, livestock, crypto
    ("SR3", "CME", "USD", "3-Month SOFR"),
    ("LE", "CME", "USD", "Live Cattle"),
    ("HE", "CME", "USD", "Lean Hogs"),
    ("GF", "CME", "USD", "Feeder Cattle"),
    ("BRR", "CME", "USD", "Bitcoin"),
    ("MBT", "CME", "USD", "Micro Bitcoin"),
    # CBOT
    ("YM", "CBOT", "USD", "E-mini Dow"),
    ("MYM", "CBOT", "USD", "Micro E-mini Dow"),
    ("ZT", "CBOT", "USD", "2-Year T-Note"),
    ("ZF", "CBOT", "USD", "5-Year T-Note"),
    ("ZN", "CBOT", "USD", "10-Year T-Note"),
    ("ZB", "CBOT", "USD", "30-Year T-Bond"),
    ("UB", "CBOT", "USD", "Ultra T-Bond"),
    ("ZC", "CBOT", "USD", "Corn"),
    ("ZS", "CBOT", "USD", "Soybeans"),
    ("ZW", "CBOT", "USD", "Chicago Wheat"),
    ("KE", "CBOT", "USD", "KC HRW Wheat"),
    ("ZM", "CBOT", "USD", "Soybean Meal"),
    ("ZL", "CBOT", "USD", "Soybean Oil"),
    # NYMEX
    ("CL", "NYMEX", "USD", "WTI Crude Oil"),
    ("MCL", "NYMEX", "USD", "Micro WTI Crude Oil"),
    ("NG", "NYMEX", "USD", "Natural Gas"),
    ("HO", "NYMEX", "USD", "Heating Oil"),
    ("RB", "NYMEX", "USD", "RBOB Gasoline"),
    ("PL", "NYMEX", "USD", "Platinum"),
    ("PA", "NYMEX", "USD", "Palladium"),
    # COMEX
    ("GC", "COMEX", "USD", "Gold"),
    ("MGC", "COMEX", "USD", "Micro Gold"),
    ("SI", "COMEX", "USD", "Silver"),
    ("SIL", "COMEX", "USD", "Micro Silver"),
    ("HG", "COMEX", "USD", "Copper"),
    # CFE
    ("VIX", "CFE", "USD", "VIX"),
    # ICE US
    ("SB", "NYBOT", "USD", "Sugar No. 11"),
    ("KC", "NYBOT", "USD", "Coffee"),
    ("CC", "NYBOT", "USD", "Cocoa"),
    ("CT", "NYBOT", "USD", "Cotton"),
    ("DX", "NYBOT", "USD", "US Dollar Index"),
    # ICE Europe
    ("COIL", "IPE", "USD", "Brent Crude"),
    # EUREX
    ("DAX", "EUREX", "EUR", "DAX"),
    ("ESTX50", "EUREX", "EUR", "Euro Stoxx 50"),
    ("GBL", "EUREX", "EUR", "Euro-Bund"),
    ("GBM", "EUREX", "EUR", "Euro-Bobl"),
    # Asia
    ("N225", "OSE.JPN", "JPY", "Nikkei 225"),
    ("HSI", "HKFE", "HKD", "Hang Seng"),
]

# Error codes that are only connection notices, not errors of a request
NOTICE_CODES = range(2100, 2200)

# Seconds between products, to stay inside IBKR's historical-data pacing
PAUSE = 1.0

# Report next to this file
OUT_FILE = Path(__file__).with_suffix(".csv")

# Report columns
COLUMNS = ["name", "symbol", "exchange", "currency", "live_contracts", "front", "front_TRADES",
           "front_ADJUSTED_LAST", "front_earliest", "expired_contracts", "expired_TRADES", "CONTFUT_TRADES"]

# %%
# Requests

# One request and the errors IBKR sends during it
def _attempt(ib, errors, request):
    """
    Run one request and collect the errors IBKR sends during it.

    Parameters
    ----------
    ib : IB
        Connected client.
    errors : list of tuple
        Filled by the errorEvent handler with (code, message).
    request : callable
        The request, without arguments.

    Returns
    -------
    result : object
        What the request returned; None if it raised.
    error : str
        "code message" of the first error, "" if none.
    """

    errors.clear()
    try:
        result = request()
    except Exception as exc:
        return None, f"exception {exc}"
    ib.sleep(0.2)
    error = f"{errors[0][0]} {errors[0][1]}" if errors else ""

    return result, error

# Daily bars of one contract
def _bars(ib, errors, contract, what, end="", duration="1 M"):
    """
    Daily bars of one contract, as a short text for the report.

    Parameters
    ----------
    ib : IB
        Connected client.
    errors : list of tuple
        Filled by the errorEvent handler.
    contract : Contract
        Qualified contract.
    what : str
        whatToShow: TRADES or ADJUSTED_LAST.
    end : str
        endDateTime as "YYYYMMDD HH:MM:SS"; "" for now.
    duration : str
        durationStr.

    Returns
    -------
    text : str
        "ok N bars first..last", or "no: <error>".
    """

    bars, error = _attempt(ib, errors, lambda: ib.reqHistoricalData(
        contract, endDateTime=end, durationStr=duration, barSizeSetting="1 day",
        whatToShow=what, useRTH=False, formatDate=1, timeout=60))
    if bars:
        return f"ok {len(bars)} bars {bars[0].date:%Y%m%d}..{bars[-1].date:%Y%m%d}"

    return f"no: {error or 'empty'}"

# Everything about one product
def check_product(ib, errors, symbol, exchange, currency):
    """
    Contract details, daily bars, earliest bar, expired contracts and the
    continuous future of one futures product.

    Parameters
    ----------
    ib : IB
        Connected client.
    errors : list of tuple
        Filled by the errorEvent handler.
    symbol : str
        IBKR futures symbol.
    exchange : str
        IBKR exchange.
    currency : str
        Contract currency.

    Returns
    -------
    row : dict
        One report row, keys in COLUMNS.
    """

    row = {"symbol": symbol, "exchange": exchange, "currency": currency}

    # Live contracts, front month first
    details, error = _attempt(ib, errors, lambda: ib.reqContractDetails(
        Future(symbol=symbol, exchange=exchange, currency=currency)))
    details = sorted(details or [], key=lambda d: d.contract.lastTradeDateOrContractMonth)
    row["live_contracts"] = len(details) if details else f"no: {error or 'none found'}"
    if not details:
        return row
    front = details[0].contract
    row["front"] = (f"{front.localSymbol} conId={front.conId} mult={front.multiplier} "
                    f"last={front.lastTradeDateOrContractMonth}")

    # Daily bars of the front contract
    row["front_TRADES"] = _bars(ib, errors, front, "TRADES")
    row["front_ADJUSTED_LAST"] = _bars(ib, errors, front, "ADJUSTED_LAST")

    # Earliest TRADES bar of the front contract
    head, error = _attempt(ib, errors, lambda: ib.reqHeadTimeStamp(front, "TRADES", useRTH=False, formatDate=1))
    row["front_earliest"] = f"{head:%Y%m%d}" if head else f"no: {error or 'empty'}"

    # Expired contracts, and the bars of the latest one up to its last trading day
    found, error = _attempt(ib, errors, lambda: ib.reqContractDetails(
        Future(symbol=symbol, exchange=exchange, currency=currency, includeExpired=True)))
    today = datetime.now().strftime("%Y%m%d")
    expired = sorted([d.contract for d in (found or []) if d.contract.lastTradeDateOrContractMonth[:8] < today],
                     key=lambda c: c.lastTradeDateOrContractMonth)
    row["expired_contracts"] = len(expired) if expired else f"no: {error or 'none found'}"
    if expired:
        last = expired[-1]
        end = f"{last.lastTradeDateOrContractMonth[:8]} 23:59:59"
        row["expired_TRADES"] = f"{last.localSymbol}: " + _bars(ib, errors, last, "TRADES", end=end)

    # Continuous future, one year of daily bars
    cont, error = _attempt(ib, errors, lambda: ib.qualifyContracts(
        ContFuture(symbol=symbol, exchange=exchange, currency=currency)))
    if cont:
        row["CONTFUT_TRADES"] = _bars(ib, errors, cont[0], "TRADES", duration="1 Y")
    else:
        row["CONTFUT_TRADES"] = f"no: {error or 'not qualified'}"

    return row

# %%
# Main

# Check every product and write the report
def main():
    """
    Connect read-only, check every product in PRODUCTS, print one line per
    product and write OUT_FILE.
    """

    parser = argparse.ArgumentParser(description="Which IBKR futures data this account can read")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=4002, help="4002 = IB Gateway paper, 7497 = TWS paper")
    parser.add_argument("--client-id", type=int, default=99)
    args = parser.parse_args()

    # Read-only connection; request errors go to `errors`, connection notices are dropped
    ib = IB()
    errors = []

    def on_error(req_id, code, message, contract=None):
        if code not in NOTICE_CODES:
            errors.append((code, message))

    ib.errorEvent += on_error
    ib.connect(args.host, args.port, clientId=args.client_id, readonly=True, timeout=15)
    print(f"connected: accounts {ib.managedAccounts()}")

    # One row per product
    rows = []
    try:
        for symbol, exchange, currency, name in PRODUCTS:
            row = {"name": name, **check_product(ib, errors, symbol, exchange, currency)}
            rows.append(row)
            print(f"{symbol:7} {exchange:8} contracts: {str(row['live_contracts'])[:30]:30} "
                  f"TRADES: {row.get('front_TRADES', '-')[:45]:45} ADJ: {row.get('front_ADJUSTED_LAST', '-')[:45]}")
            time.sleep(PAUSE)
    finally:
        ib.disconnect()

    # Report
    with OUT_FILE.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {OUT_FILE}")

if __name__ == "__main__":
    main()
