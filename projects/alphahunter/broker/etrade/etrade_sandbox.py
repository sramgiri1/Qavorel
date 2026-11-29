"""Sandbox order lifecycle validation."""

from __future__ import annotations

import argparse
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PREVIEW_DESK_NAME
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri
from projects.alphahunter.broker.broker_audit import write_audit_event
from projects.alphahunter.broker.broker_errors import BrokerSafetyError
from projects.alphahunter.broker.broker_redaction import redact

from .etrade_account_selection import resolve_account_id_key
from .etrade_client import ETradeClient
from .etrade_config import credentials_from_env, load_etrade_config
from .etrade_orders import cancel_order, extract_order_id, place_order, preview_order, ticket_preview_fingerprint
from .etrade_types import ETradeOrderTicket

OUT = Path("projects/alphahunter/output/broker/etrade/sandbox")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="E*TRADE sandbox validation")
    parser.add_argument("--validate-order-lifecycle", action="store_true")
    parser.add_argument("--symbol", default="AAPL")
    parser.add_argument("--action", default="BUY")
    parser.add_argument("--quantity", type=int, default=1)
    parser.add_argument("--order-type", default="LIMIT")
    parser.add_argument("--limit-price", type=float, default=1.0)
    parser.add_argument("--regular-session", action="store_true")
    parser.add_argument("--good-for-day", action="store_true")
    parser.add_argument("--confirm-sandbox-place", action="store_true")
    parser.add_argument("--cancel-after-place", action="store_true")
    parser.add_argument("--account-id-key")
    parser.add_argument("--config")
    args = parser.parse_args(argv)
    if not args.validate_order_lifecycle:
        print("No sandbox action requested.")
        return 0
    ticket = ETradeOrderTicket(
        symbol=args.symbol.upper(),
        quantity=args.quantity,
        limit_price=args.limit_price,
        order_action=args.action.upper(),
        price_type=args.order_type.upper(),
        market_session="REGULAR" if args.regular_session else "REGULAR",
        order_term="GOOD_FOR_DAY" if args.good_for_day else "GOOD_FOR_DAY",
        client_order_id=f"AHSBX{int(datetime.now().timestamp())}",
    )
    payload = validate_order_lifecycle(
        config_path=args.config,
        ticket=ticket,
        account_id_key=args.account_id_key,
        confirm_sandbox_place=args.confirm_sandbox_place,
        cancel_after_place=args.cancel_after_place,
    )
    write_sandbox_outputs(payload)
    print(f"E*TRADE sandbox validation: {payload.get('status')}")
    return 0 if payload.get("status") not in {"failed"} else 2


def validate_order_lifecycle(
    *,
    config_path: str | None = None,
    client: Any | None = None,
    ticket: ETradeOrderTicket | None = None,
    account_id_key: str | None = None,
    confirm_sandbox_place: bool = False,
    cancel_after_place: bool = True,
) -> dict[str, Any]:
    config = load_etrade_config(config_path)
    config["environment"] = "sandbox"
    config["enabled"] = True
    config["allow_sandbox_preview"] = True
    config["allow_sandbox_place"] = bool(confirm_sandbox_place)
    payload: dict[str, Any] = {
        "generated_at": _utc_now(),
        "environment": config.get("environment"),
        "status": "blocked",
        "steps": [],
        "credentials_present": bool(credentials_from_env().get("consumer_key") and credentials_from_env().get("consumer_secret")),
        "sandbox_place_confirmed": bool(confirm_sandbox_place),
        "cancel_after_place": bool(cancel_after_place),
        "warnings": [],
        "errors": [],
    }
    try:
        if not config.get("enabled"):
            raise BrokerSafetyError("E*TRADE broker integration is disabled.")
        if config.get("environment") != "sandbox":
            raise BrokerSafetyError("Sandbox validation refuses production environment.")
        if not config.get("allow_sandbox_preview") or not config.get("allow_sandbox_place"):
            raise BrokerSafetyError("Sandbox preview/place are disabled by config.")
        active_client = client or ETradeClient(config)
        account_id_key = resolve_account_id_key(explicit_account_id_key=account_id_key, environment="sandbox", required=True)
        ticket = ticket or ETradeOrderTicket(symbol="AAPL", quantity=1, limit_price=1.0, client_order_id=f"AHSBX{int(datetime.now().timestamp())}")
        payload["ticket"] = redact(ticket.to_dict())
        payload["order_payload_shape"] = "etrade_json_v1"
        payload["account_id_key_present"] = bool(account_id_key)
        preview = preview_order(active_client, account_id_key, ticket, config)
        payload["steps"].append({"step": "preview", "status": preview.status, "preview_id": preview.preview_id})
        if not preview.preview_id:
            raise BrokerSafetyError("Sandbox preview did not return previewId.")
        placed = place_order(active_client, account_id_key, ticket, preview_id=preview.preview_id, preview_fingerprint=ticket_preview_fingerprint(ticket), config={**config, "kill_switch_enabled": False})
        payload["steps"].append({"step": "place", "status": "succeeded", "response": redact(placed)})
        order_id = extract_order_id(placed)
        if not order_id:
            raise BrokerSafetyError("Sandbox place response did not return orderId; cancel was not attempted.")
        if cancel_after_place:
            cancelled = cancel_order(active_client, account_id_key, order_id, config=config)
            payload["steps"].append({"step": "cancel", "status": "succeeded", "response": redact(cancelled)})
        else:
            payload["steps"].append({"step": "cancel", "status": "skipped"})
        payload["status"] = "passed"
        write_audit_event("sandbox_order_place_succeeded", environment="sandbox", status="succeeded", details={"symbol": ticket.symbol, "clientOrderId": ticket.client_order_id})
    except Exception as exc:
        payload["status"] = "failed" if config.get("allow_sandbox_place") else "blocked"
        payload["errors"].append(f"{type(exc).__name__}: {exc}")
        write_audit_event("sandbox_order_place_requested", environment="sandbox", status=payload["status"], message=type(exc).__name__)
    return redact(payload)


def write_sandbox_outputs(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    json_path = OUT / "latest_sandbox_validation.json"
    html_path = OUT / "latest_sandbox_validation.html"
    json_path.write_text(json.dumps(redact(payload), indent=2, sort_keys=True), encoding="utf-8")
    rows = "".join(f"<tr><th>{html.escape(str(k))}</th><td>{html.escape(str(v))}</td></tr>" for k, v in redact(payload).items())
    html_path.write_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(PREVIEW_DESK_NAME)} E*TRADE Sandbox Validation</title>"
        f"<link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;color:#111827;margin:28px}.brand{display:flex;gap:10px;align-items:center}.brand img{width:48px;height:auto}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style>"
        "</head><body>"
        f"<div class='brand'>{data_uri_img_tag('icon_mark', width=48)}<h1>{html.escape(PREVIEW_DESK_NAME)} E*TRADE Sandbox Validation</h1></div><table>{rows}</table></body></html>",
        encoding="utf-8",
    )
    return {"sandbox_validation_json": str(json_path), "sandbox_validation_html": str(html_path)}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    raise SystemExit(main())
