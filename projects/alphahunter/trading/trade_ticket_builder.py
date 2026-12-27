"""Build equity limit tickets from eligible picks using risk-per-trade sizing."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.broker.broker_errors import BrokerOrderError

from .risk_position_sizing import sizing_from_config
from .trade_types import TradeCandidate, TradeTicket


def build_trade_ticket(
    candidate: TradeCandidate,
    config: dict[str, Any],
    *,
    account_equity: float | None = None,
    daily_notional_used: float = 0.0,
    buying_power: float | None = None,
    quantity_override: int | None = None,
) -> TradeTicket:
    if not candidate.current_price:
        raise BrokerOrderError("Cannot build ticket without current price.")
    limit_price = float(candidate.current_price)
    if candidate.ideal_entry_low and candidate.ideal_entry_high:
        limit_price = min(limit_price, float(candidate.ideal_entry_high))
    sizing = sizing_from_config(
        {
            "current_price": limit_price,
            "limit_price": limit_price,
            "invalidation_level": candidate.invalidation_level,
            "account_equity": account_equity,
        },
        config,
        account_equity=account_equity,
        daily_notional_used=daily_notional_used,
        buying_power=buying_power,
        quantity_override=quantity_override,
    )
    quantity = int(sizing["quantity"])
    notional = round(quantity * limit_price, 2)
    max_notional = float(config.get("limits", {}).get("max_single_order_notional", 500))
    if notional > max_notional + 0.01:
        raise BrokerOrderError("Generated ticket exceeds max single order notional.")
    ticket = TradeTicket(ticker=candidate.ticker, quantity=quantity, limit_price=round(limit_price, 2), notional=notional)
    return ticket
