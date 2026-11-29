"""Candidate-level calibration diagnostics."""

from __future__ import annotations

from typing import Any

from .calibration_types import CandidateDiagnostic


def build_candidate_diagnostics(candidates: list[dict[str, Any]], config: dict[str, Any]) -> list[CandidateDiagnostic]:
    thresholds = config.get("thresholds", {})
    return [diagnose_candidate(candidate, thresholds) for candidate in candidates]


def diagnose_candidate(candidate: dict[str, Any], thresholds: dict[str, Any]) -> CandidateDiagnostic:
    signals = candidate.get("signals", {})
    brain = candidate.get("brain_v2", {})
    flags = list(candidate.get("risk_flags", []))
    missing = list(candidate.get("missing_data", []))
    notes: list[str] = []
    provider_warnings = list(signals.get("provider_warnings", []))
    confidence = _number(candidate.get("confidence"))
    data_quality = _number(signals.get("provider_quality_score"))
    avg_dollar = _number(signals.get("average_dollar_volume_30d"))
    distance = _number(signals.get("distance_from_52_week_high"))
    return_1m = _number(signals.get("price_return_1m"))
    return_3m = _number(signals.get("price_return_3m"))
    market_cap = _number(signals.get("market_cap"))
    brain_score = _number(brain.get("brain_v2_score"))
    base_score = _number(candidate.get("score"))

    if confidence is not None and confidence < thresholds.get("minimum_confidence", 0.65):
        notes.append("confidence_below_minimum")
    if data_quality is not None and data_quality < thresholds.get("minimum_data_quality", 0.65):
        notes.append("data_quality_below_minimum")
    if avg_dollar is not None and avg_dollar < thresholds.get("minimum_avg_dollar_volume", 5000000):
        notes.append("average_dollar_volume_below_minimum")
    if "missing_fundamentals" in flags or any("fundamental" in item for item in missing):
        notes.append("missing_fundamentals")
    if signals.get("price_above_200dma") is False or "price_below_200dma" in flags:
        notes.append("price_below_200dma")
    if distance is not None and distance < thresholds.get("maximum_distance_from_52w_high", -0.35):
        notes.append("far_below_52w_high")
    if return_1m is not None and return_1m > thresholds.get("maximum_1m_return_without_warning", 0.50):
        notes.append("extreme_1m_momentum")
    if return_3m is not None and return_3m > thresholds.get("maximum_3m_return_without_warning", 1.20):
        notes.append("extreme_3m_momentum")
    if signals.get("provider_conflicts"):
        notes.append("provider_conflict_warning")
    if market_cap is None:
        notes.append("missing_market_cap")
    elif market_cap < thresholds.get("minimum_market_cap", 300000000):
        notes.append("market_cap_below_minimum")
    elif market_cap > thresholds.get("maximum_market_cap", 50000000000):
        notes.append("market_cap_above_maximum")

    status = _quality_status(candidate, notes, confidence, data_quality)
    action = "review" if status in {"needs_review", "low_quality_data", "high_risk", "likely_false_positive"} else "keep"
    return CandidateDiagnostic(
        ticker=candidate.get("ticker", ""),
        company_name=candidate.get("company_name", ""),
        brain_v2_score=brain_score,
        base_score=base_score,
        confidence=confidence,
        data_quality=data_quality,
        sector=signals.get("sector"),
        industry=signals.get("industry"),
        market_cap=market_cap,
        average_dollar_volume_30d=avg_dollar,
        distance_from_52w_high=distance,
        return_1m=return_1m,
        return_3m=return_3m,
        relative_volume_30d=_number(signals.get("relative_volume_30d")),
        main_positive_drivers=list(brain.get("positive_drivers", [])) or _positive_drivers(candidate),
        main_risk_flags=flags,
        missing_data=missing,
        provider_warnings=provider_warnings,
        quality_status=status,
        diagnostic_notes=notes,
        suggested_manual_review_action=action,
    )


def _quality_status(candidate: dict[str, Any], notes: list[str], confidence: float | None, data_quality: float | None) -> str:
    severe = {
        "average_dollar_volume_below_minimum",
        "far_below_52w_high",
        "market_cap_below_minimum",
        "market_cap_above_maximum",
        "provider_conflict_warning",
    }
    if any(note in severe for note in notes) and candidate.get("score", 0) >= 70:
        return "likely_false_positive"
    if confidence is not None and confidence < 0.50:
        return "likely_false_positive"
    if data_quality is not None and data_quality < 0.50:
        return "low_quality_data"
    if len(candidate.get("risk_flags", [])) >= 3:
        return "high_risk"
    if notes:
        return "needs_review"
    if candidate.get("score", 0) >= 75 and (confidence or 0) >= 0.80 and (data_quality is None or data_quality >= 0.80):
        return "strong_candidate"
    return "reasonable_candidate"


def _positive_drivers(candidate: dict[str, Any]) -> list[str]:
    drivers = []
    signals = candidate.get("signals", {})
    if signals.get("price_above_50dma"):
        drivers.append("above_50dma")
    if signals.get("price_above_200dma"):
        drivers.append("above_200dma")
    if candidate.get("tailwind", {}).get("category") != "none_or_unknown":
        drivers.append(f"tailwind_{candidate['tailwind']['category']}")
    return drivers


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None

