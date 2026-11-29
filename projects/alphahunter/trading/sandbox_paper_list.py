"""List Qavorel sandbox paper orders and positions."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.broker.broker_audit import write_audit_event
from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.broker.etrade.etrade_account_selection import resolve_account_id_key
from projects.alphahunter.broker.etrade.etrade_client import ETradeClient
from projects.alphahunter.broker.etrade.etrade_config import load_etrade_config
from projects.alphahunter.broker.etrade.etrade_token_store import load_token
from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata

from .sandbox_paper_ledger import compute_positions, read_ledger_events, write_positions_outputs

OUT = Path("projects/alphahunter/output/trading/sandbox_paper")
ORDER_LIST_JSON = OUT / "latest_sandbox_order_list.json"
ORDER_LIST_HTML = OUT / "latest_sandbox_order_list.html"
POSITIONS_LIST_JSON = OUT / "latest_sandbox_positions.json"
POSITIONS_LIST_HTML = OUT / "latest_sandbox_positions.html"


def list_sandbox_orders(*, include_broker: bool = True, client: Any | None = None) -> dict[str, Any]:
    write_audit_event("sandbox_order_list_requested", environment="sandbox", status="requested")
    local_events = read_ledger_events()
    broker_payload: Any = None
    broker_error: str | None = None
    if include_broker:
        try:
            cfg = load_etrade_config()
            cfg.update({"environment": "sandbox", "enabled": True, "allow_read_only": True})
            token = load_token()
            account_id_key = resolve_account_id_key(environment="sandbox", required=True)
            active = client or ETradeClient(cfg, token=token)
            broker_payload = active.open_orders(account_id_key) if hasattr(active, "open_orders") else active.request("GET", f"/v1/accounts/{account_id_key}/orders").data
        except Exception as exc:
            broker_error = f"{type(exc).__name__}: {exc}"
    rows = [_order_row(event) for event in local_events]
    repeated = _has_repeated_broker_ids(local_events)
    payload = {
        **brand_metadata(),
        "generated_at": _now(),
        "environment": "sandbox",
        "local_order_count": len(rows),
        "broker_order_list_attempted": bool(include_broker),
        "broker_order_payload_redacted": redact(broker_payload),
        "broker_order_error": broker_error,
        "warnings": ["E*TRADE sandbox response appears canned or repeated. Local Qavorel ledger is the source of truth for sandbox paper bookkeeping."] if repeated else [],
        "orders": rows,
    }
    write_order_list_outputs(payload)
    write_audit_event("sandbox_order_list_completed", environment="sandbox", status="succeeded", details={"local_order_count": len(rows), "broker_error": broker_error})
    return payload


def list_sandbox_positions() -> dict[str, Any]:
    write_audit_event("sandbox_position_list_requested", environment="sandbox", status="requested")
    write_positions_outputs()
    positions = compute_positions()
    payload = {**brand_metadata(), "generated_at": _now(), "environment": "sandbox", "positions": positions}
    OUT.mkdir(parents=True, exist_ok=True)
    POSITIONS_LIST_JSON.write_text(json.dumps(redact(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    POSITIONS_LIST_HTML.write_text(_positions_html(payload), encoding="utf-8")
    write_audit_event("sandbox_position_list_completed", environment="sandbox", status="succeeded", details={"position_count": len(positions)})
    return payload


def write_order_list_outputs(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    safe = redact(payload)
    ORDER_LIST_JSON.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    ORDER_LIST_HTML.write_text(_orders_html(safe), encoding="utf-8")
    return {"json": str(ORDER_LIST_JSON), "html": str(ORDER_LIST_HTML)}


def _order_row(event: dict[str, Any]) -> dict[str, Any]:
    return {
        "qavorel_order_id": event.get("qavorel_order_id"),
        "sandbox_order_id": event.get("sandbox_order_id") or event.get("broker_order_id"),
        "ticker": event.get("ticker"),
        "action": event.get("action"),
        "quantity": event.get("quantity"),
        "limit_price": event.get("limit_price"),
        "preview_status": event.get("preview_status"),
        "place_status": event.get("place_status"),
        "cancel_status": event.get("cancel_status"),
        "created_at": event.get("created_at"),
        "source": "local_ledger",
        "reconciliation_status": "broker_canned_response" if event.get("sandbox_order_id") else "local_only",
    }


def _has_repeated_broker_ids(events: list[dict[str, Any]]) -> bool:
    ids = [str(item.get("sandbox_order_id") or item.get("broker_order_id") or "") for item in events]
    ids = [item for item in ids if item]
    return len(set(ids)) < len(ids)


def _orders_html(payload: dict[str, Any]) -> str:
    rows = ""
    for item in payload.get("orders", []):
        rows += (
            "<tr>"
            f"<td>{html.escape(str(item.get('qavorel_order_id') or ''))}</td>"
            f"<td>{html.escape(str(item.get('sandbox_order_id') or ''))}</td>"
            f"<td>{html.escape(str(item.get('ticker') or ''))}</td>"
            f"<td>{html.escape(str(item.get('action') or ''))}</td>"
            f"<td>{html.escape(str(item.get('quantity') or ''))}</td>"
            f"<td>{_money(item.get('limit_price'))}</td>"
            f"<td>{html.escape(str(item.get('preview_status') or ''))}</td>"
            f"<td>{html.escape(str(item.get('place_status') or ''))}</td>"
            f"<td>{html.escape(str(item.get('cancel_status') or ''))}</td>"
            f"<td>{html.escape(str(item.get('created_at') or ''))}</td>"
            f"<td>{html.escape(str(item.get('reconciliation_status') or ''))}</td>"
            "</tr>"
        )
    rows = rows or "<tr><td colspan='11'>No local sandbox paper orders.</td></tr>"
    warnings = "".join(f"<li>{html.escape(str(item))}</li>" for item in payload.get("warnings", []))
    warning_block = f"<div class='warn'><ul>{warnings}</ul></div>" if warnings else ""
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Sandbox Paper Orders</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}.warn{background:#fffbeb;border:1px solid #f59e0b;padding:10px;border-radius:8px}</style>"
        f"</head><body><h1>{PRODUCT_BRAND} Sandbox Paper Orders</h1>"
        f"{warning_block}"
        "<table><thead><tr><th>Qavorel Order ID</th><th>Sandbox Order ID</th><th>Ticker</th><th>Action</th><th>Qty</th><th>Limit</th><th>Preview</th><th>Place</th><th>Cancel</th><th>Created</th><th>Reconciliation</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></body></html>"
    )


def _positions_html(payload: dict[str, Any]) -> str:
    rows = ""
    for item in payload.get("positions", []):
        rows += (
            "<tr>"
            f"<td>{html.escape(str(item.get('ticker') or ''))}</td>"
            f"<td>{html.escape(str(item.get('net_quantity') or 0))}</td>"
            f"<td>{_money(item.get('average_buy_price'))}</td>"
            f"<td>{_money(item.get('last_buy_price'))}</td>"
            f"<td>{_money(item.get('last_sell_price'))}</td>"
            f"<td>{_money(item.get('realized_paper_pnl'))}</td>"
            f"<td>{html.escape(str(item.get('latest_status') or ''))}</td>"
            f"<td>{html.escape(str(bool(item.get('eligible_to_sell'))))}</td>"
            f"<td>{html.escape('; '.join(str(v) for v in item.get('notes', [])))}</td>"
            "</tr>"
        )
    rows = rows or "<tr><td colspan='9'>No local sandbox paper positions.</td></tr>"
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Sandbox Paper Positions</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style>"
        f"</head><body><h1>{PRODUCT_BRAND} Sandbox Paper Positions</h1>"
        "<table><thead><tr><th>Ticker</th><th>Net Qty</th><th>Avg Buy</th><th>Last Buy</th><th>Last Sell</th><th>Realized PnL</th><th>Status</th><th>Eligible To Sell</th><th>Notes</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></body></html>"
    )


def _money(value: Any) -> str:
    if value in {None, ""}:
        return ""
    try:
        return f"${float(value):.2f}"
    except (TypeError, ValueError):
        return html.escape(str(value))


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
