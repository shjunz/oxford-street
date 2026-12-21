"""
feature.py - Shared features: computed from the public gold, read by data.py.
"""

# Step ⑪.5, only in the nightly data update, after the gold is written. Each
# strategy's config.yaml features block names a feature set, its version and
# the definition of every feature; this module only has the functions. The
# same set and version in several strategies is computed once. Features are
# always computed from the current gold and overwritten, so unlike the gold
# they keep no earlier values.

# %%
# Imports
import io
import json
import re

import pandas as pd
import yaml

from oxs.etl import paths
from oxs.etl.gold import as_of_rows, gold_lock, read_table
from oxs.runtime import storage

# %%
# Constants

# Keys of config.yaml features, and of each feature in features.values
SETTING_KEYS = ("set", "version", "values")
DEFINITION_KEYS = ("function", "field", "window")

# DailyBar fields a feature can use
FEATURE_FIELDS = ("open", "high", "low", "close", "close_raw", "close_adj", "volume")

# Key columns of a feature file
KEY = ["instrument_id", "timestamp"]

# Feature set and feature names, also used in paths and column names
NAME = re.compile(r"[a-z][a-z0-9_]*")

# Fewest sessions of a year: an update reads this many bars per year of
# history before the first year it recomputes
SESSIONS_PER_YEAR = 200

# %%
# Feature Functions

# Change over a window
def _return(x, window):
    """
    Relative change of `x` over the past `window` bars.

    Parameters
    ----------
    x : pd.Series
        Values per bar of one instrument, ascending.
    window : int
        Number of bars.

    Returns
    -------
    out : pd.Series
        Relative change per bar. NaN where either value is not positive.

    Examples
    --------
    >>> _return(pd.Series([100.0, 110.0, 121.0]), 2).round(4).tolist()
    [nan, nan, 0.21]
    """

    x = x.where(x > 0)

    return x / x.shift(window) - 1

# Standard deviation of one-bar changes
def _volatility(x, window):
    """
    Standard deviation of the past `window` one-bar changes, not annualized.

    Parameters
    ----------
    x : pd.Series
        Values per bar of one instrument, ascending.
    window : int
        Number of one-bar changes, at least 2.

    Returns
    -------
    out : pd.Series
        Standard deviation per bar. NaN before `window` changes.

    Examples
    --------
    >>> _volatility(pd.Series([100.0, 110.0, 99.0]), 2).round(4).tolist()
    [nan, nan, 0.1414]
    """

    return _return(x, 1).rolling(window, min_periods=window).std()

# Mean over a window
def _mean(x, window):
    """
    Mean of the past `window` values, including the current bar.

    Parameters
    ----------
    x : pd.Series
        Values per bar of one instrument, ascending.
    window : int
        Number of bars.

    Returns
    -------
    out : pd.Series
        Mean per bar. NaN before `window` values.

    Examples
    --------
    >>> _mean(pd.Series([1.0, 3.0, 5.0]), 2).tolist()
    [nan, 2.0, 4.0]
    """

    return x.rolling(window, min_periods=window).mean()

# config.yaml function name -> function, and its shortest window
FUNCTIONS = {"return": (_return, 1), "volatility": (_volatility, 2), "mean": (_mean, 1)}

# %%
# Settings

# Checked features block of one strategy
def feature_settings(config):
    """
    Check config.yaml features.

    Parameters
    ----------
    config : dict
        config.yaml.

    Returns
    -------
    settings : dict or None
        set, version and values (function, field and window per feature).
        None if the block is missing or blank.

    Raises
    ------
    ValueError
        If the block is incomplete, has an unknown key, or a name, version,
        function, field or window is not allowed.

    Examples
    --------
    >>> ret = {"function": "return", "field": "close", "window": 21}
    >>> feature_settings({"features": {"set": "price_basic", "version": 1, "values": {"ret_21": ret}}})["version"]
    1
    >>> feature_settings({"features": {"set": None, "version": None, "values": None}}) is None
    True
    """

    block = config.get("features")
    if block is None:
        return None
    if not isinstance(block, dict) or set(block) - set(SETTING_KEYS):
        raise ValueError(f"config.yaml features must be a mapping with {', '.join(SETTING_KEYS)}")
    if all(v is None for v in block.values()):
        return None

    # Set name and version
    name, version, values = (block.get(k) for k in SETTING_KEYS)
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise ValueError("config.yaml features.set must be lower case letters, digits and _")
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        raise ValueError("config.yaml features.version must be an integer >= 1")
    if not isinstance(values, dict) or not values:
        raise ValueError("config.yaml features.values must define at least one feature")

    # Each feature
    for feature, definition in values.items():
        where = f"config.yaml features.values.{feature}"
        if not isinstance(feature, str) or not NAME.fullmatch(feature) or feature in (*FEATURE_FIELDS, *KEY):
            raise ValueError(f"{where}: the name must be lower case letters, digits and _, and not a gold field")
        if not isinstance(definition, dict) or set(definition) != set(DEFINITION_KEYS):
            raise ValueError(f"{where} must have exactly {', '.join(DEFINITION_KEYS)}")
        function, field, window = (definition[k] for k in DEFINITION_KEYS)
        if function not in FUNCTIONS:
            raise ValueError(f"{where}.function must be one of {list(FUNCTIONS)}")
        if field not in FEATURE_FIELDS:
            raise ValueError(f"{where}.field must be one of {FEATURE_FIELDS}")
        shortest = FUNCTIONS[function][1]
        if isinstance(window, bool) or not isinstance(window, int) or window < shortest:
            raise ValueError(f"{where}.window must be an integer >= {shortest}")

    return {"set": name, "version": version, "values": values}

