"""
accounting.py - Value of a fund and of every investor's money per session, after management and performance fees.
"""

# One price for the whole fund, before any fee: price = previous price x (1 + the fund's P&L / its value before the
# session). Every contribution is a lot of units at that price, and pays its own fees by giving up units:
#
#     value            = units x price
#     management fee   = previous value x yearly rate x calendar days / 365, every session
#     accrued fee      = performance rate x max(0, value - high-water mark), every session
#     net value        = value - accrued fee: what the investor would get today
#
# The high-water mark of a lot starts at the cash paid in, so a later investor never pays for gains made before, and is
# raised when the accrued fee is charged, on the first session of a year for the year before. Contributions and
# redemptions take effect after the close of their date, so they never change that session's return.

# %%
# Imports
from dataclasses import dataclass
from datetime import date

import pandas as pd

# %%
# Constants

FLOW_TYPES = ("contribution", "redemption")
DAILY_COLUMNS = ["pnl", "return", "price", "net_index", "management_fee", "performance_fee", "contributions",
                 "redemptions", "accrued_fee", "nav"]
LOT_COLUMNS = ["session", "lot", "investor", "opened", "entry_price", "units", "price", "value", "high_water_mark",
               "accrued_fee", "net_value", "pnl", "management_fee", "performance_fee", "contribution", "redemption"]


# %%
# Fees and Lots

# One row of the fee schedule
@dataclass(frozen=True)
class Fee:
    """
    Yearly management rate and performance rate of one period.

    Attributes
    ----------
    valid_from : date
        First day.
    valid_to : date or None
        Last day. None = still valid.
    management : float
        Management fee per year, e.g. 0.01.
    performance : float
        Share of the gain above the high-water mark, e.g. 0.05.
    """

    valid_from: date
    valid_to: date | None
    management: float
    performance: float


def fee_on(fees, day):
    """
    Fee valid on a day.

    Parameters
    ----------
    fees : list of Fee
        Fee schedule.
    day : date
        Day.

    Returns
    -------
    fee : Fee
        The only row that covers the day.

    Raises
    ------
    ValueError
        If no row or more than one row covers the day.

    Examples
    --------
    >>> fees = [Fee(date(2026, 1, 1), date(2026, 6, 30), 0.01, 0.05), Fee(date(2026, 7, 1), None, 0.02, 0.05)]
    >>> fee_on(fees, date(2026, 6, 30)).management, fee_on(fees, date(2026, 7, 1)).management
    (0.01, 0.02)
    """
    found = [f for f in fees if f.valid_from <= day and (f.valid_to is None or day <= f.valid_to)]
    if len(found) != 1:
        raise ValueError(f"{len(found)} fee rows are valid on {day}, expected one")

    return found[0]


# One contribution and what is left of it
@dataclass
class Lot:
    """
    Units bought by one contribution, with their own high-water mark.

    Attributes
    ----------
    lot : str
        Flow id of the contribution.
    investor : str
        Investor id.
    opened : date
        Session after whose close it took effect.
    entry_price : float
        Price paid per unit.
    units : float
        Units left.
    high_water_mark : float
        Value in USD above which the performance fee is due.
    pays_fees : bool
        False for the manager's own money, if the fund does not charge it.
    accrued : float
        Performance fee earned but not charged yet, USD.
    """

    lot: str
    investor: str
    opened: date
    entry_price: float
    units: float
    high_water_mark: float
    pays_fees: bool = True
    accrued: float = 0.0

    def net(self, price):
        """
        Value after the accrued performance fee.
        """
        return self.units * price - self.accrued

    def charge_performance(self, price):
        """
        Pay the accrued performance fee with units and raise the high-water mark; returns the USD paid.
        """
        paid = self.accrued
        if paid > 0:
            self.units -= paid / price
            self.high_water_mark = self.units * price
            self.accrued = 0.0
        return paid

    def charge_management(self, before, price, rate, days):
        """
        Pay the management fee of some calendar days on the value before them; returns the USD paid.
        """
        paid = before * rate * days / 365 if self.pays_fees else 0.0
        self.units -= paid / price
        return paid

    def accrue(self, price, rate):
        """
        Set the accrued performance fee at a price; returns the change in USD.
        """
        old = self.accrued
        self.accrued = rate * max(0.0, self.units * price - self.high_water_mark) if self.pays_fees else 0.0
        return self.accrued - old

    def redeem(self, share):
        """
        Give back a share of the lot; its part of the accrued fee is charged on the way out.
        """
        self.units *= 1 - share
        self.high_water_mark *= 1 - share
        self.accrued *= 1 - share


# %%
# Fund Ledger

# Sessions on which the flows take effect
def _effective(flows, sessions):
    """
    Flows by the session after whose close they take effect: their date, or the next session if it is none.

    Parameters
    ----------
    flows : pd.DataFrame
        Flows. Index = row number, Columns = flow_id, date, investor, type, amount.
    sessions : list of date
        Sessions of the fund, ascending.

    Returns
    -------
    due : dict
        Session -> flow rows, in the order of `flows`.
    pending : list of str
        Ids of the flows after the last session.
    """
    due, pending = {}, []
    for flow in flows.sort_values("date", kind="stable").itertuples():
        session = next((s for s in sessions if s >= flow.date), None)
        if session is None:
            pending.append(flow.flow_id)
        else:
            due.setdefault(session, []).append(flow)
    return due, pending


