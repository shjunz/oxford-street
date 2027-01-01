"""
test_md_data_update.py - Integration tests of the IBKR data update: FakeIB
downloads into bronze, then instruments, daily bars and intraday bars into a
temporary gold.
"""

# %%
# Imports
import json
import shutil
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

pytest.importorskip("ib_async")

from oxs.etl.extraction.market import extract_market
from oxs.etl.extraction.market.ibkr.extract_ibkr import IBKRMarket
from oxs.etl.gold import as_of_rows, read_daily_bars, read_intraday_bars, read_table
from oxs.etl.transform.market import transform_market
from oxs.etl.transform.market.ibkr import transform_ibkr
from oxs.etl.transform.market.ibkr.transform_ibkr import IBKRTransform
from oxs.etl.workflow import workflow_md
from oxs.runtime import storage
from tests import fakes
from tests.fakes import SMALL, TODAY, FakeIB
from tests.schema_check import schema_errors

# %%
# Constants

# Earliest date asked for
START = date(2026, 11, 2)

# Download times of the first and second update
FIRST = datetime(2026, 12, 11, 22, 30, tzinfo=timezone.utc)
SECOND = datetime(2026, 12, 14, 22, 30, tzinfo=timezone.utc)

# Intraday bars of MES every 30 minutes
INTRADAY = {("MES", "CME"): [30]}

# %%
# Helpers

# One data update at a fixed download time
def _update(ib, today, moment, download_clock):
    """
    Download SMALL at `moment` (bronze files dated `today`) and build gold.

    Returns
    -------
    counts : dict
        Gold rows added or changed per table.
    """

    download_clock(moment)
    paths = extract_market.download(IBKRMarket(ib), SMALL, START, today=today)
    return transform_market.build_gold(IBKRTransform(), paths)

# Current close per session date of one instrument
def _closes(instrument_id, as_of=None):
    """
    Close per session date read from gold.
    """

    bars, _ = read_daily_bars([instrument_id], START, TODAY, as_of)
    dates = bars["timestamp"].dt.tz_convert("UTC").dt.tz_localize(None).dt.normalize()
    return pd.Series(bars["close"].to_numpy(), index=dates)

# %%
# First Build

def test_first_build_fills_gold(data_dir, download_clock):
    """
    The first update writes instruments (continuous and dated contracts) and
    the continuous futures' bars, equal to what IBKR sent; the lock is gone
    afterwards.
    """

    ib = FakeIB(SMALL)
    counts = _update(ib, TODAY, FIRST, download_clock)
    assert counts["instrument"] > 0 and counts["daily_bar"] > 0
    ids = set(read_table("instrument")[0]["instrument_id"].astype(str))
    assert {"CONTFUT:MES:CME", "CONTFUT:MGC:COMEX", "1002", "1402"} <= ids
    closes = _closes("CONTFUT:MES:CME")
    expected = ib.closes[("MES", "CME")]
    expected = expected[(expected.index >= pd.Timestamp(START)) & (expected.index <= pd.Timestamp(TODAY))]
    assert list(closes.index) == list(expected.index)
    assert closes.to_numpy() == pytest.approx(expected.to_numpy())
    assert not (data_dir / "gold" / "_meta" / "lock").exists()

def test_dated_contract_has_raw_and_adjusted_close(data_dir, download_clock):
    """
    A live dated contract gets close_raw from TRADES and close_adj from
    ADJUSTED_LAST (1% lower in FakeIB).
    """

    _update(FakeIB(SMALL), TODAY, FIRST, download_clock)
    bars, _ = read_daily_bars(["1002"], START, TODAY)
    assert len(bars) > 0
    assert (bars["close_adj"] / bars["close_raw"]).to_numpy() == pytest.approx(0.99)

def test_records_match_schemas(data_dir, download_clock):
    """
    Every DownloadRecord in bronze and CleanRecord in gold matches its schema.
    """

    _update(FakeIB(SMALL), TODAY, FIRST, download_clock)
    bronze = sorted((data_dir / "providers").rglob("*.json"))
    gold = sorted((data_dir / "gold").rglob("*.json"))
    assert bronze and gold
    errors = {path: schema_errors(schema, json.loads(path.read_text()))
              for schema, files in (("download-record", bronze), ("clean-record", gold)) for path in files}
    assert {path: e for path, e in errors.items() if e} == {}
    record = json.loads((data_dir / "gold" / "daily_bar" / "year=2026" / "daily_bar.json").read_text())
    assert record["start"] == "2026-11-02" and record["end"] == TODAY.isoformat()

# %%
# Rebuild

