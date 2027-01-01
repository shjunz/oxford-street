"""
security.py - The SSM connection settings of oxs-identity.
"""

# The design is I5 (docs/3_architecture/Infra_architecture/I5_Security/).
#
# Two kinds of values are put in by hand once, so they are never in git:
#     /oxs/ibkr/{MODE}_TWS_USERID, _TWS_PASSWORD   SecureString, the IBKR login per trading mode
#                                                   (AD-56: ib-gateway reads the pair of trading_mode)
#     /oxs/ibkr/IBKR_{ACCOUNT}_ACCOUNT_ID           the paper account id DU..., one per account
# CloudFormation cannot create SecureString parameters, and the ACCOUNT_ID parameters are not
# in the template either, so a deploy never overwrites them.

# %%
# Imports
from aws_cdk import aws_ssm as ssm

from deploy_config import GATEWAY_HOST, ssm_name

# %%
# Connection settings
def build(stack, env_config):
    """
    Connection settings that are not secret, one set per account (AD-9); ACCOUNT_ID is by hand.

    Parameters
    ----------
    stack : cdk.Stack
        Stack the parameters go into: oxs-identity.
    env_config : Environment
        Settings of the environment: client_id_base gives the accounts, gateway_port the port.

    Returns
    -------
    None
    """

    for account, base in sorted(env_config.client_id_base.items()):
        values = {"HOST": GATEWAY_HOST, "PORT": str(env_config.gateway_port), "CLIENT_ID": str(base)}
        for key, value in values.items():
            ssm.StringParameter(stack, f"{account}{key}", parameter_name=ssm_name(account, key),
                                string_value=value, tier=ssm.ParameterTier.STANDARD)