# Redemption out of the oldest lots first
def _redeem(lots, flow, price):
    """
    Take a redemption out of an investor's lots, the oldest first.

    Parameters
    ----------
    lots : list of Lot
        Every lot; the investor's are changed.
    flow : namedtuple
        The redemption; its amount is USD, or NaN for everything.
    price : float
        Price of the session.

    Returns
    -------
    paid : dict
        Lot id -> USD paid out.

    Raises
    ------
    ValueError
        If the investor has less than the amount.
    """
    own = [lot for lot in lots if lot.investor == flow.investor]
    held = sum(lot.net(price) for lot in own)
    left = held if pd.isna(flow.amount) else float(flow.amount)
    if left > held + 0.005:
        raise ValueError(f"{flow.flow_id}: {flow.investor} redeems {left:,.2f} but holds {held:,.2f}")

    paid = {}
    for lot in own:
        net = lot.net(price)
        cash = min(net, left)
        if cash <= 0:
            continue
        lot.redeem(cash / net)
        paid[lot.lot] = cash
        left -= cash
    return paid


def fund_ledger(pnl, flows, fees, exempt=()):
    """
    Value of the fund and of every lot after each session.

    Parameters
    ----------
    pnl : pd.Series
        P&L of the fund in USD: all strategies plus the interest. Index = session.
    flows : pd.DataFrame
        Contributions and redemptions. Index = row number, Columns = flow_id, date, investor, type, amount (USD; NaN
        redeems everything).
    fees : list of Fee
        Fee schedule.
    exempt : collection of str
        Investors who pay no fees.

    Returns
    -------
    daily : pd.DataFrame
        The fund. Index = session, Columns = DAILY_COLUMNS. `return` and `price` are before fees, `net_index` is 1 USD
        paid in on the first day after all fees, `nav` is the sum of the net values.
    lots : pd.DataFrame
        Every lot after every session. Index = row number, Columns = LOT_COLUMNS.
    pending : list of str
        Flows dated after the last session.

    Raises
    ------
    ValueError
        If there is no contribution to start with.
        If the fund has P&L but no money, or loses everything.
        If a redemption is larger than what the investor holds.

    Examples
    --------
    A pays in at 1.00 and B at 1.20. At 1.10, A still has a gain and owes 5% of it, B has a loss and owes nothing:

    >>> days = [date(2026, 3, 2), date(2026, 3, 3), date(2026, 3, 4)]
    >>> flows = pd.DataFrame([["F1", days[0], "A", "contribution", 100000.0],
    ...                       ["F2", days[1], "B", "contribution", 120000.0]],
    ...                      columns=["flow_id", "date", "investor", "type", "amount"])
    >>> pnl = pd.Series([20000.0, -20000.0], index=days[1:])
    >>> daily, lots, pending = fund_ledger(pnl, flows, [Fee(date(2026, 1, 1), None, 0.0, 0.05)])
    >>> [round(p, 4) for p in daily["price"]]
    [1.0, 1.2, 1.1]
    >>> last = lots[lots["session"] == days[2]]
    >>> [(r.investor, round(r.accrued_fee, 2), round(r.net_value, 2)) for r in last.itertuples()]
    [('A', 500.0, 109500.0), ('B', 0.0, 110000.0)]
    """
    first = flows.sort_values("date", kind="stable").iloc[0] if len(flows) else None
    if first is None or first["type"] != "contribution":
        raise ValueError("the first flow of a fund must be a contribution")
    sessions = [first["date"], *(s for s in pnl.index if s > first["date"])]
    due, pending = _effective(flows, sessions)

    # The model lot: 1 USD paid in on the first day, always with fees, never part of the fund's value
    lots, model = [], Lot("model", "", sessions[0], 1.0, 1.0, 1.0)
    price, daily, rows = 1.0, [], []
    for i, session in enumerate(sessions):
        day = dict.fromkeys(DAILY_COLUMNS, 0.0)
        moves = {lot.lot: dict.fromkeys(LOT_COLUMNS[-5:], 0.0) for lot in lots}
        fee = fee_on(fees, session)

        if i:
            # The performance fee of the year before, on the first session of a year
            previous = sessions[i - 1]
            if session.year != previous.year:
                for lot in [*lots, model]:
                    lot.charge_performance(price)

            # P&L shared by value
            opening = sum(lot.units for lot in lots) * price
            day["pnl"] = float(pnl[session])
            if opening <= 0 and day["pnl"]:
                raise ValueError(f"{session}: P&L of {day['pnl']:,.2f} but no money in the fund")
            day["return"] = day["pnl"] / opening if opening > 0 else 0.0
            before, price = price, price * (1 + day["return"])
            if price <= 0:
                raise ValueError(f"{session}: the fund lost everything")

            # Fees
            days = (session - previous).days
            for lot in [*lots, model]:
                value = lot.units * before
                paid = lot.charge_management(value, price, fee.management, days)
                accrued = lot.accrue(price, fee.performance)
                if lot is not model:
                    moves[lot.lot].update(pnl=value * day["return"], management_fee=paid, performance_fee=accrued)

        # Flows after the close
        for flow in due.get(session, []):
            if flow.type == "contribution":
                lots.append(Lot(flow.flow_id, flow.investor, session, price, flow.amount / price, float(flow.amount),
                                flow.investor not in exempt))
                moves[flow.flow_id] = dict.fromkeys(LOT_COLUMNS[-5:], 0.0) | {"contribution": float(flow.amount)}
            else:
                for lot_id, cash in _redeem(lots, flow, price).items():
                    moves[lot_id]["redemption"] += cash

        for lot in lots:
            rows.append([session, lot.lot, lot.investor, lot.opened, lot.entry_price, lot.units, price, lot.units * price,
                         lot.high_water_mark, lot.accrued, lot.net(price), *moves[lot.lot].values()])
        for total, column in [("management_fee", "management_fee"), ("performance_fee", "performance_fee"),
                              ("contributions", "contribution"), ("redemptions", "redemption")]:
            day[total] = sum(m[column] for m in moves.values())
        day.update(price=price, net_index=model.net(price), accrued_fee=sum(lot.accrued for lot in lots),
                   nav=sum(lot.net(price) for lot in lots))
        daily.append(day)
        lots = [lot for lot in lots if lot.units * price > 0.005]

    return (pd.DataFrame(daily, index=pd.Index(sessions, name="session"), columns=DAILY_COLUMNS),
            pd.DataFrame(rows, columns=LOT_COLUMNS), pending)


