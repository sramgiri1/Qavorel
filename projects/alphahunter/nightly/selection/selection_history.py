"""Persistent selection history records."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any


HISTORY_DIR = Path("projects/alphahunter/output/nightly/selection_history")
HISTORY_PATH = HISTORY_DIR / "selection_history.jsonl"
SUMMARY_JSON = HISTORY_DIR / "latest_selection_history_summary.json"
SUMMARY_HTML = HISTORY_DIR / "latest_selection_history_summary.html"


def append_selection_history(
    *,
    run_id: str | None,
    smart_profile: str | None,
    selection_mode: str,
    sections: dict[str, list[dict[str, Any]]],
) -> dict[str, str]:
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    now = _now()
    records: list[dict[str, Any]] = []
    for section, items in sections.items():
        for item in items:
            evidence = item.get("selection_evidence") if isinstance(item.get("selection_evidence"), dict) else {}
            ticker = str(item.get("ticker") or evidence.get("ticker") or "").upper()
            if not ticker:
                continue
            records.append(
                {
                    "run_id": run_id,
                    "selected_at": now,
                    "trading_date": now[:10],
                    "ticker": ticker,
                    "company_name": item.get("company_name"),
                    "section": section,
                    "smart_profile": smart_profile,
                    "selection_mode": selection_mode,
                    "selected_source_pool": evidence.get("selected_source_pool") or item.get("selected_source_pool"),
                    "selected_source_type": evidence.get("selected_source_type") or item.get("selected_source_type"),
                    "selected_reason": evidence.get("selected_reason") or item.get("selected_reason"),
                    "quote_freshness": evidence.get("quote_freshness"),
                    "news_gate_status": evidence.get("news_gate_status"),
                    "ohlcv_freshness": evidence.get("ohlcv_freshness"),
                    "plan_status": evidence.get("plan_status"),
                    "readiness_status": item.get("ready_to_enter_status") or item.get("actionability_status") or item.get("readiness_badge"),
                    "final_score": evidence.get("final_score") or item.get("final_selection_score"),
                    "was_sandbox_ordered": bool(item.get("sandbox_order_id") or item.get("qavorel_order_id")),
                    "was_production_previewed": bool(item.get("production_preview_id") or item.get("preview_id")),
                    "live_market_data_used": bool(evidence.get("live_market_data_used")),
                    "plan_repaired_today": bool(evidence.get("plan_repaired_today")),
                    "catalyst_summary": item.get("catalyst_risk_label") or item.get("news_gate_status"),
                    "entry_status_changed": bool(item.get("entry_status_changed")),
                    "repeat_allowed_reason": evidence.get("repeat_allowed_reason"),
                }
            )
    persist_history = not str(run_id or "").startswith("test-")
    if records and persist_history:
        with HISTORY_PATH.open("a", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record, sort_keys=True) + "\n")
    summary = _summary(records, selection_mode=selection_mode, run_id=run_id)
    SUMMARY_JSON.write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    SUMMARY_HTML.write_text(_html(summary), encoding="utf-8")
    return {"history_jsonl": str(HISTORY_PATH), "summary_json": str(SUMMARY_JSON), "summary_html": str(SUMMARY_HTML)}


def _summary(records: list[dict[str, Any]], *, selection_mode: str, run_id: str | None) -> dict[str, Any]:
    by_section = Counter(str(row.get("section") or "unknown") for row in records)
    by_source = Counter(str(row.get("selected_source_pool") or "unknown") for row in records)
    repeats = sum(1 for row in records if row.get("repeat_allowed_reason"))
    return {
        "run_id": run_id,
        "generated_at": _now(),
        "selection_mode": selection_mode,
        "record_count": len(records),
        "sections": dict(by_section),
        "sources": dict(by_source),
        "repeat_with_fresh_reason_count": repeats,
        "records": records,
    }


def _html(summary: dict[str, Any]) -> str:
    rows = "".join(
        "<tr>"
        f"<td>{escape(str(row.get('section') or ''))}</td>"
        f"<td><strong>{escape(str(row.get('ticker') or ''))}</strong></td>"
        f"<td>{escape(str(row.get('selected_source_pool') or ''))}</td>"
        f"<td>{escape(str(row.get('repeat_allowed_reason') or 'new today'))}</td>"
        "</tr>"
        for row in summary.get("records", [])
    )
    fallback = '<tr><td colspan="4">No selections recorded.</td></tr>'
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Selection History</title>"
        "<style>body{font-family:Arial,sans-serif;margin:24px;color:#111827}table{border-collapse:collapse;width:100%}"
        "td,th{border:1px solid #e5e7eb;padding:8px;text-align:left}th{background:#f8fafc}</style></head><body>"
        "<h1>Qavorel Selection History Summary</h1>"
        f"<p>Mode: <strong>{escape(str(summary.get('selection_mode')))}</strong>. Records this run: {int(summary.get('record_count') or 0)}.</p>"
        "<table><thead><tr><th>Section</th><th>Ticker</th><th>Source</th><th>Repeat</th></tr></thead><tbody>"
        f"{rows or fallback}</tbody></table></body></html>"
    )


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
