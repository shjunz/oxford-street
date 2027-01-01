"""
example_fund.py - A small backtest fund in a temporary folder, for the unit and integration tests of oxs.fund.
"""

# %%
# Imports
import shutil

import numpy as np
import pandas as pd
import pytest

from oxs.fund import fund_files
from oxs.strategy_loader import loader

# %%
# Fixtures

# The example fund on 300 invented sessions
@pytest.fixture
def fund_root(tmp_path, monkeypatch):
    """
    fund_record/fund_example with the committed inputs and strategy/strategy_example/records with invented returns from 2024-07-01 on.

    Returns
    -------
    root : Path
        The temporary fund folder; fund_files.FUND_ROOT points at it.
    """
    root = tmp_path / "fund_record"
    shutil.copytree(fund_files.FUND_ROOT / "fund_example", root / "fund_example", ignore=shutil.ignore_patterns("records"))
    days = pd.bdate_range("2024-07-01", periods=480)
    returns = np.random.default_rng(7).normal(0.0004, 0.008, len(days))
    records = tmp_path / "strategy" / "strategy_example" / "records"
    records.mkdir(parents=True)
    pd.DataFrame({"session": days, "strategy": returns}).to_csv(records / "backtest-returns.csv", index=False)
    monkeypatch.setattr(fund_files, "FUND_ROOT", root)
    monkeypatch.setattr(loader, "STRATEGY_ROOT", tmp_path / "strategy")

    return root
