"""Merge earnings-calendar output with S&P 500 nightly outputs."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata

OUT = Path("projects/alphahunter/output/data/earnings_calendar")
MERGE_JSON = OUT / "latest_earnings_merge_summary.json"
MERGE_HTML = OUT / "latest_earnings_merge_summary.html"
OVERLAP_JSON = OUT / "latest_earnings_sp500_overlap.json"
OVERLAP_HTML = OUT / "latest_earnings_sp500_overlap.html"


def build_earnings_sp500_merge(earnings: dict[str, Any], sp500: dict[str, Any]) -> dict[str, Any]:
    earnings_rows = earnings.get("candidates", []) if isinstance(earnings.get("candidates"), list) else []
    movers = (sp500.get("movers") or {}).get("movers", []) if isinstance(sp500.get("movers"), dict) else []
    setups = (sp500.get("picks") or {}).get("top5", []) if isinstance(sp500.get("picks"), dict) else []
    emerging = (sp500.get("emerging_leaders") or {}).get("emerging_leaders", []) if isinstance(sp500.get("emerging_leaders"), dict) else []
    sp500_rows = _tag_rows(movers, "sp500_movers") + _tag_rows(setups, "sp500_setups") + _tag_rows(emerging, "emerging_leaders")
    earnings_by_ticker = _by_ticker(earnings_rows)
    sp500_by_ticker: dict[str, list[dict[str, Any]]] = {}
    for row in sp500_rows:
        sp500_by_ticker.setdefault(str(row.get("ticker") or "").upper(), []).append(row)
    overlap_tickers = sorted(set(earnings_by_ticker) & set(sp500_by_ticker))
    overlap = [_overlap_row(ticker, earnings_by_ticker[ticker], sp500_by_ticker[ticker]) for ticker in overlap_tickers]
    earnings_only = [row for row in earnings_rows if str(row.get("ticker") or "").upper() not in overlap_tickers]
    sp500_only = [row for row in sp500_rows if str(row.get("ticker") or "").upper() not in set(earnings_by_ticker)]
    payload = {
        **brand_metadata(),
        "generated_at": _now(),
        "earnings_date": earnings.get("target_date"),
        "earnings_source": earnings.get("source"),
        "earnings_event_count": len(earnings.get("events", []) if isinstance(earnings.get("events"), list) else []),
        "sp500_candidate_count": len(sp500_rows),
        "overlap_count": len(overlap),
        "earnings_only_count": len(earnings_only),
        "sp500_only_count": len(sp500_only),
        "overlap_tickers": overlap_tickers,
        "earnings_only": earnings_only,
        "sp500_only": sp500_only,
        "overlap": overlap,
        "merged_sections": ["earnings_candidates", "sp500_movers", "sp500_setups", "earnings_sp500_overlap", "earnings_risk_notes"],
        "warnings": list(earnings.get("warnings", [])) + list(sp500.get("warnings", [])) if isinstance(sp500.get("warnings"), list) else list(earnings.get("warnings", [])),
        "errors": list(earnings.get("errors", [])) + list(sp500.get("errors", [])) if isinstance(sp500.get("errors"), list) else list(earnings.get("errors", [])),
    }
    paths = write_merge_outputs(payload)
    payload["output_paths"] = paths
    return payload


def write_merge_outputs(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    MERGE_JSON.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    MERGE_HTML.write_text(render_merge_html(payload), encoding="utf-8")
    overlap_payload = {
        **brand_metadata(),
        "generated_at": payload.get("generated_at"),
        "earnings_date": payload.get("earnings_date"),
        "overlap_count": payload.get("overlap_count"),
        "overlap_tickers": payload.get("overlap_tickers", []),
        "overlap": payload.get("overlap", []),
    }
    OVERLAP_JSON.write_text(json.dumps(overlap_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    OVERLAP_HTML.write_text(render_overlap_html(overlap_payload), encoding="utf-8")
    return {
        "earnings_merge_summary_json": str(MERGE_JSON),
        "earnings_merge_summary_html": str(MERGE_HTML),
        "earnings_sp500_overlap_json": str(OVERLAP_JSON),
        "earnings_sp500_overlap_html": str(OVERLAP_HTML),
    }


def render_merge_html(payload: dict[str, Any]) -> str:
    rows = "".join(_simple_row(row) for row in payload.get("overlap", [])) or "<tr><td colspan='6'>No overlap.</td></tr>"
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Earnings + S&P 500 Merge</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style></head><body>"
        f"<h1>{PRODUCT_BRAND} Earnings + S&P 500 Merge</h1>"
        f"<p>Earnings date: {html.escape(str(payload.get('earnings_date') or ''))}</p>"
        f"<p>Overlap: {html.escape(str(payload.get('overlap_count') or 0))}; Earnings only: {html.escape(str(payload.get('earnings_only_count') or 0))}; S&P only: {html.escape(str(payload.get('sp500_only_count') or 0))}</p>"
        "<table><thead><tr><th>Ticker</th><th>Company</th><th>Sources</th><th>Report</th><th>Setup</th><th>Final Action</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></body></html>"
    )


def render_overlap_html(payload: dict[str, Any]) -> str:
    rows = "".join(_simple_row(row) for row in payload.get("overlap", [])) or "<tr><td colspan='6'>No overlap.</td></tr>"
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Earnings S&P 500 Overlap</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style></head><body>"
        f"<h1>{PRODUCT_BRAND} Earnings + S&P 500 Overlap</h1>"
        f"<table><thead><tr><th>Ticker</th><th>Company</th><th>Sources</th><th>Report</th><th>Setup</th><th>Final Action</th></tr></thead><tbody>{rows}</tbody></table></body></html>"
    )


def _overlap_row(ticker: str, earnings: dict[str, Any], sp500_rows: list[dict[str, Any]]) -> dict[str, Any]:
    sources = ["earnings_calendar"] + sorted({str(row.get("source_label") or "") for row in sp500_rows if row.get("source_label")})
    badges = ["Earnings Tomorrow", "S&P 500"]
    if any(source == "sp500_setups" for source in sources):
        badges.append("Setup")
    if any(source == "emerging_leaders" for source in sources):
        badges.append("Emerging")
    return {
        **earnings,
        "ticker": ticker,
        "company_name": earnings.get("company_name") or (sp500_rows[0].get("company_name") if sp500_rows else ticker),
        "source_labels": sources,
        "source_badges": badges,
        "sp500_rows": sp500_rows,
    }


def _tag_rows(rows: list[dict[str, Any]], label: str) -> list[dict[str, Any]]:
    tagged = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("ticker"):
            continue
        item = dict(row)
        item["source_label"] = label
        tagged.append(item)
    return tagged


def _by_ticker(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(row.get("ticker") or "").upper(): row for row in rows if isinstance(row, dict) and row.get("ticker")}


def _simple_row(row: dict[str, Any]) -> str:
    report = f"{row.get('report_date')} {row.get('report_time')}"
    return (
        "<tr>"
        f"<td>{html.escape(str(row.get('ticker') or ''))}</td>"
        f"<td>{html.escape(str(row.get('company_name') or ''))}</td>"
        f"<td>{html.escape(', '.join(row.get('source_labels', [])))}</td>"
        f"<td>{html.escape(report)}</td>"
        f"<td>{html.escape(str(row.get('setup_engine_status') or row.get('setup_type') or ''))}</td>"
        f"<td>{html.escape(str(row.get('final_action') or ''))}</td>"
        "</tr>"
    )


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
