"""Diagnostics writer for requested-count fill."""

from __future__ import annotations

import json
from html import escape
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri
from projects.alphahunter.nightly.config import resolve_path
from .fill_status import OUTPUT_DIR


def write_fill_diagnostics(payload: dict[str, Any], *, output_dir: str | Path = OUTPUT_DIR) -> dict[str, str]:
    out = resolve_path(str(output_dir))
    out.mkdir(parents=True, exist_ok=True)
    data = {**brand_metadata(), **payload}
    json_path = out / "latest_fill_diagnostics.json"
    html_path = out / "latest_fill_diagnostics.html"
    json_path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_render_html(data), encoding="utf-8")
    return {"json": str(json_path), "html": str(html_path)}


def _render_html(payload: dict[str, Any]) -> str:
    pool_rows = []
    pools = payload.get("pools_scanned") if isinstance(payload.get("pools_scanned"), dict) else {}
    for section, section_pools in pools.items():
        for pool in section_pools or []:
            if not isinstance(pool, dict):
                continue
            pool_rows.append(
                "<tr>"
                f"<td>{escape(str(section))}</td>"
                f"<td>{escape(str(pool.get('pool_name') or 'unknown'))}</td>"
                f"<td>{escape(str(pool.get('candidates_scanned') or 0))}</td>"
                "</tr>"
            )
    pool_body = "".join(pool_rows) or '<tr><td colspan="3">No pool expansion data was recorded.</td></tr>'
    rows = []
    for item in payload.get("diagnostics", []):
        rows.append(
            "<tr>"
            f"<td>{escape(str(item.get('section') or ''))}</td>"
            f"<td>{escape(str(item.get('ticker') or ''))}</td>"
            f"<td>{escape(str(item.get('status') or ''))}</td>"
            f"<td>{escape(', '.join(str(v) for v in item.get('blockers', [])))}</td>"
            f"<td>{escape(str(item.get('next_action_condition') or ''))}</td>"
            "</tr>"
        )
    body = "".join(rows) or '<tr><td colspan="5">No rejected candidates.</td></tr>'
    terminal_status = escape(str(payload.get("terminal_status") or payload.get("status") or "unknown"))
    terminal_reason = escape(str(payload.get("terminal_reason") or ""))
    return (
        f"<!doctype html><html><head><meta charset=\"utf-8\"><title>{PRODUCT_BRAND} Fill Diagnostics</title>"
        f"<link rel=\"icon\" href=\"{favicon_data_uri()}\">"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:1100px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}.pill{display:inline-block;background:#eef2ff;color:#3730a3;border-radius:999px;padding:4px 10px;font-weight:700}table{width:100%;border-collapse:collapse;margin-top:12px;margin-bottom:22px}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}th{background:#f8fafc}h2{font-size:18px;margin-top:22px}</style>"
        "</head><body><main>"
        f"<div style=\"text-align:center\">{data_uri_img_tag('icon_mark', width=56)}<h1>{PRODUCT_BRAND} Requested Count Fill Diagnostics</h1></div>"
        f"<p><span class=\"pill\">Terminal status: {terminal_status}</span></p>"
        f"<p>{terminal_reason}</p>"
        "<h2>Pool Expansion</h2>"
        "<table><thead><tr><th>Section</th><th>Pool</th><th>Candidates scanned</th></tr></thead>"
        f"<tbody>{pool_body}</tbody></table>"
        "<h2>Rejected Candidates</h2>"
        "<table><thead><tr><th>Section</th><th>Ticker</th><th>Status</th><th>Blockers</th><th>Next condition</th></tr></thead>"
        f"<tbody>{body}</tbody></table>"
        "</main></body></html>"
    )
