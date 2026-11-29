"""Build first-version equity limit tickets from eligible picks."""

from __future__ import annotations

import math
from typing import Any

from projects.alphahunter.broker.broker_errors import BrokerOrderError

from .trade_types import TradeCandidate, TradeTicket


def build_trade_ticket(candidate: TradeCandidate, config: dict[str, Any]) -> TradeTicket:
    if not candidate.current_price:
        raise BrokerOrderError("Cannot build ticket without current price.")
    limits = config.get("limits", {})
    max_notional = float(limits.get("max_single_order_notional", 500))
    limit_price = float(candidate.current_price)
    if candidate.ideal_entry_low and candidate.ideal_entry_high:
        limit_price = min(limit_price, float(candidate.ideal_entry_high))
    quantity = max(1, math.floor(max_notional / limit_price))
    notional = round(quantity * limit_price, 2)
    if notional > max_notional + 0.01:
        raise BrokerOrderError("Generated ticket exceeds max single order notional.")
    return TradeTicket(ticker=candidate.ticker, quantity=quantity, limit_price=round(limit_price, 2), notional=notional)