# Feature sets of every strategy
def collect_feature_sets(strategy_root):
    """
    Feature sets in the config.yaml of every strategy.

    Parameters
    ----------
    strategy_root : Path
        Folder of the strategy folders.

    Returns
    -------
    sets : dict of tuple to dict
        (set, version) -> values, the definitions, and instruments, the
        universes of all strategies using it.

    Raises
    ------
    ValueError
        If a features block is not allowed.
        If two strategies define the same set and version differently.
    """

    sets, owners = {}, {}
    for path in sorted(strategy_root.glob("*/config.yaml")):
        config = yaml.safe_load(path.read_text()) or {}
        name = path.parent.name
        try:
            settings = feature_settings(config)
        except ValueError as exc:
            raise ValueError(f"strategy {name}: {exc}") from None
        if settings is None:
            continue
        key = (settings["set"], settings["version"])
        found = sets.setdefault(key, {"values": settings["values"], "instruments": set()})
        if found["values"] != settings["values"]:
            raise ValueError(f"feature set {key[0]} v{key[1]} is defined differently in strategies "
                             f"{owners[key]} and {name}; use another version")
        owners.setdefault(key, name)
        found["instruments"] |= {str(m["instrument_id"] if isinstance(m, dict) else m)
                                 for m in config.get("universe") or []}

    return sets

# %%
# Compute

# Feature values of some daily bars
def compute_features(bars, values):
    """
    Features of every bar, each instrument on its own bars. A value uses the
    bars up to its own only.

    Parameters
    ----------
    bars : pd.DataFrame
        DailyBar rows, one per key. Index = row number, Columns =
        instrument_id, timestamp, FEATURE_FIELDS.
    values : dict of str to dict
        function, field and window per feature.

    Returns
    -------
    features : pd.DataFrame
        Feature values. Index = row number, Columns = instrument_id,
        timestamp, features.

    Examples
    --------
    >>> bars = pd.DataFrame({"instrument_id": ["a", "a", "b"], "timestamp": [1, 2, 1], "close": [1.0, 3.0, 5.0]})
    >>> compute_features(bars, {"avg": {"function": "mean", "field": "close", "window": 2}})["avg"].tolist()
    [nan, 2.0, nan]
    """

    bars = bars.sort_values(KEY, ignore_index=True)
    features = bars[KEY].copy()
    for name, definition in values.items():
        function, _ = FUNCTIONS[definition["function"]]
        column = bars[definition["field"]].astype("float64")
        features[name] = column.groupby(bars["instrument_id"]).transform(
            lambda x, f=function, w=definition["window"]: f(x, w))

    return features

# %%
# Files

# Saved files of one feature set
def _read_set(feature_set, version, years=None):
    """
    Saved rows of a feature set with its definition.

    Parameters
    ----------
    feature_set : str
        Feature set name.
    version : int
        Version of the definition.
    years : iterable of int
        Years to read. All if None.

    Returns
    -------
    rows : pd.DataFrame
        Saved rows; empty without columns if nothing is saved.
    definitions : list of dict
        values in the FeatureRecord of each file.
    inputs : list of dict
        Files read: key relative to data/ and version_id.
    """

    wanted = None if years is None else set(years)
    files = [path for path in storage.list_files(paths.FEATURE_DIR / feature_set / f"v{version}",
                                                 "year=*/feature.parquet")
             if wanted is None or int(path.parent.name.removeprefix("year=")) in wanted]
    contents = storage.read_many(f for path in files for f in (path, path.with_suffix(".json")))
    frames, definitions, inputs = [], [], []
    for path, (body, version_id), (record, _) in zip(files, contents[::2], contents[1::2]):
        frames.append(pd.read_parquet(io.BytesIO(body)))
        if record is not None:
            definitions.append(json.loads(record)["values"])
        inputs.append({"key": path.relative_to(paths.DATA_DIR).as_posix(), "version_id": version_id})
    rows = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()

    return rows, definitions, inputs

