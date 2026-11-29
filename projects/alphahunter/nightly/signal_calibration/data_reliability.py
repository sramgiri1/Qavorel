"""Data reliability scoring for calibrated directional signals."""

from __future__ import annotations

from typing import Any

from .calibration_types import DataReliabilityResult


CRITICAL_MISSING = {"latest_price", "price_history", "missing_price", "missing_price_history", "critical_fields", "critical_price_missing"}
NONCRITICAL_MISSING = {"fundamentals", "missing_fundamentals", "earnings_date", "news", "outcome_history", "backtest_context"}


def score_data_reliability(record: dict[str, Any], config: dict[str, Any]) -> DataReliabilityResult:
    score = 100.0
    notes: list[str] = []
    missing_critical: list[str] = []
    missing_noncritical: list[str] = []
    stale_critical: list[str] = []
    stale_noncritical: list[str] = []

    if record.get("brain_v2_score") is None:
        score -= 55
        missing_critical.append("score")
    if record.get("confidence") is None:
        score -= 18
        missing_noncritical.append("confidence")
    data_quality = _quality_100(record.get("data_quality"))
    if data_quality is not None:
        score = min(score, max(0.0, data_quality))
        if data_quality < 40:
            missing_critical.append("data_quality_very_low")
    else:
        score -= 12
        missing_noncritical.append("data_quality")

    for field in _list(record.get("missing_data")):
        normalized = str(field).lower().replace(" ", "_")
        if normalized in CRITICAL_MISSING:
            score -= 45
            missing_critical.append(normalized)
        elif normalized in NONCRITICAL_MISSING or normalized:
            score -= 7
            missing_noncritical.append(normalized)

    for flag in _stale_flags(record):
        if "critical" in flag or "price" in flag:
            score -= 35
            stale_critical.append(flag)
        elif flag:
            score -= 8
            stale_noncritical.append(flag)

    provider = record.get("provider_quality_context") if isinstance(record.get("provider_quality_context"), dict) else {}
    status = str(provider.get("provider_validation_status") or "").lower()
    if status in {"failed", "error"}:
        score -= 30
        missing_critical.append("provider_validation_failed")
    elif status in {"stale", "warning", "partial"}:
        score -= 10
        stale_noncritical.append("provider_validation_warning")
    if provider.get("provider_conflict_count", 0):
        score -= min(25, int(provider.get("provider_conflict_count", 0)) * 10)

    score = max(0.0, min(100.0, score))
    if score >= 80:
        band = "high"
    elif score >= 65:
        band = "acceptable"
    elif score >= 45:
        band = "moderate"
    else:
        band = "low"
    if not stale_critical and not stale_noncritical:
        notes.append("no stale-data flags found in local outputs")
    return DataReliabilityResult(
        data_reliability_score=round(score, 2),
        reliability_band=band,
        stale_critical_fields=_dedupe(stale_critical),
        stale_noncritical_fields=_dedupe(stale_noncritical),
        missing_critical_fields=_dedupe(missing_critical),
        missing_noncritical_fields=_dedupe(missing_noncritical),
        notes=notes,
    )


def _stale_flags(record: dict[str, Any]) -> list[str]:
    freshness = record.get("freshness_context") if isinstance(record.get("freshness_context"), dict) else {}
    flags = freshness.get("stale_flags", [])
    if isinstance(flags, list):
        return [str(flag) for flag in flags]
    return []


def _quality_100(value: Any) -> float | None:
    number = _number(value)
    if number is None:
        return None
    return number * 100 if number <= 1 else number


def _number(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _dedupe(items: list[str]) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()
    for item in items:
        if item and item not in seen:
            seen.add(item)
            output.append(item)
    return output

