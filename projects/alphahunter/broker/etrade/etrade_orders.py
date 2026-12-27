"""E*TRADE order preview/place/cancel wrappers."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.broker.broker_errors import BrokerHTTPError, BrokerSafetyError

from .etrade_account_selection import MISSING_ACCOUNT_ID_KEY_MESSAGE
from .etrade_client_order_ids import build_run_unique_client_order_id, mark_client_order_status, persist_client_order_id
from .etrade_order_payloads import assert_preview_matches, build_cancel_order_payload, build_equity_limit_order_payload, order_fingerprint, sanitize_client_order_id
from .etrade_types import ETradeOrderTicket, ETradePreviewResult


def _runtime_kill_switch_tripped() -> bool:
    try:
        from projects.alphahunter.trading.risk_halt import runtime_kill_switch_tripped

        return runtime_kill_switch_tripped()
    except Exception:
        return False


def assert_place_environment(config: dict[str, Any]) -> None:
    environment = str(config.get("environment") or "").lower()
    allow_live = bool(config.get("allow_live_place"))
    allow_sandbox = bool(config.get("allow_sandbox_place"))
    if allow_live and allow_sandbox:
        raise BrokerSafetyError("Mixed placement flags are not allowed: sandbox place and live place cannot both be enabled.")
    if allow_sandbox and environment != "sandbox":
        raise BrokerSafetyError("Sandbox placement requires environment=sandbox.")
    if allow_live and environment != "production":
        raise BrokerSafetyError("Live placement requires environment=production.")
    if environment == "production" and allow_sandbox:
        raise BrokerSafetyError("Sandbox placement cannot authorize production orders.")
    if environment == "sandbox" and allow_live:
        raise BrokerSafetyError("Live placement cannot authorize sandbox orders.")
    if environment == "production":
        if not allow_live:
            raise BrokerSafetyError("Production placement requires allow_live_place=true.")
        return
    if environment == "sandbox":
        if not allow_sandbox:
            raise BrokerSafetyError("Sandbox placement requires allow_sandbox_place=true.")
        return
    raise BrokerSafetyError("Order placement requires environment=sandbox or environment=production.")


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
    if config.get("kill_switch_enabled", True) or _runtime_kill_switch_tripped():
        raise BrokerSafetyError("Kill switch is enabled; order placement is blocked.")
    if not config.get("allow_live_place") and not config.get("allow_sandbox_place"):
        raise BrokerSafetyError("Order placement is disabled by config.")
    assert_place_environment(config)
    assert_preview_matches(ticket, preview_fingerprint)
    client_order_id = _ensure_client_order_id(ticket)
    persist_client_order_id(
        client_order_id,
        run_id=str(ticket.run_id or "unknown-run"),
        ticker=ticket.symbol,
        side=ticket.order_action,
        attempt=int(ticket.attempt or 1),
        extra={"account_id_key_suffix": str(account_id_key)[-4:]},
    )
    existing = find_order_by_client_order_id(client, account_id_key, client_order_id)
    if existing:
        mark_client_order_status(client_order_id, "already_present", extra={"order_id": existing.get("orderId") or existing.get("order_id")})
        return existing
    payload = build_equity_limit_order_payload(account_id_key, ticket, preview_id=preview_id, config=config)
    try:
        response = client.request("POST", f"/v1/accounts/{account_id_key}/orders/place.json", body=payload)
    except (BrokerHTTPError, TimeoutError, OSError) as exc:
        recovered = find_order_by_client_order_id(client, account_id_key, client_order_id)
        if recovered:
            mark_client_order_status(client_order_id, "recovered_after_submit_error", extra={"error": str(exc), "order_id": recovered.get("orderId") or recovered.get("order_id")})
            return recovered
        mark_client_order_status(client_order_id, "submit_failed", extra={"error": str(exc)})
        raise
    data = response.data if isinstance(response.data, dict) else {"response": response.data}
    mark_client_order_status(client_order_id, "submitted", extra={"order_id": extract_order_id(data)})
    return data


def cancel_order(client: Any, account_id_key: str, order_id: str, config: dict[str, Any]) -> dict[str, Any]:
    _require_account_id_key(account_id_key)
    if config.get("environment") == "production" and not config.get("allow_live_place"):
        raise BrokerSafetyError("Production cancel is blocked unless live mode is explicitly enabled.")
    response = client.request("PUT", f"/v1/accounts/{account_id_key}/orders/cancel.json", body=build_cancel_order_payload(order_id))
    return response.data if isinstance(response.data, dict) else {"response": response.data}


def get_order_status(client: Any, account_id_key: str, order_id: str) -> dict[str, Any]:
    _require_account_id_key(account_id_key)
    if not str(order_id or "").strip():
        raise BrokerSafetyError("orderId is required for order status.")
    response = client.request("GET", f"/v1/accounts/{account_id_key}/orders/{order_id}.json")
    data = getattr(response, "data", response)
    return data if isinstance(data, dict) else {"response": data}


def ticket_preview_fingerprint(ticket: ETradeOrderTicket) -> str:
    return order_fingerprint(ticket)


def find_order_by_client_order_id(client: Any, account_id_key: str, client_order_id: str) -> dict[str, Any] | None:
    _require_account_id_key(account_id_key)
    wanted = sanitize_client_order_id(client_order_id)
    try:
        response = client.request("GET", f"/v1/accounts/{account_id_key}/orders")
    except Exception:
        return None
    payload = getattr(response, "data", response)
    for item in _walk_orders(payload):
        found = item.get("clientOrderId") or item.get("client_order_id")
        if found and sanitize_client_order_id(str(found)) == wanted:
            return item
    return None


def _ensure_client_order_id(ticket: ETradeOrderTicket) -> str:
    if ticket.client_order_id:
        ticket.client_order_id = sanitize_client_order_id(ticket.client_order_id)
        return ticket.client_order_id
    ticket.client_order_id = build_run_unique_client_order_id(
        run_id=str(ticket.run_id or "unknown-run"),
        ticker=ticket.symbol,
        side=ticket.order_action,
        attempt=int(ticket.attempt or 1),
    )
    return ticket.client_order_id


def _walk_orders(payload: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    stack = [payload]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            if item.get("clientOrderId") or item.get("orderId") or item.get("client_order_id"):
                found.append(item)
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
    return found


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
