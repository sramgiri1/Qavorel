"""Threshold suggestion generator for signal calibration v2.

This module never changes configuration automatically. It only writes review
suggestions based on the calibrated output distribution.
"""

from __future__ import annotations

from typing import Any


def suggest_threshold_adjustments(records: list[dict[str, Any]], distribution: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    suggestions: list[dict[str, Any]] = []
    counts = distribution.get("counts", {})
    ratios = distribution.get("ratios", {})
    if ratios.get("NEEDS_REVIEW", 0) > config.get("distribution_warnings", {}).get("needs_review_warning_ratio", 0.70):
        suggestions.append({
            "condition": "NEEDS_REVIEW ratio above warning threshold",
            "suggestion": "Allow single moderate risks to resolve to WATCH when positive evidence is below BUY threshold.",
            "config_area": "decision_rules",
        })
        suggestions.append({
            "condition": "NEEDS_REVIEW ratio above warning threshold",
            "suggestion": "Raise needs_review_uncertainty_score or require at least two moderate risks for NEEDS_REVIEW.",
            "config_area": "thresholds.needs_review_uncertainty_score",
        })
    strong_watch_pool = [record for record in records if record.get("positive_evidence_score", 0) >= 70 and record.get("calibrated_signal") in {"WATCH", "NEEDS_REVIEW"}]
    if counts.get("BUY", 0) == 0 and strong_watch_pool:
        suggestions.append({
            "condition": "No BUY candidates but positive evidence exists",
            "suggestion": "Inspect minimum_buy_data_reliability, minimum_buy_confidence, and moderate-risk BUY blockers.",
            "config_area": "thresholds / decision_rules",
            "affected_count": len(strong_watch_pool),
        })
    if ratios.get("AVOID", 0) > config.get("distribution_warnings", {}).get("avoid_warning_ratio", 0.30):
        suggestions.append({
            "condition": "AVOID ratio elevated",
            "suggestion": "Inspect severe risk mapping for over-classification.",
            "config_area": "risk_severity.severe_flags",
        })
    return {
        "suggestion_count": len(suggestions),
        "suggestions": suggestions,
        "auto_applied": False,
    }

