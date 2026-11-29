"""E*TRADE order preview/place/cancel wrappers."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.broker.broker_errors import BrokerSafetyError

from .etrade_account_selection import MISSING_ACCOUNT_ID_KEY_MESSAGE
from .etrade_order_payloads import assert_preview_matches, build_cancel_order_payload, build_equity_limit_order_payload, order_fingerprint
from .etrade_types import ETradeOrderTicket, ETradePreviewResult


def preview_order(client: Any, account_id_key: str, ticket: ETradeOrderTicket, config: dict[str, Any]) -> ETradePreviewResult:
    _require_account_id_key(account_id_key)
    if config.get("mode") == "read_only" or not (config.get("allow_sandbox_preview") or config.get("allow_production_preview")):
        raise BrokerSafetyError("Order preview is disabled by config.")
    payload = build_equity_limit_order_payload(account_id_key, ticket, config=config)
    response = client.request("POST", f"/v1/accounts/{account_id_key}/orders/preview.json", body=payload)
    raw = response.data if isinstance(response.data, dict) else {"response": response.data}
    preview_id = _extract_preview_id(raw)
    return ETradePreviewResult(preview_id=preview_id, status="succeeded" if preview_id else "unknown", messages=_extract_messages(raw), raw=raw)


def place_order(
    client: Any,
    account_id_key: str,
    ticket: ETradeOrderTicket,
    *,
    preview_id: str,
    preview_fingerprint: str,
    config: dict[str, Any],
) -> dict[str, Any]:
    _require_account_id_key(account_id_key)
    if config.get("kill_switch_enabled", True):
        raise BrokerSafetyError("Kill switch is enabled; order placement is blocked.")
    if not config.get("allow_live_place") and not config.get("allow_sandbox_place"):
        raise BrokerSafetyError("Order placement is disabled by config.")
    assert_preview_matches(ticket, preview_fingerprint)
    payload = build_equity_limit_order_payload(account_id_key, ticket, preview_id=preview_id, config=config)
    response = client.request("POST", f"/v1/accounts/{account_id_key}/orders/place.json", body=payload)
    return response.data if isinstance(response.data, dict) else {"response": response.data}


def cancel_order(client: Any, account_id_key: str, order_id: str, config: dict[str, Any]) -> dict[str, Any]:
    _require_account_id_key(account_id_key)
    if config.get("environment") == "production" and not config.get("allow_live_place"):
        raise BrokerSafetyError("Production cancel is blocked unless live mode is explicitly enabled.")
    response = client.request("PUT", f"/v1/accounts/{account_id_key}/orders/cancel.json", body=build_cancel_order_payload(order_id))
    return response.data if isinstance(response.data, dict) else {"response": response.data}


def ticket_preview_fingerprint(ticket: ETradeOrderTicket) -> str:
    return order_fingerprint(ticket)


def _require_account_id_key(account_id_key: str | None) -> None:
    if not account_id_key:
        raise BrokerSafetyError(MISSING_ACCOUNT_ID_KEY_MESSAGE)


def _extract_preview_id(payload: dict[str, Any]) -> str | None:
    candidates = [payload]
    for value in payload.values():
        if isinstance(value, dict):
            candidates.append(value)
        elif isinstance(value, list):
            candidates.extend(item for item in value if isinstance(item, dict))
    for item in candidates:
        if item.get("previewId"):
            return str(item["previewId"])
        if isinstance(item.get("PreviewIds"), list) and item["PreviewIds"]:
            first = item["PreviewIds"][0]
            if isinstance(first, dict) and first.get("previewId"):
                return str(first["previewId"])
    return None


def extract_order_id(payload: dict[str, Any]) -> str | None:
    stack: list[Any] = [payload]
    while stack:
        item = stack.pop(0)
        if isinstance(item, dict):
            for key in ("orderId", "order_id"):
                if item.get(key):
                    return str(item[key])
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
    return None


def _extract_messages(payload: dict[str, Any]) -> list[str]:
    messages: list[str] = []
    for key in ("messages", "Message", "messagesList"):
        value = payload.get(key)
        if isinstance(value, list):
            messages.extend(str(item.get("description") if isinstance(item, dict) else item) for item in value)
    return [item for item in messages if item]
