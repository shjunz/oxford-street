'''
tradable_assets.py - execution_remove_invalid_assets: drop NaN, dust,
untradable contracts and disallowed shorts from the target weights.
'''

# %%
# Constants

# Weights smaller than this are treated as 0
DUST_WEIGHT = 1e-6

# %%
# Targets

# Tradable target weights
def execution_remove_invalid_assets(weights, assets, allow_shorts):
    """
    Drop NaN, dust, members whose trade contract cannot be traded, and
    disallowed shorts from the target weights.

    Parameters
    ----------
    weights : pd.Series
        Target weight per universe member.
    assets : dict of str to AssetInfo
        Broker permissions of each member's trade contract.
    allow_shorts : bool
        config.yaml paper.limits allow_shorts.

    Returns
    -------
    targets : dict of str to float
        Weights that can be traded.
    notes : list of str
        One line per dropped member.

    Examples
    --------
    >>> import pandas as pd
    >>> from oxs.broker_interface import AssetInfo
    >>> ok, expired = AssetInfo(True, True, True), AssetInfo(False, False, False)
    >>> assets = {"CONTFUT:MES:CME": ok, "CONTFUT:MNQ:CME": expired, "CONTFUT:MGC:COMEX": ok}
    >>> weights = pd.Series({"CONTFUT:MES:CME": 0.6, "CONTFUT:MNQ:CME": 0.2,
    ...                      "CONTFUT:MGC:COMEX": -0.2, "CONTFUT:MCL:NYMEX": float("nan")})
    >>> targets, notes = execution_remove_invalid_assets(weights, assets, allow_shorts=False)
    >>> targets
    {'CONTFUT:MES:CME': 0.6}
    >>> notes
    ['CONTFUT:MNQ:CME: not tradable at the broker, target set to 0', 'CONTFUT:MGC:COMEX: short not allowed or not borrowable, target set to 0']
    """

    targets, notes = {}, []
    for member, w in weights.dropna().items():
        w = float(w)

        # Dust
        if abs(w) < DUST_WEIGHT:
            continue

        # Not tradable at the broker
        info = assets.get(member)
        if info is None or not info.tradable:
            notes.append(f"{member}: not tradable at the broker, target set to 0")
            continue

        # Short not allowed or not borrowable
        if w < 0 and not (allow_shorts and info.shortable and info.easy_to_borrow):
            notes.append(f"{member}: short not allowed or not borrowable, target set to 0")
            continue

        targets[member] = w

    return targets, notes
