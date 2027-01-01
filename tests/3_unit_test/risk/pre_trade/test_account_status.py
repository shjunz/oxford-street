"""
test_account_status.py - Unit tests of oxs.risk.pre_trade.account_status.
"""

# %%
# Imports
import pytest

from oxs.live.brokers import AccountState
from oxs.risk import risk_account

# %%
# Account

# An account in good standing with some changes
def _account(**changes):
    """
    Active, unblocked account with 100,000 USD equity, with `changes` applied.
    """

    fields = {"equity": 100_000.0, "buying_power": 200_000.0, "active": True, "trading_blocked": False,
              "account_blocked": False, "status": "ACTIVE", **changes}

    return AccountState(**fields)

@pytest.mark.parametrize("changes,failures", [
    ({}, []),
    ({"active": False, "status": "CLOSED"}, ["account status CLOSED"]),
    ({"trading_blocked": True}, ["account is blocked"]),
    ({"account_blocked": True}, ["account is blocked"]),
    ({"equity": 99_999.0}, ["capital 100,000 > account equity 99,999"]),
])
def test_risk_account(changes, failures):
    """
    Each problem gives its own failure; capital equal to equity is fine.
    """

    assert risk_account(_account(**changes), capital=100_000) == failures
