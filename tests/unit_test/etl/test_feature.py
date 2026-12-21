"""
test_feature.py - Unit tests of oxs.etl.feature on a small temporary gold.
"""

# %%
# Imports
import json

import pandas as pd
import pytest
import yaml

from oxs.etl import feature, gold
from oxs.etl.feature import collect_feature_sets, read_features, update_features
from tests.schema_check import schema_errors

# %%
# Constants

VALUES = {"ret_1": {"function": "return", "field": "close", "window": 1},
          "avg_2": {"function": "mean", "field": "volume", "window": 2}}
SETTINGS = {"set": "basic", "version": 1, "values": VALUES}
DAYS = pd.to_datetime(["2025-12-30", "2025-12-31", "2026-01-02"]).tz_localize("UTC") + pd.Timedelta(hours=22)
KNOWN = pd.Timestamp("2026-01-03", tz="UTC")

# %%
# Helpers

# Strategies' config.yaml
def strategies(data_dir, **features):
    """
    Write strategy/{name}/config.yaml per keyword, with the universe
    [{NAME}] and its features; returns the strategy folder.
    """

    root = data_dir.parent / "strategy"
    for name, block in features.items():
        (root / name).mkdir(parents=True, exist_ok=True)
        (root / name / "config.yaml").write_text(yaml.safe_dump({"universe": [name.upper()], "features": block}))

    return root

# Closes of some instruments into the gold
def save_bars(closes, known_from=KNOWN, days=DAYS):
    """
    Merge closes into daily_bar; volume is always 10, 20, 30.
    """

    rows = [{"instrument_id": i, "timestamp": d, "provider": "test", "close": c, "volume": 10.0 * (n + 1)}
            for i, values in closes.items() for n, (d, c) in enumerate(zip(days, values))]
    fresh = pd.DataFrame(rows).assign(known_from=known_from, **{f: 1.0 for f in (
        "open", "high", "low", "close_raw", "close_adj")})
    with gold.gold_lock("test"):
        gold.update_table("daily_bar", fresh, [])

# Rows asked for
def bars(instruments, days=DAYS):
    """
    DailyBar keys of some instruments and sessions.
    """

    return pd.DataFrame([(i, d) for i in instruments for d in days], columns=["instrument_id", "timestamp"])

# %%
# Update

def test_same_set_is_computed_once_for_every_universe(data_dir):
    """
    Two strategies with one definition share the files; the window crosses
    the year, and each instrument stands alone.
    """

    root = strategies(data_dir, a=SETTINGS, b=SETTINGS)
    save_bars({"A": [100.0, 110.0, 99.0], "B": [50.0, 50.0, 60.0], "C": [1.0, 1.0, 1.0]})
    assert update_features(root) == {"basic/v1": 2}
    rows, inputs, notes = read_features(SETTINGS, bars(["A", "B"]), KNOWN)
    assert rows["ret_1"].tolist() == pytest.approx([float("nan"), 0.1, -0.1, float("nan"), 0, 0.2], nan_ok=True)
    assert rows["avg_2"].iloc[:3].tolist() == pytest.approx([float("nan"), 15, 25], nan_ok=True)
    assert [i["key"] for i in inputs] == ["feature/basic/v1/year=2025/feature.parquet",
                                          "feature/basic/v1/year=2026/feature.parquet"]
    assert notes == []
    record = json.loads((data_dir / "feature/basic/v1/year=2025/feature.json").read_text())
    assert schema_errors("feature-record", record) == [] and record["sources"] == ["gold/daily_bar/year=2025/daily_bar.parquet"]
    with pytest.raises(ValueError, match="no rows of C"):
        read_features(SETTINGS, bars(["C"]), KNOWN)

def test_rerun_writes_only_what_the_gold_changed(data_dir):
    """
    Nothing on the same gold; a revised price overwrites the old values.
    """

    root = strategies(data_dir, a=SETTINGS)
    save_bars({"A": [100.0, 110.0, 99.0]})
    update_features(root)
    assert update_features(root) == {"basic/v1": 0}
    save_bars({"A": [100.0, 110.0, 121.0]}, KNOWN + pd.Timedelta(days=1))
    assert update_features(root) == {"basic/v1": 1}
    rows, _, _ = read_features(SETTINGS, bars(["A"]), KNOWN)
    assert rows["ret_1"].iloc[-1] == pytest.approx(0.1)

def test_unchanged_gold_is_not_read(data_dir, monkeypatch):
    """
    With the gold as the newest record saw it, no gold file is read.
    """

    root = strategies(data_dir, a=SETTINGS)
    save_bars({"A": [100.0, 110.0, 99.0]})
    update_features(root)
    monkeypatch.setattr(feature, "read_table", lambda *args: pytest.fail("gold read"))
    assert update_features(root) == {"basic/v1": 0}

