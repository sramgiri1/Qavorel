"""Technical momentum component for Alpha Score v1."""

from __future__ import annotations

from scoring_types import ComponentScore, ScoreInputBundle, ScoringContext

from components._helpers import add_contribution, component_result, confidence_from_missing, missing_for, signal_value

INPUT_SIGNALS = [
    "price_above_50dma",
    "price_above_200dma",
    "distance_from_52_week_high",
    "percent_return_1m",
    "percent_return_3m",
    "percent_return_6m",
    "percent_return_12m",
]


def calculate(bundle: ScoreInputBundle, context: ScoringContext) -> ComponentScore:
    missing: list[str] = []
    contributions: list[dict] = []
    score = 0.0

    above_50 = signal_value(bundle, "price_above_50dma")
    points = 3.0 if above_50 is True else 0.0
    score += points
    add_contribution(contributions, "price_above_50dma", points, 3, "Price above 50DMA boolean contribution.")

    above_200 = signal_value(bundle, "price_above_200dma")
    points = 3.0 if above_200 is True else 0.0
    score += points
    add_contribution(contributions, "price_above_200dma", points, 3, "Price above 200DMA boolean contribution.")

    distance = signal_value(bundle, "distance_from_52_week_high")
    if isinstance(distance, float):
        points = 3.0 if distance >= -0.05 else 2.0 if distance >= -0.10 else 1.0 if distance >= -0.20 else 0.0
    else:
        points = 0.0
    score += points
    add_contribution(contributions, "distance_from_52_week_high", points, 3, "Distance from 52-week high threshold contribution.")

    one_month = signal_value(bundle, "percent_return_1m")
    points = 1.0 if isinstance(one_month, float) and one_month > 0 else 0.0
    score += points
    add_contribution(contributions, "percent_return_1m", points, 1, "Positive one-month return contribution.")

    three_month = signal_value(bundle, "percent_return_3m")
    points = 0.0 if not isinstance(three_month, float) or three_month < 0 else 1.0 if three_month <= 0.10 else 2.0
    score += points
    add_contribution(contributions, "percent_return_3m", points, 2, "Three-month return threshold contribution.")

    six_month = signal_value(bundle, "percent_return_6m")
    points = 0.0 if not isinstance(six_month, float) or six_month < 0 else 1.0 if six_month <= 0.20 else 2.0
    score += points
    add_contribution(contributions, "percent_return_6m", points, 2, "Six-month return threshold contribution.")

    twelve_month = signal_value(bundle, "percent_return_12m")
    points = 1.0 if isinstance(twelve_month, float) and twelve_month > 0 else 0.0
    score += points
    add_contribution(contributions, "percent_return_12m", points, 1, "Positive twelve-month return contribution.")

    for signal_name in INPUT_SIGNALS:
        missing.extend(missing_for(bundle, signal_name))

    explanation = f"Technical momentum component calculated {score:.2f} of 15 points from Phase 4 technical signals."
    return component_result(
        bundle=bundle,
        context=context,
        component_name="technical_momentum",
        raw_score=score,
        input_signals=INPUT_SIGNALS,
        explanation=explanation,
        missing_inputs=missing,
        confidence=confidence_from_missing(missing),
        contributions=contributions,
    )

