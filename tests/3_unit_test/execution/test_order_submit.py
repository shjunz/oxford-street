"""
test_order_submit.py - Unit tests of oxs.execution.order_submit: the submit
gate and sending orders once, with retries.
"""

# %%
# Imports
from datetime import datetime
from types import SimpleNamespace

import pytest

from oxs.broker_interface import CheckedOrders
from oxs.execution import execution_submit, execution_submit_gate, order_submit
from oxs.live.brokers import OrderIntent, OrderRecord
from tests.fakes import CT

# %%
# Constants

# Session close and a time 10 minutes before it
CLOSE = datetime(2026, 12, 14, 16, 0, tzinfo=CT)
LATE = datetime(2026, 12, 14, 15, 50, tzinfo=CT)

# Since time for already-sent orders
SINCE = datetime(2026, 12, 11, tzinfo=CT)

# %%
# Helpers

# Market clock
def _clock(now, is_open=True):
    """
    A clock at `now` closing at CLOSE.
    """

    return SimpleNamespace(timestamp=now, is_open=is_open, next_close=CLOSE)

# One order
def _order(symbol):
    """
    A one-contract buy of strategy "demo", round 2026-12-14T1445.
    """

    return OrderIntent("1", symbol, "buy", 1, f"demo-2026-12-14T1445-{symbol}-open", 0.3, "open", 5.0)

# Orders that passed the pre-trade checks
def _checked(*orders, order_type="market"):
    """
    CheckedOrders of some orders, as risk_approve_orders gives them.
    """

    return CheckedOrders(orders, order_type)

# Broker answering from scripts
class ScriptedBroker:
    """
    Broker whose submit and orders_with_prefix answer from lists, one item
    per call; an exception item is raised.

    Parameters
    ----------
    submits : list
        Status or exception per submit call.
    lookups : list
        List of client_order_ids, or an exception, per orders_with_prefix call.
    """

    def __init__(self, submits, lookups):
        self.submits, self.lookups = list(submits), list(lookups)
        self.sent = []

    def submit(self, order, order_type):
        """
        Record the order and give the next answer; an exception is raised.
        """

        self.sent.append((order.client_order_id, order_type))
        answer = self.submits.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def orders_with_prefix(self, prefix, since):
        """
        The next set of orders the broker knows; an exception is raised.
        """

        answer = self.lookups.pop(0) if self.lookups else []
        if isinstance(answer, Exception):
            raise answer
        return [SimpleNamespace(client_order_id=c, status="new") for c in answer]

# No waiting between retries
@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    """
    Record the waits instead of sleeping.

    Returns
    -------
    waits : list of float
        Seconds of each wait.
    """

    waits = []
    monkeypatch.setattr(order_submit.time, "sleep", waits.append)

    return waits

# %%
# Gate

def test_gate_market_closed():
    """
    A closed market blocks any order type; the MOC cut-off is not checked then.
    """

    assert execution_submit_gate({"enabled": True, "order_type": "moc"}, _clock(LATE, is_open=False)) == \
        ["market is closed"]

def test_gate_moc_default_cutoff():
    """
    Without moc_cutoff_minutes, MOC orders need 15 minutes before the close.
    """

    assert execution_submit_gate({"enabled": True, "order_type": "moc"}, _clock(LATE)) == \
        ["only 10 min to the close; MOC cut-off buffer is 15 min"]
    assert execution_submit_gate({"enabled": True, "order_type": "moc", "moc_cutoff_minutes": 5}, _clock(LATE)) == []

def test_gate_limit_orders_have_no_cutoff():
    """
    Limit orders, like market orders, can go out up to the close.
    """

    assert execution_submit_gate({"enabled": True, "order_type": "limit"}, _clock(LATE)) == []

# %%
# Submit

def test_submit_refuses_unchecked_orders():
    """
    Orders that skipped risk_approve_orders are refused before the broker is asked anything.
    """

    broker = ScriptedBroker(["accepted"], [[]])
    with pytest.raises(TypeError, match="takes CheckedOrders from risk_approve_orders, not list"):
        execution_submit(broker, [_order("MESZ6")], "demo-", SINCE)
    assert broker.sent == [] and broker.lookups == [[]]

def test_submit_passes_order_type():
    """
    Each order is sent once with the strategy's order type.
    """

    broker = ScriptedBroker(["accepted", "accepted"], [[]])
    checked = _checked(_order("MESZ6"), _order("MGCG7"), order_type="limit")
    out = execution_submit(broker, checked, "demo-2026-12-14T1445-", SINCE)
    assert broker.sent == [("demo-2026-12-14T1445-MESZ6-open", "limit"), ("demo-2026-12-14T1445-MGCG7-open", "limit")]
    assert [x["status"] for x in out] == ["accepted", "accepted"]

def test_submit_retries_until_exhausted(no_sleep):
    """
    Temporary errors are retried `retries` times, waiting retry_seconds
    each time, then the order is reported rejected.
    """

    broker = ScriptedBroker([TimeoutError("t1"), ConnectionError("c2"), TimeoutError("t3")], [[], [], []])
    [out] = execution_submit(broker, _checked(_order("MESZ6")), "demo-", SINCE, retries=2, retry_seconds=5)
    assert out["status"] == "rejected: t3" and len(broker.sent) == 3
    assert no_sleep == [5.0, 5.0]

