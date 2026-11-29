"""Risk severity classification for calibrated directional signals."""

from __future__ import annotations

from typing import Any

from .calibration_types import RiskSeverityResult


DEFAULT_SEVERE = {
    "legal_regulatory_risk",
    "financing_dilution_risk",
    "severe_provider_conflict",
    "critical_price_missing",
    "critical_fundamentals_missing",
    "stale_critical_price",
    "severe_negative_guidance",
    "earnings_miss_with_gap_down",
    "liquidity_failure",
    "data_quality_very_low",
}
DEFAULT_MODERATE = {
    "negative_free_cash_flow",
    "high_debt_to_equity",
    "partial_data_fetch_warning",
    "missing_fundamentals",
    "medium_confidence",
    "upcoming_earnings",
    "provider_warning",
    "stale_noncritical_data",
    "provider_conflict",
}
DEFAULT_MILD = {"missing_news", "no_catalyst", "no_outcome_history", "backtest_sample_small", "no_prior_rank"}


def classify_risk_severity(record: dict[str, Any], config: dict[str, Any]) -> RiskSeverityResult:
    risk_config = config.get("risk_severity", {})
    severe_flags = set(risk_config.get("severe_flags", [])) or DEFAULT_SEVERE
    moderate_flags = set(risk_config.get("moderate_flags", [])) or DEFAULT_MODERATE
    severe: list[str] = []
    moderate: list[str] = []
    mild: list[str] = []
    informational: list[str] = []

    for flag in _all_risk_terms(record):
        if flag in severe_flags or flag in DEFAULT_SEVERE:
            severe.append(flag)
        elif flag in moderate_flags or flag in DEFAULT_MODERATE:
            moderate.append(flag)
        elif flag in DEFAULT_MILD:
            mild.append(flag)
        else:
            informational.append(flag)

    for catalyst in _catalysts(record):
        category = str(catalyst.get("category") or "")
        risk_score = _number(catalyst.get("risk_score_impact")) or 0
        if category in {"legal_regulatory_risk", "financing_dilution_risk", "guidance_negative"} or risk_score <= -6:
            severe.append(category or "severe_negative_catalyst")
        elif catalyst.get("sentiment_label") == "negative" or risk_score < 0:
            moderate.append(category or "negative_catalyst")

    data_quality = _number(record.get("data_quality"))
    if data_quality is not None and data_quality < 0.40:
        severe.append("data_quality_very_low")
    confidence = _confidence_100(record)
    if 0 < confidence < 70:
        moderate.append("medium_confidence")
    if _earnings_days(record) is not None and _earnings_days(record) <= 7:
        moderate.append("upcoming_earnings")

    provider = record.get("provider_quality_context") if isinstance(record.get("provider_quality_context"), dict) else {}
    if provider.get("provider_conflict_count", 0) and int(provider.get("provider_conflict_count", 0)) >= 2:
        severe.append("severe_provider_conflict")
    elif provider.get("provider_conflict_count", 0):
        moderate.append("provider_conflict")

    severe = _dedupe(severe)
    moderate = _dedupe(moderate)
    mild = _dedupe(mild)
    informational = _dedupe(informational)
    score = min(100.0, len(severe) * 45 + len(moderate) * 18 + len(mild) * 6)
    return RiskSeverityResult(
        severe_blockers=severe,
        moderate_risks=moderate,
        mild_risks=mild,
        informational=informational,
        blocker_severity_score=score,
    )


def _all_risk_terms(record: dict[str, Any]) -> list[str]:
    terms: list[str] = []
    for key in ["risk_flags", "missing_data", "blocking_issues", "negative_drivers"]:
        value = record.get(key)
        if isinstance(value, list):
            terms.extend(str(item).lower().strip().replace(" ", "_") for item in value)
    triage = record.get("triage_context") if isinstance(record.get("triage_context"), dict) else {}
    for bucket in triage.get("bucket_names", []) if isinstance(triage.get("bucket_names"), list) else []:
        terms.append(str(bucket).lower())
    return [term for term in terms if term]


def _catalysts(record: dict[str, Any]) -> list[dict[str, Any]]:
    context = record.get("news_catalyst_context") if isinstance(record.get("news_catalyst_context"), dict) else {}
    catalysts = context.get("catalysts", [])
    return [item for item in catalysts if isinstance(item, dict)] if isinstance(catalysts, list) else []


def _confidence_100(record: dict[str, Any]) -> float:
    confidence = _number(record.get("confidence"))
    if confidence is None:
        return 0.0
    return confidence * 100 if confidence <= 1 else confidence


def _earnings_days(record: dict[str, Any]) -> int | None:
    context = record.get("earnings_context") if isinstance(record.get("earnings_context"), dict) else {}
    days = context.get("days_until_earnings")
    return int(days) if isinstance(days, int) else None


def _number(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _dedupe(items: list[str]) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()
    for item in items:
        if item and item not in seen:
            seen.add(item)
            output.append(item)
    return output

