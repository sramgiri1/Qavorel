"""Normalize E*TRADE account, position, and open-order snapshots."""

from __future__ import annotations

from typing import Any


def _as_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return [value]
    return []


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


def extract_positions(payload: Any) -> list[dict[str, Any]]:
    positions: list[dict[str, Any]] = []
    for item in _walk(payload):
        product = item.get("Product") if isinstance(item.get("Product"), dict) else {}
        symbol = str(item.get("symbol") or item.get("symbolDescription") or product.get("symbol") or "").upper()
        quantity = _number(item.get("quantity") or item.get("qty") or item.get("positionQty"))
        if not symbol or quantity is None:
            continue
        price = _number(item.get("pricePaid") or item.get("averagePrice") or item.get("costPerShare") or item.get("Quick", {}).get("lastTrade") if isinstance(item.get("Quick"), dict) else item.get("pricePaid"))
        market_value = _number(item.get("marketValue") or item.get("totalMarketValue"))
        positions.append(
            {
                "ticker": symbol,
                "quantity": quantity,
                "average_price": price,
                "market_value": market_value,
                "sector": item.get("sector") or item.get("sectorName"),
            }
        )
    deduped: dict[str, dict[str, Any]] = {}
    for row in positions:
        current = deduped.get(row["ticker"])
        if current is None or abs(float(row["quantity"])) >= abs(float(current["quantity"])):
            deduped[row["ticker"]] = row
    return list(deduped.values())


def extract_open_orders(payload: Any) -> list[dict[str, Any]]:
    orders: list[dict[str, Any]] = []
    for item in _walk(payload):
        order_id = item.get("orderId") or item.get("order_id")
        status = str(item.get("status") or item.get("orderStatus") or "").upper()
        product = item.get("Product") if isinstance(item.get("Product"), dict) else {}
        instrument = item.get("Instrument")
        if isinstance(instrument, list) and instrument:
            first = instrument[0] if isinstance(instrument[0], dict) else {}
            product = first.get("Product") if isinstance(first.get("Product"), dict) else product
        symbol = str(item.get("symbol") or product.get("symbol") or "").upper()
        if not order_id and not symbol:
            continue
        if status in {"EXECUTED", "CANCELLED", "CANCELED", "EXPIRED", "REJECTED"}:
            continue
        if order_id or symbol:
            orders.append(
                {
                    "order_id": str(order_id) if order_id else "",
                    "ticker": symbol,
                    "status": status or "OPEN",
                    "quantity": _number(item.get("quantity") or item.get("orderedQuantity")),
                    "filled_quantity": _number(item.get("filledQuantity") or item.get("filledQty")),
                }
            )
    return orders


def extract_buying_power(payload: Any) -> float | None:
    for item in _walk(payload):
        for key in ("cashBuyingPower", "buyingPower", "cashAvailableForInvestment", "accountBalance", "cashBalance"):
            value = _number(item.get(key))
            if value is not None:
                return value
        computed = item.get("Computed") if isinstance(item.get("Computed"), dict) else {}
        for key in ("cashBuyingPower", "cashAvailableForInvestment", "marginBuyingPower"):
            value = _number(computed.get(key))
            if value is not None:
                return value
    return None


def extract_account_value(payload: Any) -> float | None:
    for item in _walk(payload):
        for key in ("totalAccountValue", "accountValue", "netAccountValue", "totalMarketValue"):
            value = _number(item.get(key))
            if value is not None:
                return value
        computed = item.get("Computed") if isinstance(item.get("Computed"), dict) else {}
        value = _number(computed.get("RealTimeValues", {}).get("totalAccountValue") if isinstance(computed.get("RealTimeValues"), dict) else computed.get("totalAccountValue"))
        if value is not None:
            return value
    return None


def load_account_snapshot(client: Any, account_id_key: str) -> dict[str, Any]:
    snapshot = {
        "positions": [],
        "open_orders": [],
        "buying_power": None,
        "account_value": None,
        "errors": [],
    }
    if client is None or not account_id_key:
        snapshot["errors"].append("broker_client_or_account_missing")
        return snapshot
    try:
        positions_payload = client.positions(account_id_key) if hasattr(client, "positions") else client.request("GET", f"/v1/accounts/{account_id_key}/portfolio").data
        snapshot["positions"] = extract_positions(positions_payload)
    except Exception as exc:
        snapshot["errors"].append(f"positions:{type(exc).__name__}")
    try:
        orders_payload = client.open_orders(account_id_key) if hasattr(client, "open_orders") else client.request("GET", f"/v1/accounts/{account_id_key}/orders").data
        snapshot["open_orders"] = extract_open_orders(orders_payload)
    except Exception as exc:
        snapshot["errors"].append(f"open_orders:{type(exc).__name__}")
    try:
        balance_payload = client.balance(account_id_key) if hasattr(client, "balance") else client.request("GET", f"/v1/accounts/{account_id_key}/balance").data
        snapshot["buying_power"] = extract_buying_power(balance_payload)
        snapshot["account_value"] = extract_account_value(balance_payload)
    except Exception as exc:
        snapshot["errors"].append(f"balance:{type(exc).__name__}")
    return snapshot


def position_tickers(positions: list[dict[str, Any]]) -> list[str]:
    return [str(item.get("ticker") or "").upper() for item in positions if float(item.get("quantity") or item.get("net_quantity") or 0) != 0]


def open_order_tickers(orders: list[dict[str, Any]]) -> list[str]:
    return [str(item.get("ticker") or "").upper() for item in orders if item.get("ticker")]
