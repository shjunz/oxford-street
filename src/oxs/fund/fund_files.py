"""
fund_files.py - The files of one fund in docs/6_fund_record/fund/{fund}/: settings, investors, flows, and what the
reports are made from. In S3 they are at fund_record/{fund}/.
"""

# %%
# Imports
import hashlib
import io
import json
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import yaml

from oxs.fund.accounting import FLOW_TYPES, Fee
from oxs.runtime import storage

# %%
# Constants

FUND_ROOT = Path(__file__).resolve().parents[3] / "docs" / "6_fund_record" / "fund"

# Folder of the funds in S3; it does not follow the folder in the repository, whose number can change
S3_PREFIX = "fund_record"

# Where the P&L comes from; only live is a track record, the reports of the two others say 模拟 on every page
MODES = ("live", "paper", "backtest")

SETTINGS, INVESTORS, FLOWS = "fund.yaml", "investors.csv", "flows.csv"
DAILY, LOTS, ALLOCATION = "records/fund-daily.csv", "records/investor-lots.csv", "records/allocation.csv"
# What fund.yaml says about a strategy: texts, and lists of texts
PROFILE_TEXTS, PROFILE_LISTS = ("id", "name", "summary"), ("why", "how", "loses", "risk")

FLOW_COLUMNS = ["flow_id", "date", "investor", "type", "amount", "voids", "recorded_at", "note"]


# %%
# Settings

# One fund
@dataclass(frozen=True)
class Fund:
    """
    Settings of one fund, from fund.yaml.

    Attributes
    ----------
    id : str
        Folder name under docs/6_fund_record/fund/.
    name : str
        Name on the reports.
    description : str
        What the fund does, in one sentence.
    mode : str
        One of MODES.
    strategies : list of dict
        Mode backtest only: strategy, capital (list of from, amount).
    fees : list of Fee
        Fee schedule.
    manager_pays_fees : bool
        True to charge the manager's own money too.
    benchmark : dict or None
        name, instrument_id in the gold.
    redemption : str
        Redemption terms on the reports.
    profiles : dict of str to dict
        Strategy -> what both reports tell the reader about it: PROFILE_TEXTS, PROFILE_LISTS, signal.
    suits, unsuitable : list of str
        Whom the fund is for and not for, on the scorecard.
    products : dict of str to str
        Symbol -> name on the reports.
    """

    id: str
    name: str
    description: str
    mode: str
    strategies: list
    fees: list
    manager_pays_fees: bool
    benchmark: dict | None
    redemption: str
    profiles: dict
    suits: list
    unsuitable: list
    products: dict


# S3 key of a file under FUND_ROOT
def _key(path):
    """
    S3 key of a file under FUND_ROOT.

    Parameters
    ----------
    path : Path
        Local path under FUND_ROOT.

    Returns
    -------
    key : str
        Key under S3_PREFIX.
    """
    return f"{S3_PREFIX}/{path.relative_to(FUND_ROOT).as_posix()}"


# Content from S3 if it is used, or from the local file, e.g. the example fund, which is only in git
def _read(path):
    """
    Content of a fund file, from S3 first and then from the local disk.

    Parameters
    ----------
    path : Path
        Local path under FUND_ROOT.

    Returns
    -------
    body : bytes or None
        None if the file is in neither place.
    """
    store = storage.s3_store()
    body = store.get(_key(path))[0] if store is not None else None
    if body is None and path.exists():
        body = path.read_bytes()
    return body


def save_file(path, body, producer):
    """
    Write a file of a fund and, if S3 is used, upload it at once to fund_record/{fund}/.

    Parameters
    ----------
    path : Path
        File under FUND_ROOT.
    body : bytes or str
        Content.
    producer : str
        Module that wrote the file.
    """
    body = body.encode() if isinstance(body, str) else body
    storage.write_local(path, body)
    store = storage.s3_store()
    if store is not None:
        store.put(_key(path), body, producer)