def test_rebuild_from_bronze_gives_the_same_gold(data_dir, download_clock):
    """
    Deleting gold and loading every bronze file again gives the same
    versions: the same known_from, known_to and prices.
    """

    ib = FakeIB(SMALL)
    _update(ib, TODAY, FIRST, download_clock)
    ib.scale[("MES", "CME")] = 1.01
    _update(ib, date(2026, 12, 14), SECOND, download_clock)
    key = ["instrument_id", "timestamp", "known_from"]
    before = read_table("daily_bar")[0].sort_values(key, ignore_index=True)
    assert before["known_to"].notna().any()

    # A full reconcile on top of the gold changes nothing
    assert transform_market.build_gold(IBKRTransform())["daily_bar"] == 0
    shutil.rmtree(data_dir / "gold")
    transform_market.build_gold(IBKRTransform())
    pd.testing.assert_frame_equal(read_table("daily_bar")[0].sort_values(key, ignore_index=True), before)

def test_bronze_is_read_again_under_the_lock(data_dir, download_clock, monkeypatch):
    """
    A full reconcile that waited for the lock also loads what another writer
    downloaded meanwhile.
    """

    ib = FakeIB(SMALL)
    _update(ib, TODAY, FIRST, download_clock)
    lock = transform_market.gold_lock

    # Lock that is only free after another writer's download
    @contextmanager
    def late_lock(owner):
        ib.scale[("MES", "CME")] = 1.01
        download_clock(SECOND)
        extract_market.download(IBKRMarket(ib), SMALL, START, today=date(2026, 12, 14))
        with lock(owner) as held:
            yield held

    monkeypatch.setattr(transform_market, "gold_lock", late_lock)
    assert transform_market.build_gold(IBKRTransform())["daily_bar"] > 0

def test_revised_last_trade_date_leaves_one_validity(data_dir, download_clock):
    """
    A contract whose last trade date IBKR revised has one validity row per
    code, not the old one next to the new one.
    """

    _update(FakeIB(SMALL), TODAY, FIRST, download_clock)
    path = data_dir / "gold" / "instrument_identifier" / "instrument_identifier.parquet"
    stored = pd.read_parquet(path)
    moved = stored.assign(valid_from=[d - timedelta(days=1) for d in stored["valid_from"]])
    moved.to_parquet(path, index=False)
    transform_market.build_gold(IBKRTransform(), [])
    ids = read_table("instrument_identifier")[0]
    assert len(ids) == len(stored) and not ids.duplicated(["id_type", "id_value", "instrument_id"]).any()

# %%
# Trading and Roll Calendars

def test_update_writes_both_calendars(data_dir, download_clock):
    """
    One update writes each product's sessions, stamped with the download
    time, and the roll date of each dated contract; the same data again
    changes neither table.
    """

    ib = FakeIB(SMALL)
    counts = _update(ib, TODAY, FIRST, download_clock)
    sessions, files = read_table("trading_session")
    assert counts["trading_session"] == len(sessions) == 2 * (5 + 4)
    assert [f.parent.name for f in files] == ["year=2026"]
    assert set(sessions["instrument_id"]) == {"CONTFUT:MES:CME", "CONTFUT:MGC:COMEX"}
    schedule = read_table("roll_schedule")[0].set_index("instrument_id")
    assert schedule.loc["1002", ["rule", "roll_by", "next_instrument_id"]].tolist() == \
        ["last_trade", date(2026, 12, 18), "1003"]
    assert schedule.loc["1402", ["rule", "roll_by"]].tolist() == ["first_notice", date(2027, 1, 29)]

    counts = _update(ib, date(2026, 12, 14), SECOND, download_clock)
    assert counts["trading_session"] == 0 and counts["roll_schedule"] == 0

def test_changed_hours_add_a_version(data_dir, download_clock, monkeypatch):
    """
    Hours IBKR changed close the old version; reading as of the first
    download still gives the old hours.
    """

    ib = FakeIB(SMALL)
    _update(ib, TODAY, FIRST, download_clock)
    monkeypatch.setattr(fakes, "TRADING_HOURS", "20261213:1700-20261214:1200")
    assert _update(ib, date(2026, 12, 14), SECOND, download_clock)["trading_session"] == 2
    rows = read_table("trading_session")[0]
    rows = rows[(rows["instrument_id"] == "CONTFUT:MES:CME") & (rows["session"] == date(2026, 12, 14))
                & (rows["kind"] == "trading")]
    closes = [as_of_rows(rows, t)["close_at"].item() for t in (pd.Timestamp("2026-12-12", tz="UTC"), None)]
    assert closes == [pd.Timestamp("2026-12-14 22:00", tz="UTC"), pd.Timestamp("2026-12-14 18:00", tz="UTC")]

