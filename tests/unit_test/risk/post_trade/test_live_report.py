"""
test_live_report.py - Unit tests of oxs.risk.post_trade.live_report: the
live trading PDF.
"""

# %%
# Imports
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from oxs.risk import risk_fills

# The report draws with matplotlib (the live extra)
pytest.importorskip("matplotlib")

from oxs.risk.post_trade.live_report import write_live_report  # noqa: E402

# %%
# PDF

@pytest.mark.parametrize("compared", [20, 12, 1, 0])
def test_write_live_report_futures_orders(tmp_path, compared):
    """
    The live report is written for futures orders, including one without a
    fill, whether the saved backtest covers all, some or none of the sessions.
    """

    cmp = pd.DataFrame(np.random.default_rng(0).normal(0.0005, 0.01, (20, 3)),
                       index=pd.bdate_range("2026-11-16", periods=20), columns=["live", "backtest", "benchmark"])
    cmp.iloc[compared:, 1:] = np.nan
    orders = [SimpleNamespace(client_order_id="demo-2026-12-14T1445-MESH7-open", side="buy", symbol="MESH7",
                              instrument_id="1003", multiplier=5.0, qty=5, filled_qty=5, filled_avg_price=6050.25,
                              status="filled"),
              SimpleNamespace(client_order_id="demo-2026-12-14T1445-MGCG7-open", side="sell", symbol="MGCG7",
                              instrument_id="1402", multiplier=10.0, qty=2, filled_qty=0, filled_avg_price=None,
                              status="canceled")]
    closes = pd.DataFrame({"1003": [6049.0], "1402": [2600.0]}, index=pd.to_datetime(["2026-12-14"]))
    strategy = SimpleNamespace(name="demo")
    path = write_live_report(tmp_path / "live.pdf", strategy, ["Live since 2026-11-16"], cmp,
                             risk_fills(orders, closes, "demo"))
    assert path.read_bytes()[:5] == b"%PDF-"
