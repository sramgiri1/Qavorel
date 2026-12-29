"""Quality checks for sentiment artifacts and attached evidence."""

from __future__ import annotations

from typing import Any


def sentiment_quality_payload(payload: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    warnings: list[str] = list(payload.get("warnings", []))
    candidates = payload.get("candidates", [])
    for item in candidates if isinstance(candidates, list) else []:
        if not isinstance(item, dict):
            continue
        if item.get("sentiment_check_attempted") is not True:
            failures.append(f"{item.get('ticker')}:sentiment_not_attempted")
        if item.get("sentiment_gate_status") == "blocked" and not item.get("sentiment_gate_reason"):
            failures.append(f"{item.get('ticker')}:blocked_without_reason")
        if item.get("sentiment_gate_status") == "passed" and item.get("market_regime_label") == "Unknown":
            failures.append(f"{item.get('ticker')}:unknown_sentiment_marked_passed")
        if item.get("sentiment_gate_status") == "unavailable":
            warnings.append(f"{item.get('ticker')}:sentiment_unavailable")
    return {"status": "failed" if failures else "passed_with_warnings" if warnings else "passed", "failures": failures, "warnings": warnings}


def execution_sentiment_failures(payload: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    if payload.get("sentiment_enabled") is False:
        return failures
    request = payload.get("request") if isinstance(payload.get("request"), dict) else {}
    mode = str(request.get("execution_mode") or "")
    if mode not in {"sandbox_preview", "sandbox_place", "finnhub_paper", "production_preview", "live_canary_locked", "live_place_locked", "execution_manifest_only"}:
        return failures
    for ticket in payload.get("tickets", []) if isinstance(payload.get("tickets"), list) else []:
        if not isinstance(ticket, dict):
            continue
        if ticket.get("sentiment_check_attempted") is not True:
            failures.append(f"{ticket.get('ticker')}:ticket_missing_sentiment_evidence")
        if ticket.get("sentiment_gate_status") == "blocked" and mode not in {"live_canary_locked", "live_place_locked", "execution_manifest_only"}:
            failures.append(f"{ticket.get('ticker')}:blocked_sentiment_ticket_created")
    for item in payload.get("evidence", []) if isinstance(payload.get("evidence"), list) else []:
        if not isinstance(item, dict):
            continue
        if item.get("execution_eligibility") == "eligible" and item.get("sentiment_check_attempted") is not True:
            failures.append(f"{item.get('ticker')}:eligible_evidence_missing_sentiment")
    return failures
