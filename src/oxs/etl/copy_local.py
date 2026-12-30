'''
copy_local.py - Copy public gold or bronze files from S3 to data/ of this
computer, to research or debug with the data the cloud runs use. Reads S3
only; a local file of the same name is overwritten.

Run (OXS_S3_BUCKET set, with an AWS login):
    python -m oxs.etl.copy_local gold daily_bar --years 2025,2026
    python -m oxs.etl.copy_local gold instrument
    python -m oxs.etl.copy_local bronze ibkr CONTFUT --since 2026-12-01
'''

# %%
# Imports
import argparse
import sys
from datetime import date

from oxs.etl.gold import TABLES
from oxs.etl.paths import GOLD_DIR, PROVIDERS_DIR
from oxs.runtime import storage

# %%
# Files

# Files of one gold table
def gold_files(table, years=None):
    """
    Parquet files of one gold table and their CleanRecords.

    Parameters
    ----------
    table : str
        Gold table name.
    years : iterable of int
        Years to copy. All if None.

    Returns
    -------
    files : list of Path
        Local paths of the files in the backend.

    Raises
    ------
    ValueError
        If years are given for a table that is not partitioned.
    """

    partition = TABLES[table]["partition"]
    if partition is None:
        if years:
            raise ValueError(f"gold {table} is one file, without years")
        return storage.list_files(GOLD_DIR / table, "*")

    # year={YYYY} or date={YYYY-MM-DD}: the year is the first four digits
    files = storage.list_files(GOLD_DIR / table, "*=*/*")
    wanted = {str(y) for y in years or ()}

    return [f for f in files if not wanted or f.parent.name.partition("=")[2][:4] in wanted]

# Files of one bronze dataset
def bronze_files(provider, dataset, since=None):
    """
    Files of one bronze dataset and their DownloadRecords.

    Parameters
    ----------
    provider : str
        Data provider, e.g. 'ibkr'.
    dataset : str
        Dataset name, e.g. 'CONTFUT'.
    since : datetime.date
        First download date to copy. All if None.

    Returns
    -------
    files : list of Path
        Local paths of the files in the backend.
    """

    files = storage.list_files(PROVIDERS_DIR / provider / "bronze" / dataset, "*")
    first = "" if since is None else f"{since:%Y%m%d}"

    return [f for f in files if f.name[:8] >= first]

# %%
# Command Line

# Command line
def main(argv=None):
    """
    Copy the files asked for and print how many.

    Parameters
    ----------
    argv : list of str
        Arguments. sys.argv[1:] if None.

    Returns
    -------
    code : int
        Process exit code: 0 on success, 1 if OXS_S3_BUCKET is not set or
        nothing matches.
    """

    parser = argparse.ArgumentParser(description="Copy public gold or bronze from S3 to data/")
    layers = parser.add_subparsers(dest="layer", required=True)
    gold = layers.add_parser("gold", help="one gold table")
    gold.add_argument("table", choices=sorted(TABLES))
    gold.add_argument("--years", type=lambda t: [int(y) for y in t.split(",")], help="YYYY,... (default: every year)")
    bronze = layers.add_parser("bronze", help="one bronze dataset")
    bronze.add_argument("provider", help="data provider, e.g. ibkr")
    bronze.add_argument("dataset", help="dataset, e.g. CONTFUT")
    bronze.add_argument("--since", type=date.fromisoformat, help="first download date (YYYY-MM-DD)")
    args = parser.parse_args(argv)

    if storage.s3_store() is None:
        print("OXS_S3_BUCKET is not set: there is no bucket to copy from")
        return 1
    if args.layer == "gold":
        if args.years and TABLES[args.table]["partition"] is None:
            parser.error(f"gold {args.table} is one file; leave out --years")
        files = gold_files(args.table, args.years)
    else:
        files = bronze_files(args.provider, args.dataset, args.since)
    if not files:
        print("no file in the bucket matches")
        return 1
    storage.fetch(files)
    print(f"{len(files)} files copied to {files[0].parents[1]}")

    return 0

if __name__ == "__main__":
    sys.exit(main())
