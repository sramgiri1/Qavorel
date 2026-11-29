"""HTML renderers for dashboard action artifacts."""

from __future__ import annotations

import html
from typing import Any


def render_action_audit_html(payload: dict[str, Any]) -> str:
    records = payload.get("records") if isinstance(payload.get("records"), list) else []
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(item.get('requested_at') or item.get('started_at') or ''))}</td>"
        f"<td>{html.escape(str(item.get('action_type') or ''))}</td>"
        f"<td>{html.escape(str(item.get('status') or ''))}</td>"
        f"<td>{html.escape(str(item.get('profile') or ''))}</td>"
        f"<td>{html.escape(str(item.get('preflight_status') or ''))}</td>"
        f"<td>{html.escape(str(item.get('broker_preview_called', False)))}</td>"
        f"<td>{html.escape(str(item.get('broker_place_called', False)))}</td>"
        f"<td>{html.escape(str(item.get('production_endpoint_used', False)))}</td>"
        f"<td>{html.escape(str(item.get('live_orders_placed', 0)))}</td>"
        f"<td>{html.escape(str(item.get('message') or ''))}</td>"
        "</tr>"
        for item in records[-100:]
    )
    fallback_row = '<tr><td colspan="10">No dashboard actions recorded.</td></tr>'
    return _page(
        "Qavorel Dashboard Action Audit",
        "<h1>Qavorel Dashboard Action Audit</h1>"
        "<p>Local dashboard actions only. Secrets, tokens, and account identifiers are redacted before writing.</p>"
        "<table><thead><tr><th>Time</th><th>Action</th><th>Status</th><th>Profile</th><th>Preflight</th><th>Preview</th><th>Place</th><th>Production Endpoint</th><th>Live Orders</th><th>Message</th></tr></thead>"
        f"<tbody>{rows or fallback_row}</tbody></table>",
    )


def render_manifest_html(payload: dict[str, Any]) -> str:
    if not payload:
        body = "<h1>Qavorel Dashboard Preview Manifest</h1><p>No preview manifest has been written yet.</p>"
    else:
        symbols = ", ".join(str(item) for item in payload.get("ticket_symbols", []))
        warnings = "".join(f"<li>{html.escape(str(w))}</li>" for w in payload.get("warnings", []))
        errors = "".join(f"<li>{html.escape(str(e))}</li>" for e in payload.get("errors", []))
        body = (
            "<h1>Qavorel Dashboard Preview Manifest</h1>"
            "<table><tbody>"
            f"<tr><th>Preview ID</th><td>{html.escape(str(payload.get('dashboard_preview_id', '')))}</td></tr>"
            f"<tr><th>Action ID</th><td>{html.escape(str(payload.get('action_id', '')))}</td></tr>"
            f"<tr><th>Execution Mode</th><td>{html.escape(str(payload.get('execution_mode', '')))}</td></tr>"
            f"<tr><th>Expires At</th><td>{html.escape(str(payload.get('expires_at', '')))}</td></tr>"
            f"<tr><th>Tickets Previewed</th><td>{html.escape(str(payload.get('tickets_previewed', 0)))}</td></tr>"
            f"<tr><th>Symbols</th><td>{html.escape(symbols)}</td></tr>"
            f"<tr><th>Place Allowed</th><td>{html.escape(str(payload.get('place_allowed', False)))}</td></tr>"
            f"<tr><th>Bridge Available</th><td>{html.escape(str(payload.get('place_bridge_available', False)))}</td></tr>"
            f"<tr><th>Production Endpoint Used</th><td>{html.escape(str(payload.get('production_endpoint_used', False)))}</td></tr>"
            f"<tr><th>Live Orders Placed</th><td>{html.escape(str(payload.get('live_orders_placed', 0)))}</td></tr>"
            "</tbody></table>"
            f"<h2>Warnings</h2><ul>{warnings or '<li>None</li>'}</ul>"
            f"<h2>Errors</h2><ul>{errors or '<li>None</li>'}</ul>"
        )
    return _page("Qavorel Dashboard Preview Manifest", body)


def render_status_html(payload: dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><th>{html.escape(str(key))}</th><td>{html.escape(str(value))}</td></tr>"
        for key, value in payload.items()
        if key not in {"warnings", "errors", "output_paths"}
    )
    warnings = "".join(f"<li>{html.escape(str(w))}</li>" for w in payload.get("warnings", []))
    errors = "".join(f"<li>{html.escape(str(e))}</li>" for e in payload.get("errors", []))
    return _page(
        "Qavorel Dashboard Action Status",
        "<h1>Qavorel Dashboard Action Status</h1>"
        f"<table><tbody>{rows}</tbody></table>"
        f"<h2>Warnings</h2><ul>{warnings or '<li>None</li>'}</ul>"
        f"<h2>Errors</h2><ul>{errors or '<li>None</li>'}</ul>",
    )


def _page(title: str, body: str) -> str:
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}"
        "table{border-collapse:collapse;width:100%;margin:14px 0}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}"
        "th{background:#f9fafb}code{background:#f3f4f6;padding:2px 4px;border-radius:4px}</style>"
        "</head><body>"
        f"{body}</body></html>"
    )
