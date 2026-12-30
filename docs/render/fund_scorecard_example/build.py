"""
build.py - Write the sample scorecard and statements in docs/4_Deployed_Schedule/report_example/1_Fund_scorecard/.

The samples are the reports of fund_record/example: two virtual clients, 资金A and 资金B, whose money follows the backtest of
strategy_example. The returns are the committed sample backtest-returns.csv, so the reports match the backtest report beside
them; the benchmark is read from the local gold (data/gold).

Everything runs in a temporary folder, so fund_record/, strategy/ and S3 are never written. Run from the repository root by
`make fund-scorecard-example`:

    uv run --no-sync python docs/render/fund_scorecard_example/build.py <repo root> [--out <folder>]
"""

# %%
# Imports
import argparse
import shutil
import sys
import tempfile
from pathlib import Path

# %%
# Constants

FUND, STRATEGY = "example", "strategy_example"
EXAMPLES = Path("docs/4_Deployed_Schedule/report_example")
OUT_DIR = EXAMPLES / "1_Fund_scorecard"
RETURNS = EXAMPLES / "3_Task_report" / "backtest" / "backtest-returns.csv"
INPUTS = ["fund.yaml", "investors.csv", "flows.csv"]


# %%
# Main

def build(root, out):
    """
    Write one scorecard and one statement per investor.

    Parameters
    ----------
    root : Path
        Repository root.
    out : Path
        Folder for the PDFs. Files with the same name are replaced.

    Returns
    -------
    written : list of str
        File names.
    """
    sys.path.insert(0, str(root / "src"))
    from oxs.fund import fund_files, workflow_fs
    from oxs.runtime import storage
    from oxs.strategy_loader import loader

    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        (work / "fund_record" / FUND).mkdir(parents=True)
        for name in INPUTS:
            shutil.copy(root / "fund_record" / FUND / name, work / "fund_record" / FUND / name)
        records = work / "strategy" / STRATEGY / "records"
        records.mkdir(parents=True)
        shutil.copy(root / RETURNS, records / RETURNS.name)
        fund_files.FUND_ROOT, loader.STRATEGY_ROOT, storage.BUCKET = work / "fund_record", work / "strategy", None

        workflow_fs.run_scorecard(FUND)
        for investor in fund_files.read_investors(FUND).index:
            workflow_fs.run_statement(FUND, investor)
        out.mkdir(parents=True, exist_ok=True)
        written = sorted((work / "fund_record" / FUND / "records").glob("*.pdf"))
        for path in written:
            shutil.copy(path, out / path.name)
        return [p.name for p in written]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Write the sample fund reports")
    parser.add_argument("root", type=Path, help="repository root")
    parser.add_argument("--out", type=Path, help=f"output folder; default {OUT_DIR}")
    args = parser.parse_args()
    where = args.out or args.root / OUT_DIR
    print(f"{where}: {', '.join(build(args.root.resolve(), where))}")
