"""Render and write S&P 500 movers reports."""

from __future__ import annotations

import json
from html import escape
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri

from ..config import resolve_path


def write_sp500_movers_outputs(payload: dict[str, Any], output_dir: str | Path = "projects/alphahunter/output/nightly/sp500_movers") -> dict[str, str]:
    out = resolve_path(str(output_dir))
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / "latest_sp500_movers.json"
    html_path = out / "latest_sp500_movers.html"
    summary_path = out / "latest_sp500_movers_summary.json"
    paths = {
        "sp500_movers_json": str(json_path),
        "sp500_movers_html": str(html_path),
        "sp500_movers_summary_json": str(summary_path),
    }
    payload.update({key: value for key, value in brand_metadata().items() if key not in payload})
    payload["output_paths"] = paths
    payload.setdefault("summary", {})["output_paths"] = paths
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary_path.write_text(json.dumps(payload.get("summary", {}), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(render_sp500_movers_html(payload), encoding="utf-8")
    return paths


def render_sp500_movers_html(payload: dict[str, Any]) -> str:
    movers = payload.get("movers", []) if isinstance(payload.get("movers"), list) else []
    rows = "".join(
        "<tr>"
        f"<td>{escape(str(item.get('rank') or ''))}</td>"
        f"<td><strong>{escape(str(item.get('ticker') or ''))}</strong><div class=\"muted\">{escape(str(item.get('company_name') or ''))}</div></td>"
        f"<td>{escape(str(item.get('sector') or 'Unknown'))}</td>"
        f"<td>{escape(str(item.get('mover_type') or ''))}</td>"
        f"<td>{_pct(item.get('percent_change_1d'))}</td>"
        f"<td>{escape(_display(item.get('relative_volume'), suffix='x'))}</td>"
        f"<td>{escape(_display(item.get('atr_move'), suffix=' ATR'))}</td>"
        f"<td>{escape(str(item.get('volume_confirmation') or 'Unknown'))}</td>"
        f"<td>{escape(_money(item.get('follow_through_watch_level')))}</td>"
        f"<td>{escape(_money(item.get('fade_watch_level')))}</td>"
        f"<td>{escape(_display(item.get('mover_score')))}</td>"
        "</tr>"
        for item in movers
    )
    cards = "".join(
        "<article class=\"card\">"
        f"<h2>{escape(str(item.get('ticker') or ''))} - {escape(str(item.get('mover_type') or 'Mover'))}</h2>"
        f"<p class=\"muted\">{escape(str(item.get('company_name') or ''))} · {escape(str(item.get('sector') or 'Unknown'))}</p>"
        "<ul>"
        f"<li>Move: {_pct(item.get('percent_change_1d'))}</li>"
        f"<li>Relative volume: {escape(_display(item.get('relative_volume'), suffix='x'))}</li>"
        f"<li>ATR move: {escape(_display(item.get('atr_move'), suffix=' ATR'))}</li>"
        f"<li>Volume confirmation: {escape(str(item.get('volume_confirmation') or 'Unknown'))}</li>"
        f"<li>Mover window: {escape(str(item.get('mover_time_window') or '1-3 trading days'))}</li>"
        f"<li>Follow-through watch: {escape(_money(item.get('follow_through_watch_level')))}</li>"
        f"<li>Fade watch: {escape(_money(item.get('fade_watch_level')))}</li>"
        f"<li>Why it matters: {escape(str(item.get('move_reason') or 'Price and volume action stood out versus peers.'))}</li>"
        "</ul></article>"
        for item in movers
    )
    if not rows:
        rows = '<tr><td colspan="11">No S&P 500 movers were available from saved outputs.</td></tr>'
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{PRODUCT_BRAND} S&P 500 Top Movers</title>"
        f"<link rel=\"icon\" href=\"{favicon_data_uri()}\">"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:1100px;margin:auto}"
        ".hero{background:#0f172a;color:#fff;text-align:center;border-radius:10px;padding:26px}.hero img{display:block;margin:0 auto 10px;max-width:96px;height:auto}.card{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:16px;margin:14px 0}"
        "table{width:100%;border-collapse:collapse;background:#fff}td,th{padding:8px;border-bottom:1px solid #e5e7eb;text-align:left}.muted{color:#64748b}</style>"
        f"</head><body><main><section class=\"hero\">{data_uri_img_tag('icon_mark', width=84)}<h1>{PRODUCT_BRAND} Movers</h1><p>S&P 500 Top 5 Movers</p></section>"
        "<section class=\"card\"><h2>Quick Reference</h2><table><thead><tr><th>#</th><th>Ticker</th><th>Sector</th><th>Type</th><th>1D Move</th><th>Rel Vol</th><th>ATR Move</th><th>Volume</th><th>Follow-Through</th><th>Fade Watch</th><th>Score</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></section>{cards}"
        "<section class=\"card\"><h2>Methodology</h2><p>Movers are ranked from saved local price history using one-day move, relative volume, dollar volume, ATR-adjusted move, close location, and volume confirmation. No provider calls are made.</p></section>"
        "</main></body></html>"
    )


def _display(value: Any, *, suffix: str = "") -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "n/a"
    return f"{number:.2f}{suffix}"


def _pct(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "n/a"
    return f"{number:+.2f}%"


def _money(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "n/a"
    return f"${number:.2f}"
