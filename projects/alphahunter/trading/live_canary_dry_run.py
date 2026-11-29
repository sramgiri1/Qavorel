"""Live-canary dry-run manifest generation."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.broker.broker_audit import write_audit_event
from projects.alphahunter.broker.broker_redaction import redact

OUT = Path("projects/alphahunter/output/trading/live_canary")


def write_live_canary_dry_run_outputs(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = build_live_canary_manifest(payload)
    safe_payload = redact({**payload, "live_canary_manifest": manifest})
    dry_json = OUT / "latest_live_canary_dry_run.json"
    dry_html = OUT / "latest_live_canary_dry_run.html"
    manifest_json = OUT / "latest_live_canary_manifest.json"
    manifest_html = OUT / "latest_live_canary_manifest.html"
    dry_json.write_text(json.dumps(safe_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    dry_html.write_text(_render_table_html("Live Canary Dry Run", safe_payload), encoding="utf-8")
    manifest_json.write_text(json.dumps(redact(manifest), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    manifest_html.write_text(_render_table_html("Live Canary Manifest", redact(manifest)), encoding="utf-8")
    write_audit_event("live_canary_manifest_created", environment="production", status="created", details={"ticker": manifest.get("ticker"), "live_trading_locked": True})
    write_audit_event("live_canary_place_blocked_locked_profile", environment="production", status="blocked", details={"production_place_allowed": False})
    return {
        "live_canary_dry_run_json": str(dry_json),
        "live_canary_dry_run_html": str(dry_html),
        "live_canary_manifest_json": str(manifest_json),
        "live_canary_manifest_html": str(manifest_html),
    }


def build_live_canary_manifest(payload: dict[str, Any]) -> dict[str, Any]:
    ticket = payload.get("ticket") if isinstance(payload.get("ticket"), dict) else {}
    return {
        "generated_at": _now(),
        "profile": "live-canary-dry-run",
        "ticker": ticket.get("ticker"),
        "company": ticket.get("company_name"),
        "side": "BUY",
        "quantity": 1,
        "order_type": "LIMIT",
        "limit_price": ticket.get("limit_price"),
        "account_environment": "production",
        "production_preview_id": payload.get("preview_id"),
        "production_preview_status": payload.get("preview_status"),
        "production_place_allowed": False,
        "live_trading_locked": True,
        "manual_confirmation_required_in_future": True,
        "kill_switch_status": "enabled_required_for_future_live_canary",
        "max_notional_status": "future_canary_one_share_limit",
        "audit_status": "audit_written" if payload.get("run_id") else "audit_pending",
        "reconciliation_plan": [
            "production preview must succeed",
            "future M27B place must use same ticket fingerprint",
            "order status reconciliation required after place",
            "position reconciliation required after place",
            "same-day exit only for emergency policy",
        ],
        "locked_notice": "Live placement is locked in this build. No production place endpoint was called.",
        "production_place_called": False,
        "live_order_placed": False,
    }


def _render_table_html(title: str, payload: dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><th>{html.escape(str(key))}</th><td><pre>{html.escape(json.dumps(value, indent=2, sort_keys=True) if isinstance(value, (dict, list)) else str(value))}</pre></td></tr>"
        for key, value in payload.items()
    )
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title>"
        "<style>body{font-family:Arial,sans-serif;color:#111827;margin:28px}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}pre{white-space:pre-wrap;margin:0}.notice{background:#eef2ff;border:1px solid #c7d2fe;border-radius:8px;padding:12px;margin:12px 0}</style>"
        f"</head><body><h1>{html.escape(title)}</h1><div class='notice'>Live placement is locked in this build. No production place endpoint was called.</div><table>{rows}</table></body></html>"
    )


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
