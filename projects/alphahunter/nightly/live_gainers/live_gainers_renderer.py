"""Render and write live gainer reports."""

from __future__ import annotations

import json
from html import escape
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri
from projects.alphahunter.nightly.config import resolve_path


OUTPUT_DIR = Path("projects/alphahunter/output/nightly/live_gainers")


def write_live_gainer_outputs(payload: dict[str, Any], *, output_dir: str | Path = OUTPUT_DIR) -> dict[str, str]:
    out = resolve_path(str(output_dir))
    out.mkdir(parents=True, exist_ok=True)
    market_json = out / "latest_live_market_gainers.json"
    market_html = out / "latest_live_market_gainers.html"
    sp500_json = out / "latest_sp500_gainers.json"
    sp500_html = out / "latest_sp500_gainers.html"
    summary_json = out / "latest_gainer_discovery_summary.json"
    diagnostics_json = out / "latest_gainer_diagnostics.json"
    diagnostics_html = out / "latest_gainer_diagnostics.html"
    manual_html = out / "manual_seed_analysis.html"
    market_json.write_text(json.dumps({"gainers": payload.get("market_gainers", []), "summary": payload.get("summary", {})}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    sp500_json.write_text(json.dumps({"gainers": payload.get("sp500_gainers", []), "summary": payload.get("summary", {})}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary_json.write_text(json.dumps(payload.get("summary", {}), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    diagnostics_json.write_text(json.dumps(payload.get("diagnostics", {}), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    market_html.write_text(_render_table("Live Market Gainers", payload.get("market_gainers", []), payload), encoding="utf-8")
    sp500_html.write_text(_render_table("Live S&P 500 Gainers", payload.get("sp500_gainers", []), payload), encoding="utf-8")
    diagnostics_html.write_text(_render_diagnostics(payload), encoding="utf-8")
    manual_html.write_text(_render_manual_seed(payload), encoding="utf-8")
    return {
        "live_market_gainers_json": str(market_json),
        "live_market_gainers_html": str(market_html),
        "live_sp500_gainers_json": str(sp500_json),
        "live_sp500_gainers_html": str(sp500_html),
        "live_gainer_summary_json": str(summary_json),
        "live_gainer_diagnostics_json": str(diagnostics_json),
        "live_gainer_diagnostics_html": str(diagnostics_html),
        "manual_seed_analysis_html": str(manual_html),
    }


def _render_table(title: str, rows: list[dict[str, Any]], payload: dict[str, Any]) -> str:
    body = "".join(
        "<tr>"
        f"<td>{escape(str(item.get('ticker') or ''))}</td>"
        f"<td>{escape(str(item.get('company_name') or ''))}</td>"
        f"<td>{escape(str(item.get('sector') or ''))}</td>"
        f"<td>{escape(_fmt(item.get('percent_change'), suffix='%'))}</td>"
        f"<td>{escape(_fmt(item.get('current_price'), prefix='$'))}</td>"
        f"<td>{escape(_fmt(item.get('relative_volume'), suffix='x'))}</td>"
        f"<td>{escape(_fmt(item.get('dollar_volume'), prefix='$'))}</td>"
        f"<td>{escape(str(item.get('provider_source') or ''))}</td>"
        "</tr>"
        for item in rows
    ) or '<tr><td colspan="8">No gainers available.</td></tr>'
    return _page(title, f"<p>Provider source: {escape(str(payload.get('summary', {}).get('provider_source') or 'unknown'))}</p><table><thead><tr><th>Ticker</th><th>Company</th><th>Sector</th><th>Move</th><th>Price</th><th>Rel Vol</th><th>Dollar Vol</th><th>Source</th></tr></thead><tbody>{body}</tbody></table>")


def _render_diagnostics(payload: dict[str, Any]) -> str:
    diag = payload.get("diagnostics", {}) if isinstance(payload.get("diagnostics"), dict) else {}
    seeds = diag.get("manual_seed_analysis", []) if isinstance(diag.get("manual_seed_analysis"), list) else []
    seed_rows = "".join(
        f"<tr><td>{escape(str(item.get('ticker')))}</td><td>{escape(str(item.get('found')))}</td><td>{escape(str(item.get('sp500_member')))}</td><td>{escape(str(item.get('selected_as_mover')))}</td><td>{escape(str(item.get('reason') or ''))}</td></tr>"
        for item in seeds
    ) or '<tr><td colspan="5">No manual seed tickers supplied.</td></tr>'
    content = (
        f"<p>Status: <strong>{escape(str(payload.get('summary', {}).get('status') or 'unknown'))}</strong></p>"
        f"<p>Provider used: {escape(str(payload.get('summary', {}).get('provider_source') or 'unknown'))}</p>"
        f"<p>Symbols considered: {escape(str(payload.get('summary', {}).get('symbols_considered') or 0))}</p>"
        "<h2>Manual Seed Analysis</h2>"
        f"<table><thead><tr><th>Ticker</th><th>Found</th><th>S&P 500</th><th>Mover</th><th>Reason</th></tr></thead><tbody>{seed_rows}</tbody></table>"
    )
    return _page("Live Gainer Diagnostics", content)


def _render_manual_seed(payload: dict[str, Any]) -> str:
    return _render_diagnostics(payload).replace("Live Gainer Diagnostics", "Manual Seed Analysis")


def _page(title: str, content: str) -> str:
    return (
        f"<!doctype html><html><head><meta charset=\"utf-8\"><title>{PRODUCT_BRAND} {escape(title)}</title>"
        f"<link rel=\"icon\" href=\"{favicon_data_uri()}\">"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:1100px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}table{width:100%;border-collapse:collapse}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}th{background:#f8fafc}</style>"
        f"</head><body><main><div style=\"text-align:center\">{data_uri_img_tag('icon_mark', width=56)}<h1>{PRODUCT_BRAND} {escape(title)}</h1></div>{content}</main></body></html>"
    )


def _fmt(value: Any, *, prefix: str = "", suffix: str = "") -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "n/a"
    if abs(number) >= 1_000_000:
        return f"{prefix}{number / 1_000_000:.1f}M{suffix}"
    return f"{prefix}{number:.2f}{suffix}"