def load_fund(fund):
    """
    Read and check fund.yaml.

    Parameters
    ----------
    fund : str
        Folder name under docs/6_fund_record/fund/.

    Returns
    -------
    settings : Fund
        The fund.

    Raises
    ------
    ValueError
        If the fund does not exist or a setting is missing or wrong.
    """
    body = _read(FUND_ROOT / fund / SETTINGS)
    if body is None:
        raise ValueError(f"no docs/6_fund_record/fund/{fund}/{SETTINGS}")
    raw = yaml.safe_load(body)
    missing = [k for k in ("name", "mode", "fees", "manager_pays_fees") if k not in raw]
    if missing:
        raise ValueError(f"docs/6_fund_record/fund/{fund}/{SETTINGS}: missing {', '.join(missing)}")
    if raw["mode"] not in MODES:
        raise ValueError(f"docs/6_fund_record/fund/{fund}/{SETTINGS}: mode is {raw['mode']!r}, expected one of {MODES}")
    if not isinstance(raw["manager_pays_fees"], bool):
        raise ValueError(f"docs/6_fund_record/fund/{fund}/{SETTINGS}: manager_pays_fees must be true or false")
    if (raw["mode"] == "backtest") != bool(raw.get("strategies")):
        raise ValueError(f"docs/6_fund_record/fund/{fund}/{SETTINGS}: strategies is needed for mode backtest and only for it")
    fees = [Fee(row["valid_from"], row["valid_to"], float(row["management"]), float(row["performance"]))
            for row in raw["fees"]]
    if any(not 0 <= rate < 1 for f in fees for rate in (f.management, f.performance)):
        raise ValueError(f"docs/6_fund_record/fund/{fund}/{SETTINGS}: a fee rate is a share from 0 to 1, e.g. 0.05 for 5%")
    profiles = raw.get("profiles") or {}
    for strategy, profile in profiles.items():
        wrong = [k for k in PROFILE_TEXTS if not isinstance(profile.get(k), str)]
        wrong += [k for k in PROFILE_LISTS if not isinstance(profile.get(k), list) or not profile[k]]
        if wrong or profile.get("signal") not in (None, "momentum"):
            raise ValueError(f"docs/6_fund_record/fund/{fund}/{SETTINGS}: profile of {strategy} is missing or has a wrong "
                             f"{', '.join(wrong) or 'signal'}")

    return Fund(fund, raw["name"], raw.get("description", ""), raw["mode"], raw.get("strategies") or [], fees,
                raw["manager_pays_fees"], raw.get("benchmark"), raw.get("redemption", ""), profiles, raw.get("suits") or [],
                raw.get("unsuitable") or [], raw.get("products") or {})


def read_investors(fund):
    """
    Investors of a fund.

    Parameters
    ----------
    fund : str
        Folder name under docs/6_fund_record/fund/.

    Returns
    -------
    investors : pd.DataFrame
        Index = investor (id), Columns = name, is_manager.
    """
    body = _read(FUND_ROOT / fund / INVESTORS)
    if body is None:
        raise ValueError(f"no docs/6_fund_record/fund/{fund}/{INVESTORS}")
    table = pd.read_csv(io.BytesIO(body), dtype={"investor": str, "name": str}, keep_default_na=False)
    if table["investor"].duplicated().any() or table["is_manager"].dtype != bool:
        raise ValueError(f"docs/6_fund_record/fund/{fund}/{INVESTORS}: one row per investor, is_manager true or false")

    return table.set_index("investor")


# %%
# Flows

# Every recorded row, corrections included
def _flow_rows(fund):
    """
    Every recorded row of flows.csv, corrections included.

    Parameters
    ----------
    fund : str
        Folder name under docs/6_fund_record/fund/.

    Returns
    -------
    rows : pd.DataFrame
        Rows as text. Index = row number, Columns = FLOW_COLUMNS.
    """
    body = _read(FUND_ROOT / fund / FLOWS)
    if body is None:
        return pd.DataFrame(columns=FLOW_COLUMNS)
    return pd.read_csv(io.BytesIO(body), dtype=str, keep_default_na=False)


def read_flows(fund):
    """
    Contributions and redemptions that count: a row voided by a later one is left out, and so is the later one.

    Parameters
    ----------
    fund : str
        Folder name under docs/6_fund_record/fund/.

    Returns
    -------
    flows : pd.DataFrame
        Index = row number, Columns = flow_id, date, investor, type, amount (USD; NaN = redeem everything).
    """
    rows = _flow_rows(fund)
    voided = set(rows["voids"]) - {""}
    rows = rows[(rows["voids"] == "") & ~rows["flow_id"].isin(voided)]

    return pd.DataFrame({"flow_id": rows["flow_id"], "date": rows["date"].map(date.fromisoformat),
                         "investor": rows["investor"], "type": rows["type"],
                         "amount": rows["amount"].replace("all", "nan").astype(float)}).reset_index(drop=True)


