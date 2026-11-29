"""Production preview-only helpers."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.broker.broker_errors import BrokerSafetyError

from .etrade_orders import preview_order
from .etrade_types import ETradeOrderTicket


def preview_equity_limit_order(client: Any, account_id_key: str, ticket: ETradeOrderTicket, config: dict[str, Any]) -> dict[str, Any]:
    if config.get("environment") != "production":
        raise BrokerSafetyError("Production preview-only requires production environment.")
    if not config.get("allow_production_preview"):
        raise BrokerSafetyError("Production preview-only is disabled by config.")
    if config.get("allow_live_place"):
        raise BrokerSafetyError("Preview-only pipeline refuses configs with live placement enabled.")
    return preview_order(client, account_id_key, ticket, config).to_dict()

