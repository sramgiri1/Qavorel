"""Formula-based score explanation helpers."""

from __future__ import annotations

from scoring_math import confidence_band
from scoring_types import ComponentScore, ScoreExplanation

DISALLOWED_LANGUAGE = [
    "buy this stock",
    "sell this stock",
    "hold this stock",
    "skyrocket",
    "guaranteed winner",
    "invest now",
    "high-conviction trade",
    "multibagger",
]


def build_score_explanation(
    *,
    ticker: str,
    total_score: float,
    component_scores: list[ComponentScore],
    missing_data_notes: list[str],
    confidence: float,
    positive_score_raw: float,
    positive_score_normalized: float,
    risk_penalty: float,
) -> ScoreExplanation:
    component_summary = [
        {
            "component_name": component.component_name,
            "score": component.raw_score,
            "max_score": component.max_score,
            "explanation": component.explanation,
        }
        for component in component_scores
    ]
    positive_contributors = []
    negative_contributors = []
    risk_penalties = []
    for component in component_scores:
        for contribution in component.contributions:
            text = (
                f"{component.component_name}: {contribution['signal_name']} contributed "
                f"{contribution['points']} of {contribution['max_points']} points."
            )
            if contribution["points"] > 0:
                positive_contributors.append(text)
            elif contribution["points"] < 0:
                negative_contributors.append(text)
                risk_penalties.append(contribution["reason"])
    return ScoreExplanation(
        ticker=ticker,
        total_score=total_score,
        component_summary=component_summary,
        top_positive_contributors=positive_contributors[:5],
        top_negative_contributors=negative_contributors[:5],
        risk_penalties=risk_penalties,
        missing_data_notes=missing_data_notes,
        confidence_explanation=(
            f"Confidence band {confidence_band(confidence)} from numeric confidence "
            f"{confidence:.2f}; positive raw score {positive_score_raw:.2f}, "
            f"normalized positive score {positive_score_normalized:.2f}, risk penalty {risk_penalty:.2f}."
        ),
        reproducibility_notes=[
            "Score uses stored Phase 4 signal records and Phase 3 universe records.",
            "Component formulas and thresholds are stored in component_definitions.json.",
            "Score calculation version is stored on the score record.",
        ],
    )


def contains_disallowed_language(text: str) -> bool:
    lowered = text.lower()
    return any(phrase in lowered for phrase in DISALLOWED_LANGUAGE)

