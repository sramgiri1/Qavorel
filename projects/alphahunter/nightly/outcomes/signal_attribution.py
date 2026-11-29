"""Simple descriptive outcome grouping by scanner attributes."""

from __future__ import annotations

from statistics import median
from typing import Any, Callable


def build_signal_attribution(outcome_records: list[dict[str, Any]], winner_threshold: float = 0.0) -> dict[str, Any]:
    groups = []
    groupers: list[tuple[str, Callable[[dict[str, Any], dict[str, Any]], str]]] = [
        ("brain_v2_score_bucket", lambda selection, outcome: _score_bucket(selection.get("brain_v2_score"))),
        ("confidence_bucket", lambda selection, outcome: _confidence_bucket(selection.get("confidence"))),
        ("quality_status", lambda selection, outcome: selection.get("quality_status") or "unknown"),
        ("sector", lambda selection, outcome: selection.get("sector") or "unknown"),
        ("tailwind_category", lambda selection, outcome: selection.get("tailwind_category") or "none_or_unknown"),
        ("provider_quality_band", lambda selection, outcome: selection.get("provider_quality_band") or "unknown"),
        ("top25_status", lambda selection, outcome: "stayed_top_25" if outcome.get("stayed_in_top_25") else "dropped_top_25"),
    ]
    for group_name, grouper in groupers:
        buckets: dict[str, list[dict[str, Any]]] = {}
        for record in outcome_records:
            selection = record.get("selection") or {}
            outcome = record.get("outcome") or {}
            buckets.setdefault(grouper(selection, outcome), []).append(outcome)
        for bucket, outcomes in sorted(buckets.items()):
            groups.append(_summarize(group_name, bucket, outcomes, winner_threshold))
    return {"group_name": "signal_attribution", "groups": groups}


def _summarize(group_name: str, bucket: str, outcomes: list[dict[str, Any]], winner_threshold: float) -> dict[str, Any]:
    returns = [float(item["current_return"]) for item in outcomes if isinstance(item.get("current_return"), (int, float))]
    drawdowns = [float(item["max_drawdown_since_selection"]) for item in outcomes if isinstance(item.get("max_drawdown_since_selection"), (int, float))]
    gains = [float(item["max_gain_since_selection"]) for item in outcomes if isinstance(item.get("max_gain_since_selection"), (int, float))]
    return {
        "group_name": group_name,
        "bucket": bucket,
        "count": len(outcomes),
        "average_current_return": _avg(returns),
        "median_current_return": median(returns) if returns else None,
        "hit_rate": sum(1 for value in returns if value > winner_threshold) / len(returns) if returns else None,
        "average_max_drawdown": _avg(drawdowns),
        "average_max_gain": _avg(gains),
    }


def _score_bucket(score: Any) -> str:
    if not isinstance(score, (int, float)):
        return "unknown"
    if score >= 90:
        return "90-100"
    if score >= 80:
        return "80-90"
    if score >= 70:
        return "70-80"
    if score >= 60:
        return "60-70"
    return "below_60"


def _confidence_bucket(confidence: Any) -> str:
    if not isinstance(confidence, (int, float)):
        return "unknown"
    if confidence >= 0.85:
        return "high"
    if confidence >= 0.65:
        return "medium"
    if confidence >= 0.40:
        return "low"
    return "very_low"


def _avg(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None
