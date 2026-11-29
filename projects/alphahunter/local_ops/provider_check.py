"""Check Qavorel provider readiness and latest validation output."""

from __future__ import annotations

from typing import Any

from ._common import env_presence, file_status, read_json, status_from_errors, utc_now


PROVIDER_ENV_KEYS = ["ALPHAHUNTER_FMP_API_KEY", "ALPHAHUNTER_FINNHUB_API_KEY", "ALPHAHUNTER_POLYGON_API_KEY"]


def check_provider_setup() -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    env_status = env_presence(PROVIDER_ENV_KEYS)
    summary = read_json("projects/alphahunter/output/nightly/provider_logs/latest_provider_summary.json", {})
    validation = read_json("projects/alphahunter/output/nightly/provider_logs/latest_provider_validation.json", {})
    validation_file = file_status("projects/alphahunter/output/nightly/provider_logs/latest_provider_validation.json", min_size=16, stale_hours=30)
    providers_available = [str(item).lower() for item in (summary.get("providers_available", []) if isinstance(summary, dict) else [])]
    fmp_used = "fmp" in providers_available or (summary.get("field_source_counts", {}) if isinstance(summary, dict) else {}).get("fmp", 0) > 0
    if env_status["ALPHAHUNTER_FMP_API_KEY"] == "present" and not fmp_used:
        warnings.append("FMP key is present but latest provider summary does not show FMP usage")
    if not providers_available:
        warnings.append("latest provider summary does not list available providers")
    if not validation_file["exists"]:
        warnings.append("provider validation file missing")
    ticker_failure_rate = _number(validation.get("ticker_failure_rate") if isinstance(validation, dict) else None)
    if ticker_failure_rate is not None and ticker_failure_rate > 0.20:
        warnings.append("ticker failure rate above local ops threshold")
    conflict_count = _int((summary or {}).get("provider_conflict_count") if isinstance(summary, dict) else None) or _int((validation or {}).get("provider_conflict_count") if isinstance(validation, dict) else None) or 0
    status = status_from_errors(warnings, errors)
    if validation and str(validation.get("validation_status") or validation.get("status")).lower() == "failed":
        status = "failed"
        errors.append("provider validation status is failed")
    return {
        "generated_at": utc_now(),
        "status": status,
        "env": env_status,
        "fmp_used_if_present": bool(fmp_used),
        "providers_available": providers_available,
        "provider_validation_file": validation_file,
        "provider_failure_count": _int((summary or {}).get("provider_failure_count") if isinstance(summary, dict) else None) or 0,
        "provider_conflict_count": conflict_count,
        "missing_fundamentals_count": _int((validation or {}).get("missing_fundamentals_count") if isinstance(validation, dict) else None) or 0,
        "low_quality_count": _int((summary or {}).get("low_quality_count") if isinstance(summary, dict) else None) or 0,
        "warnings": warnings,
        "errors": errors,
    }


def _number(value: Any) -> float | None:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _int(value: Any) -> int | None:
    try:
        if value is None:
            return None
        return int(value)
    except (TypeError, ValueError):
        return None
