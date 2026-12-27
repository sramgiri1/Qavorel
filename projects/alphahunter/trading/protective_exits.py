"""Monitored protective exits for filled positions."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.broker.broker_audit import write_audit_event
from projects.alphahunter.broker.etrade.etrade_orders import extract_order_id, place_order, preview_order, ticket_preview_fingerprint
from projects.alphahunter.broker.etrade.etrade_types import ETradeOrderTicket

from .order_fill_poller import poll_order_fill
from .risk_halt import runtime_kill_switch_tripped


def protective_exit_signal(position: dict[str, Any], last_price: float | None) -> str | None:
    if last_price is None:
        return None
    invalidation = position.get("invalidation")
    target = position.get("target_1") or position.get("target_2")
    try:
        if invalidation is not None and float(last_price) <= float(invalidation):
            return "invalidation"
        if target is not None and float(last_price) >= float(target):
            return "target"
    except (TypeError, ValueError):
        return None
    return None


def build_protective_ticket(position: dict[str, Any], *, reason: str, last_price: float) -> ETradeOrderTicket:
    quantity = int(float(position.get("net_quantity") or position.get("quantity") or 0))
    invalidation = float(position.get("invalidation") or last_price)
    target = float(position.get("target_1") or position.get("target_2") or last_price)
    if reason == "invalidation":
        return ETradeOrderTicket(
            symbol=str(position.get("ticker") or "").upper(),
            quantity=quantity,
            limit_price=round(min(last_price, invalidation), 2),
            order_action="SELL",
            price_type="STOP",
            security_type="EQ",
            market_session="REGULAR",
            order_term="GOOD_FOR_DAY",
            stop_price=round(invalidation, 2),
        )
    return ETradeOrderTicket(
        symbol=str(position.get("ticker") or "").upper(),
        quantity=quantity,
        limit_price=round(target, 2),
        order_action="SELL",
        price_type="LIMIT",
        security_type="EQ",
        market_session="REGULAR",
        order_term="GOOD_FOR_DAY",
    )


def submit_protective_exit(
    client: Any,
    account_id_key: str,
    position: dict[str, Any],
    *,
    last_price: float,
    config: dict[str, Any],
    confirm: bool = False,
) -> dict[str, Any]:
    reason = protective_exit_signal(position, last_price)
    result = {
        "ticker": position.get("ticker"),
        "reason": reason,
        "submitted": False,
        "preview_id": None,
        "order_id": None,
        "fill": None,
    }
    if not reason:
        result["status"] = "no_exit_signal"
        return result
    if runtime_kill_switch_tripped() and reason != "invalidation":
        result["status"] = "blocked_kill_switch"
        return result
    ticket = build_protective_ticket(position, reason=reason, last_price=last_price)
    preview_config = {**config, "allow_protective_exits": True, "allow_sandbox_sell_to_close": True}
    preview = preview_order(client, account_id_key, ticket, preview_config)
    result["preview_id"] = preview.preview_id
    if not preview.preview_id:
        result["status"] = "preview_failed"
        return result
    if not confirm:
        result["status"] = "preview_only"
        return result
    place_config = {
        **preview_config,
        "kill_switch_enabled": False if str(config.get("environment")) == "sandbox" else bool(config.get("kill_switch_enabled", True)),
    }
    placed = place_order(
        client,
        account_id_key,
        ticket,
        preview_id=str(preview.preview_id),
        preview_fingerprint=ticket_preview_fingerprint(ticket),
        config=place_config,
    )
    order_id = extract_order_id(placed)
    fill = poll_order_fill(client, account_id_key, str(order_id or ""), requested_quantity=ticket.quantity, sleep_seconds=0)
    result.update({"submitted": True, "order_id": order_id, "fill": fill, "status": "submitted"})
    write_audit_event(
        "protective_exit_submitted",
        environment=str(config.get("environment") or "sandbox"),
        status="succeeded",
        details={"ticker": ticket.symbol, "reason": reason, "order_id": order_id, "fill_status": fill.get("fill_status")},
    )
    return result


def monitor_protective_exits(
    positions: list[dict[str, Any]],
    quotes: dict[str, dict[str, Any]],
    *,
    client: Any | None = None,
    account_id_key: str | None = None,
    config: dict[str, Any] | None = None,
    confirm: bool = False,
) -> list[dict[str, Any]]:
    results = []
    for position in positions:
        ticker = str(position.get("ticker") or "").upper()
        last = (quotes.get(ticker) or {}).get("last_price")
        signal = protective_exit_signal(position, None if last is None else float(last))
        row = {"ticker": ticker, "signal": signal, "last_price": last}
        if signal and client is not None and account_id_key and config is not None:
            row.update(submit_protective_exit(client, account_id_key, position, last_price=float(last), config=config, confirm=confirm))
        results.append(row)
    return results
