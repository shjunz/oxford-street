"""
conftest.py - Fixtures shared by the unit, integration and end-to-end tests.
"""

# Tests never touch <repo>/data or strategy/*/records: data_dir moves every
# data path to a temporary folder.
#
# Run from the repository root (the live extra brings ib_async and matplotlib):
#     uv run --extra dev --extra live pytest tests/
#     uv run --extra dev --extra live pytest tests/3_unit_test

# %%
# Imports
from datetime import datetime

import pytest

from tests.example_fund import fund_root  # noqa: F401 (fixture of the unit and integration tests of oxs.fund)

# %%
# Storage Backend

# Local files in every test, whatever the environment says
@pytest.fixture(autouse=True)
def local_storage(tmp_path, monkeypatch):
    """
    Turn the S3 backend off, so no test reaches a real bucket, and keep the
    account locks and fences (accounts/) in the test's temporary folder.
    """

    from oxs.runtime import storage, task

    monkeypatch.setattr(storage, "BUCKET", None)
    monkeypatch.setattr(task, "account_folder", lambda account: tmp_path / "accounts" / account)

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

    from oxs.etl import copy_local, gold, paths
    from oxs.etl.extraction.market import extract_market
    from oxs.etl.extraction.market.ibkr import extract_ibkr
    from oxs.etl.extraction.news import extract_news
    from oxs.etl.transform.market import transform_market
    from oxs.agent_hypothesis import review, workflow_hy
    from oxs.runtime import storage

    root = tmp_path / "data"
    providers, gold_dir = root / "providers", root / "gold"
    lock = gold_dir / "_meta" / "lock"
    hypothesis_dir, review_dir = root / "research" / "hypothesis", root / "research" / "hypothesis_review"
    for module, values in ((paths, {"DATA_DIR": root, "PROVIDERS_DIR": providers, "GOLD_DIR": gold_dir,
                                    "GOLD_LOCK": lock, "FEATURE_DIR": root / "feature",
                                    "RESEARCH_DIR": root / "research", "NEWS_DIR": root / "research" / "news",
                                    "HYPOTHESIS_DIR": hypothesis_dir, "HYPOTHESIS_REVIEW_DIR": review_dir}),
                           (extract_news, {"NEWS_DIR": root / "research" / "news"}),
                           (workflow_hy, {"HYPOTHESIS_DIR": hypothesis_dir, "HYPOTHESIS_REVIEW_DIR": review_dir}),
                           (review, {"HYPOTHESIS_DIR": hypothesis_dir}),
                           (storage, {"DATA_DIR": root}),
                           (gold, {"DATA_DIR": root, "GOLD_DIR": gold_dir, "GOLD_LOCK": lock}),
                           (copy_local, {"PROVIDERS_DIR": providers, "GOLD_DIR": gold_dir}),
                           (extract_ibkr, {"PROVIDERS_DIR": providers}),
                           (transform_market, {"PROVIDERS_DIR": providers}),
                           (extract_market, {"STRATEGY_ROOT": tmp_path / "strategy"})):
        for name, value in values.items():
            monkeypatch.setattr(module, name, value)

    return root

# %%
# S3 Bucket

# In-memory S3 as the storage backend
@pytest.fixture
def s3(data_dir, monkeypatch):
    """
    Turn the S3 backend on with an empty versioned bucket that only exists in
    memory (moto), and the temporary folders of data_dir.

    Returns
    -------
    store : storage.S3Store
        Store of the bucket.
    """

    pytest.importorskip("moto")
    from moto import mock_aws

    from oxs.runtime import storage

    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("OXS_GIT_SHA", "3eaab8d")
    with mock_aws():
        import boto3

        client = boto3.client("s3")
        client.create_bucket(Bucket="oxs-test")
        client.put_bucket_versioning(Bucket="oxs-test", VersioningConfiguration={"Status": "Enabled"})
        monkeypatch.setattr(storage, "BUCKET", "oxs-test")
        storage._store.cache_clear()
        yield storage.s3_store()
        storage._store.cache_clear()

# %%
# Download Clock

# Download time written into each DownloadRecord
@pytest.fixture
def download_clock(monkeypatch):
    """
    Fix the downloaded_at time extract_ibkr.py writes into each DownloadRecord.

    Returns
    -------
    set_time : callable
        set_time(moment) makes every later download happen at `moment`, a
        time zone aware datetime.
    """

    from oxs.etl.extraction.market.ibkr import extract_ibkr

    class Frozen(datetime):
        moment = None

        # The frozen time
        @classmethod
        def now(cls, tz=None):
            return cls.moment

    # Move the frozen time
    def set_time(moment):
        Frozen.moment = moment

    monkeypatch.setattr(extract_ibkr, "datetime", Frozen)

    return set_time
