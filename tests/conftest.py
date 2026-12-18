"""
conftest.py - Fixtures shared by the unit, integration and functional tests.
"""

# Tests never touch <repo>/data or strategy/*/records: data_dir moves every
# data path to a temporary folder.
#
# Run from the repository root (the live extra brings ib_async and matplotlib):
#     uv run --extra dev --extra live pytest tests/
#     uv run --extra dev --extra live pytest tests/unit_test

# %%
# Imports
from datetime import datetime

import pytest

# %%
# Data Folder

# Temporary data folder in place of <repo>/data
@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """
    Point every module that reads or writes the data folder at
    tmp_path/data, with an empty strategy folder at tmp_path/strategy.

    Returns
    -------
    root : Path
        The temporary data folder.
    """

    from oxs.etl import gold, paths
    from oxs.etl.provider.ibkr import extract, pipeline

    root = tmp_path / "data"
    providers, gold_dir = root / "providers", root / "gold"
    lock = gold_dir / "_meta" / "lock"
    for module, values in ((paths, {"DATA_DIR": root, "PROVIDERS_DIR": providers, "GOLD_DIR": gold_dir,
                                    "GOLD_LOCK": lock}),
                           (gold, {"DATA_DIR": root, "GOLD_DIR": gold_dir, "GOLD_LOCK": lock}),
                           (extract, {"PROVIDERS_DIR": providers}),
                           (pipeline, {"PROVIDERS_DIR": providers, "STRATEGY_ROOT": tmp_path / "strategy"})):
        for name, value in values.items():
            monkeypatch.setattr(module, name, value)

    return root

# %%
# Download Clock

# Download time written into each DownloadRecord
@pytest.fixture
def download_clock(monkeypatch):
    """
    Fix the downloaded_at time extract.py writes into each DownloadRecord.

    Returns
    -------
    set_time : callable
        set_time(moment) makes every later download happen at `moment`, a
        time zone aware datetime.
    """

    from oxs.etl.provider.ibkr import extract

    class Frozen(datetime):
        moment = None

        @classmethod
        def now(cls, tz=None):
            return cls.moment

    def set_time(moment):
        Frozen.moment = moment

    monkeypatch.setattr(extract, "datetime", Frozen)

    return set_time
