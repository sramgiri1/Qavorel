"""Provider run validation for AlphaHunter nightly scanner."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def validate_provider_run(
    summary: dict[str, Any],
    field_sources: list[dict[str, Any]],
    failures: list[dict[str, Any]],
    conflicts: list[dict[str, Any]],
    *,
    fmp_key_status: str = "missing",
) -> dict[str, Any]:
    tickers_requested = int(summary.get("tickers_requested") or 0)
    tickers_successful = int(summary.get("tickers_successful") or 0)
    fmp_failures = [failure for failure in failures if failure.get("provider") == "fmp"]
    fmp_fields = [source for source in field_sources if source.get("provider") == "fmp"]
    legacy_endpoint_usage_detected = any(
        "legacy endpoint" in str(failure.get("error_message_sanitized", "")).lower()
        or "/api/v3" in str(failure.get("error_message_sanitized", "")).lower()
        or "/api/v4" in str(failure.get("error_message_sanitized", "")).lower()
        for failure in fmp_failures
    )
    field_counts = Counter(source.get("field") for source in fmp_fields)
    fmp_success_rate = (tickers_successful / tickers_requested) if tickers_requested else 0.0
    fallback_total = sum(int(value) for value in summary.get("fallback_counts", {}).values())
    fallback_usage_rate = (fallback_total / tickers_successful) if tickers_successful else 0.0
    required_missing = [
        failure for failure in failures
        if failure.get("stage") in {"get_all_data", "availability"}
    ]
    coverage = {
        "company_profile": _coverage(field_counts, ["company_name", "sector", "industry"]),
        "quote": _coverage(field_counts, ["latest_price"]),
        "market_cap": _coverage(field_counts, ["market_cap"]),
        "revenue_growth": _coverage(field_counts, ["revenue_growth"]),
        "free_cash_flow": _coverage(field_counts, ["free_cash_flow", "free_cash_flow_ttm"]),
        "debt_to_equity": _coverage(field_counts, ["debt_to_equity"]),
        "earnings_date": _coverage(field_counts, ["earnings_date", "upcoming_earnings_date"]),
        "news_catalyst": _coverage(field_counts, ["recent_news"]),
    }
    warnings = []
    errors = []
    if tickers_requested == 0:
        warnings.append("No ticker data was validated in this provider run.")
    if fmp_key_status == "present" and "fmp" not in summary.get("providers_available", []):
        errors.append("FMP key is present but FMP provider is not available.")
    if conflicts:
        warnings.append(f"{len(conflicts)} provider conflicts recorded.")
    if fallback_usage_rate > 0.50:
        warnings.append("Fallback usage rate is above 50%.")
    if required_missing:
        warnings.append(f"{len(required_missing)} provider failures affected ticker fetches.")
    if legacy_endpoint_usage_detected:
        warnings.append("Legacy FMP endpoint usage detected. Qavorel should use stable endpoints before running an FMP-enabled scanner.")
    status = "passed"
    if errors:
        status = "failed"
    elif warnings:
        status = "passed_with_warnings"
    return {
        "generated_at": utc_now(),
        "validation_status": status,
        "fmp_key_status": fmp_key_status,
        "fmp_provider_available": "fmp" in summary.get("providers_available", []),
        "fmp_base_url": summary.get("fmp_base_url", "https://financialmodelingprep.com/stable"),
        "fmp_endpoint_family": summary.get("fmp_endpoint_family", "stable"),
        "legacy_endpoint_usage_detected": legacy_endpoint_usage_detected,
        "stable_profile_probe_status": summary.get("stable_profile_probe_status"),
        "last_fmp_http_status": summary.get("last_fmp_http_status"),
        "fmp_requests_attempted": int(summary.get("fmp_requests_attempted") or 0),
        "fmp_requests_succeeded": int(summary.get("fmp_requests_succeeded") or 0),
        "fmp_requests_failed": int(summary.get("fmp_requests_failed") or 0),
        "fmp_circuit_breaker_open": bool(summary.get("fmp_circuit_breaker_open", False)),
        "fmp_success_rate": round(fmp_success_rate, 4),
        "fmp_failure_count": len(fmp_failures),
        "field_coverage": coverage,
        "fallback_usage_rate": round(fallback_usage_rate, 4),
        "provider_conflict_count": len(conflicts),
        "missing_required_field_failure_count": len(required_missing),
        "ticker_failure_count": int(summary.get("tickers_failed") or 0),
        "cache_hit_count": int(summary.get("cache_hit_count") or 0),
        "cache_miss_count": int(summary.get("cache_miss_count") or 0),
        "low_quality_count": int(summary.get("low_quality_count") or 0),
        "warnings": warnings,
        "errors": errors,
    }


def _coverage(counter: Counter, fields: list[str]) -> int:
    return sum(counter.get(field, 0) for field in fields)
