"""HTML renderers for execution fill reports."""

from __future__ import annotations

import html
import json
from typing import Any


def render_execution_fill_html(payload: dict[str, Any]) -> str:
    summary = {
        "terminal_status": payload.get("terminal_status"),
        "search_terminal_status": payload.get("search_terminal_status"),
        "placement_release_status": payload.get("placement_release_status"),
        "requested": payload.get("execution_requested_count"),
        "built": payload.get("execution_built_count"),
        "for_broker": payload.get("execution_ticket_count"),
        "attempted": payload.get("candidates_attempted"),
        "candidate_seeds_loaded": payload.get("candidate_seeds_loaded"),
        "validation_attempts": payload.get("validation_attempts"),
        "max_total_candidates": payload.get("max_total_candidates"),
    }
    rows = _table_rows(summary)
    tickets = "".join(
        f"<tr><td>{html.escape(str(ticket.get('ticker')))}</td><td>{html.escape(str(ticket.get('quantity')))}</td><td>{html.escape(str(ticket.get('limit_price')))}</td><td>{html.escape(str(ticket.get('source_pool') or ticket.get('source_section')))}</td><td>{html.escape(str(ticket.get('market_regime_label') or ''))}</td><td>{html.escape(str(ticket.get('sector_regime_label') or ''))}</td><td>{html.escape(str(ticket.get('sentiment_gate_status') or ''))}</td></tr>"
        for ticket in payload.get("tickets", [])
        if isinstance(ticket, dict)
    )
    producer_rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(item.get('producer_name')))}</td>"
        f"<td>{html.escape(str(item.get('started')))}</td>"
        f"<td>{html.escape(str(item.get('seeds_loaded')))}</td>"
        f"<td>{html.escape(str(item.get('seeds_attempted')))}</td>"
        f"<td>{html.escape(str(item.get('tickets_built')))}</td>"
        f"<td>{html.escape(str(item.get('seeds_rejected_before_validation')))}</td>"
        f"<td>{html.escape(str(item.get('exhausted')))}</td>"
        f"<td>{html.escape(str(item.get('exhaustion_reason') or item.get('skip_reason') or ''))}</td>"
        "</tr>"
        for item in payload.get("candidate_producers", [])
        if isinstance(item, dict)
    )
    if not producer_rows:
        producer_rows = "<tr><td colspan='8'>No candidate producer records were written.</td></tr>"
    warnings = "".join(f"<li>{html.escape(str(item))}</li>" for item in payload.get("warnings", []))
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Execution Fill</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%;margin:12px 0}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}code{background:#f3f4f6;padding:2px 4px}</style>"
        "</head><body><h1>Qavorel Execution Fill</h1>"
        "<p>Research candidates are not execution tickets. Tickets below passed final execution gates.</p>"
        f"<h2>Summary</h2><table>{rows}</table>"
        f"<h2>Tickets Built</h2><table><tr><th>Ticker</th><th>Qty</th><th>Limit</th><th>Source</th><th>Market</th><th>Sector</th><th>Sentiment Gate</th></tr>{tickets}</table>"
        "<h2>Candidate Producer Exhaustion Table</h2>"
        "<table><tr><th>Producer</th><th>Started</th><th>Seeds Loaded</th><th>Attempted</th><th>Eligible</th><th>Rejected Before Validation</th><th>Exhausted</th><th>Reason</th></tr>"
        f"{producer_rows}</table>"
        f"<h2>Warnings</h2><ul>{warnings}</ul>"
        "</body></html>"
    )


def render_rejections_html(payload: dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><td>{html.escape(str(item.get('ticker')))}</td><td>{html.escape(str(item.get('source_pool')))}</td><td>{html.escape(str(item.get('reason')))}</td></tr>"
        for item in payload.get("rejections", [])
    )
    return "<!doctype html><html><head><meta charset='utf-8'><title>Execution Rejections</title></head><body><h1>Execution Rejections</h1><table><tr><th>Ticker</th><th>Source Pool</th><th>Reason</th></tr>" + rows + "</table></body></html>"


def render_evidence_html(payload: dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><td>{html.escape(str(item.get('ticker')))}</td><td>{html.escape(str(item.get('source_pool')))}</td><td>{html.escape(str(item.get('execution_eligibility')))}</td><td>{html.escape(str(item.get('market_regime_label') or ''))}</td><td>{html.escape(str(item.get('sector_regime_label') or ''))}</td><td>{html.escape(str(item.get('sentiment_gate_status') or ''))}</td><td>{html.escape(str(item.get('why_tradeable_now') or item.get('why_skipped') or ''))}</td></tr>"
        for item in payload.get("evidence", [])
    )
    return "<!doctype html><html><head><meta charset='utf-8'><title>Execution Evidence</title></head><body><h1>Execution Evidence</h1><table><tr><th>Ticker</th><th>Source Pool</th><th>Eligibility</th><th>Market</th><th>Sector</th><th>Sentiment</th><th>Why</th></tr>" + rows + "</table></body></html>"


def render_quality_html(payload: dict[str, Any]) -> str:
    return "<!doctype html><html><head><meta charset='utf-8'><title>Execution Fill Quality</title></head><body><h1>Execution Fill Quality</h1><pre>" + html.escape(json.dumps(payload, indent=2, sort_keys=True)) + "</pre></body></html>"


def _table_rows(payload: dict[str, Any]) -> str:
    return "".join(f"<tr><th>{html.escape(str(k))}</th><td>{html.escape(str(v))}</td></tr>" for k, v in payload.items())