def test_old_bronze_still_loads(data_dir, download_clock):
    """
    Contract details downloaded before the new fields were kept rebuild the
    gold: no trading sessions, empty new instrument columns, a full roll schedule.
    """

    _update(FakeIB(SMALL), TODAY, FIRST, download_clock)
    for path in (data_dir / "providers" / "ibkr" / "bronze" / "CONTRACT_DETAILS").glob("*.csv"):
        rows = pd.read_csv(path, dtype=str)
        rows.drop(columns=["timeZoneId", "lastTradeTime", "tradingHours", "liquidHours"]).to_csv(path, index=False)
    before = read_table("roll_schedule")[0]
    for table in ("instrument", "trading_session", "roll_schedule"):
        shutil.rmtree(data_dir / "gold" / table)
    counts = transform_market.build_gold(IBKRTransform())
    assert counts["trading_session"] == 0 and counts["roll_schedule"] == len(before)
    assert read_table("instrument")[0][["time_zone", "last_trade_time"]].isna().all().all()

@pytest.mark.parametrize("table", ["instrument", "instrument_identifier", "trading_session", "roll_schedule",
                                   "daily_bar"])
def test_replay_gives_the_same_gold(data_dir, download_clock, monkeypatch, table):
    """
    Gold rebuilt from bronze without IBKR equals the gold the updates wrote, versions included.
    """

    ib = FakeIB(SMALL)
    _update(ib, TODAY, FIRST, download_clock)
    ib.scale[("MES", "CME")] = 1.01
    monkeypatch.setattr(fakes, "TRADING_HOURS", "20261213:1700-20261214:1200")
    _update(ib, date(2026, 12, 14), SECOND, download_clock)
    before = read_table(table)[0]
    shutil.rmtree(data_dir / "gold")
    monkeypatch.setattr(workflow_md, "update_features", lambda root, rebuild: [])
    workflow_md.replay_bronze()
    after = read_table(table)[0]
    left_out = [c for c in ("computed_at",) if c in after]
    pd.testing.assert_frame_equal(after.drop(columns=left_out), before.drop(columns=left_out))

# %%
# Later Updates

def test_same_data_again_changes_nothing(data_dir, download_clock):
    """
    A later update that downloads the same prices adds no gold rows.
    """

    ib = FakeIB(SMALL)
    _update(ib, TODAY, FIRST, download_clock)
    counts = _update(ib, date(2026, 12, 14), SECOND, download_clock)
    assert counts["daily_bar"] == 0 and counts["instrument"] == 0

def test_revised_prices_are_versioned(data_dir, download_clock):
    """
    IBKR revising its prices adds new versions of the re-downloaded bars;
    reading as of a time before the revision gives the old prices.
    """

    ib = FakeIB(SMALL)
    _update(ib, TODAY, FIRST, download_clock)
    before = _closes("CONTFUT:MES:CME")
    ib.scale[("MES", "CME")] = 1.01
    counts = _update(ib, date(2026, 12, 14), SECOND, download_clock)
    assert counts["daily_bar"] > 0
    after = _closes("CONTFUT:MES:CME")
    revised = after.index[after.ne(before)]
    assert len(revised) > 0 and revised.min() > pd.Timestamp(START)
    assert (after[revised] / before[revised]).to_numpy() == pytest.approx(1.01)
    as_of = pd.Timestamp("2026-12-12", tz="UTC")
    pd.testing.assert_series_equal(_closes("CONTFUT:MES:CME", as_of), before)
    pd.testing.assert_series_equal(_closes("CONTFUT:MGC:COMEX", as_of), _closes("CONTFUT:MGC:COMEX"))

def test_catch_up_loads_what_a_stopped_update_left_in_bronze(data_dir, download_clock):
    """
    An incremental update with catch-up also loads the bronze files of an
    earlier update that stopped before its gold write, so the gold equals a
    full rebuild.
    """

    ib = FakeIB(SMALL)
    download_clock(FIRST)
    extract_market.download(IBKRMarket(ib), SMALL, START, today=TODAY)
    ib.scale[("MES", "CME")] = 1.01
    download_clock(SECOND)
    paths = extract_market.download(IBKRMarket(ib), SMALL, START, today=date(2026, 12, 14))
    transform_market.build_gold(IBKRTransform(), paths, catch_up=True)
    key = ["instrument_id", "timestamp", "known_from"]
    caught = read_table("daily_bar")[0].sort_values(key, ignore_index=True)
    shutil.rmtree(data_dir / "gold")
    transform_market.build_gold(IBKRTransform())
    pd.testing.assert_frame_equal(read_table("daily_bar")[0].sort_values(key, ignore_index=True), caught)

