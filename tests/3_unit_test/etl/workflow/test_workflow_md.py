"""
test_workflow_md.py - Unit tests of oxs.etl.workflow.workflow_md: the nightly
IBKR data update entry point and its command line.
"""

# %%
# Imports
from datetime import date

import pytest

from oxs.etl.workflow import workflow_md

# The downloads build ib_async contracts
pytest.importorskip("ib_async")

# %%
# Data Update

def test_data_update_without_products(data_dir):
    """
    No product anywhere: the nightly update refuses to run.
    """

    with pytest.raises(ValueError, match="no CONTFUT"):
        workflow_md.data_update_ibkr("TEST")

# %%
# Command Line

def test_main_parses_products(monkeypatch):
    """
    --products SYMBOL:EXCHANGE,... and --rebuild reach data_update_ibkr.
    """

    seen = {}
    monkeypatch.setattr(workflow_md, "data_update_ibkr", lambda account, products, start, rebuild: seen.update(
        account=account, products=products, start=start, rebuild=rebuild))
    workflow_md.main(["--account", "TEST", "--products", "MES:CME,N225M:OSE.JPN", "--start", "2024-01-02",
                   "--rebuild"])
    assert seen == {"account": "TEST", "products": [("MES", "CME"), ("N225M", "OSE.JPN")],
                    "start": date(2024, 1, 2), "rebuild": True}

def test_main_defaults(monkeypatch):
    """
    Without --products the strategies' universes are used, loaded incrementally.
    """

    seen = {}
    monkeypatch.setattr(workflow_md, "data_update_ibkr", lambda account, products, start, rebuild: seen.update(
        products=products, start=start, rebuild=rebuild))
    workflow_md.main(["--account", "TEST"])
    assert seen["products"] is None and seen["rebuild"] is False and seen["start"] == workflow_md.DEFAULT_START

def test_main_no_download_never_connects(monkeypatch):
    """
    --no-download replays bronze without an account and never runs the download.
    """

    calls = []
    monkeypatch.setattr(workflow_md, "data_update_ibkr", lambda *args, **kwargs: calls.append("download"))
    monkeypatch.setattr(workflow_md, "replay_bronze", lambda: calls.append("replay"))
    workflow_md.main(["--no-download"])
    assert calls == ["replay"]

@pytest.mark.parametrize("argv", [[], ["--no-download", "--products", "MES:CME"], ["--no-download", "--start", "2024-01-02"]])
def test_main_refuses_unclear_options(argv):
    """
    A download needs an account; a replay takes neither products nor a start.
    """

    with pytest.raises(SystemExit, match="2"):
        workflow_md.main(argv)