# Newest FeatureRecord of a feature set
def _last_record(feature_set, version):
    """
    FeatureRecord of the newest saved year of a feature set.

    Parameters
    ----------
    feature_set : str
        Feature set name.
    version : int
        Version of the definition.

    Returns
    -------
    record : dict or None
        The record; None if nothing is saved.
    """

    files = storage.list_files(paths.FEATURE_DIR / feature_set / f"v{version}", "year=*/feature.json")
    body, _ = storage.read(files[-1]) if files else (None, None)

    return json.loads(body) if body is not None else None

# First year a feature set must be recomputed from
def _first_changed_year(record, instruments, gold_etags):
    """
    Earliest gold year whose file changed since the newest FeatureRecord was
    written; the first gold year if the set is not saved yet, has new
    instruments, or its record predates source_etags.

    Parameters
    ----------
    record : dict or None
        Output of _last_record.
    instruments : set of str
        Instruments the set is wanted for.
    gold_etags : dict of str to str
        ETag per gold daily_bar key.

    Returns
    -------
    year : int or None
        First year to recompute; None if nothing changed.

    Examples
    --------
    >>> etags = {"gold/daily_bar/year=2025/daily_bar.parquet": "a", "gold/daily_bar/year=2026/daily_bar.parquet": "b"}
    >>> record = {"instruments": ["A"], "source_etags": {**etags, "gold/daily_bar/year=2026/daily_bar.parquet": "x"}}
    >>> _first_changed_year(record, {"A"}, etags), _first_changed_year(record, {"A", "B"}, etags)
    (2026, 2025)
    """

    years = {k: int(k.split("/")[-2].removeprefix("year=")) for k in gold_etags}
    if (record is None or "source_etags" not in record or "instruments" not in record
            or instruments - set(record["instruments"]) or set(record["source_etags"]) - set(gold_etags)):
        return min(years.values())
    changed = [years[k] for k, etag in gold_etags.items() if record["source_etags"].get(k) != etag]

    return min(changed) if changed else None

# One year of a feature set and its FeatureRecord
def _write_year(rows, feature_set, version, year, values, sources, source_etags, instruments):
    """
    Write one feature file and the FeatureRecord next to it, each only if its
    content changed (the record's git_sha aside).

    Parameters
    ----------
    rows : pd.DataFrame
        Rows of the year. Index = row number, Columns = instrument_id,
        timestamp, features.
    feature_set : str
        Feature set name.
    version : int
        Version of the definition.
    year : int
        Year partition.
    values : dict of str to dict
        Definition per feature.
    sources : list of str
        Gold files used, relative to data/.
    source_etags : dict of str to str
        ETag per gold file used.
    instruments : list of str
        Instruments the set is computed for.

    Returns
    -------
    written : bool
        True if the feature file was written.
    """

    path = paths.feature_path(feature_set, version, year)
    body = rows.to_parquet(index=False)
    record_path = path.with_suffix(".json")
    (stored, _), (stored_record, _) = storage.read_many([path, record_path])
    record = {"feature_set": feature_set, "version": version, "values": values,
              "start": f"{rows['timestamp'].min():%Y-%m-%d}", "end": f"{rows['timestamp'].max():%Y-%m-%d}",
              "git_sha": storage.code_version(), "sources": sources, "source_etags": source_etags,
              "instruments": instruments}
    old = json.loads(stored_record) if stored_record is not None else None
    written = stored != body
    if written:
        storage.save(path, body, "oxs.etl.feature")
    if written or old is None or {**old, "git_sha": None} != {**record, "git_sha": None}:
        storage.save(record_path, json.dumps(record, indent=2), "oxs.etl.feature")

    return written

