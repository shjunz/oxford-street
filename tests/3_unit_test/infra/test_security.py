"""
test_security.py - Unit tests of infra/security.py: the SSM connection settings of I5.
"""

# %%
# Connection settings

def test_connection_settings_but_not_the_account_id(identity, resources):
    """
    HOST, PORT and CLIENT_ID per account; ACCOUNT_ID is put in by hand and not in the template.
    """

    params = {p["Properties"]["Name"]: p["Properties"]["Value"]
              for p in resources(identity, "AWS::SSM::Parameter").values()}
    assert params == {
        "/oxs/ibkr/IBKR_DEMO_HOST": "ib-gateway.oxs.local", "/oxs/ibkr/IBKR_DEMO_PORT": "4004",
        "/oxs/ibkr/IBKR_DEMO_CLIENT_ID": "10",
        "/oxs/ibkr/IBKR_OTHER_HOST": "ib-gateway.oxs.local", "/oxs/ibkr/IBKR_OTHER_PORT": "4004",
        "/oxs/ibkr/IBKR_OTHER_CLIENT_ID": "20",
    }

def test_logins_are_not_in_the_template(identity, resources):
    """
    The IBKR logins are SecureString parameters put in by hand: no secret, no TWS_* parameter (AD-9).
    """

    assert resources(identity, "AWS::SecretsManager::Secret") == {}
    names = [p["Properties"]["Name"] for p in resources(identity, "AWS::SSM::Parameter").values()]
    assert not [n for n in names if "TWS_" in n]
