'''
weights.py - Target weights of this strategy, and limit prices for limit
orders. Fill in the body of compute (and of limit_prices if paper.order_type is
limit); keep their names and arguments. strategy_example/weights.py is a full
example.
'''

# %%
# Target Weights

# Target weights of every session
def compute(data, params):
    """
    Target weights of every session.

    Parameters
    ----------
    data : pd.DataFrame
        Daily bars from data.fetch. Index = session dates, Columns = (field,
        member), fields open, high, low, close; e.g. close = data["close"]
        has one column per universe member.
    params : dict
        config.yaml params. Every parameter comes from here.

    Returns
    -------
    weights : pd.DataFrame
        Target fraction of capital, same index as `data`, Columns = universe
        members: long > 0,
        short < 0, no position = 0. Row t uses data up to session t only.
    """

    # 1. Signal: one score per product per session, e.g. close = data["close"]; signal = close.shift(skip) / close.shift(lookback) - 1

    # signal =

    # 2. Eligible: drop products without a price today or enough history, e.g. eligible_signal = signal.where(close.notna())

    # eligible_signal =

    # 3. Select: the products to hold, e.g. selected_asset = eligible_signal.rank(axis=1, ascending=False) <= top_n

    # selected_asset =

    # 4. Weights: e.g. selected_asset_rebalance_weights = selected_asset.div(selected_asset.sum(axis=1), axis=0) * gross, then fillna(0.0)

    # selected_asset_rebalance_weights =

    raise NotImplementedError("fill in compute in weights.py")

# Limit prices of every session
def limit_prices(data, params):
    """
    Limit price of every session. Called only when config.yaml
    paper.order_type is "limit"; delete it otherwise.

    Parameters
    ----------
    data : pd.DataFrame
        Daily bars from data.fetch. Index = session dates, Columns = (field,
        member), fields open, high, low, close; e.g. close = data["close"]
        has one column per universe member.
    params : dict
        config.yaml params. Every parameter comes from here.

    Returns
    -------
    limits : pd.DataFrame
        Limit price in USD, same index as `data`, Columns = universe
        members, e.g. data["close"] * (1 - params["limit_discount"]). Row t uses data up to
        session t only; the orders of session t+1 use row t.
    """

    raise NotImplementedError("fill in limit_prices in weights.py, or delete it if paper.order_type is not limit")
