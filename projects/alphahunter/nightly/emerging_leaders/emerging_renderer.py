"""Render and write Emerging Leader reports."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata, brand_text
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri
from projects.alphahunter.automation.digest.research_card_renderer import (
    render_research_card_static_html,
    research_card_from_emerging_leader,
)

from ..config import resolve_path
from .emerging_quality import build_emerging_quality, render_emerging_quality_html


DEFAULT_OUTPUT_DIR = "projects/alphahunter/output/nightly/emerging_leaders"


def write_emerging_outputs(payload: dict[str, Any], config: dict[str, Any] | None = None) -> dict[str, str]:
    config = config or {}
    output_config = config.get("output", {}) if isinstance(config.get("output"), dict) else {}
    output_dir = resolve_path(output_config.get("output_dir", DEFAULT_OUTPUT_DIR))
    history_dir = resolve_path(output_config.get("history_dir", str(output_dir / "history")))
    output_dir.mkdir(parents=True, exist_ok=True)
    history_dir.mkdir(parents=True, exist_ok=True)
    json_path = resolve_path(output_config.get("latest_emerging_leaders_json", str(output_dir / "latest_emerging_leaders.json")))
    html_path = resolve_path(output_config.get("latest_emerging_leaders_html", str(output_dir / "latest_emerging_leaders.html")))
    summary_path = resolve_path(output_config.get("latest_emerging_leaders_summary_json", str(output_dir / "latest_emerging_leaders_summary.json")))
    diagnostics_json_path = resolve_path(output_config.get("emerging_leader_diagnostics_json", str(output_dir / "emerging_leader_diagnostics.json")))
    diagnostics_html_path = resolve_path(output_config.get("emerging_leader_diagnostics_html", str(output_dir / "emerging_leader_diagnostics.html")))
    quality_json_path = resolve_path(output_config.get("emerging_quality_json", str(output_dir / "emerging_quality.json")))
    quality_html_path = resolve_path(output_config.get("emerging_quality_html", str(output_dir / "emerging_quality.html")))
    date = str(payload.get("generated_at") or _utc_now())[:10]
    history_path = history_dir / f"{date}_emerging_leaders.json"
    paths = {
        "emerging_leaders_json": str(json_path),
        "emerging_leaders_html": str(html_path),
        "emerging_leaders_summary_json": str(summary_path),
        "emerging_leader_diagnostics_json": str(diagnostics_json_path),
        "emerging_leader_diagnostics_html": str(diagnostics_html_path),
        "emerging_quality_json": str(quality_json_path),
        "emerging_quality_html": str(quality_html_path),
        "emerging_leaders_history_json": str(history_path),
    }
    payload.update({key: value for key, value in brand_metadata().items() if key not in payload})
    payload["output_paths"] = paths
    payload.setdefault("summary", {})["output_paths"] = paths
    for path in (json_path, html_path, summary_path, diagnostics_json_path, diagnostics_html_path, quality_json_path, quality_html_path, history_path):
        path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary_path.write_text(json.dumps(payload.get("summary", {}), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    history_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(render_emerging_html(payload), encoding="utf-8")
    diagnostics = build_emerging_diagnostics(payload)
    diagnostics_json_path.write_text(json.dumps(diagnostics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    diagnostics_html_path.write_text(render_emerging_diagnostics_html(diagnostics), encoding="utf-8")
    quality = build_emerging_quality(payload)
    quality_json_path.write_text(json.dumps(quality, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    quality_html_path.write_text(render_emerging_quality_html(quality), encoding="utf-8")
    return paths


def render_emerging_html(payload: dict[str, Any]) -> str:
    leaders = payload.get("emerging_leaders", []) if isinstance(payload.get("emerging_leaders"), list) else []
    summary = payload.get("summary", {}) if isinstance(payload.get("summary"), dict) else {}
    rows = "".join(_quick_row(item) for item in leaders)
    if not rows:
        rows = '<tr><td colspan="14">No complete emerging leaders were available from saved local outputs.</td></tr>'
    cards = "".join(_leader_card(item) for item in leaders)
    diagnostics = payload.get("diagnostics", []) if isinstance(payload.get("diagnostics"), list) else []
    diagnostic_rows = "".join(
        f"<tr><td>{escape(str(item.get('ticker') or ''))}</td><td>{escape(str(item.get('sector') or 'Unknown'))}</td><td>{escape(str(item.get('rejected_reason') or ''))}</td><td>{escape(str(item.get('recommended_fix') or ''))}</td></tr>"
        for item in diagnostics[:12]
    )
    return brand_text(f"""<!doctype html>
