"""
test_live_report.py - Unit tests of oxs.risk.post_trade.live_report: the
live trading PDF.
"""

# %%
# Imports
import re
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
    assert _pages(path) == 2

# Pages of a PDF matplotlib wrote
def _pages(path):
    """
    Number of page objects in the PDF at `path`.
    """

    return len(re.findall(rb"/Type\s*/Page[^s]", path.read_bytes()))

@pytest.mark.parametrize("held, equity", [(1, 300000.0), (20, 300000.0), (0, 300000.0), (1, None)])
def test_positions_page_is_added(tmp_path, held, equity):
    """
    With positions the report has the positions page after the returns page:
    for one contract, for more than fit (the rest summed in one row), for
    none, and without the equity.
    """

    cmp = pd.DataFrame(0.001, index=pd.bdate_range("2026-12-14", periods=5), columns=["live", "backtest", "benchmark"])
    cmp[["backtest", "benchmark"]] = np.nan
    order = SimpleNamespace(client_order_id="demo-2026-12-14T1445-MESH7-open", side="buy", symbol="MESH7",
                            instrument_id="1003", multiplier=5.0, qty=2, filled_qty=2, filled_avg_price=6050.25,
                            status="filled")
    closes = pd.DataFrame({"1003": [6049.0]}, index=pd.to_datetime(["2026-12-14"]))
    fills = [{"client_order_id": order.client_order_id, "commission": 1.24}]
    positions = pd.DataFrame([{"symbol": f"C{i}", "key": str(i), "qty": 2.0 - i % 2 * 4, "avg_price": 100.0 + i,
                               "close": 101.0 + i, "close_session": pd.Timestamp("2026-12-18"),
                               "multiplier": 5.0, "notional": 1000.0 - i, "weight": 0.003, "open_pnl": 10.0,
                               "commission": 1.24} for i in range(held)],
                             columns=["symbol", "key", "qty", "avg_price", "close", "close_session", "multiplier",
                                      "notional", "weight", "open_pnl", "commission"])
    pnl = pd.DataFrame({"position_pnl": 300.0, "trade_pnl": 0.0, "commission": 1.24, "pnl": 298.76,
                        "return": 0.001}, index=cmp.index)
    path = write_live_report(tmp_path / "live.pdf", SimpleNamespace(name="demo"), ["Live since 2026-12-14"], cmp,
                             risk_fills([order], closes, "demo", fills), positions=positions, pnl=pnl, equity=equity)
    assert _pages(path) == 3
