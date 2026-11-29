"""Context builders for global Qavorel emails."""

from __future__ import annotations

from typing import Any


def source_confidence_from_payload(payload: dict[str, Any], *, broker: bool = False) -> dict[str, Any]:
    orders = payload.get("orders") if isinstance(payload.get("orders"), list) else []
    tickets = [item.get("ticket") for item in orders if isinstance(item, dict) and isinstance(item.get("ticket"), dict)]
    first = tickets[0] if tickets else {}
    return {
        "quote": {
            "provider": first.get("quote_provider") or first.get("final_quote_provider") or first.get("sell_quote_provider") or payload.get("quote_provider") or "not evaluated",
            "freshness": first.get("quote_freshness") or first.get("final_quote_status") or first.get("sell_quote_freshness") or "not evaluated",
            "fetched_at": first.get("quote_fetched_at") or first.get("final_quote_fetched_at") or "not evaluated",
        },
        "news": {
            "provider": first.get("news_provider") or payload.get("news_provider") or "not evaluated",
            "status": first.get("news_gate_status") or payload.get("news_gate_status") or "not evaluated",
            "checked_count": _checked_count(tickets),
            "gate_impact": "sandbox blocked when unavailable" if broker else "analysis label only",
        },
        "setup": {
            "source": first.get("source_section") or payload.get("source") or "not evaluated",
            "plan_source": first.get("plan_source") or payload.get("plan_source") or "not evaluated",
        },
        "broker": {
            "environment": payload.get("environment") or ("sandbox" if broker else "none"),
            "preview_status": payload.get("preview_succeeded_count", "not evaluated"),
            "place_status": payload.get("placed_count", "not evaluated"),
            "production_endpoint_used": bool(payload.get("production_endpoint_used", False)),
            "live_orders_placed": int(payload.get("live_orders_placed") or 0),
        },
    }


def safety_from_payload(payload: dict[str, Any], *, kind: str) -> dict[str, Any]:
    if kind in {"sandbox_order_buy", "sandbox_order_sell"}:
        return {
            "environment": payload.get("environment") or "sandbox",
            "production_endpoint_used": bool(payload.get("production_endpoint_used", False)),
            "live_orders_placed": int(payload.get("live_orders_placed") or 0),
            "preview_before_place": "yes",
            "quantity_source": "user-requested fixed shares",
        }
    if kind == "production_preview":
        return {
            "environment": "production preview-only",
            "production_place_called": bool(payload.get("production_place_called", False)),
            "live_order_placed": bool(payload.get("live_order_placed", False)),
            "order_type": "LIMIT",
        }
    return {"workflow": "research only", "production_endpoint_used": False, "live_orders_placed": 0}


def report_status_from_payload(payload: dict[str, Any], *, attachments_enabled: bool = False) -> dict[str, Any]:
    return {
        "attachments_enabled": bool(attachments_enabled),
        "html_report": "written",
        "plain_text": "included",
        "errors": len(payload.get("errors", []) if isinstance(payload.get("errors"), list) else []),
        "warnings": len(payload.get("warnings", []) if isinstance(payload.get("warnings"), list) else []),
    }


def _checked_count(tickets: list[dict[str, Any]]) -> int:
    return sum(1 for item in tickets if item.get("latest_news_checked"))