def test_incremental_update_equals_a_rebuild(data_dir):
    """
    A revision in the last year recomputes from that year only, from the
    bars before it, and gives what a full recompute gives; a record without
    source_etags is recomputed in full once.
    """

    root = strategies(data_dir, a=SETTINGS)
    save_bars({"A": [100.0, 110.0, 99.0]})
    update_features(root)
    old = (data_dir / "feature/basic/v1/year=2025/feature.parquet").stat().st_mtime_ns
    save_bars({"A": [100.0, 110.0, 121.0]}, KNOWN + pd.Timedelta(days=1))
    assert update_features(root) == {"basic/v1": 1}
    assert (data_dir / "feature/basic/v1/year=2025/feature.parquet").stat().st_mtime_ns == old
    incremental = read_features(SETTINGS, bars(["A"]), KNOWN)[0]
    assert update_features(root, rebuild=True) == {"basic/v1": 0}
    pd.testing.assert_frame_equal(read_features(SETTINGS, bars(["A"]), KNOWN)[0], incremental)
    path = data_dir / "feature/basic/v1/year=2026/feature.json"
    record = json.loads(path.read_text())
    path.write_text(json.dumps({k: v for k, v in record.items() if k != "source_etags"}))
    assert update_features(root) == {"basic/v1": 0}
    assert json.loads(path.read_text())["source_etags"] == record["source_etags"]

def test_no_features_writes_nothing(data_dir):
    """
    Blank blocks leave feature/ alone.
    """

    assert update_features(strategies(data_dir, a=None, b={"set": None, "version": None, "values": None})) == {}
    assert not (data_dir / "feature").exists()

# %%
# Definitions

def test_strategies_must_agree(data_dir):
    """
    The same name and version with another definition is an error; another
    version is not.
    """

    other = {**SETTINGS, "values": {"ret_1": {**VALUES["ret_1"], "window": 5}}}
    with pytest.raises(ValueError, match="basic v1 is defined differently in strategies a and b"):
        collect_feature_sets(strategies(data_dir, a=SETTINGS, b=other))
    assert set(collect_feature_sets(strategies(data_dir, b={**other, "version": 2}))) == {("basic", 1), ("basic", 2)}

def test_changed_definition_needs_a_new_version(data_dir):
    """
    Saved files are never replaced by another definition nor read as one;
    the new version leaves them alone.
    """

    save_bars({"A": [100.0, 110.0, 99.0]})
    update_features(strategies(data_dir, a=SETTINGS))
    changed = {**SETTINGS, "values": {"ret_1": {**VALUES["ret_1"], "window": 2}}}
    with pytest.raises(ValueError, match="use a new version"):
        update_features(strategies(data_dir, a=changed))
    with pytest.raises(ValueError, match="use a new version"):
        read_features(changed, bars(["A"]), KNOWN)
    before = (data_dir / "feature/basic/v1/year=2026/feature.parquet").read_bytes()
    assert update_features(strategies(data_dir, a={**changed, "version": 2})) == {"basic/v2": 2}
    assert (data_dir / "feature/basic/v1/year=2026/feature.parquet").read_bytes() == before

# %%
# Read

def test_bars_after_the_last_update_take_the_last_values(data_dir):
    """
    The bar of the open session does so silently; a closed session without
    features is noted.
    """

    save_bars({"A": [100.0, 110.0, 99.0]})
    update_features(strategies(data_dir, a=SETTINGS))
    later = DAYS.append(pd.DatetimeIndex([DAYS[-1] + pd.Timedelta(days=3)]))
    rows, _, notes = read_features(SETTINGS, bars(["A"], later), later[-1] - pd.Timedelta(hours=2))
    assert rows["ret_1"].iloc[-1] == pytest.approx(-0.1) and notes == []
    _, _, notes = read_features(SETTINGS, bars(["A"], later), later[-1])
    assert notes == ["A: features basic v1 end 2026-01-02, their last values are used"]

def test_saved_in_the_bucket(s3, data_dir):
    """
    With S3 the files are written to and read from the bucket, with the
    version of each file read.
    """

    save_bars({"A": [100.0, 110.0, 99.0]})
    root = strategies(data_dir, a=SETTINGS)
    assert update_features(root) == {"basic/v1": 2} and update_features(root) == {"basic/v1": 0}
    rows, inputs, _ = read_features(SETTINGS, bars(["A"]), KNOWN)
    assert rows["ret_1"].iloc[-1] == pytest.approx(-0.1) and all(i["version_id"] for i in inputs)