@pytest.mark.parametrize("table", ["instrument", "instrument_identifier"])
def test_incremental_instruments_equal_a_full_rebuild(data_dir, download_clock, monkeypatch, table):
    """
    Instruments loaded one download at a time equal those rebuilt from every
    download, first sightings included, and a later update reads only the
    new contract details.
    """

    ib = FakeIB(SMALL)
    _update(ib, TODAY, FIRST, download_clock)
    read = []
    reader = transform_ibkr.read_bronze
    monkeypatch.setattr(transform_ibkr, "read_bronze", lambda path: read.append(path) or reader(path))
    download_clock(SECOND)
    paths = extract_market.download(IBKRMarket(ib), SMALL, START, today=date(2026, 12, 14))
    transform_market.build_gold(IBKRTransform(), paths)
    details = [p for p in read if p.parent.name == "CONTRACT_DETAILS"]
    assert details and all(p.name.startswith("20261214") for p in details)
    incremental = read_table(table)[0]
    shutil.rmtree(data_dir / "gold")
    transform_market.build_gold(IBKRTransform())
    rebuilt = read_table(table)[0]
    columns = list(rebuilt.columns)
    pd.testing.assert_frame_equal(incremental[columns].sort_values(columns[:3], ignore_index=True),
                                  rebuilt.sort_values(columns[:3], ignore_index=True))

def test_unchanged_contract_details_are_read_once(data_dir, download_clock, monkeypatch):
    """
    Contract details that change no instrument are still recorded as loaded,
    so the next update does not read them again.
    """

    ib = FakeIB(SMALL)
    _update(ib, TODAY, FIRST, download_clock)
    assert _update(ib, date(2026, 12, 14), SECOND, download_clock)["instrument"] == 0
    read = []
    reader = transform_ibkr.read_bronze
    monkeypatch.setattr(transform_ibkr, "read_bronze", lambda path: read.append(path) or reader(path))
    _update(ib, date(2026, 12, 15), SECOND + timedelta(days=1), download_clock)
    details = [p.name[:8] for p in read if p.parent.name == "CONTRACT_DETAILS"]
    assert details and set(details) == {"20261215"}

def test_daily_bars_are_read_once_per_update(data_dir, download_clock, monkeypatch):
    """
    A later update reads each stored daily_bar year once: filling the
    missing half and merging use the same rows.
    """

    ib = FakeIB(SMALL)
    _update(ib, TODAY, FIRST, download_clock)
    read = []
    read_many = storage.read_many

    # Read the files and remember the daily_bar ones
    def counted(files):
        files = list(files)
        read.extend(f for f in files if f.parent.parent.name == "daily_bar" and f.suffix == ".parquet")
        return read_many(files)

    monkeypatch.setattr(storage, "read_many", counted)
    _update(ib, date(2026, 12, 14), SECOND, download_clock)
    assert read and len(read) == len(set(read))

def test_catch_up_skips_loaded_bronze(data_dir, download_clock, monkeypatch):
    """
    Once the gold has loaded a bronze file, a later incremental update reads
    only its own downloads.
    """

    ib = FakeIB(SMALL)
    _update(ib, TODAY, FIRST, download_clock)
    download_clock(SECOND)
    paths = extract_market.download(IBKRMarket(ib), SMALL, START, today=date(2026, 12, 14))
    seen = []
    clean = transform_ibkr.clean_bars
    monkeypatch.setattr(transform_ibkr, "clean_bars", lambda files, exchanges: seen.append(files) or clean(files, exchanges))
    transform_market.build_gold(IBKRTransform(), paths, catch_up=True)
    assert seen == [[p for p in paths if p.parent.name != "CONTRACT_DETAILS"]]

