"""Native E*TRADE equity limit order payload builder."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from projects.alphahunter.broker.broker_errors import BrokerOrderError

from .etrade_types import ETradeOrderTicket


def validate_equity_limit_ticket(ticket: ETradeOrderTicket, config: dict[str, Any] | None = None) -> None:
    cfg = config or {}
    if ticket.security_type != "EQ":
        raise BrokerOrderError("Only equity orders are supported in the first E*TRADE version.")
    if ticket.order_action == "SELL" and not cfg.get("allow_sandbox_sell_to_close", False):
        raise BrokerOrderError("SELL is allowed only for explicit sandbox sell-to-close paper orders.")
    if ticket.order_action not in {"BUY", "SELL"}:
        raise BrokerOrderError("Only BUY and sandbox SELL-to-close orders are supported.")
    protective_stop = (
        ticket.price_type == "STOP"
        and ticket.order_action == "SELL"
        and bool(cfg.get("allow_protective_exits"))
        and ticket.stop_price is not None
        and float(ticket.stop_price) > 0
    )
    if ticket.price_type != "LIMIT" and not protective_stop:
        raise BrokerOrderError("Only LIMIT orders are supported; market orders are blocked.")
    if ticket.quantity <= 0:
        raise BrokerOrderError("Order quantity must be positive.")
    if ticket.limit_price <= 0:
        raise BrokerOrderError("Limit price must be positive.")
    if ticket.client_order_id and not sanitize_client_order_id(ticket.client_order_id):
        raise BrokerOrderError("clientOrderId must be 20 or fewer alphanumeric characters.")
    if not cfg.get("allow_market_orders", False) and ticket.price_type == "MARKET":
        raise BrokerOrderError("Market orders are disabled.")
    if not cfg.get("allow_short_selling", False) and ticket.order_action in {"SELL_SHORT", "SHORT"}:
        raise BrokerOrderError("Short selling is disabled.")
    if not cfg.get("allow_options", False) and ticket.security_type != "EQ":
        raise BrokerOrderError("Options are disabled.")


def build_equity_limit_order_payload(
    account_id_key: str,
    ticket: ETradeOrderTicket,
    *,
    preview_id: str | None = None,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    validate_equity_limit_ticket(ticket, config)
    order = {
        "orderType": "EQ",
        "clientOrderId": sanitize_client_order_id(ticket.client_order_id or _default_client_order_id(ticket)),
        "Order": [
            {
                "allOrNone": "false",
                "priceType": ticket.price_type,
                "orderTerm": ticket.order_term,
                "marketSession": ticket.market_session,
                "stopPrice": "" if ticket.stop_price in {None, ""} else _format_price(float(ticket.stop_price)),
                "limitPrice": "" if ticket.price_type == "STOP" else _format_price(ticket.limit_price),
                "Instrument": [
                    {
                        "Product": {"securityType": "EQ", "symbol": ticket.symbol.upper()},
                        "orderAction": ticket.order_action,
                        "quantityType": "QUANTITY",
                        "quantity": str(int(ticket.quantity)),
                    }
                ],
            }
        ],
    }
    if preview_id:
        order["PreviewIds"] = [{"previewId": str(preview_id)}]
    return {"PreviewOrderRequest" if not preview_id else "PlaceOrderRequest": order}


def build_cancel_order_payload(order_id: str) -> dict[str, Any]:
    if not str(order_id or "").strip():
        raise BrokerOrderError("orderId is required for sandbox cancellation.")
    return {"CancelOrderRequest": {"orderId": str(order_id).strip()}}


def order_fingerprint(ticket: ETradeOrderTicket) -> str:
    stable = {
        "symbol": ticket.symbol.upper(),
        "quantity": int(ticket.quantity),
        "limit_price": round(float(ticket.limit_price), 2),
        "stop_price": None if ticket.stop_price in {None, ""} else round(float(ticket.stop_price), 2),
        "order_action": ticket.order_action,
        "price_type": ticket.price_type,
        "security_type": ticket.security_type,
        "market_session": ticket.market_session,
        "order_term": ticket.order_term,
        "routing_destination": ticket.routing_destination,
    }
    return hashlib.sha256(json.dumps(stable, sort_keys=True).encode("utf-8")).hexdigest()


def assert_preview_matches(ticket: ETradeOrderTicket, preview_fingerprint: str) -> None:
    if order_fingerprint(ticket) != preview_fingerprint:
        raise BrokerOrderError("Order parameters changed after preview; request a new preview before placement.")


def _default_client_order_id(ticket: ETradeOrderTicket) -> str:
    from .etrade_client_order_ids import build_run_unique_client_order_id

    run_id = str(getattr(ticket, "run_id", None) or datetime_run_id())
    return build_run_unique_client_order_id(run_id=run_id, ticker=ticket.symbol, side=ticket.order_action, attempt=1)


def datetime_run_id() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def sanitize_client_order_id(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]", "", str(value or ""))
    if not cleaned:
        cleaned = "QAVOREL"
    return cleaned[:20]


def _format_price(value: float) -> str:
    return f"{float(value):.2f}".rstrip("0").rstrip(".")
