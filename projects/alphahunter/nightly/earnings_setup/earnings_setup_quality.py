"""Quality checks for earnings setup integration."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.branding.brand import brand_metadata


def build_earnings_setup_quality(candidates: list[dict[str, Any]]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    for row in candidates:
        ticker = row.get("ticker")
        if row.get("final_action") in {"sandbox_preview_eligible", "sandbox_place_eligible"} and row.get("setup_engine_status") != "full":
            errors.append(f"{ticker}: sandbox eligibility requires full setup engine output.")
        if row.get("setup_engine_status") in {"partial", "unavailable"}:
            warnings.append(f"{ticker}: setup engine fallback used - {row.get('setup_engine_fallback_reason') or 'unspecified'}.")
        for field in ("report_date", "report_time", "source_confidence"):
            if not row.get(field):
                errors.append(f"{ticker}: missing earnings metadata field {field}.")
    return {
        **brand_metadata(),
        "status": "failed" if errors else "passed_with_warnings" if warnings else "passed",
        "candidate_count": len(candidates),
        "full_count": sum(1 for row in candidates if row.get("setup_engine_status") == "full"),
        "partial_count": sum(1 for row in candidates if row.get("setup_engine_status") == "partial"),
        "unavailable_count": sum(1 for row in candidates if row.get("setup_engine_status") == "unavailable"),
        "errors": errors,
        "warnings": warnings,
    }
