"""Portfolio learning report for sandbox-paper research loops."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata

from .sandbox_outcome_tracker import refresh_sandbox_outcomes
from .sandbox_portfolio_attribution import FIXED_SHARE_NOTE, build_portfolio_attribution

OUT = Path("projects/alphahunter/output/trading/sandbox_paper")
LEARNING_JSON = OUT / "latest_portfolio_learning_report.json"
LEARNING_HTML = OUT / "latest_portfolio_learning_report.html"


def build_portfolio_learning_report(*, refresh_quotes: bool = True) -> dict[str, Any]:
    attribution = build_portfolio_attribution(refresh_quotes=refresh_quotes)
    outcomes = refresh_sandbox_outcomes(refresh_quotes=refresh_quotes)
    portfolio = attribution.get("portfolio", {})
    positions = attribution.get("positions", [])
    report = {
        **brand_metadata(),
        "generated_at": _now(),
        "environment": "sandbox",
        "portfolio_snapshot": portfolio,
        "pl_attribution": positions,
        "fixed_share_exposure_impact": {
            "quantity_mode": "fixed_shares",
            "message": FIXED_SHARE_NOTE,
            "largest_position": portfolio.get("largest_position"),
            "concentration_warnings": portfolio.get("concentration_warnings", []),
        },
        "entry_quality": _entry_quality_summary(positions),
        "quote_freshness_quality": _quote_quality_summary(positions),
        "fill_assumptions": {
            "status": "simulated",
            "message": "Sandbox paper P/L is simulated. Live promotion cannot rely on assumed-fill sandbox results.",
            "live_promotion_eligible": False,
        },
        "sector_market_regime": _regime_summary(positions),
        "intraday_confirmation": _intraday_summary(),
        "outcome_progress": outcomes.get("outcomes", []),
        "lessons_from_this_run": [
            "Current P/L is too early to judge.",
            "Fixed-share sandbox orders can create unequal notional exposure.",
            "Large-notional positions can dominate P/L.",
            "This phase does not change order sizing.",
            "Need outcome windows before judging predictive quality.",
        ],
        "recommended_system_fixes": [
            "Keep final quote refresh upstream of ranking, email, buy, and sell operations.",
            "Continue separating research candidates from sandbox-eligible candidates.",
            "Require repaired or rebuilt plans when price drift invalidates saved geometry.",
            "Add live news access before removing the default news block for sandbox eligibility.",
            "Collect MFE/MAE and 1D/3D/5D/10D/21D windows before judging signal quality.",
        ],
        "output_sources": {
            "attribution_json": str(OUT / "latest_portfolio_attribution.json"),
            "outcomes_json": str(OUT / "latest_sandbox_outcomes.json"),
        },
    }
    write_learning_report_outputs(report)
    return report


def write_learning_report_outputs(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    safe = redact(payload)
    LEARNING_JSON.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    LEARNING_HTML.write_text(render_learning_report_html(safe), encoding="utf-8")
    return {"json": str(LEARNING_JSON), "html": str(LEARNING_HTML)}


def render_learning_report_html(payload: dict[str, Any]) -> str:
    portfolio = payload.get("portfolio_snapshot", {})
    sections = [
        ("Portfolio Snapshot", _portfolio_snapshot_html(portfolio)),
        ("P/L Attribution", _positions_table(payload.get("pl_attribution", []))),
        ("Fixed-Share Exposure Impact", _dict_html(payload.get("fixed_share_exposure_impact", {}))),
        ("Entry Quality", _dict_html(payload.get("entry_quality", {}))),
        ("Quote/Freshness Quality", _dict_html(payload.get("quote_freshness_quality", {}))),
        ("Fill Assumptions", _dict_html(payload.get("fill_assumptions", {}))),
        ("Sector / Market Regime", _dict_html(payload.get("sector_market_regime", {}))),
        ("Intraday Confirmation", _dict_html(payload.get("intraday_confirmation", {}))),
        ("Outcome Progress", _outcomes_table(payload.get("outcome_progress", []))),
        ("Lessons From This Run", _list_html(payload.get("lessons_from_this_run", []))),
        ("Recommended System Fixes", _list_html(payload.get("recommended_system_fixes", []))),
    ]
    body = "".join(f"<section><h2>{html.escape(title)}</h2>{content}</section>" for title, content in sections)
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Sandbox Learning Report</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}section{margin:0 0 22px}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}.note{background:#eef2ff;border:1px solid #c7d2fe;border-radius:8px;padding:10px}</style>"
        f"</head><body><h1>{PRODUCT_BRAND} Sandbox Portfolio Learning Report</h1><p>Generated {html.escape(str(payload.get('generated_at') or ''))}</p>{body}</body></html>"
    )


def _portfolio_snapshot_html(portfolio: dict[str, Any]) -> str:
    return (
        "<div class='note'>"
        f"Cost basis: {_money(portfolio.get('total_cost_basis'))}<br>"
        f"Current value: {_money(portfolio.get('total_current_value'))}<br>"
        f"P/L: {_money(portfolio.get('total_unrealized_pnl'))}<br>"
        f"Return: {_percent(portfolio.get('total_return_pct'))}<br>"
        f"Winners: {html.escape(str(portfolio.get('winners') or 0))} / Losers: {html.escape(str(portfolio.get('losers') or 0))}"
        "</div>"
    )


def _positions_table(rows: list[dict[str, Any]]) -> str:
    body = ""
    for item in rows:
        body += (
            "<tr>"
            f"<td>{html.escape(str(item.get('ticker') or ''))}</td>"
            f"<td>{html.escape(str(item.get('quantity') or 0))}</td>"
            f"<td>{_money(item.get('cost_basis'))}</td>"
            f"<td>{_money(item.get('current_value'))}</td>"
            f"<td>{_money(item.get('unrealized_pnl'))}</td>"
            f"<td>{_percent(item.get('portfolio_weight'))}</td>"
            f"<td>{html.escape(str(item.get('entry_timing_label') or ''))}</td>"
            f"<td>{html.escape(str(item.get('quote_source') or ''))}</td>"
            "</tr>"
        )
    body = body or "<tr><td colspan='8'>No open sandbox positions.</td></tr>"
    return "<table><thead><tr><th>Ticker</th><th>Qty</th><th>Cost</th><th>Value</th><th>P/L</th><th>Weight</th><th>Entry Quality</th><th>Quote Source</th></tr></thead><tbody>" + body + "</tbody></table>"


def _outcomes_table(rows: list[dict[str, Any]]) -> str:
    body = ""
    for item in rows:
        body += (
            "<tr>"
            f"<td>{html.escape(str(item.get('ticker') or ''))}</td>"
            f"<td>{_money(item.get('mfe'))}</td>"
            f"<td>{_money(item.get('mae'))}</td>"
            f"<td>{_percent(item.get('mfe_pct'))}</td>"
            f"<td>{_percent(item.get('mae_pct'))}</td>"
            f"<td>{html.escape(str(item.get('target_1_touched')))}</td>"
            f"<td>{html.escape(str(item.get('invalidation_touched')))}</td>"
            "</tr>"
        )
    body = body or "<tr><td colspan='7'>Outcome windows pending.</td></tr>"
    return "<table><thead><tr><th>Ticker</th><th>MFE</th><th>MAE</th><th>MFE %</th><th>MAE %</th><th>T1</th><th>Invalidation</th></tr></thead><tbody>" + body + "</tbody></table>"


def _dict_html(data: dict[str, Any]) -> str:
    rows = "".join(f"<tr><th>{html.escape(str(key))}</th><td>{html.escape(str(value))}</td></tr>" for key, value in data.items())
    return f"<table><tbody>{rows or '<tr><td>No data.</td></tr>'}</tbody></table>"


def _list_html(items: list[Any]) -> str:
    return "<ul>" + "".join(f"<li>{html.escape(str(item))}</li>" for item in items) + "</ul>"


def _entry_quality_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for row in rows:
        label = str(row.get("entry_timing_label") or "Unknown")
        counts[label] = counts.get(label, 0) + 1
    return {"counts": counts, "blocked_labels": ["Chasing", "Outside zone"], "policy": "Sandbox entries outside zone are blocked unless an active breakout/retest condition exists."}


def _quote_quality_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for row in rows:
        label = str(row.get("quote_freshness") or "unknown")
        counts[label] = counts.get(label, 0) + 1
    return {"quote_freshness_counts": counts, "policy": "Stale or unavailable quotes block sandbox eligibility by default."}


def _regime_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "market_regime": "Regime unknown",
        "sector_regime": "Regime unknown",
        "position_count": len(rows),
        "sandbox_policy": "Unknown regime warns in this phase; conservative blocking can be enabled later.",
    }


def _intraday_summary() -> dict[str, Any]:
    return {
        "status": "intraday_data_unavailable",
        "sandbox_policy": "Warn by default. Block only when --require-intraday-confirmation-for-sandbox is enabled in a later enforcement path.",
    }


def _money(value: Any) -> str:
    try:
        return f"${float(value):,.2f}"
    except (TypeError, ValueError):
        return ""


def _percent(value: Any) -> str:
    try:
        return f"{float(value):.2f}%"
    except (TypeError, ValueError):
        return ""


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
