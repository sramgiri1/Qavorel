"""Read-only scoring weight diagnostics."""

from __future__ import annotations

from typing import Any

from .calibration_types import WeightSuggestion


def build_weight_suggestions(candidates: list[dict[str, Any]], brain_config: dict[str, Any], quality_review: dict[str, Any]) -> list[WeightSuggestion]:
    weights = brain_config.get("weights", {})
    risk = brain_config.get("risk", {})
    total = max(len(candidates), 1)
    suggestions: list[WeightSuggestion] = []
    missing_fundamentals = sum(1 for item in candidates if "missing_fundamentals" in item.get("risk_flags", []))
    low_confidence = sum(1 for item in candidates if item.get("confidence", 1) < 0.65)
    extreme_momentum = sum(1 for item in candidates if _extreme(item))
    tailwind_only = sum(1 for item in candidates if _tailwind_only(item))
    catalyst_neutral = sum(1 for item in candidates if "neutral_catalyst_points_missing_data" in item.get("brain_v2", {}).get("positive_drivers", []))
    sector_heavy = sum(1 for item in candidates if item.get("brain_v2", {}).get("components", {}).get("sector_relative_component", 0) >= 11)

    if low_confidence > 3:
        suggestions.append(_suggest("low_confidence_penalty", "risk.low_confidence", -5, -8, "Low-confidence candidates are appearing frequently.", "high", "Push incomplete data candidates lower."))
    if missing_fundamentals / total > 0.40:
        suggestions.append(_suggest("missing_fundamentals_penalty", "risk.missing_fundamentals", -3, -5, "Many Top 25 candidates are missing fundamentals.", "medium", "Reduce rankings driven by price-only data."))
    if catalyst_neutral / total > 0.50:
        suggestions.append(_suggest("catalyst_neutral_points", "catalyst_score", 2, 1, "Many candidates receive neutral catalyst points because catalyst data is unavailable.", "low", "Reduce unavailable catalyst data contribution."))
    if extreme_momentum:
        suggestions.append(_suggest("extreme_momentum_penalty", "risk.extreme_recent_runup", -4, -6, "Extended momentum names are appearing in the report.", "medium", "Make extended-risk flags more visible in ranking."))
    if tailwind_only / total > 0.35:
        suggestions.append(_suggest("tailwind_weight", "weights.tailwind_score", weights.get("tailwind_score", 10), max(6, weights.get("tailwind_score", 10) - 2), "Tailwind-heavy candidates may be ranking without enough confirmation.", "medium", "Favor candidates with broader confirmation."))
    if sector_heavy / total > 0.50:
        suggestions.append(_suggest("sector_relative_weight", "weights.sector_relative_score", weights.get("sector_relative_score", 15), max(10, weights.get("sector_relative_score", 15) - 3), "Sector-relative contribution is high for many candidates.", "low", "Keep peer ranking useful but less dominant."))
    if quality_review.get("quality_grade") in {"weak", "poor"}:
        suggestions.append(_suggest("base_score_weight", "weights.base_score", weights.get("base_score", 35), min(45, weights.get("base_score", 35) + 5), "Overall quality grade is weak; base score should carry more proven signal weight.", "high", "Reduce noisy secondary boosts."))
        suggestions.append(_suggest("max_risk_penalty", "risk.max_total_penalty", risk.get("max_total_penalty", 25), min(35, risk.get("max_total_penalty", 25) + 5), "Risk diagnostics show too many low-quality names.", "high", "Let risk flags offset noisy upside components."))
    return suggestions


def _suggest(identifier: str, component: str, current: Any, suggested: Any, reason: str, severity: str, effect: str) -> WeightSuggestion:
    return WeightSuggestion(identifier, component, current, suggested, reason, severity, effect, False)


def _extreme(candidate: dict[str, Any]) -> bool:
    signals = candidate.get("signals", {})
    return _gt(signals.get("price_return_1m"), 0.50) or _gt(signals.get("price_return_3m"), 1.20)


def _tailwind_only(candidate: dict[str, Any]) -> bool:
    brain = candidate.get("brain_v2", {})
    components = brain.get("components", {})
    return components.get("tailwind_component", 0) >= 8 and components.get("momentum_confirmation_component", 0) < 8 and components.get("volume_confirmation_component", 0) < 5


def _gt(value: Any, threshold: float) -> bool:
    return isinstance(value, (int, float)) and value > threshold

