"""Broker audit logging with mandatory redaction."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import TRADE_GUARD_NAME
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri

from .broker_redaction import redact

AUDIT_DIR = Path("projects/alphahunter/output/trading/audit")
AUDIT_JSONL = AUDIT_DIR / "trade_audit_events.jsonl"
AUDIT_HTML = AUDIT_DIR / "latest_trade_audit.html"
STRUCTURED_BROKER_JSONL = AUDIT_DIR / "broker_events.jsonl"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def write_audit_event(
    event_type: str,
    *,
    broker: str = "etrade",
    environment: str = "sandbox",
    status: str = "info",
    message: str = "",
    details: dict[str, Any] | None = None,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    out_dir = Path(output_dir) if output_dir else AUDIT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = out_dir / AUDIT_JSONL.name
    html_path = out_dir / AUDIT_HTML.name
    event = {
        "event_type": event_type,
        "timestamp": utc_now(),
        "broker": broker,
        "environment": environment,
        "status": status,
        "message": message,
        "safe_details": redact(details or {}),
    }
    with jsonl_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, sort_keys=True) + "\n")
    structured_path = out_dir / STRUCTURED_BROKER_JSONL.name
    structured = {
        "schema": "qavorel.broker.event.v1",
        "event_type": event_type,
        "timestamp": event["timestamp"],
        "broker": broker,
        "environment": environment,
        "status": status,
        "message": message,
        "details": event["safe_details"],
    }
    with structured_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(structured, sort_keys=True) + "\n")
    render_latest_audit_report(jsonl_path=jsonl_path, html_path=html_path)
    return event


def read_audit_events(jsonl_path: str | Path = AUDIT_JSONL, limit: int = 200) -> list[dict[str, Any]]:
    path = Path(jsonl_path)
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]:
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            rows.append(item)
    return rows


def render_latest_audit_report(
    *,
    jsonl_path: str | Path = AUDIT_JSONL,
    html_path: str | Path = AUDIT_HTML,
) -> str:
    events = read_audit_events(jsonl_path)
    rows = []
    for event in reversed(events[-100:]):
        details = html.escape(json.dumps(event.get("safe_details", {}), sort_keys=True))
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(event.get('timestamp', '')))}</td>"
            f"<td>{html.escape(str(event.get('event_type', '')))}</td>"
            f"<td>{html.escape(str(event.get('status', '')))}</td>"
            f"<td>{html.escape(str(event.get('message', '')))}</td>"
            f"<td><code>{details}</code></td>"
            "</tr>"
        )
    body = "\n".join(rows) or "<tr><td colspan='5'>No broker audit events recorded.</td></tr>"
    doc = (
        f"<!doctype html><html><head><meta charset='utf-8'><title>{html.escape(TRADE_GUARD_NAME)} Trade Audit</title>"
        f"<link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif;margin:28px;color:#111827}"
        "table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}"
        "code{font-size:12px;white-space:pre-wrap}.brand{display:flex;gap:10px;align-items:center}.brand img{width:48px;height:auto}</style></head><body>"
        f"<div class='brand'>{data_uri_img_tag('icon_mark', width=48)}<h1>{html.escape(TRADE_GUARD_NAME)} Broker Audit</h1></div>"
        "<p>Secrets, OAuth tokens, and account identifiers are redacted before writing audit output.</p>"
        "<table><thead><tr><th>Time</th><th>Event</th><th>Status</th><th>Message</th><th>Details</th></tr></thead>"
        f"<tbody>{body}</tbody></table></body></html>"
    )
    path = Path(html_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(doc, encoding="utf-8")
    return str(path)