def example_costs(daily, fees, amount):
    """
    What became of an amount paid in on the first day, always with fees.

    Parameters
    ----------
    daily : pd.DataFrame
        The fund, from fund_ledger. Index = session.
    fees : list of Fee
        Fee schedule.
    amount : float
        USD paid in.

    Returns
    -------
    costs : dict of str to float
        pnl, management_fee, performance_fee (accrued included), closing; amount + pnl - fees = closing.

    Examples
    --------
    >>> days = [date(2025, 12, 30), date(2025, 12, 31), date(2026, 1, 2)]
    >>> daily = pd.DataFrame({"price": [1.0, 1.2, 1.2], "return": [0.0, 0.2, 0.0]}, index=days)
    >>> example_costs(daily, [Fee(date(2025, 1, 1), None, 0.0, 0.05)], 1000.0)
    {'pnl': 200.0, 'management_fee': 0.0, 'performance_fee': 10.0, 'closing': 1190.0}
    """
    days = [s.date() if isinstance(s, pd.Timestamp) else s for s in daily.index]
    prices, returns = daily["price"].tolist(), daily["return"].tolist()
    lot = Lot("example", "", days[0], prices[0], amount / prices[0], amount)
    costs = dict.fromkeys(["pnl", "management_fee", "performance_fee"], 0.0)
    for i in range(1, len(days)):
        # The same steps as in fund_ledger
        if days[i].year != days[i - 1].year:
            lot.charge_performance(prices[i - 1])
        value, fee = lot.units * prices[i - 1], fee_on(fees, days[i])
        costs["pnl"] += value * returns[i]
        costs["management_fee"] += lot.charge_management(value, prices[i], fee.management, (days[i] - days[i - 1]).days)
        costs["performance_fee"] += lot.accrue(prices[i], fee.performance)

    return {name: round(v, 6) for name, v in {**costs, "closing": lot.net(prices[-1])}.items()}


# %%
# One Investor

def investor_history(lots, investor):
    """
    An investor's money per session, over all lots.

    Parameters
    ----------
    lots : pd.DataFrame
        Output of fund_ledger.
    investor : str
        Investor id.

    Returns
    -------
    history : pd.DataFrame
        Index = session, Columns = net_value, pnl, management_fee, performance_fee, contribution, redemption, return.
        `return` is after fees, over the net value before the session, so flows do not change it.

    Raises
    ------
    ValueError
        If the investor has no lot.
        If the movements do not add up to the net value.
    """
    own = lots[lots["investor"] == investor]
    if own.empty:
        raise ValueError(f"no contribution of investor {investor} yet")
    history = own.groupby("session")[["net_value", "pnl", "management_fee", "performance_fee", "contribution",
                                      "redemption"]].sum()
    before = history["net_value"].shift(1, fill_value=0.0)
    gain = history["pnl"] - history["management_fee"] - history["performance_fee"]
    gap = (before + gain + history["contribution"] - history["redemption"] - history["net_value"]).abs().max()
    if gap > 0.005:
        raise ValueError(f"the movements of investor {investor} miss the net value by {gap:.4f} USD")
    history["return"] = (gain / before).where(before > 0.005, 0.0)

    return history