def add_flow(fund, day=None, investor=None, flow_type=None, amount=None, voids=None, note="", now=None):
    """
    Append one contribution, redemption or correction to flows.csv; the rows before it are never changed.

    Parameters
    ----------
    fund : str
        Folder name under docs/6_fund_record/fund/.
    day : date or None
        Day of the flow; it takes effect after the close.
    investor : str or None
        Investor id.
    flow_type : str or None
        One of FLOW_TYPES.
    amount : float or None
        USD, positive. None redeems everything.
    voids : str or None
        Flow id that was a mistake: the new row only takes it back, and needs nothing of the above.
    note : str
        Free text.
    now : datetime or None
        Time recorded; the clock if None.

    Returns
    -------
    flow_id : str
        Id of the new row.

    Raises
    ------
    ValueError
        If the investor, the type, the amount or the voided flow is wrong.
    """
    rows = _flow_rows(fund)
    if voids is not None:
        if voids not in set(read_flows(fund)["flow_id"]):
            raise ValueError(f"{voids} is not a flow that counts in docs/6_fund_record/fund/{fund}/{FLOWS}")
        values = ["", "", "", "", voids]
    else:
        if investor not in read_investors(fund).index:
            raise ValueError(f"investor {investor} is not in docs/6_fund_record/fund/{fund}/{INVESTORS}")
        if flow_type not in FLOW_TYPES:
            raise ValueError(f"type is {flow_type!r}, expected one of {FLOW_TYPES}")
        if amount is None and flow_type != "redemption" or amount is not None and not amount > 0:
            raise ValueError("the amount must be positive; only a redemption can be of everything")
        values = [day.isoformat(), investor, flow_type, "all" if amount is None else f"{amount:.2f}", ""]
    flow_id = f"F{len(rows) + 1:04d}"
    stamp = (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")
    rows.loc[len(rows)] = [flow_id, *values, stamp, note]
    save_file(FUND_ROOT / fund / FLOWS, rows.to_csv(index=False), "oxs.fund.fund_files")

    return flow_id


# %%
# Results

def save_table(fund, name, table):
    """
    Write a result table and say from which session on it differs from the saved one.

    Parameters
    ----------
    fund : str
        Folder name under docs/6_fund_record/fund/.
    name : str
        File, relative to the fund's folder; its first column is the session.
    table : pd.DataFrame
        New content, with the session as a column.

    Returns
    -------
    changed : str or None
        First session both have with other numbers. None if there is none.
    """
    path = FUND_ROOT / fund / name
    text = table.to_csv(index=False, float_format="%.10g", date_format="%Y-%m-%d")
    old = _read(path)
    save_file(path, text, "oxs.fund.fund_files")
    if old is None:
        return None
    old, new = old.decode().splitlines(), text.splitlines()
    saved = {line.split(",", 1)[0] for line in old[1:]} & {line.split(",", 1)[0] for line in new[1:]}
    changed = {line.split(",", 1)[0] for line in set(old) ^ set(new)} & saved

    return min(changed) if changed else None


def issue_report(fund, path, body, details, git_sha):
    """
    Keep a report that is given to someone: the PDF under records/issued/, never replaced, and a JSON record beside it.

    Parameters
    ----------
    fund : str
        Folder name under docs/6_fund_record/fund/.
    path : Path
        The report in records/.
    body : bytes
        The PDF.
    details : dict
        What the record says besides the file: report, investor, asof, nav.
    git_sha : str
        Code version.

    Returns
    -------
    issued : Path
        The kept PDF; _2, _3 are added to the name if the report was issued before.
    """
    folder = FUND_ROOT / fund / "records" / "issued"
    store = storage.s3_store()
    kept = store.list_etags(_key(folder) + "/") if store is not None else []
    taken = {p.name for p in folder.glob("*.pdf")} | {key.rsplit("/", 1)[1] for key in kept}
    issued, n = folder / path.name, 1
    while issued.name in taken:
        n += 1
        issued = folder / f"{path.stem}_{n}.pdf"
    record = {**details, "file": issued.name, "sha256": hashlib.sha256(body).hexdigest(), "git_sha": git_sha,
              "issued_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    save_file(issued, body, "oxs.fund.fund_files")
    save_file(issued.with_suffix(".json"), json.dumps(record, indent=2, ensure_ascii=False), "oxs.fund.fund_files")

    return issued
