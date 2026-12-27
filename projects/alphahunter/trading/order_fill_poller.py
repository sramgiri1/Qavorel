"""Poll E*TRADE order status after placement and persist fill details."""

from __future__ import annotations

import time
from typing import Any

from projects.alphahunter.broker.etrade.etrade_orders import extract_order_id, get_order_status


TERMINAL_STATUSES = {"EXECUTED", "FILLED", "CANCELLED", "CANCELED", "EXPIRED", "REJECTED", "CANCEL_REQUESTED"}


def _walk(payload: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    stack = [payload]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            found.append(item)
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
    return found


def _number(value: Any) -> float | None:
    try:
        if value in {None, ""}:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_order_fill(payload: Any, *, requested_quantity: float | None = None) -> dict[str, Any]:
    status = ""
    filled_quantity = None
    average_fill_price = None
    ordered_quantity = requested_quantity
    order_id = extract_order_id(payload) if isinstance(payload, dict) else None
    for item in _walk(payload):
        status = str(item.get("status") or item.get("orderStatus") or status or "").upper()
        filled_quantity = _number(item.get("filledQuantity") or item.get("filledQty") or filled_quantity)
        average_fill_price = _number(
            item.get("averageExecutionPrice")
            or item.get("avgPrice")
            or item.get("executedPrice")
            or item.get("limitPrice")
            or average_fill_price
        )
        ordered_quantity = _number(item.get("orderedQuantity") or item.get("quantity") or ordered_quantity)
        order_id = str(item.get("orderId") or order_id or "") or order_id
    filled_quantity = 0.0 if filled_quantity is None else filled_quantity
    if status in {"EXECUTED", "FILLED"} or (ordered_quantity and filled_quantity >= float(ordered_quantity) > 0):
        fill_status = "filled"
    elif filled_quantity > 0:
        fill_status = "partial"
    elif status in {"CANCELLED", "CANCELED", "EXPIRED", "REJECTED"}:
        fill_status = "rejected" if status == "REJECTED" else "canceled"
    elif status in {"OPEN", "PARTIAL", "PARTIAL_FILL", ""}:
        fill_status = "working" if status else "unknown"
    else:
        fill_status = "working"
    return {
        "order_id": order_id,
        "broker_status": status or "unknown",
        "fill_status": fill_status,
        "filled_quantity": filled_quantity,
        "average_fill_price": average_fill_price,
        "ordered_quantity": ordered_quantity,
        "terminal": status in TERMINAL_STATUSES or fill_status in {"filled", "rejected", "canceled"},
    }


def poll_order_fill(
    client: Any,
    account_id_key: str,
    order_id: str,
    *,
    requested_quantity: float | None = None,
    max_attempts: int = 5,
    sleep_seconds: float = 0.2,
) -> dict[str, Any]:
    last: dict[str, Any] = {
        "order_id": order_id,
        "broker_status": "unknown",
        "fill_status": "unknown",
        "filled_quantity": 0.0,
        "average_fill_price": None,
        "ordered_quantity": requested_quantity,
        "terminal": False,
        "poll_attempts": 0,
    }
    if not order_id:
        last["fill_status"] = "unknown"
        return last
    attempts = max(1, int(max_attempts))
    for attempt in range(1, attempts + 1):
        try:
            payload = get_order_status(client, account_id_key, order_id)
            parsed = parse_order_fill(payload, requested_quantity=requested_quantity)
            parsed["poll_attempts"] = attempt
            last = parsed
            if parsed.get("terminal"):
                return parsed
        except Exception as exc:
            last["poll_error"] = f"{type(exc).__name__}: {exc}"
            last["poll_attempts"] = attempt
        if attempt < attempts and sleep_seconds > 0:
            time.sleep(sleep_seconds)
    if last.get("fill_status") == "unknown" and last.get("filled_quantity"):
        last["fill_status"] = "partial"
    return last
