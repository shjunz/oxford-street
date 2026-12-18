"""
test_backtest_report.py - Unit tests of oxs.backtesting.backtest_report:
report file names and the PDF.
"""

# %%
# Imports
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

# The report draws with matplotlib (the live extra)
pytest.importorskip("matplotlib")

from oxs.backtesting.backtest_report import backtest_report_name, write_backtest_report  # noqa: E402

# %%
# Constants

# Sixty sessions of synthetic backtest returns
BT = pd.DataFrame({"strategy": np.random.default_rng(0).normal(0.0005, 0.01, 60),
                   "benchmark": np.random.default_rng(1).normal(0.0003, 0.01, 60), "turnover": 0.0},
                  index=pd.bdate_range("2026-09-01", periods=60))

# %%
# File Name

def test_name_without_oos():
    """
    An embargo reaching the last session leaves only the IS span in the name.
    """

    name = backtest_report_name("2026-12-14T1445", BT, {"is_end": "2026-10-30", "embargo_sessions": 100})
    assert name == "2026-12-14T1445-backtest_IS-20260901-20261030.pdf"

def test_name_uses_round_key():
    """
    The name starts with whatever round key is given (session and slot).
    """

    assert backtest_report_name("2026-12-14T0900", BT, None).startswith("2026-12-14T0900-backtest_FULL-20260901-")

# %%
# PDF

@pytest.mark.parametrize("split", [None, {"is_end": "2026-10-15", "embargo_sessions": 5}])
def test_write_backtest_report(tmp_path, split):
    """
    The report is a PDF at the given path, with or without a split.
    """

    strategy = SimpleNamespace(name="demo", config={"rebalance": {"days": "M"}, "split": split})
    path = write_backtest_report(tmp_path / "report.pdf", strategy, BT)
    assert path == tmp_path / "report.pdf"
    assert path.read_bytes()[:5] == b"%PDF-"
