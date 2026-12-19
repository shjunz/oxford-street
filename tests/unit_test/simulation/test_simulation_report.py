"""
test_simulation_report.py - Unit tests of oxs.simulation.simulation_report:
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

from oxs.simulation.simulation_report import backtest_report_name, write_backtest_report  # noqa: E402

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

    name = backtest_report_name("2026-12-11", BT, {"is_end": "2026-10-30", "embargo_sessions": 100})
    assert name == "2026-12-11-backtest_IS-20260901-20261030.pdf"

def test_name_uses_round_key():
    """
    The name starts with whatever round key is given (session and slot).
    """

    assert backtest_report_name("2026-12-11", BT, None).startswith("2026-12-11-backtest_FULL-20260901-")

# %%
# PDF

@pytest.mark.parametrize("split", [None, {"is_end": "2026-10-15", "embargo_sessions": 5}])
def test_write_backtest_report(tmp_path, split):
    """
    The report is a PDF at the given path, with or without a split.
    """

    strategy = SimpleNamespace(name="demo", config={"rebalance": {"days": "M"}, "split": split},
                               paper={})
    path = write_backtest_report(tmp_path / "report.pdf", strategy, BT)
    assert path == tmp_path / "report.pdf"
    assert path.read_bytes()[:5] == b"%PDF-"

@pytest.mark.parametrize("paper, fill", [({}, "filled at the t+1 open"),
                                         ({"order_type": "market"}, "filled at the t+1 open"),
                                         ({"order_type": "moc"}, "filled at the t+1 close"),
                                         ({"order_type": "limit"}, "filled at the limit price on t+1")])
def test_title_names_the_fill_price(tmp_path, monkeypatch, paper, fill):
    """
    The title states the fill price of paper.order_type (market by default).
    """

    titles = []
    monkeypatch.setattr("matplotlib.figure.Figure.suptitle", lambda self, text, **kwargs: titles.append(text))
    strategy = SimpleNamespace(name="demo", config={"rebalance": {"days": "M"}, "split": None}, paper=paper)
    write_backtest_report(tmp_path / "report.pdf", strategy, BT)
    assert len(titles) == 1 and fill in titles[0]
