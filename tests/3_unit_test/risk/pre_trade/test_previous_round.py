"""
test_previous_round.py - Unit tests of oxs.risk.pre_trade.previous_round:
status of earlier orders, cancels and the check after them.
"""

# %%
# Imports
from datetime import date, datetime

from oxs.live.brokers import OrderRecord
from oxs.risk import risk_previous_round, risk_previous_round_check
from tests.fakes import CT

# %%
# Constants

# Since time for the earlier orders
SINCE = datetime(2026, 11, 1, tzinfo=CT)

# %%
# Helpers

# Broker holding some orders
class LedgerBroker:
    """
    Broker with a fixed list of orders; cancel_orders marks them canceled
    unless `stuck`.

    Parameters
    ----------
    orders : dict of str to tuple
        client_order_id -> (status, qty, filled_qty).
    stuck : bool
        True if cancels never take effect.
    """

    def __init__(self, orders, stuck=False):
        self.orders = dict(orders)
        self.stuck = stuck
        self.cancel_calls = []

    def orders_with_prefix(self, prefix, since):
        """
        Orders whose id starts with prefix.
        """

        return [OrderRecord(cid, "X", "buy", qty, filled, None, status, None)
                for cid, (status, qty, filled) in self.orders.items() if cid.startswith(prefix)]

    def cancel_orders(self, ids):
        """
        Record the cancel; the orders end as canceled unless stuck.
        """

        self.cancel_calls.append(list(ids))
        if not self.stuck:
            for cid in ids:
                status, qty, filled = self.orders[cid]
                self.orders[cid] = ("canceled", qty, filled)
        return list(ids)

# %%
# Previous Round

def test_no_earlier_orders():
    """
    Without earlier orders there is no round, nothing to cancel, and no failure.
    """

    broker = LedgerBroker({"demo-2026-12-14T1445-MESH7-open": ("new", 1.0, 0.0)})
    result = risk_previous_round(broker, "demo", "2026-12-14T1445", SINCE, cancel=True)
    assert result == {"round": None, "orders": 0, "unfilled_ratio": 0.0, "cancelled": [], "open": [], "cancel": True}
    assert broker.cancel_calls == [] and risk_previous_round_check(result) == []

def test_other_strategies_and_foreign_ids_ignored():
    """
    Orders of another strategy, or ids without a round (flatten orders), are
    not part of the previous round.
    """

    broker = LedgerBroker({"other-2026-12-11T1445-MESZ6-open": ("new", 1.0, 0.0),
                           "flatten-2026-12-11-MESZ6": ("new", 1.0, 0.0),
                           "demo-2026-12-11T1445-MESZ6-open": ("filled", 2.0, 2.0)})
    result = risk_previous_round(broker, "demo", "2026-12-14T1445", SINCE, cancel=True)
    assert result["round"] == "2026-12-11T1445" and result["orders"] == 1 and result["cancelled"] == []

def test_strategy_with_longer_name_is_not_ours():
    """
    Orders of a strategy named "demo-x" share the "demo-" prefix but are not
    part of demo's previous round and are never cancelled by it.
    """

    broker = LedgerBroker({"demo-x-2026-12-11T1445-MESZ6-open": ("new", 1.0, 0.0),
                           "demo-2026-12-11T1445-MESZ6-open": ("filled", 2.0, 2.0)})
    result = risk_previous_round(broker, "demo", "2026-12-14T1445", SINCE, cancel=True)
    assert result["orders"] == 1 and result["cancelled"] == [] and result["open"] == []
    assert broker.cancel_calls == []

def test_date_before_leaves_that_session_alone():
    """
    With a date as `before` (the performance command), orders of that
    session are left alone; earlier sessions, including ids from before
    slots, are reconciled.
    """

    broker = LedgerBroker({"demo-2026-12-11-MESZ6-open": ("new", 2.0, 1.0),
                           "demo-2026-12-14T0900-MESH7-open": ("new", 2.0, 0.0)})
    result = risk_previous_round(broker, "demo", date(2026, 12, 14), SINCE, cancel=True)
    assert result["round"] == "2026-12-11" and result["cancelled"] == ["demo-2026-12-11-MESZ6-open"]
    assert broker.orders["demo-2026-12-14T0900-MESH7-open"][0] == "new"

