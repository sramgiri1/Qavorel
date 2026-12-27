"""Deterministic portfolio accounting helpers."""

from __future__ import annotations

from typing import Any

from slippage_model import apply_slippage_to_price
from transaction_costs import calculate_transaction_cost


def calculate_position_value(shares: float, price: float) -> float:
    return shares * price


def calculate_portfolio_value(cash: float, positions: dict[str, dict[str, Any]], prices: dict[str, float]) -> float:
    return cash + sum(position["shares"] * prices.get(ticker, position.get("last_price", 0)) for ticker, position in positions.items())


def calculate_target_shares(target_value: float, price: float, allow_fractional: bool = True) -> float:
    if price <= 0:
        return 0.0
    shares = target_value / price
    return shares if allow_fractional else int(shares)


def calculate_trade_quantity(current_shares: float, target_shares: float) -> float:
    return target_shares - current_shares


def apply_transaction_costs(notional: float, config: dict[str, float]) -> float:
    return calculate_transaction_cost(notional, config).total_cost


def apply_slippage(price: float, slippage_bps: float, action: str) -> float:
    return apply_slippage_to_price(price, slippage_bps, action)


def calculate_cash_after_trades(cash: float, trades: list[dict[str, Any]]) -> float:
    result = cash
    for trade in trades:
        signed_notional = trade["quantity"] * trade["price"]
        result -= signed_notional
        result -= trade["cost"]
    return result


def update_positions(positions: dict[str, dict[str, Any]], trades: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    updated = {ticker: position.copy() for ticker, position in positions.items()}
    for trade in trades:
        ticker = trade["ticker"]
        existing = updated.get(ticker, {"ticker": ticker, "shares": 0.0, "cost_basis": trade["price"], "last_price": trade["price"]})
        new_shares = existing["shares"] + trade["quantity"]
        if abs(new_shares) < 1e-9:
            updated.pop(ticker, None)
            continue
        existing["shares"] = new_shares
        existing["last_price"] = trade["price"]
        existing["cost_basis"] = trade["price"]
        updated[ticker] = existing
    return updated


def mark_to_market(positions: dict[str, dict[str, Any]], prices: dict[str, float]) -> dict[str, dict[str, Any]]:
    marked = {}
    total_position_value = 0.0
    for ticker, position in positions.items():
        price = prices.get(ticker, position.get("last_price", 0.0))
        value = position["shares"] * price
        total_position_value += value
        marked[ticker] = {**position, "last_price": price, "value": value}
    for position in marked.values():
        position["weight"] = position["value"] / total_position_value if total_position_value else 0.0
    return marked


def handle_missing_price(ticker: str, date: str, price_history: dict[str, list[dict[str, Any]]]) -> tuple[float | None, str | None]:
    """Return a same-session price only. Missing or delisted names are not filled from future bars."""
    for record in price_history.get(ticker, []):
        if record.get("date") == date:
            price = record.get("open") or record.get("adjusted_open") or record.get("adjusted_close") or record.get("close")
            if price is None:
                return None, None
            return float(price), record["date"]
    return None, None


def next_session_date(date: str, calendar: list[str]) -> str | None:
    later = [item for item in calendar if item > date]
    return later[0] if later else None


def session_open_price(ticker: str, date: str, price_history: dict[str, list[dict[str, Any]]]) -> float | None:
    for record in price_history.get(ticker, []):
        if record.get("date") == date:
            price = record.get("open") or record.get("adjusted_open") or record.get("adjusted_close") or record.get("close")
            return float(price) if price is not None else None
    return None