<html>
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{PRODUCT_BRAND} Emerging Leaders</title>
    <link rel="icon" href="{favicon_data_uri()}">
    <style>
      body {{ margin:0; background:#f6f8fb; color:#111827; font-family:Arial, Helvetica, sans-serif; }}
      main {{ max-width:1120px; margin:0 auto; padding:24px 16px 44px; }}
      .hero {{ background:#0f172a; color:#fff; border-radius:12px; padding:28px 22px; text-align:center; }}
      .hero img {{ display:block; margin:0 auto 12px; max-width:92px; height:auto; }}
      .card {{ background:#fff; border:1px solid #e5e7eb; border-radius:10px; padding:16px; margin:14px 0; }}
      .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:10px; }}
      .metric {{ background:#0f172a; color:#fff; border-radius:8px; padding:10px; }}
      .metric span {{ display:block; color:#cbd5e1; font-size:12px; }}
      .metric strong {{ display:block; margin-top:3px; }}
      table {{ width:100%; border-collapse:collapse; background:#fff; }}
      th, td {{ text-align:left; padding:8px; border-bottom:1px solid #edf0f4; font-size:13px; vertical-align:top; }}
      th {{ color:#64748b; text-transform:uppercase; font-size:11px; letter-spacing:.04em; }}
      ul {{ margin:6px 0 0; padding-left:20px; line-height:1.45; }}
      .muted {{ color:#64748b; }}
    </style>
  </head>
  <body>
    <main>
      <section class="hero">
        {data_uri_img_tag('icon_mark', width=84)}
        <h1>{PRODUCT_BRAND} Emerging Leaders</h1>
        <p>Pre-breakout discovery from saved local data · Provider calls 0 · FMP calls 0</p>
      </section>
      <section class="card">
        <h2>Emerging Leaders Summary</h2>
        <ul>
          <li>{len(leaders)} complete emerging leader candidate(s) selected; requested {summary.get('top_n_requested', payload.get('top_n_requested', 5))}.</li>
          <li>{summary.get('emerging_candidates_considered', payload.get('candidates_considered', 0))} candidate(s) considered from local outputs.</li>
          <li>Incomplete candidates are retained in diagnostics and are not rendered as full cards.</li>
        </ul>
      </section>
      <section class="card">
        <h2>Quick Reference</h2>
        <table><thead><tr><th>#</th><th>Ticker</th><th>Theme</th><th>Stage</th><th>Setup</th><th>Current</th><th>Breakout Level</th><th>Distance</th><th>Entry</th><th>Trigger</th><th>Target 1</th><th>Target 2</th><th>Invalidation</th><th>R/R</th></tr></thead><tbody>{rows}</tbody></table>
      </section>
      <section>{cards}</section>
      <section class="card">
        <h2>Diagnostics</h2>
        <table><thead><tr><th>Ticker</th><th>Sector</th><th>Reason</th><th>Recommended Fix</th></tr></thead><tbody>{diagnostic_rows or '<tr><td colspan="4">No rejected candidates.</td></tr>'}</tbody></table>
      </section>
      <section class="card">
        <h2>Methodology</h2>
        <ul>
          <li>Emerging Leaders answer what is quietly building before an obvious breakout.</li>
          <li>Composite score blends theme strength, relative strength, base formation, accumulation, fundamental acceleration, technical setup, catalyst context, and data quality.</li>
          <li>Breakout levels, entry zones, targets, and invalidation levels are derived from saved local OHLCV only.</li>
          <li>These are watch-first research candidates, not automatic trades.</li>
        </ul>
      </section>
    </main>
  </body>
</html>
""")


def build_emerging_diagnostics(payload: dict[str, Any]) -> dict[str, Any]:
    diagnostics = payload.get("diagnostics", []) if isinstance(payload.get("diagnostics"), list) else []
    return {
        **brand_metadata(),
        "generated_at": payload.get("generated_at"),
        "mode": "emerging_leader_diagnostics",
        "rejected_count": len(diagnostics),
        "diagnostics": diagnostics,
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
    }


def render_emerging_diagnostics_html(payload: dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><td>{escape(str(item.get('ticker') or ''))}</td><td>{escape(str(item.get('completion_reasons') or item.get('rejected_reason') or ''))}</td><td>{escape(str(item.get('recommended_fix') or ''))}</td></tr>"
        for item in payload.get("diagnostics", [])
    )
    empty_row = '<tr><td colspan="3">No diagnostics.</td></tr>'
    return brand_text(
        "<!doctype html><html><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{PRODUCT_BRAND} Emerging Leader Diagnostics</title><link rel=\"icon\" href=\"{favicon_data_uri()}\">"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:980px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}td,th{padding:8px;border-bottom:1px solid #e5e7eb;text-align:left}</style>"
        f"</head><body><main>{data_uri_img_tag('icon_mark', width=72)}<h1>{PRODUCT_BRAND} Emerging Leader Diagnostics</h1><table><thead><tr><th>Ticker</th><th>Reasons</th><th>Recommended Fix</th></tr></thead><tbody>{rows or empty_row}</tbody></table></main></body></html>"
    )


def _quick_row(item: dict[str, Any]) -> str:
    return (
        "<tr>"
        f"<td>{escape(str(item.get('rank') or ''))}</td>"
        f"<td><strong>{escape(str(item.get('ticker') or ''))}</strong></td>"
        f"<td>{escape(str(item.get('theme') or 'Unknown / Other'))}</td>"
        f"<td>{escape(str(item.get('pre_breakout_stage') or 'Watch only'))}</td>"
        f"<td>{escape(str(item.get('setup_type') or 'Pre-Breakout Base'))}</td>"
        f"<td>{escape(_money(item.get('current_price')))}</td>"
        f"<td>{escape(_money(item.get('breakout_level')))}</td>"
        f"<td>{escape(_pct(item.get('distance_to_breakout_pct')))}</td>"
        f"<td>{escape(str(item.get('entry_zone') or ''))}</td>"
        f"<td>{escape(_money(item.get('trigger_price')))}</td>"
        f"<td>{escape(_money(item.get('target_1')))}</td>"
        f"<td>{escape(_money(item.get('target_2')))}</td>"
        f"<td>{escape(_money(item.get('invalidation_level')))}</td>"
        f"<td>{escape(str(item.get('reward_risk') or ''))}</td>"
        "</tr>"
    )


def _leader_card(item: dict[str, Any]) -> str:
    return render_research_card_static_html(research_card_from_emerging_leader(item))


def _bullets(values: Any) -> str:
    rows = []
    for value in values or []:
        if value:
            rows.append(f"<li>{escape(str(value))}</li>")
    return "<ul>" + ("".join(rows) or "<li>n/a</li>") + "</ul>"


def _money(value: Any) -> str:
    number = _num(value)
    return "n/a" if number is None else f"${number:.2f}"


def _pct(value: Any) -> str:
    number = _num(value)
    return "n/a" if number is None else f"{number:.1f}%"


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
