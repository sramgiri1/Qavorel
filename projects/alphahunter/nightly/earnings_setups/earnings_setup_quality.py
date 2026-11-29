"""Diagnostics for earnings setup refresh."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DIAGNOSTICS_JSON = Path("projects/alphahunter/output/data/earnings_calendar/latest_earnings_setup_diagnostics.json")
DIAGNOSTICS_HTML = Path("projects/alphahunter/output/data/earnings_calendar/latest_earnings_setup_diagnostics.html")
ATTEMPTS_JSON = Path("projects/alphahunter/output/data/earnings_calendar/setup_refresh/latest_earnings_setup_attempts.json")
ATTEMPTS_HTML = Path("projects/alphahunter/output/data/earnings_calendar/setup_refresh/latest_earnings_setup_attempts.html")


def build_earnings_setup_diagnostics(candidates: list[dict[str, Any]], *, ohlcv_payload: dict[str, Any] | None = None, technical_payload: dict[str, Any] | None = None) -> dict[str, Any]:
    attempts = [_attempt(row) for row in candidates]
    summary = {
        "candidates_considered": len(candidates),
        "liquidity_passed": sum(1 for row in candidates if row.get("liquidity_status") == "passed"),
        "ohlcv_refresh_attempted": sum(1 for row in candidates if row.get("ohlcv_refresh_attempted")),
        "ohlcv_refresh_succeeded": sum(1 for row in candidates if row.get("ohlcv_refresh_status") in {"cache_fresh", "refreshed"}),
        "ohlcv_refresh_failed": sum(1 for row in candidates if row.get("ohlcv_refresh_status") == "failed"),
        "technical_rebuild_succeeded": sum(1 for row in candidates if row.get("technical_refresh_status") == "succeeded"),
        "full_setup_plans_generated": sum(1 for row in candidates if row.get("setup_plan_available")),
        "setup_not_available_count": sum(1 for row in candidates if row.get("liquidity_status") == "passed" and not row.get("setup_plan_available")),
        "stale_ohlcv_count": sum(1 for row in candidates if row.get("ohlcv_freshness_status") == "stale"),
        "quote_ohlcv_mismatch_count": sum(1 for row in candidates if row.get("ohlcv_quote_mismatch")),
        "skipped_early_blocked_count": sum(1 for row in candidates if row.get("ohlcv_refresh_status") == "skipped_early_blocked"),
        "yfinance_ohlcv_calls": (ohlcv_payload or {}).get("yfinance_ohlcv_calls", 0),
        "fmp_ohlcv_calls": (ohlcv_payload or {}).get("fmp_ohlcv_calls", 0),
        "budget_exhausted": False,
    }
    return {"generated_at": _now(), "summary": summary, "attempts": attempts, "ohlcv_refresh": ohlcv_payload or {}, "technical_refresh": technical_payload or {}}


def write_earnings_setup_diagnostics(payload: dict[str, Any]) -> dict[str, str]:
    DIAGNOSTICS_JSON.parent.mkdir(parents=True, exist_ok=True)
    ATTEMPTS_JSON.parent.mkdir(parents=True, exist_ok=True)
    DIAGNOSTICS_JSON.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    DIAGNOSTICS_HTML.write_text(_render_html(payload), encoding="utf-8")
    attempts_payload = {"generated_at": payload.get("generated_at"), "attempts": payload.get("attempts", [])}
    ATTEMPTS_JSON.write_text(json.dumps(attempts_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    ATTEMPTS_HTML.write_text(_render_html({"summary": {}, "attempts": payload.get("attempts", [])}, title="Qavorel Earnings Setup Attempts"), encoding="utf-8")
    return {
        "earnings_setup_diagnostics_json": str(DIAGNOSTICS_JSON),
        "earnings_setup_diagnostics_html": str(DIAGNOSTICS_HTML),
        "earnings_setup_attempts_json": str(ATTEMPTS_JSON),
        "earnings_setup_attempts_html": str(ATTEMPTS_HTML),
    }


def _attempt(row: dict[str, Any]) -> dict[str, Any]:
    missing = row.get("setup_not_available_missing_fields") or row.get("setup_engine_missing_fields") or row.get("missing_technical_fields") or []
    return {
        "ticker": row.get("ticker"),
        "quote_status": row.get("quote_freshness_status") or row.get("quote_status"),
        "quote_provider": row.get("quote_provider"),
        "ohlcv_status": row.get("ohlcv_freshness_status"),
        "ohlcv_provider": row.get("ohlcv_provider"),
        "technical_status": row.get("technical_refresh_status"),
        "setup_status": "generated" if row.get("setup_plan_available") else row.get("setup_plan_status") or row.get("setup_engine_status"),
        "setup_plan_available": bool(row.get("setup_plan_available")),
        "missing_fields": missing,
        "reason": row.get("setup_unavailable_reason") or row.get("setup_engine_fallback_reason"),
        "recommended_next_step": _next_step(row),
    }


def _next_step(row: dict[str, Any]) -> str:
    if row.get("setup_plan_available"):
        return "Review event risk and revalidate quote/news after the earnings event."
    if row.get("ohlcv_freshness_status") not in {"fresh", "not_checked_early_block"}:
        return "Rerun with live OHLCV refresh or verify provider history."
    if row.get("ohlcv_quote_mismatch"):
        return "Verify quote/OHLCV provider alignment before using setup geometry."
    if row.get("eligible_for_setup_engine") is False:
        return "No action; candidate was blocked before setup by price/liquidity filters."
    return "Review missing setup fields and rerun after technical inputs refresh."


def _render_html(payload: dict[str, Any], *, title: str = "Qavorel Earnings Setup Diagnostics") -> str:
    summary_rows = "".join(f"<tr><th>{html.escape(str(key).replace('_', ' ').title())}</th><td>{html.escape(str(value))}</td></tr>" for key, value in (payload.get("summary") or {}).items())
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(row.get('ticker') or ''))}</td>"
        f"<td>{html.escape(str(row.get('quote_status') or ''))}</td>"
        f"<td>{html.escape(str(row.get('ohlcv_status') or ''))}</td>"
        f"<td>{html.escape(str(row.get('ohlcv_provider') or ''))}</td>"
        f"<td>{html.escape(str(row.get('technical_status') or ''))}</td>"
        f"<td>{html.escape(str(row.get('setup_status') or ''))}</td>"
        f"<td>{html.escape(str(row.get('reason') or ''))}</td>"
        f"<td>{html.escape(', '.join(str(item) for item in row.get('missing_fields') or []))}</td>"
        f"<td>{html.escape(str(row.get('recommended_next_step') or ''))}</td>"
        "</tr>"
        for row in payload.get("attempts", [])
    )
    return (
        f"<!doctype html><html><head><meta charset='utf-8'><title>{html.escape(title)}</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}</style></head>"
        f"<body><h1>{html.escape(title)}</h1><h2>Summary</h2><table>{summary_rows}</table>"
        "<h2>Per Ticker</h2><table><thead><tr><th>Ticker</th><th>Quote</th><th>OHLCV</th><th>OHLCV Provider</th><th>Technical</th><th>Setup</th><th>Reason</th><th>Missing</th><th>Next Step</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></body></html>"
    )


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