def test_unfilled_ratio_of_latest_round_only():
    """
    The unfilled ratio covers only the latest earlier round, and an overfill
    does not offset another order's shortfall.
    """

    broker = LedgerBroker({"demo-2026-12-11T1445-MESZ6-open": ("canceled", 10.0, 0.0),
                           "demo-2026-12-14T0900-MESH7-open": ("filled", 4.0, 5.0),
                           "demo-2026-12-14T0900-MGCG7-open": ("canceled", 4.0, 2.0)})
    result = risk_previous_round(broker, "demo", "2026-12-14T1445", SINCE, cancel=True)
    assert result["round"] == "2026-12-14T0900" and result["orders"] == 2
    assert result["unfilled_ratio"] == 0.25

def test_cancel_that_does_not_take_effect_fails_the_check():
    """
    An order still open after the cancel blocks the run.
    """

    broker = LedgerBroker({"demo-2026-12-14T0900-MESH7-open": ("partially_filled", 4.0, 1.0)}, stuck=True)
    result = risk_previous_round(broker, "demo", "2026-12-14T1445", SINCE, cancel=True)
    assert result["cancelled"] == ["demo-2026-12-14T0900-MESH7-open"]
    assert result["open"] == ["demo-2026-12-14T0900-MESH7-open"]
    assert risk_previous_round_check(result) == [
        "previous round: 1 order(s) still open after cancel: demo-2026-12-14T0900-MESH7-open"]

def test_every_open_status_is_cancelled():
    """
    Every status that can still fill is cancelled; final ones are not.
    """

    statuses = ["pending_new", "accepted", "new", "partially_filled", "held", "filled", "canceled", "rejected"]
    broker = LedgerBroker({f"demo-2026-12-11T1445-C{i}-open": (s, 1.0, 0.0) for i, s in enumerate(statuses)})
    result = risk_previous_round(broker, "demo", "2026-12-14T1445", SINCE, cancel=True)
    assert len(result["cancelled"]) == 5 and result["open"] == []

# %%
# Evening Slots

def test_evening_slot_comes_before_the_daytime_slots():
    """
    The 18:00 slot of a CME session is on the evening before: its open order
    is cancelled by the 09:00 run, and the 18:00 run leaves 09:00 alone.
    """

    evening, morning = "demo-2026-12-15T1800-MESH7-open", "demo-2026-12-15T0900-MESH7-adjust"
    cme = {"calendar": "CMES", "timezone": "America/Chicago"}
    broker = LedgerBroker({"demo-2026-12-14T1445-MESH7-open": ("filled", 1.0, 1.0), evening: ("new", 1.0, 0.0)})
    result = risk_previous_round(broker, "demo", "2026-12-15T0900", SINCE, cancel=True, **cme)
    assert result["round"] == "2026-12-15T1800" and result["cancelled"] == [evening] and result["open"] == []
    broker = LedgerBroker({morning: ("new", 1.0, 0.0)})
    assert risk_previous_round(broker, "demo", "2026-12-15T1800", SINCE, cancel=True, **cme)["round"] is None

def test_date_leaves_the_evening_slot_of_its_session_alone():
    """
    performance passes a session date: every slot of that session, the
    evening one included, is left alone.
    """

    broker = LedgerBroker({"demo-2026-12-15T1800-MESH7-open": ("new", 1.0, 0.0)})
    result = risk_previous_round(broker, "demo", date(2026, 12, 15), SINCE, cancel=True, calendar="CMES",
                                 timezone="America/Chicago")
    assert result["round"] is None and broker.cancel_calls == []
