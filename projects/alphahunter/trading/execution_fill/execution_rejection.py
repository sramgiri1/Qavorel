"""Rejection helpers for execution fill."""

from __future__ import annotations

from typing import Any


def rejection_record(candidate: dict[str, Any], reason: str) -> dict[str, Any]:
    row = candidate.get("row") if isinstance(candidate.get("row"), dict) else {}
    validation = row.get("ticker_validation_status") if isinstance(row.get("ticker_validation_status"), dict) else {}
    return {
        "ticker": str(row.get("ticker") or "").upper(),
        "source_section": candidate.get("source_section"),
        "source_pool": candidate.get("source_pool"),
        "producer_name": candidate.get("producer_name"),
        "reason": reason,
        "rejection_reason": reason,
        "primary_reason": reason.split(";")[0].strip() if reason else "unknown",
        "repair_attempted": bool(row.get("repair_attempted") or row.get("plan_repair_status")),
        "repair_failure_reason": row.get("repair_failure_reason") or row.get("plan_repair_reason"),
        "news_refresh_attempted": bool(row.get("news_refresh_attempted")),
        "news_refresh_failure_reason": row.get("news_refresh_failure_reason"),
        "ticker_validation_status": validation.get("validation_status") or row.get("validation_status"),
        "ticker_validation_errors": validation.get("fatal_errors") or row.get("ticker_validation_errors"),
        "ticker_first_failed_rule": validation.get("first_failed_rule") or row.get("ticker_first_failed_rule"),
        "why_skipped": f"{str(row.get('ticker') or '').upper() or 'candidate'} skipped: {reason}",
    }
