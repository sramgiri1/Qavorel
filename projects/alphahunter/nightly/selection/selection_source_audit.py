"""Selection source audit report generation."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand_assets import asset_data_uri


AUDIT_DIR = Path("projects/alphahunter/output/nightly/selection_quality")
EXPLANATIONS_DIR = AUDIT_DIR / "explanations"
AUDIT_JSON = AUDIT_DIR / "latest_selection_source_audit.json"
AUDIT_HTML = AUDIT_DIR / "latest_selection_source_audit.html"


def write_selection_source_audit(payload: dict[str, Any]) -> dict[str, str]:
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    EXPLANATIONS_DIR.mkdir(parents=True, exist_ok=True)
    payload = {**payload, "generated_at": _now()}
    AUDIT_JSON.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    AUDIT_HTML.write_text(_html(payload), encoding="utf-8")
    for section in payload.get("sections", {}).values():
        if not isinstance(section, dict):
            continue
        for item in section.get("selected_tickers", []):
            if not isinstance(item, dict):
                continue
            ticker = str(item.get("ticker") or "").upper()
            section_name = str(section.get("section") or "section")
            if ticker:
                explanation = explain_selection_from_record(item, section_name=section_name)
                stem = f"{section_name}_{ticker}".replace("/", "_").replace(" ", "_")
                (EXPLANATIONS_DIR / f"{stem}.json").write_text(json.dumps(explanation, indent=2, sort_keys=True), encoding="utf-8")
                (EXPLANATIONS_DIR / f"{stem}.html").write_text(_explanation_html(explanation), encoding="utf-8")
    return {"json": str(AUDIT_JSON), "html": str(AUDIT_HTML), "explanations_dir": str(EXPLANATIONS_DIR)}


def explain_selection_from_record(item: dict[str, Any], *, section_name: str) -> dict[str, Any]:
    evidence = item.get("selection_evidence") if isinstance(item.get("selection_evidence"), dict) else item
    ticker = str(evidence.get("ticker") or item.get("ticker") or "").upper()
    return {
        "ticker": ticker,
        "section": section_name,
        "selected_because": evidence.get("selected_reason") or f"{ticker} passed the {section_name} gate and ranked within the requested count.",
        "source_pool": evidence.get("selected_source_pool"),
        "source_type": evidence.get("selected_source_type"),
        "live_evidence": {
            "live_market_data_used": bool(evidence.get("live_market_data_used")),
            "fresh_quote_used": bool(evidence.get("fresh_quote_used")),
            "fresh_news_used": bool(evidence.get("fresh_news_used")),
            "fresh_ohlcv_used": bool(evidence.get("fresh_ohlcv_used")),
            "plan_repaired_today": bool(evidence.get("plan_repaired_today")),
        },
        "repeat_status": {
            "is_repeat_pick": bool(evidence.get("is_repeat_pick")),
            "repeat_count_2d": evidence.get("repeat_count_2d"),
            "repeat_count_7d": evidence.get("repeat_count_7d"),
            "repeat_allowed_reason": evidence.get("repeat_allowed_reason"),
        },
        "gates_passed": {
            "quote_freshness": evidence.get("quote_freshness"),
            "news_gate_status": evidence.get("news_gate_status"),
            "plan_status": evidence.get("plan_status"),
        },
        "risks_remaining": evidence.get("warnings") or [],
        "blockers": evidence.get("blockers") or [],
    }


def _html(payload: dict[str, Any]) -> str:
    sections_html = []
    for name, section in (payload.get("sections") or {}).items():
        if not isinstance(section, dict):
            continue
        selected_rows = "".join(
            "<tr>"
            f"<td><strong>{escape(str(item.get('ticker') or ''))}</strong></td>"
            f"<td>{escape(_source_label(item.get('selected_source_pool')))}</td>"
            f"<td>{escape(_source_label(item.get('selected_source_type')))}</td>"
            f"<td>{_repeat_badge(item.get('repeat_status'))}</td>"
            f"<td>{escape(str(item.get('selected_reason') or ''))}</td>"
            "</tr>"
            for item in section.get("selected_tickers", [])
            if isinstance(item, dict)
        )
        rejected_rows = "".join(
            "<tr>"
            f"<td>{escape(str(item.get('ticker') or ''))}</td>"
            f"<td>{escape(_source_label(item.get('source_pool')))}</td>"
            f"<td>{escape(_source_label(item.get('reject_reason')))}</td>"
            f"<td>{escape(str(item.get('score_before_rejection') or ''))}</td>"
            "</tr>"
            for item in section.get("rejected_live_candidates", [])[:50]
            if isinstance(item, dict)
        )
        warnings = "".join(f"<li>{escape(str(value))}</li>" for value in section.get("warnings", []))
        failures = "".join(f"<li>{escape(str(value))}</li>" for value in section.get("failures", []))
        selected_fallback = '<tr><td colspan="5">No selected tickers.</td></tr>'
        rejected_fallback = '<tr><td colspan="4">No rejected live candidates recorded.</td></tr>'
        selected_count = len([item for item in section.get("selected_tickers", []) if isinstance(item, dict)])
        rejected_count = len([item for item in section.get("rejected_live_candidates", []) if isinstance(item, dict)])
        pool_order = "".join(_pill(value) for value in section.get("pool_order_used", [])) or '<span class="muted">No pool order recorded.</span>'
        warning_block = f'<div class="callout warn"><strong>Warnings</strong><ul>{warnings}</ul></div>' if warnings else ""
        failure_block = f'<div class="callout fail"><strong>Failures</strong><ul>{failures}</ul></div>' if failures else ""
        sections_html.append(
            "<section class='card section-card'>"
            "<div class='section-head'>"
            f"<div><h2>{escape(str(name).replace('_', ' ').title())}</h2>"
            f"<p>Selection mode {_badge(section.get('selection_mode'), 'blue')} Quality {_quality_badge(section.get('quality_result'))}</p></div>"
            f"<div class='section-counts'><span>{selected_count} selected</span><span>{rejected_count} rejected</span></div>"
            "</div>"
            f"<div class='pool-order'>{pool_order}</div>"
            f"{warning_block}"
            f"{failure_block}"
            "<h3>Selected</h3><div class='table-wrap'><table><thead><tr><th>Ticker</th><th>Source Pool</th><th>Source Type</th><th>Repeat</th><th>Why picked today</th></tr></thead><tbody>"
            f"{selected_rows or selected_fallback}</tbody></table></div>"
            "<h3>Rejected Live Candidates</h3><div class='table-wrap'><table><thead><tr><th>Ticker</th><th>Pool</th><th>Reason</th><th>Score</th></tr></thead><tbody>"
            f"{rejected_rows or rejected_fallback}</tbody></table></div>"
            "</section>"
        )
    sections = payload.get("sections") if isinstance(payload.get("sections"), dict) else {}
    quality_values = [str(section.get("quality_result") or "unknown") for section in sections.values() if isinstance(section, dict)]
    selected_total = sum(len(section.get("selected_tickers", [])) for section in sections.values() if isinstance(section, dict))
    rejected_total = sum(len(section.get("rejected_live_candidates", [])) for section in sections.values() if isinstance(section, dict))
    logo = asset_data_uri("horizontal_logo", channel="report")
    sections_body = "".join(sections_html) or '<section class="card"><p>No selection sections recorded.</p></section>'
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Selection Source Audit</title>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<style>{_report_css()}</style></head><body>"
        "<main class='shell'>"
        "<header class='hero'>"
        f"<img src='{logo}' alt='Qavorel' class='logo'>"
        "<div><h1>Selection Source Audit</h1>"
        "<p>Why each research ticker was selected, which pools were scanned, and where fallback was used.</p></div>"
        "</header>"
        "<section class='summary-grid'>"
        f"{_summary_card('Run ID', payload.get('run_id') or '--')}"
        f"{_summary_card('Mode', payload.get('selection_mode') or '--')}"
        f"{_summary_card('Sections', len(sections))}"
        f"{_summary_card('Selected', selected_total)}"
        f"{_summary_card('Rejected Live', rejected_total)}"
        f"{_summary_card('Quality', ', '.join(quality_values[:2]) if quality_values else '--')}"
        "</section>"
        f"{sections_body}"
        "</main></body></html>"
    )


def _explanation_html(explanation: dict[str, Any]) -> str:
    live = explanation.get("live_evidence") if isinstance(explanation.get("live_evidence"), dict) else {}
    repeat = explanation.get("repeat_status") if isinstance(explanation.get("repeat_status"), dict) else {}
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Selection Explanation</title>"
        "<style>body{font-family:Arial,sans-serif;margin:24px;color:#111827}</style></head><body>"
        f"<h1>{escape(str(explanation.get('ticker') or ''))} Selection Explanation</h1>"
        f"<p><strong>Section:</strong> {escape(str(explanation.get('section') or ''))}</p>"
        f"<p><strong>Selected because:</strong> {escape(str(explanation.get('selected_because') or ''))}</p>"
        f"<p><strong>Source:</strong> {escape(str(explanation.get('source_pool') or ''))} ({escape(str(explanation.get('source_type') or ''))})</p>"
        f"<p><strong>Live evidence:</strong> quote={bool(live.get('fresh_quote_used'))}, news={bool(live.get('fresh_news_used'))}, OHLCV={bool(live.get('fresh_ohlcv_used'))}, plan repaired={bool(live.get('plan_repaired_today'))}</p>"
        f"<p><strong>Repeat:</strong> {bool(repeat.get('is_repeat_pick'))}; {escape(str(repeat.get('repeat_allowed_reason') or 'new today'))}</p>"
        "</body></html>"
    )


SOURCE_LABELS = {
    "current_email_section": "Previous email fallback",
    "latest_artifact_only": "Latest artifact fallback",
    "latest_sp500_movers": "Latest S&P movers",
    "latest_sp500_ranked_candidates": "Latest ranked candidates",
    "local_cache_computed": "Local computed cache",
    "local_cache_computed_selected": "Local computed cache",
    "live_gainers": "Live gainers",
    "live_gainer": "Live gainer",
    "live_market_gainers_json": "Live market gainers",
    "live_quote_computed_mover": "Quote-computed live mover",
    "yfinance_quote_computed": "YFinance quote-computed mover",
    "fresh_quote_refreshed_setup": "Quote-refreshed setup",
    "fresh_technical_composite": "Fresh technical composite",
    "emerging_diagnostics_candidates": "Emerging diagnostics",
    "core_watchlist_selected": "Core watchlist",
    "core_watchlist_records": "Core watchlist",
}


def _source_label(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return "--"
    return SOURCE_LABELS.get(text, text.replace("_", " ").replace("-", " ").title())


def _badge(value: Any, tone: str = "gray") -> str:
    return f"<span class='badge {tone}'>{escape(str(value or '--'))}</span>"


def _quality_badge(value: Any) -> str:
    text = str(value or "unknown")
    lower = text.lower()
    tone = "green" if "confirmed" in lower or lower == "passed" else "amber" if "fallback" in lower or "warning" in lower else "red" if "fail" in lower else "gray"
    return _badge(text.replace("_", " "), tone)


def _repeat_badge(value: Any) -> str:
    text = str(value or "New")
    tone = "amber" if "repeat" in text.lower() else "green"
    return _badge(text, tone)


def _pill(value: Any) -> str:
    return f"<span class='pill'>{escape(_source_label(value))}</span>"


def _summary_card(label: str, value: Any) -> str:
    return f"<div class='summary-card'><span>{escape(label)}</span><strong>{escape(str(value))}</strong></div>"


def _report_css() -> str:
    return """
    :root{--bg:#f4f6fb;--surface:#fff;--surface2:#f8fafc;--border:#e6e9f0;--ink:#111827;--muted:#64748b;--blue:#2563eb;--bluebg:#e6efff;--green:#16803a;--greenbg:#e7f7ea;--amber:#b45309;--amberbg:#fff7ed;--red:#b4234f;--redbg:#fae3ec;--gray:#475569;--graybg:#eef1f6}
    *{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif}
    .shell{max-width:1180px;margin:0 auto;padding:28px 22px 56px}
    .hero{display:flex;align-items:center;gap:18px;background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:18px 20px;box-shadow:0 1px 2px rgba(24,36,64,.06)}
    .logo{width:178px;height:auto;display:block}.hero h1{margin:0;font-size:24px;letter-spacing:-.3px}.hero p{margin:4px 0 0;color:var(--muted)}
    .summary-grid{display:grid;grid-template-columns:repeat(6,minmax(130px,1fr));gap:12px;margin:18px 0}
    .summary-card{background:var(--surface);border:1px solid var(--border);border-radius:9px;padding:14px 16px}.summary-card span{display:block;color:var(--muted);font-size:11px;font-weight:800;text-transform:uppercase;letter-spacing:.05em}.summary-card strong{display:block;margin-top:6px;font-size:18px}
    .card{background:var(--surface);border:1px solid var(--border);border-radius:10px;margin:16px 0;padding:18px 20px;box-shadow:0 1px 2px rgba(24,36,64,.05)}
    .section-head{display:flex;justify-content:space-between;gap:16px;align-items:flex-start}.section-head h2{margin:0 0 4px;font-size:19px}.section-head p{margin:0;color:var(--muted)}.section-counts{display:flex;gap:8px;white-space:nowrap}.section-counts span{background:var(--surface2);border:1px solid var(--border);border-radius:999px;padding:4px 9px;color:var(--muted);font-size:12px;font-weight:700}
    .pool-order{display:flex;flex-wrap:wrap;gap:6px;margin:14px 0}.pill{background:var(--graybg);color:var(--gray);border-radius:999px;padding:4px 9px;font-size:12px;font-weight:700}
    .badge{display:inline-block;border-radius:999px;padding:2px 8px;font-size:12px;font-weight:800}.badge.green{background:var(--greenbg);color:var(--green)}.badge.blue{background:var(--bluebg);color:var(--blue)}.badge.amber{background:var(--amberbg);color:var(--amber)}.badge.red{background:var(--redbg);color:var(--red)}.badge.gray{background:var(--graybg);color:var(--gray)}
    .callout{border-radius:9px;padding:10px 12px;margin:12px 0}.callout ul{margin:6px 0 0;padding-left:18px}.callout.warn{background:var(--amberbg);color:var(--amber);border:1px solid #fed7aa}.callout.fail{background:var(--redbg);color:var(--red);border:1px solid #f5b7ca}
    h3{margin:18px 0 8px;font-size:14px}.table-wrap{overflow:auto;border:1px solid var(--border);border-radius:9px}table{border-collapse:collapse;width:100%;background:#fff}th,td{padding:9px 11px;text-align:left;vertical-align:top;border-bottom:1px solid var(--border)}th{background:var(--surface2);color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.05em}tr:last-child td{border-bottom:0}.muted{color:var(--muted)}
    @media(max-width:900px){.summary-grid{grid-template-columns:repeat(2,minmax(130px,1fr))}.hero{align-items:flex-start;flex-direction:column}.section-head{flex-direction:column}.logo{width:160px}}
    """


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
