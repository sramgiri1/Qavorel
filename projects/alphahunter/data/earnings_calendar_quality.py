"""Quality and diagnostics helpers for earnings-calendar mode."""

from __future__ import annotations

from typing import Any


def build_earnings_diagnostics(
    *,
    target_date: str,
    source_used: str | None,
    fallback_attempts: list[str],
    raw_event_count: int,
    normalized_event_count: int,
    session_filter_count: int,
    candidates: list[dict[str, Any]],
    errors: list[str],
    warnings: list[str],
) -> dict[str, Any]:
    return {
        "target_date": target_date,
        "source_used": source_used,
        "source_fallback_attempts": fallback_attempts,
        "raw_event_count": raw_event_count,
        "normalized_event_count": normalized_event_count,
        "session_filter_count": session_filter_count,
        "liquidity_filter_count": sum(1 for row in candidates if not str(row.get("final_action", "")).startswith("blocked_")),
        "setup_eligible_count": sum(1 for row in candidates if row.get("final_action") in {"setup_review", "sandbox_preview_eligible", "sandbox_place_eligible", "analysis_only"}),
        "sandbox_eligible_count": sum(1 for row in candidates if row.get("final_action") in {"sandbox_preview_eligible", "sandbox_place_eligible"}),
        "blocked_by_hold_through_count": sum(1 for row in candidates if row.get("final_action") == "blocked_hold_through_event"),
        "blocked_by_quote_liquidity_count": sum(1 for row in candidates if row.get("final_action") in {"blocked_missing_quote", "blocked_low_liquidity", "blocked_low_price", "blocked_wide_spread"}),
        "errors": errors,
        "warnings": warnings,
    }


def build_earnings_quality(payload: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    candidates = payload.get("candidates", []) if isinstance(payload.get("candidates"), list) else []
    for row in candidates:
        ticker = row.get("ticker")
        if row.get("final_action") in {"sandbox_preview_eligible", "sandbox_place_eligible"} and row.get("setup_engine_status") != "full":
            errors.append(f"{ticker}: sandbox eligibility is not backed by full setup-engine output.")
        if row.get("setup_engine_fallback_used"):
            warnings.append(f"{ticker}: setup engine fallback used.")
        for field in ("ticker", "report_date", "report_time", "source_confidence"):
            if not row.get(field):
                errors.append(f"{ticker or 'unknown'}: missing earnings metadata field {field}.")
    merge = payload.get("merge") if isinstance(payload.get("merge"), dict) else {}
    if payload.get("merge_requested") and not merge:
        errors.append("--earnings-merge-with-sp500 requested but no merge payload was written.")
    return {
        "status": "failed" if errors else "passed_with_warnings" if warnings else "passed",
        "candidate_count": len(candidates),
        "full_setup_engine_count": sum(1 for row in candidates if row.get("setup_engine_status") == "full"),
        "fallback_count": sum(1 for row in candidates if row.get("setup_engine_fallback_used")),
        "sandbox_eligible_count": sum(1 for row in candidates if row.get("final_action") in {"sandbox_preview_eligible", "sandbox_place_eligible"}),
        "errors": errors,
        "warnings": warnings,
    }
