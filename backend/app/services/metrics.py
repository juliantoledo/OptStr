"""
Pure derived-metric functions.  No DB access — callers supply the data.
All results are computed; nothing here is persisted (see CLAUDE.md golden rule 6).
"""
from datetime import date
from decimal import Decimal

from app.models.position import OptionPosition, Strategy


def dte(expiration: date, as_of: date) -> int:
    """Days to expiration (negative if already past)."""
    return (expiration - as_of).days


def net_premium(position: OptionPosition) -> Decimal:
    """Gross premium less fees and any buyback cost."""
    cost = (position.close_cost or Decimal("0")) + position.fees
    return position.premium_received - cost


def capital_at_risk(
    position: OptionPosition,
    avg_cost_basis: Decimal | None = None,
) -> Decimal:
    """
    Capital committed to the position.

    CC:  100 × contracts × avg_cost_basis (falls back to strike when basis unknown).
    CSP: strike × 100 × contracts (the cash secured against assignment).
    """
    shares = Decimal(100 * position.contracts)
    if position.strategy == Strategy.COVERED_CALL:
        basis = avg_cost_basis if avg_cost_basis is not None else position.strike
        return shares * basis
    return position.strike * shares


def return_on_capital(net_prem: Decimal, capital: Decimal) -> Decimal:
    """Net premium as a fraction of capital at risk.  Returns 0 if capital is 0."""
    if capital == 0:
        return Decimal("0")
    return net_prem / capital


def annualized_yield(roc: Decimal, days: int) -> Decimal:
    """Annualise a return-on-capital over `days` holding period.  Returns 0 for ≤0 days."""
    if days <= 0:
        return Decimal("0")
    return roc * Decimal("365") / Decimal(days)


def holding_period(position: OptionPosition, as_of: date) -> int:
    """Days from open_date to close_date (or as_of for OPEN positions); minimum 1."""
    end = position.close_date if position.close_date is not None else as_of
    return max(1, (end - position.open_date).days)


def position_annualized_yield(
    position: OptionPosition,
    as_of: date,
    avg_cost_basis: Decimal | None = None,
) -> Decimal:
    """Convenience: full yield calculation in one call."""
    net = net_premium(position)
    capital = capital_at_risk(position, avg_cost_basis)
    roc = return_on_capital(net, capital)
    days = holding_period(position, as_of)
    return annualized_yield(roc, days)


def distance_to_strike(current_price: Decimal, strike: Decimal) -> Decimal:
    """
    (price − strike) / price.

    Positive → stock above strike (call is ITM or approaching).
    Negative → stock below strike (put is ITM or approaching).
    """
    if current_price == 0:
        return Decimal("0")
    return (current_price - strike) / current_price


def assignment_risk_proxy(
    current_price: Decimal,
    strike: Decimal,
    strategy: Strategy,
    delta: float | None = None,
) -> float:
    """
    0.0 = no assignment risk, 1.0 = certain assignment.

    Uses |delta| when available.  Falls back to a linear moneyness proxy:
      0.5 at ATM, 0 at 50 % OTM, 1.0 at 50 % ITM.
    """
    if delta is not None:
        return min(abs(delta), 1.0)
    if strategy == Strategy.COVERED_CALL:
        itm_pct = float((current_price - strike) / strike)
    else:
        itm_pct = float((strike - current_price) / strike)
    return min(max(itm_pct + 0.5, 0.0), 1.0)


def unrealized_pnl(position: OptionPosition, current_mark: Decimal) -> Decimal:
    """
    Unrealized P&L for an OPEN position given the current option mid-price (per share).

    = premium_received − fees − (current_mark × 100 × contracts)
    """
    buyback = current_mark * 100 * position.contracts
    return position.premium_received - position.fees - buyback
