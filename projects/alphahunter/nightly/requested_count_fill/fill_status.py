"""Status and heartbeat writers for requested-count fill."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri
from projects.alphahunter.nightly.config import resolve_path

OUTPUT_DIR = Path("projects/alphahunter/output/nightly/requested_count_fill")


def write_fill_heartbeat(payload: dict[str, Any], *, output_dir: str | Path = OUTPUT_DIR) -> str:
    out = resolve_path(str(output_dir))
    out.mkdir(parents=True, exist_ok=True)
    path = out / "latest_fill_heartbeat.json"
    path.write_text(json.dumps({**brand_metadata(), **payload, "last_updated_at": _now()}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return str(path)


def write_fill_status(payload: dict[str, Any], *, output_dir: str | Path = OUTPUT_DIR) -> dict[str, str]:
    out = resolve_path(str(output_dir))
    out.mkdir(parents=True, exist_ok=True)
    data = {**brand_metadata(), **payload, "generated_at": _now()}
    json_path = out / "latest_fill_status.json"
    html_path = out / "latest_fill_status.html"
    json_path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_render_status_html(data), encoding="utf-8")
    return {"json": str(json_path), "html": str(html_path)}


def _render_status_html(payload: dict[str, Any]) -> str:
    rows = []
    for section, data in (payload.get("sections") or {}).items():
        pools = ", ".join(str(item.get("pool_name")) for item in data.get("pools_scanned", []) if isinstance(item, dict))
        rows.append(
            "<tr>"
            f"<td>{escape(str(section))}</td>"
            f"<td>{escape(str(data.get('requested_count', 0)))}</td>"
            f"<td>{escape(str(data.get('filled_count', 0)))}</td>"
            f"<td>{escape(str(data.get('status', '')))}</td>"
            f"<td>{escape(', '.join(str(t) for t in data.get('selected_tickers', [])))}</td>"
            f"<td>{escape(str(data.get('candidates_scanned', 0)))}</td>"
            f"<td>{escape(pools)}</td>"
            f"<td>{escape(str(data.get('terminal_reason') or ''))}</td>"
            "</tr>"
        )
    body = "".join(rows) or '<tr><td colspan="8">No requested sections.</td></tr>'
    return (
        f"<!doctype html><html><head><meta charset=\"utf-8\"><title>{PRODUCT_BRAND} Requested Count Fill Status</title>"
        f"<link rel=\"icon\" href=\"{favicon_data_uri()}\">"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:1000px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}table{width:100%;border-collapse:collapse}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}th{background:#f8fafc}</style>"
        "</head><body><main>"
        f"<div style=\"text-align:center\">{data_uri_img_tag('icon_mark', width=56)}<h1>{PRODUCT_BRAND} Requested Count Fill Status</h1></div>"
        f"<p>Status: <strong>{escape(str(payload.get('status')))}</strong></p>"
        f"<p>Terminal reason: {escape(str(payload.get('terminal_reason') or ''))}</p>"
        "<table><thead><tr><th>Section</th><th>Requested</th><th>Filled</th><th>Status</th><th>Selected</th><th>Scanned</th><th>Pools</th><th>Reason</th></tr></thead>"
        f"<tbody>{body}</tbody></table>"
        "</main></body></html>"
    )


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
