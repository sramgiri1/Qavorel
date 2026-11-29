"""Shared helpers for score component calculators."""

from __future__ import annotations

from typing import Any

from scoring_math import is_signal_valid, safe_get_signal_value
from scoring_types import ComponentScore, ScoreInputBundle, ScoringContext, build_data_quality


def signal(bundle: ScoreInputBundle, name: str) -> dict[str, Any] | None:
    return bundle.signals_by_name.get(name)


def signal_value(bundle: ScoreInputBundle, name: str) -> float | bool | None:
    return safe_get_signal_value(signal(bundle, name))


def missing_for(bundle: ScoreInputBundle, name: str) -> list[str]:
    item = signal(bundle, name)
    if item is None:
        return [name]
    if item.get("error_state", {}).get("has_error"):
        return item.get("data_quality", {}).get("missing_fields", [name])
    return []


def used_signal_ids(bundle: ScoreInputBundle, names: list[str]) -> list[str]:
    ids = []
    for name in names:
        item = signal(bundle, name)
        if item is not None:
            ids.append(item["id"])
    return ids


def component_quality(
    context: ScoringContext,
    *,
    missing_inputs: list[str],
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    status = "valid" if not missing_inputs else "partial"
    completeness = max(0.0, 1.0 - 0.08 * len(set(missing_inputs)))
    return build_data_quality(
        generated_at=context.generated_at,
        quality_status=status,
        completeness_score=completeness,
        freshness_score=1.0,
        consistency_score=1.0,
        warnings=warnings or [],
        missing_fields=sorted(set(missing_inputs)),
    )


def component_result(
    *,
    bundle: ScoreInputBundle,
    context: ScoringContext,
    component_name: str,
    raw_score: float,
    input_signals: list[str],
    explanation: str,
    missing_inputs: list[str],
    confidence: float,
    warnings: list[str] | None = None,
    contributions: list[dict[str, Any]] | None = None,
) -> ComponentScore:
    definition = context.component_definitions[component_name]
    return ComponentScore(
        component_name=component_name,
        raw_score=max(0.0, min(float(definition.max_score), float(raw_score))) if definition.max_score > 0 else float(raw_score),
        max_score=float(definition.max_score),
        normalized_score=None if definition.max_score == 0 else raw_score / definition.max_score,
        input_signals=input_signals,
        formula=definition.scoring_formula,
        explanation=explanation,
        missing_inputs=sorted(set(missing_inputs)),
        confidence=confidence,
        data_quality=component_quality(context, missing_inputs=missing_inputs, warnings=warnings),
        warnings=warnings or [],
        contributions=contributions or [],
    )


def confidence_from_missing(missing_inputs: list[str], critical_missing: int = 0) -> float:
    confidence = 1.0 - critical_missing * 0.1 - max(0, len(set(missing_inputs)) - critical_missing) * 0.03
    return max(0.0, min(1.0, confidence))


def add_contribution(contributions: list[dict[str, Any]], signal_name: str, points: float, max_points: float, reason: str) -> None:
    contributions.append(
        {
            "signal_name": signal_name,
            "points": points,
            "max_points": max_points,
            "reason": reason,
        }
    )

