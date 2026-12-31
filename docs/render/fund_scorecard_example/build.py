"""
build.py - Write the sample scorecard and statements in docs/6_fund_record/fund/fund_example/: the statements
in Investor_report/Client_{investor}/, the scorecard in raise_report/, and the investors and returns tables of the fund summary (README.md).

The samples are the reports of docs/6_fund_record/fund/fund_example: two virtual clients, 客户A and 客户B, whose money follows the backtest of
strategy_example (folder S01_futures_momentum). The returns are the committed sample backtest-returns.csv, so the reports match
the sample backtest report, and the positions the committed sample sim-positions.csv; the benchmark and the ranking of the
products are read from the local gold (data/gold).

Everything runs in a temporary folder, so the fund folder, strategy/ and S3 are never written. Run from the repository root by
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

# STRATEGY is the id in the code, FOLDER the strategy's folder in the fund
FUND, STRATEGY, FOLDER = "fund_example", "strategy_example", "S01_futures_momentum"
RECORDS = Path("docs/6_fund_record")
FUND_DIR = RECORDS / "fund" / FUND
SUMMARY = FUND_DIR / "README.md"
RETURNS = FUND_DIR / FOLDER / "backtest_report" / "backtest-returns.csv"
POSITIONS = FUND_DIR / FOLDER / "daily_sim_report" / "sim-positions.csv"
INPUTS = ["fund.yaml", "investors.csv", "flows.csv"]

# Rows of the returns table: name, key of figures.performance_figures, format
FIGURES = [("成立以来累计收益", "cumulative", "{:.1%}"), ("年化收益", "annual", "{:.1%}"), ("今年以来", "ytd", "{:.1%}"),
           ("最近一年", "one_year", "{:.1%}"), ("年化波动率", "volatility", "{:.1%}"), ("夏普比率", "sharpe", "{:.2f}"),
           ("最大回撤", "max_drawdown", "{:.1%}")]


# %%
# Fund Summary

# Text with the lines between <!-- name:start --> and <!-- name:end --> replaced
def _between(text, name, lines):
    start, end = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError(f"{SUMMARY}: needs one {start} and one {end}")
    head, rest = text.split(start)
    return head + "\n".join([start, *lines, end]) + rest.split(end)[1]


def summary_tables(text, books):
    """
    The fund summary with its investors and returns tables written from the books.

    Parameters
    ----------
    text : str
        README.md of the fund folder.
    books : oxs.fund.workflow_fs.Books
        The fund.

    Returns
    -------
    text : str
        The same text with the lines between the two pairs of markers replaced.

    Raises
    ------
    ValueError
        If a marker is missing.
    """
    from oxs.fund.figures import money_weighted_return, performance_figures

    first, last = books.daily.index[0].date(), books.daily.index[-1].date()
    lots = books.lots
    now = lots[lots["session"] == last].groupby("investor")["net_value"].sum()
    rows = [f"| 投资人 | 入金 | 已赎回 | {last} 净值 | 占基金 | 盈亏 | 年化收益 |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for investor, person in books.investors.iterrows():
        own = lots[lots["investor"] == investor]
        paid, out, value = own["contribution"].sum(), own["redemption"].sum(), now.get(investor, 0.0)
        flows = [(r.session, r.contribution - r.redemption) for r in own.itertuples() if r.contribution or r.redemption]
        rate = money_weighted_return(flows, value, last)
        rows.append(f"| {person['name']} | {paid:,.0f} | {out:,.0f} | {value:,.0f} | {value / now.sum():.1%} | "
                    f"{value + out - paid:,.0f} | {'—' if rate is None else f'{rate:.1%}'} |")
    text = _between(text, "investors", rows)

    fund = performance_figures(books.daily["net_index"])
    market = {} if books.benchmark is None else performance_figures(books.benchmark)
    show = lambda figures, key, form: "—" if figures.get(key) is None else form.format(figures[key])
    rows = [f"| {first} 至 {last} | 基金 | 标普 500 期货 |", "| --- | --- | --- |"]
    rows += [f"| {name} | {show(fund, key, form)} | {show(market, key, form)} |" for name, key, form in FIGURES]
    return _between(text, "returns", rows)


# %%
# Main

def build(root, out):
    """
    Write one scorecard and one statement per investor, and the tables of the fund summary if out is the fund folder.

    Parameters
    ----------
    root : Path
        Repository root.
    out : Path
        Folder for Investor_report/ and raise_report/. Files with the same name are replaced.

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
            shutil.copy(root / FUND_DIR / name, work / "fund_record" / FUND / name)
        records = work / "strategy" / STRATEGY / "records"
        shutil.copytree(root / "strategy" / STRATEGY, records.parent, ignore=shutil.ignore_patterns("records", "__pycache__"))
        records.mkdir()
        for path in (RETURNS, POSITIONS):
            shutil.copy(root / path, records / path.name)
        fund_files.FUND_ROOT, loader.STRATEGY_ROOT, storage.BUCKET = work / "fund_record", work / "strategy", None

        workflow_fs.run_scorecard(FUND)
        for investor in fund_files.read_investors(FUND).index:
            workflow_fs.run_statement(FUND, investor)
        if out.resolve() == (root / FUND_DIR).resolve():
            summary = root / SUMMARY
            summary.write_text(summary_tables(summary.read_text(encoding="utf-8"), workflow_fs.make_books(FUND)), encoding="utf-8")
        # Report -> place in the fund folder: one folder per investor, the scorecard for people asked to invest
        reports, written = work / "fund_record" / FUND / "records", []
        for path in sorted(reports.glob("*.pdf")):
            day, investor = path.stem[:10], path.stem.partition("-statement-")[2]
            target = f"Investor_report/Client_{investor}/{day}-statement.pdf" if investor else f"raise_report/{day}-raise-report.pdf"
            (out / target).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(path, out / target)
            written.append(target)
        return written


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Write the sample fund reports")
    parser.add_argument("root", type=Path, help="repository root")
    parser.add_argument("--out", type=Path, help=f"output folder; default {FUND_DIR}")
    args = parser.parse_args()
    where = args.out or args.root / FUND_DIR
    print(f"{where}: {', '.join(build(args.root.resolve(), where))}")
