"""HTML rendering for earnings setup integration."""

from __future__ import annotations

import html
import json
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND


def render_earnings_setup_html(payload: dict[str, Any]) -> str:
    quality = payload.get("quality", {}) if isinstance(payload.get("quality"), dict) else payload
    rows = ""
    for row in payload.get("candidates", []):
        rows += (
            "<tr>"
            f"<td>{html.escape(str(row.get('ticker') or ''))}</td>"
            f"<td>{html.escape(str(row.get('company_name') or ''))}</td>"
            f"<td>{html.escape(str(row.get('report_date') or ''))}</td>"
            f"<td>{html.escape(str(row.get('report_time') or ''))}</td>"
            f"<td>{html.escape(str(row.get('setup_engine_status') or ''))}</td>"
            f"<td>{html.escape(str(row.get('setup_engine_fallback_reason') or ''))}</td>"
            f"<td>{html.escape(str(row.get('final_action') or ''))}</td>"
            "</tr>"
        )
    rows = rows or "<tr><td colspan='7'>No candidates.</td></tr>"
    quality_rows = "".join(
        f"<tr><th>{html.escape(str(key))}</th><td>{html.escape(json.dumps(value, sort_keys=True) if isinstance(value, (list, dict)) else str(value))}</td></tr>"
        for key, value in quality.items()
    )
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Earnings Setup Engine</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%;margin-bottom:20px}"
        "td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}.meta{color:#64748b}</style></head><body>"
        f"<h1>{PRODUCT_BRAND} Earnings Setup Engine</h1>"
        f"<p class='meta'>Mode: {html.escape(str(payload.get('mode') or 'earnings_setup'))}</p>"
        "<h2>Candidates</h2><table><thead><tr><th>Ticker</th><th>Company</th><th>Date</th><th>Time</th><th>Engine</th><th>Fallback</th><th>Final Action</th></tr></thead>"
        f"<tbody>{rows}</tbody></table><h2>Quality</h2><table>{quality_rows}</table></body></html>"
    )