def test_submit_other_errors_are_not_retried():
    """
    A rejection that is not temporary is reported at once and the next
    order is still sent.
    """

    broker = ScriptedBroker([RuntimeError("201 Order rejected"), "accepted"], [[]])
    out = execution_submit(broker, _checked(_order("MESZ6"), _order("MGCG7")), "demo-", SINCE, retries=3)
    assert [x["status"] for x in out] == ["rejected: 201 Order rejected", "accepted"]
    assert len(broker.sent) == 2

def test_submit_unanswered_lookup_skips_that_attempt():
    """
    If the broker cannot say whether the order arrived, that attempt sends
    nothing; a later attempt that finds the order does not send it again.
    """

    order = _order("MESZ6")
    broker = ScriptedBroker([TimeoutError("t1")], [[], TimeoutError("lookup"), [order.client_order_id]])
    [out] = execution_submit(broker, _checked(order), "demo-", SINCE, retries=2)
    assert out["status"] == "new" and len(broker.sent) == 1

def test_submit_unanswered_lookup_on_last_attempt():
    """
    An unanswered lookup on the last attempt reports the order rejected,
    without a second send.
    """

    broker = ScriptedBroker([TimeoutError("t1")], [[], TimeoutError("lookup")])
    [out] = execution_submit(broker, _checked(_order("MESZ6")), "demo-", SINCE, retries=1)
    assert out["status"] == "rejected: lookup" and len(broker.sent) == 1

# %%
# Running a Slot Again

# An order the first run of the slot sent
def _sent(symbol, status, filled=0.0, instrument_id="1", reason="open"):
    """
    OrderRecord of 5 contracts in the round of _order.
    """

    return OrderRecord(f"demo-2026-12-14T1445-{symbol}-{reason}", symbol, "buy", 5.0, filled, None, status, None,
                       instrument_id=instrument_id)

# Broker that already has some orders
def _holding(*orders):
    """
    ScriptedBroker accepting one order, whose lookups return `orders`.
    """

    broker = ScriptedBroker(["accepted"], [])
    broker.orders_with_prefix = lambda prefix, since: list(orders)

    return broker

@pytest.mark.parametrize("status", ["rejected", "canceled", "expired"])
def test_failed_order_is_sent_again(status):
    """
    An order that ended without any fill is sent again under the same id.
    """

    broker = _holding(_sent("MESH7", status))
    out = execution_submit(broker, _checked(_order("MESH7")), "demo-", SINCE)
    assert out == [{"client_order_id": "demo-2026-12-14T1445-MESH7-open", "status": "accepted"}]
    assert len(broker.sent) == 1

@pytest.mark.parametrize("status, filled", [("new", 0.0), ("pending_new", 0.0), ("filled", 5.0), ("canceled", 2.0)])
def test_live_or_filled_order_is_not_sent_again(status, filled):
    """
    The same id is skipped if the order is open or filled, also in part.
    """

    broker = _holding(_sent("MESH7", status, filled))
    assert execution_submit(broker, _checked(_order("MESH7")), "demo-", SINCE)[0]["status"] == "already_present"
    assert broker.sent == []

def test_rest_of_a_partly_filled_order_is_not_sent_twice():
    """
    After a partial fill the plan gives an "adjust" order with a new id; it
    waits while the first order is still open, and is sent once it is
    cancelled.
    """

    rest = OrderIntent("1", "MESH7", "buy", 3, "demo-2026-12-14T1445-MESH7-adjust", 0.3, "adjust", 5.0)
    broker = _holding(_sent("MESH7", "partially_filled", 2.0))
    assert execution_submit(broker, _checked(rest), "demo-", SINCE) == [
        {"client_order_id": rest.client_order_id, "status": "already_present: demo-2026-12-14T1445-MESH7-open"}]
    assert broker.sent == []
    broker = _holding(_sent("MESH7", "canceled", 2.0))
    assert execution_submit(broker, _checked(rest), "demo-", SINCE)[0]["status"] == "accepted"

def test_open_order_on_another_contract_does_not_block():
    """
    Only an open order on the same contract holds an order back.
    """

    broker = _holding(_sent("MGCG7", "new", instrument_id="2"))
    assert execution_submit(broker, _checked(_order("MESH7")), "demo-", SINCE)[0]["status"] == "accepted"

def test_retry_ignores_the_earlier_rejection(no_sleep):
    """
    A dropped connection while sending a rejected order again: the old
    rejection in the ledger does not count as the new order having arrived.
    """

    broker = _holding(_sent("MESH7", "rejected"))
    broker.submits = [ConnectionError("socket closed"), "accepted"]
    assert execution_submit(broker, _checked(_order("MESH7")), "demo-", SINCE, retries=1)[0]["status"] == "accepted"
    assert len(broker.sent) == 2
