"""Acceleration component for Alpha Score v1."""

from __future__ import annotations

from scoring_types import ComponentScore, ScoreInputBundle, ScoringContext

from components._helpers import add_contribution, component_result, confidence_from_missing, missing_for, signal_value

INPUT_SIGNALS = [
    "revenue_growth_acceleration_3q",
    "revenue_growth_acceleration_consistency",
    "eps_growth_acceleration_3q",
    "gross_margin_acceleration_3q",
    "operating_margin_acceleration_3q",
    "free_cash_flow_margin_acceleration_3q",
    "revenue_growth_trend_slope",
]


def _acceleration_points(value: float | None, *, max_points: float, strong: float = 0.15, modest: float = 0.02) -> float:
    if value is None or value < -0.005:
        return 0.0
    if abs(value) <= 0.005:
        return max_points / 3
    if value < modest:
        return max_points / 3
    if value < strong:
        return max_points * 2 / 3
    return max_points


def _margin_points(value: float | None) -> float:
    if value is None or value < -0.002:
        return 0.0
    if abs(value) <= 0.002:
        return 1.0
    return 2.0


def calculate(bundle: ScoreInputBundle, context: ScoringContext) -> ComponentScore:
    missing: list[str] = []
    contributions: list[dict] = []
    score = 0.0

    revenue_accel = signal_value(bundle, "revenue_growth_acceleration_3q")
    points = _acceleration_points(revenue_accel if isinstance(revenue_accel, float) else None, max_points=6)
    score += points
    add_contribution(contributions, "revenue_growth_acceleration_3q", points, 6, "Revenue growth acceleration threshold contribution.")

    consistency = signal_value(bundle, "revenue_growth_acceleration_consistency")
    points = 4.0 if consistency is True else 0.0
    score += points
    add_contribution(contributions, "revenue_growth_acceleration_consistency", points, 4, "Sequential acceleration consistency contribution.")

    eps_accel = signal_value(bundle, "eps_growth_acceleration_3q")
    points = _acceleration_points(eps_accel if isinstance(eps_accel, float) else None, max_points=3, strong=0.25)
    score += points
    add_contribution(contributions, "eps_growth_acceleration_3q", points, 3, "EPS growth acceleration threshold contribution.")

    for signal_name in [
        "gross_margin_acceleration_3q",
        "operating_margin_acceleration_3q",
        "free_cash_flow_margin_acceleration_3q",
    ]:
        value = signal_value(bundle, signal_name)
        points = _margin_points(value if isinstance(value, float) else None)
        score += points
        add_contribution(contributions, signal_name, points, 2, f"{signal_name} threshold contribution.")

    slope = signal_value(bundle, "revenue_growth_trend_slope")
    points = 1.0 if isinstance(slope, float) and slope > 0 else 0.0
    score += points
    add_contribution(contributions, "revenue_growth_trend_slope", points, 1, "Positive revenue growth trend slope contribution.")

    for signal_name in INPUT_SIGNALS:
        missing.extend(missing_for(bundle, signal_name))

    explanation = f"Acceleration component calculated {score:.2f} of 20 points from Phase 4 acceleration signals."
    return component_result(
        bundle=bundle,
        context=context,
        component_name="acceleration",
        raw_score=score,
        input_signals=INPUT_SIGNALS,
        explanation=explanation,
        missing_inputs=missing,
        confidence=confidence_from_missing(missing),
        contributions=contributions,
    )

