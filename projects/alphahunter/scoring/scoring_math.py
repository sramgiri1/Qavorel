"""Reusable helpers for AlphaHunter scoring."""

from __future__ import annotations

from typing import Any


def clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def linear_scale(value: float | None, low: float, high: float, max_score: float) -> float:
    if value is None:
        return 0.0
    if high == low:
        return max_score if value >= high else 0.0
    return clamp((value - low) / (high - low) * max_score, 0.0, max_score)


def threshold_score(value: float | None, thresholds: list[tuple[float | None, float]]) -> float:
    if value is None:
        return 0.0
    score = 0.0
    for threshold, threshold_points in thresholds:
        if threshold is None or value > threshold:
            score = threshold_points
        elif value >= threshold:
            score = threshold_points
        else:
            break
    return score


def boolean_score(value: Any, true_score: float, false_score: float = 0.0) -> float:
    return true_score if value is True else false_score


def missing_data_penalty(missing_count: int, penalty_per_item: float, cap: float | None = None) -> float:
    penalty = missing_count * penalty_per_item
    return min(penalty, cap) if cap is not None else penalty


def normalize_positive_score(positive_score_raw: float, positive_max_score: float = 95.0) -> float:
    if positive_max_score <= 0:
        return 0.0
    return clamp(positive_score_raw / positive_max_score * 100.0, 0.0, 100.0)


def weighted_sum(values: list[tuple[float, float]]) -> float:
    return sum(value * weight for value, weight in values)


def confidence_band(confidence: float) -> str:
    if confidence >= 0.85:
        return "high"
    if confidence >= 0.65:
        return "medium"
    if confidence >= 0.40:
        return "low"
    return "very_low"


def is_signal_valid(signal: dict[str, Any] | None) -> bool:
    return bool(signal) and not signal.get("error_state", {}).get("has_error")


def safe_get_signal_value(signal: dict[str, Any] | None) -> float | bool | None:
    if not is_signal_valid(signal):
        return None
    value = signal.get("value", {}).get("normalized_value")
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def collect_missing_inputs(signals: list[dict[str, Any]]) -> list[str]:
    missing: list[str] = []
    for signal in signals:
        if signal.get("error_state", {}).get("has_error"):
            missing.extend(signal.get("data_quality", {}).get("missing_fields", []))
    return sorted(set(missing))


def calculate_confidence(
    *,
    total_signals: int,
    valid_signals: int,
    missing_critical_count: int,
    missing_secondary_count: int,
    stale_data_flag: bool,
    structured_error_count: int,
    validation_warning_count: int,
    config: dict[str, Any],
) -> float:
    confidence = 1.0
    min_coverage = config["min_required_signal_coverage"]
    if total_signals > 0:
        coverage = valid_signals / total_signals
        if coverage < min_coverage:
            confidence -= (min_coverage - coverage) / min_coverage
    else:
        confidence -= 1.0

    confidence -= missing_critical_count * config["missing_critical_signal_penalty"]
    confidence -= missing_secondary_count * config.get("missing_secondary_signal_penalty", 0.03)
    if stale_data_flag:
        confidence -= config["stale_data_penalty"]
    confidence -= missing_data_penalty(
        structured_error_count,
        config["structured_error_penalty"],
        config.get("structured_error_penalty_cap", 0.25),
    )
    confidence -= missing_data_penalty(
        validation_warning_count,
        config["validation_warning_penalty"],
        config.get("validation_warning_penalty_cap", 0.15),
    )
    return clamp(confidence, 0.0, 1.0)