# ⑪.5 Feature sets from the gold that changed
def update_features(strategy_root, rebuild=False):
    """
    Step ⑪.5: compute the feature sets of every strategy from the current
    gold and write the years that changed. Incrementally, a set is recomputed
    from the first gold year whose file changed since it was saved (every
    year for a new set or new instruments), reading enough earlier bars for
    its longest window. Instruments no strategy uses any more stay in the set.

    Parameters
    ----------
    strategy_root : Path
        Folder of the strategy folders.
    rebuild : bool
        True to recompute every year of every set.

    Returns
    -------
    counts : dict of str to int
        Years written per {set}/v{version}. Empty if no strategy has features.

    Raises
    ------
    ValueError
        If a features block is not allowed or two strategies disagree.
        If the definition of a saved set changed without a new version.
    """

    sets = collect_feature_sets(strategy_root)
    if not sets:
        return {}

    # Under the gold's write lock, so the gold does not change halfway
    counts = {}
    with gold_lock("data_update_feature"):
        gold_etags = {storage.storage_key(f): e for f, e in
                      storage.file_etags(paths.GOLD_DIR / "daily_bar", "year=*/*.parquet").items()}
        if not gold_etags:
            return {}
        gold_years = {k: int(k.split("/")[-2].removeprefix("year=")) for k in gold_etags}
        for (name, version), wanted in sets.items():
            key = f"{name}/v{version}"

            # Saved definition and instruments, and the first year to recompute
            if rebuild:
                saved, definitions, _ = _read_set(name, version)
                record, instruments = None, set(saved["instrument_id"]) if len(saved) else set()
            else:
                record = _last_record(name, version)
                definitions = [record["values"]] if record is not None else []
                instruments = set(record.get("instruments", [])) if record is not None else set()
            if any(d != wanted["values"] for d in definitions):
                raise ValueError(f"feature set {name} v{version} is saved with another definition; use a new version")
            since = _first_changed_year(record, wanted["instruments"], gold_etags)
            if since is None:
                counts[key] = 0
                continue
            if record is not None and "instruments" not in record:
                saved, _, _ = _read_set(name, version)
                instruments |= set(saved["instrument_id"]) if len(saved) else set()
            instruments |= wanted["instruments"]

            # Bars from enough years before `since` for the longest window
            window = max(d["window"] for d in wanted["values"].values()) + 1
            first = since - -(-window // SESSIONS_PER_YEAR)
            gold, _ = read_table("daily_bar", range(first, max(gold_years.values()) + 1))
            bars = as_of_rows(gold, None) if len(gold) else gold
            if bars.empty:
                counts[key] = 0
                continue
            rows = compute_features(bars[bars["instrument_id"].isin(instruments)], wanted["values"])
            rows = rows[rows["timestamp"].dt.year >= since]
            years = rows["timestamp"].dt.year
            counts[key] = sum(
                _write_year(rows[years == year].reset_index(drop=True), name, version, int(year), wanted["values"],
                            sorted(k for k, y in gold_years.items() if y <= year),
                            {k: e for k, e in gold_etags.items() if gold_years[k] <= year}, sorted(instruments))
                for year in sorted(years.unique()))

    return counts

# %%
# Read

# Saved features of some daily bars
def read_features(settings, bars, as_of):
    """
    Saved features of the same instruments and sessions as `bars`. The data
    update runs once a night, so a bar after an instrument's last saved one
    (today's bar so far, or a failed update) takes the last saved values.

    Parameters
    ----------
    settings : dict
        Output of feature_settings.
    bars : pd.DataFrame
        DailyBar rows read for the strategy. Index = row number, Columns =
        instrument_id, timestamp, others.
    as_of : pd.Timestamp
        UTC time the gold was read.

    Returns
    -------
    features : pd.DataFrame
        Feature values. Index = row number, Columns = instrument_id,
        timestamp, features.
    inputs : list of dict
        Files read: key relative to data/ and version_id.
    notes : list of str
        Instruments whose features end before their last closed session.

    Raises
    ------
    ValueError
        If the saved definition differs from `settings`.
        If an instrument has no saved features.
    """

    name, version = settings["set"], settings["version"]
    saved, definitions, inputs = _read_set(name, version, bars["timestamp"].dt.year.unique())
    if any(d != settings["values"] for d in definitions):
        raise ValueError(f"feature set {name} v{version} is saved with another definition; use a new version")
    columns = list(settings["values"])
    last_saved = saved.groupby("instrument_id")["timestamp"].max() if len(saved) else pd.Series(dtype=object)
    missing = sorted(set(bars["instrument_id"]) - set(last_saved.index))
    if missing:
        raise ValueError(f"feature set {name} v{version} has no rows of {', '.join(missing)}; run the data update")

    # Saved values, then the last ones for the bars after them
    rows = bars[KEY].merge(saved[[*KEY, *columns]], on=KEY, how="left")
    last_values = saved.sort_values("timestamp").drop_duplicates("instrument_id", keep="last").set_index("instrument_id")
    later = rows["timestamp"] > rows["instrument_id"].map(last_saved)
    rows.loc[later, columns] = last_values.loc[rows.loc[later, "instrument_id"], columns].to_numpy()

    # Closed sessions without their own features
    late = rows.loc[later & (rows["timestamp"] <= as_of), "instrument_id"].unique()
    notes = [f"{i}: features {name} v{version} end {last_saved[i]:%Y-%m-%d}, their last values are used"
             for i in sorted(late)]

    return rows, inputs, notes
