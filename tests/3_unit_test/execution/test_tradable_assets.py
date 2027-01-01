"""
test_tradable_assets.py - Unit tests of oxs.execution.tradable_assets: which
target weights can be traded.
"""

# %%
# Imports
import numpy as np
import pandas as pd

from oxs.execution import execution_remove_invalid_assets
from oxs.execution.tradable_assets import DUST_WEIGHT
from oxs.live.brokers import AssetInfo

# %%
# Constants

# Broker permissions
OK = AssetInfo(True, True, True)
NO_SHORT = AssetInfo(True, False, True)
NO_BORROW = AssetInfo(True, True, False)

# %%
# Targets

def test_dust_and_nan_are_dropped_silently():
    """
    NaN and weights below DUST_WEIGHT are dropped without a note.
    """

    weights = pd.Series({"A": np.nan, "B": DUST_WEIGHT / 2, "C": -DUST_WEIGHT / 2, "D": 0.3})
    targets, notes = execution_remove_invalid_assets(weights, {k: OK for k in "ABCD"}, allow_shorts=True)
    assert targets == {"D": 0.3} and notes == []

def test_member_without_permissions_is_not_tradable():
    """
    A member the broker returned nothing for counts as not tradable.
    """

    targets, notes = execution_remove_invalid_assets(pd.Series({"A": 0.2}), {}, allow_shorts=False)
    assert targets == {} and notes == ["A: not tradable at the broker, target set to 0"]

def test_shorts_need_permission_and_borrow():
    """
    A short is kept only if shorts are allowed and the contract is shortable
    and easy to borrow; longs ignore those flags.
    """

    weights = pd.Series({"A": -0.2, "B": -0.2, "C": -0.2, "D": 0.2})
    assets = {"A": OK, "B": NO_SHORT, "C": NO_BORROW, "D": NO_SHORT}
    targets, notes = execution_remove_invalid_assets(weights, assets, allow_shorts=True)
    assert targets == {"A": -0.2, "D": 0.2}
    assert notes == ["B: short not allowed or not borrowable, target set to 0",
                     "C: short not allowed or not borrowable, target set to 0"]

def test_weights_come_back_as_floats():
    """
    Integer and numpy weights come back as Python floats.
    """

    targets, _ = execution_remove_invalid_assets(pd.Series({"A": np.float32(0.5), "B": 1}), {"A": OK, "B": OK}, False)
    assert all(type(w) is float for w in targets.values())
