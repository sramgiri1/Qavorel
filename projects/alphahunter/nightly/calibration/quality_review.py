"""Aggregate quality review for Top 25 diagnostics."""

from __future__ import annotations

from statistics import mean
from typing import Any

from .calibration_types import CandidateDiagnostic


def build_quality_review(diagnostics: list[CandidateDiagnostic]) -> dict[str, Any]:
    statuses = [item.quality_status for item in diagnostics]
    confidence_values = [item.confidence for item in diagnostics if isinstance(item.confidence, (int, float))]
    data_values = [item.data_quality for item in diagnostics if isinstance(item.data_quality, (int, float))]
    review = {
        "total_top_25_count": len(diagnostics),
        "strong_candidate_count": statuses.count("strong_candidate"),
        "reasonable_candidate_count": statuses.count("reasonable_candidate"),
        "needs_review_count": statuses.count("needs_review"),
        "low_quality_data_count": statuses.count("low_quality_data"),
        "high_risk_count": statuses.count("high_risk"),
        "likely_false_positive_count": statuses.count("likely_false_positive"),
        "average_confidence": round(mean(confidence_values), 3) if confidence_values else None,
        "average_data_quality": round(mean(data_values), 3) if data_values else None,
        "missing_fundamentals_count": _count_note(diagnostics, "missing_fundamentals"),
        "low_liquidity_count": _count_note(diagnostics, "average_dollar_volume_below_minimum"),
        "provider_conflict_count": _count_note(diagnostics, "provider_conflict_warning"),
        "far_below_52w_high_count": _count_note(diagnostics, "far_below_52w_high"),
        "extreme_momentum_count": _count_note(diagnostics, "extreme_1m_momentum") + _count_note(diagnostics, "extreme_3m_momentum"),
    }
    review["quality_grade"] = quality_grade(review)
    return review


def quality_grade(review: dict[str, Any]) -> str:
    total = review.get("total_top_25_count", 0)
    false_count = review.get("likely_false_positive_count", 0)
    low_quality = review.get("low_quality_data_count", 0)
    average_confidence = review.get("average_confidence") or 0
    if total and false_count + low_quality > total / 2:
        return "poor"
    if false_count <= 2 and average_confidence >= 0.80 and low_quality <= 2:
        return "excellent"
    if false_count <= 4 and average_confidence >= 0.70:
        return "good"
    if false_count <= 8 and average_confidence >= 0.60:
        return "mixed"
    return "weak"


def _count_note(diagnostics: list[CandidateDiagnostic], note: str) -> int:
    return sum(1 for item in diagnostics if note in item.diagnostic_notes)

