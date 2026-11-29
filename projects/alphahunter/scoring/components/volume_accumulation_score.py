"""Volume behavior component for Alpha Score v1."""

from __future__ import annotations

from scoring_types import ComponentScore, ScoreInputBundle, ScoringContext

from components._helpers import add_contribution, component_result, confidence_from_missing, missing_for, signal_value

INPUT_SIGNALS = [
    "relative_volume_30d",
    "relative_volume_90d",
    "dollar_volume_change_30d_vs_90d",
    "volume_trend_slope_30d",
    "average_dollar_volume_30d",
]


def calculate(bundle: ScoreInputBundle, context: ScoringContext) -> ComponentScore:
    missing: list[str] = []
    contributions: list[dict] = []
    score = 0.0

    rv30 = signal_value(bundle, "relative_volume_30d")
    points = 0.0
    if isinstance(rv30, float):
        points = 0.0 if rv30 < 1.0 else 1.0 if rv30 <= 1.5 else 2.0 if rv30 <= 2.0 else 3.0 if rv30 <= 3.0 else 4.0
    score += points
    add_contribution(contributions, "relative_volume_30d", points, 4, "Relative volume 30D threshold contribution.")

    rv90 = signal_value(bundle, "relative_volume_90d")
    points = 0.0
    if isinstance(rv90, float):
        points = 0.0 if rv90 < 1.0 else 1.0 if rv90 <= 2.0 else 2.0
    score += points
    add_contribution(contributions, "relative_volume_90d", points, 2, "Relative volume 90D threshold contribution.")

    dollar_change = signal_value(bundle, "dollar_volume_change_30d_vs_90d")
    points = 0.0 if not isinstance(dollar_change, float) or dollar_change < 0 else 1.0 if dollar_change <= 0.25 else 2.0
    score += points
    add_contribution(contributions, "dollar_volume_change_30d_vs_90d", points, 2, "Dollar-volume change threshold contribution.")

    slope = signal_value(bundle, "volume_trend_slope_30d")
    points = 1.0 if isinstance(slope, float) and slope > 0 else 0.0
    score += points
    add_contribution(contributions, "volume_trend_slope_30d", points, 1, "Positive volume trend slope contribution.")

    avg_dollar_volume = signal_value(bundle, "average_dollar_volume_30d")
    minimum = context.scoring_config.get("universe_minimums", {}).get("average_daily_dollar_volume", 5000000)
    points = 1.0 if isinstance(avg_dollar_volume, float) and avg_dollar_volume >= minimum else 0.0
    score += points
    add_contribution(contributions, "average_dollar_volume_30d", points, 1, "Average dollar volume above universe minimum contribution.")

    for signal_name in INPUT_SIGNALS:
        missing.extend(missing_for(bundle, signal_name))

    explanation = f"Volume behavior component calculated {score:.2f} of 10 points from Phase 4 volume signals."
    return component_result(
        bundle=bundle,
        context=context,
        component_name="volume_accumulation",
        raw_score=score,
        input_signals=INPUT_SIGNALS,
        explanation=explanation,
        missing_inputs=missing,
        confidence=confidence_from_missing(missing),
        contributions=contributions,
    )

