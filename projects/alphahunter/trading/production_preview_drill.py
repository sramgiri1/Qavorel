"""Production preview drill history and no-place enforcement reports."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.broker.broker_audit import write_audit_event
from projects.alphahunter.broker.broker_redaction import redact

OUT = Path("projects/alphahunter/output/trading/production_preview")
HISTORY_JSONL = OUT / "production_preview_drill_history.jsonl"
HISTORY_HTML = OUT / "latest_production_preview_drill_history.html"
NO_PLACE_JSON = OUT / "latest_no_place_enforcement.json"
NO_PLACE_HTML = OUT / "latest_no_place_enforcement.html"


def append_preview_drill_history(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    ticket = payload.get("ticket") if isinstance(payload.get("ticket"), dict) else {}
    record = {
        "run_id": payload.get("run_id"),
        "timestamp": _now(),
        "profile": payload.get("profile") or "prod-preview-drill-1",
        "ticker": ticket.get("ticker"),
        "quantity": ticket.get("quantity"),
        "order_type": ticket.get("order_type"),
        "limit_price": ticket.get("limit_price"),
        "preview_status": payload.get("preview_status"),
        "preview_id_present": bool(payload.get("preview_id")),
        "broker_warnings": payload.get("warnings", []),
        "broker_errors": payload.get("errors", []),
        "production_place_called": False,
        "live_order_placed": False,
        "quote_status": ticket.get("quote_status"),
        "news_gate_status": ticket.get("news_gate_status"),
        "readiness_status": ticket.get("readiness_badge"),
        "account_key_source_redacted": redact(ticket.get("account_id_key_source")),
        "token_status": redact((payload.get("preflight") or {}).get("production_token_status", {})) if isinstance(payload.get("preflight"), dict) else {},
        "audit_event_ids": [],
    }
    HISTORY_JSONL.parent.mkdir(parents=True, exist_ok=True)
    with HISTORY_JSONL.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(redact(record), sort_keys=True) + "\n")
    write_preview_drill_history_html()
    return {"production_preview_drill_history_jsonl": str(HISTORY_JSONL), "production_preview_drill_history_html": str(HISTORY_HTML)}


def write_preview_drill_history_html(limit: int = 50) -> str:
    rows = []
    for record in _read_history(limit=limit):
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(record.get('timestamp') or ''))}</td>"
            f"<td>{html.escape(str(record.get('profile') or ''))}</td>"
            f"<td>{html.escape(str(record.get('ticker') or ''))}</td>"
            f"<td>{html.escape(str(record.get('preview_status') or ''))}</td>"
            f"<td>{html.escape(str(record.get('production_place_called') or False))}</td>"
            f"<td>{html.escape(str(record.get('news_gate_status') or ''))}</td>"
            "</tr>"
        )
    body = "\n".join(rows) or "<tr><td colspan='6'>No preview drill history yet.</td></tr>"
    HISTORY_HTML.parent.mkdir(parents=True, exist_ok=True)
    HISTORY_HTML.write_text(
        "<!doctype html><html><head><meta charset='utf-8'><title>Production Preview Drill History</title>"
        "<style>body{font-family:Arial,sans-serif;color:#111827;margin:28px}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style>"
        "</head><body><h1>Production Preview Drill History</h1>"
        "<table><thead><tr><th>Time</th><th>Profile</th><th>Ticker</th><th>Preview</th><th>Place Called</th><th>News Gate</th></tr></thead>"
        f"<tbody>{body}</tbody></table></body></html>",
        encoding="utf-8",
    )
    return str(HISTORY_HTML)


def write_no_place_enforcement(payload: dict[str, Any], *, request_paths: list[str] | None = None) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    paths = [str(path) for path in (request_paths or payload.get("broker_request_paths") or [])]
    place_paths = [path for path in paths if "/place" in path.lower()]
    ticket = payload.get("ticket") if isinstance(payload.get("ticket"), dict) else {}
    checks = {
        "production_place_endpoint_not_called": not bool(payload.get("production_place_called")) and not place_paths,
        "live_order_placed_false": bool(payload.get("live_order_placed")) is False,
        "no_place_order_request_body_generated": not bool(payload.get("place_request_body")),
        "no_place_url_invoked": not place_paths,
        "profile_execution_mode_preview_or_locked": str(payload.get("profile") or "") in {"prod-preview-1", "prod-preview-drill-1", "live-canary-dry-run"} or str(payload.get("environment") or "") == "production_preview_only",
        "preview_endpoint_called_at_most_once": int(payload.get("preview_succeeded_count") or 0) <= 1,
        "order_action_buy_only": str(ticket.get("order_action") or "BUY").upper() == "BUY",
        "quantity_one": int(ticket.get("quantity") or payload.get("quantity") or 1) == 1,
        "limit_only": str(ticket.get("order_type") or "LIMIT").upper() == "LIMIT",
    }
    status = "passed" if all(checks.values()) else "failed"
    report = {
        "generated_at": _now(),
        "profile": payload.get("profile"),
        "status": status,
        "checks": checks,
        "request_paths_redacted": redact(paths),
        "place_paths_detected": redact(place_paths),
        "production_place_called": False if not place_paths else True,
        "live_order_placed": bool(payload.get("live_order_placed")),
        "errors": [] if status == "passed" else ["No-place enforcement failed; a production place path or unsafe order shape was detected."],
    }
    safe = redact(report)
    NO_PLACE_JSON.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    NO_PLACE_HTML.write_text(_render_table_html("No-Place Enforcement", safe), encoding="utf-8")
    write_audit_event("no_place_enforcement_checked", environment="production", status=status, details={"profile": payload.get("profile"), "checks": checks})
    return {"no_place_enforcement_json": str(NO_PLACE_JSON), "no_place_enforcement_html": str(NO_PLACE_HTML)}


def _read_history(limit: int) -> list[dict[str, Any]]:
    if not HISTORY_JSONL.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in HISTORY_JSONL.read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]:
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            rows.append(item)
    return list(reversed(rows))


def _render_table_html(title: str, payload: dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><th>{html.escape(str(key))}</th><td><pre>{html.escape(json.dumps(value, indent=2, sort_keys=True) if isinstance(value, (dict, list)) else str(value))}</pre></td></tr>"
        for key, value in payload.items()
    )
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title>"
        "<style>body{font-family:Arial,sans-serif;color:#111827;margin:28px}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}pre{white-space:pre-wrap;margin:0}</style>"
        f"</head><body><h1>{html.escape(title)}</h1><table>{rows}</table></body></html>"
    )


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