def test_full_rebuild_after_contfut_only_update(data_dir, download_clock):
    """
    Gold first built from continuous futures only has no adjusted close; it is
    stored as a number column, and a full rebuild from every bronze file works
    and adds the dated contracts.
    """

    download_clock(FIRST)
    paths = extract_market.download(IBKRMarket(FakeIB(SMALL)), SMALL, START, today=TODAY)
    transform_market.build_gold(IBKRTransform(), [p for p in paths if p.parent.name == "CONTFUT"])
    stored, _ = read_table("daily_bar")
    assert stored["close_adj"].isna().all() and stored["close_adj"].dtype == "float64"

    # Gold written before this fix has the empty column without a type
    for path in (data_dir / "gold" / "daily_bar").rglob("*.parquet"):
        pd.read_parquet(path).astype({"close_adj": "object"}).assign(close_adj=None).to_parquet(path, index=False)
    before = _closes("CONTFUT:MES:CME")
    counts = transform_market.build_gold(IBKRTransform(), transform_market._bronze_files("ibkr", extract_market.BAR_DATASETS))
    assert counts["daily_bar"] > 0
    pd.testing.assert_series_equal(_closes("CONTFUT:MES:CME"), before)
    bars, _ = read_daily_bars(["1002"], START, TODAY)
    assert (bars["close_adj"] / bars["close_raw"]).to_numpy() == pytest.approx(0.99)

# %%
# Intraday Bars

# Every 30-minute MES bar in gold
def _intraday_bars():
    """
    IntradayBar rows of MES at 30 minutes over the last 30 days to TODAY.
    """

    bars, _ = read_intraday_bars(["CONTFUT:MES:CME"], 30, pd.Timestamp(TODAY - timedelta(days=30), tz="UTC"),
                                 pd.Timestamp(TODAY + timedelta(days=1), tz="UTC"))
    return bars

def test_intraday_bars_reach_gold(data_dir, download_clock):
    """
    An intraday download asks IBKR for the last 30 days of 30-minute bars,
    leaves out the bar still forming, and gold stores each bar at its end
    time in the UTC day partition of that time.
    """

    ib = FakeIB(SMALL)
    download_clock(datetime(2026, 12, 11, 20, 50, tzinfo=timezone.utc))
    paths = extract_market.download(IBKRMarket(ib), SMALL, START, today=TODAY, intraday=INTRADAY)
    intraday = [p for p in paths if p.parent.name == "CONTFUT_INTRADAY"]
    assert len(intraday) == 1 and ("TRADES", "CONTFUT:MES", "30 mins/30 D") in ib.requests
    counts = transform_market.build_gold(IBKRTransform(), paths)

    bars = _intraday_bars()
    assert counts["intraday_bar"] == len(bars) > 0
    assert bars["timestamp"].min() == pd.Timestamp("2026-11-12 00:30", tz="UTC")
    assert bars["timestamp"].max() == pd.Timestamp("2026-12-11 20:30", tz="UTC")
    assert (bars["timestamp"].diff().dropna() == pd.Timedelta(minutes=30)).all()
    assert (data_dir / "gold" / "intraday_bar" / "date=2026-12-11" / "intraday_bar.parquet").exists()

def test_same_day_intraday_download_asks_one_day(data_dir, download_clock):
    """
    A second download on the same day (the next rebalance slot) asks for one
    day only, adds the bar completed since, and stores no bar twice.
    """

    ib = FakeIB(SMALL)
    download_clock(datetime(2026, 12, 11, 20, 50, tzinfo=timezone.utc))
    transform_market.build_gold(IBKRTransform(), extract_market.download(IBKRMarket(ib), SMALL, START, today=TODAY, intraday=INTRADAY))
    before = _intraday_bars()

    download_clock(datetime(2026, 12, 11, 21, 20, tzinfo=timezone.utc))
    ib.requests.clear()
    counts = transform_market.build_gold(IBKRTransform(), extract_market.download(IBKRMarket(ib), SMALL, START, today=TODAY, intraday=INTRADAY))
    after = _intraday_bars()
    assert ("TRADES", "CONTFUT:MES", "30 mins/1 D") in ib.requests
    assert counts["intraday_bar"] == 1 and len(after) == len(before) + 1
    assert after["timestamp"].max() == pd.Timestamp("2026-12-11 21:00", tz="UTC")

def test_rebuild_loads_intraday_bars_again(data_dir, download_clock):
    """
    A full rebuild from every bronze file gives the same intraday gold, and
    catch_up loads an intraday file the gold has not loaded yet.
    """

    download_clock(datetime(2026, 12, 11, 20, 50, tzinfo=timezone.utc))
    paths = extract_market.download(IBKRMarket(FakeIB(SMALL)), SMALL, START, today=TODAY, intraday=INTRADAY)
    transform_market.build_gold(IBKRTransform(), [p for p in paths if p.parent.name != "CONTFUT_INTRADAY"], catch_up=True)
    assert len(_intraday_bars()) > 0
    before = _intraday_bars()

    shutil.rmtree(data_dir / "gold")
    transform_market.build_gold(IBKRTransform())
    pd.testing.assert_frame_equal(_intraday_bars(), before)
