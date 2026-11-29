"""Growth component for Alpha Score v1."""

from __future__ import annotations

from scoring_types import ComponentScore, ScoreInputBundle, ScoringContext

from components._helpers import (
    add_contribution,
    component_result,
    confidence_from_missing,
    missing_for,
    signal_value,
)

INPUT_SIGNALS = [
    "revenue_growth_yoy",
    "revenue_growth_qoq",
    "eps_diluted_growth_yoy",
    "free_cash_flow_growth_yoy",
    "gross_profit_growth_yoy",
    "net_income_growth_yoy",
]


def _score_revenue_yoy(value: float | None) -> float:
    if value is None or value < 0:
        return 0
    if value < 0.10:
        return 2
    if value < 0.25:
        return 4
    if value <= 0.40:
        return 6
    return 8


def _score_revenue_qoq(value: float | None) -> float:
    if value is None or value < 0:
        return 0
    if value < 0.05:
        return 1
    if value <= 0.10:
        return 2
    return 3


def _score_three_point_growth(value: float | None) -> float:
    if value is None or value < 0:
        return 0
    if value < 0.20:
        return 1
    if value <= 0.50:
        return 2
    return 3


def _score_two_point_growth(value: float | None) -> float:
    if value is None or value < 0:
        return 0
    if value <= 0.25:
        return 1
    return 2


def calculate(bundle: ScoreInputBundle, context: ScoringContext) -> ComponentScore:
    missing: list[str] = []
    contributions: list[dict] = []
    score = 0.0

    revenue_yoy = signal_value(bundle, "revenue_growth_yoy")
    score_part = _score_revenue_yoy(revenue_yoy if isinstance(revenue_yoy, float) else None)
    score += score_part
    add_contribution(contributions, "revenue_growth_yoy", score_part, 8, "Revenue growth YoY threshold contribution.")

    revenue_qoq = signal_value(bundle, "revenue_growth_qoq")
    score_part = _score_revenue_qoq(revenue_qoq if isinstance(revenue_qoq, float) else None)
    score += score_part
    add_contribution(contributions, "revenue_growth_qoq", score_part, 3, "Revenue growth QoQ threshold contribution.")

    eps_growth = signal_value(bundle, "eps_diluted_growth_yoy")
    score_part = _score_three_point_growth(eps_growth if isinstance(eps_growth, float) else None)
    score += score_part
    add_contribution(contributions, "eps_diluted_growth_yoy", score_part, 3, "Diluted EPS growth threshold contribution.")

    for signal_name, max_points in [
        ("free_cash_flow_growth_yoy", 2),
        ("gross_profit_growth_yoy", 2),
        ("net_income_growth_yoy", 2),
    ]:
        value = signal_value(bundle, signal_name)
        score_part = _score_two_point_growth(value if isinstance(value, float) else None)
        score += score_part
        add_contribution(contributions, signal_name, score_part, max_points, f"{signal_name} threshold contribution.")

    for signal_name in INPUT_SIGNALS:
        missing.extend(missing_for(bundle, signal_name))

    critical_missing = 1 if missing_for(bundle, "revenue_growth_yoy") else 0
    explanation = f"Growth component calculated {score:.2f} of 20 points from Phase 4 growth signals."
    return component_result(
        bundle=bundle,
        context=context,
        component_name="growth",
        raw_score=score,
        input_signals=INPUT_SIGNALS,
        explanation=explanation,
        missing_inputs=missing,
        confidence=confidence_from_missing(missing, critical_missing),
        contributions=contributions,
    )

