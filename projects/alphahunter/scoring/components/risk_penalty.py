"""Risk penalty component for Alpha Score v1."""

from __future__ import annotations

from scoring_math import clamp
from scoring_types import ComponentScore, ScoreInputBundle, ScoringContext

from components._helpers import component_result, confidence_from_missing, missing_for, signal_value

INPUT_SIGNALS = [
    "negative_revenue_growth_flag",
    "negative_free_cash_flow_flag",
    "negative_fcf_margin_flag",
    "high_debt_to_equity_flag",
    "declining_gross_margin_yoy_flag",
    "declining_operating_margin_yoy_flag",
    "share_dilution_flag",
    "insufficient_price_history_flag",
    "missing_fundamentals_flag",
    "stale_data_flag",
    "debt_to_equity",
    "cash_to_debt",
]

PENALTIES = {
    "negative_revenue_growth_flag": -5,
    "negative_free_cash_flow_flag": -3,
    "negative_fcf_margin_flag": -3,
    "high_debt_to_equity_flag": -4,
    "declining_gross_margin_yoy_flag": -2,
    "declining_operating_margin_yoy_flag": -2,
    "share_dilution_flag": -3,
    "insufficient_price_history_flag": -3,
    "missing_fundamentals_flag": -5,
    "stale_data_flag": -3,
}


def calculate(bundle: ScoreInputBundle, context: ScoringContext) -> ComponentScore:
    missing: list[str] = []
    contributions: list[dict] = []
    penalty = 0.0
    for signal_name, penalty_points in PENALTIES.items():
        value = signal_value(bundle, signal_name)
        applied = float(penalty_points) if value is True else 0.0
        penalty += applied
        contributions.append(
            {
                "signal_name": signal_name,
                "points": applied,
                "max_points": 0,
                "reason": f"Penalty applied because {signal_name} was true." if applied else f"No penalty because {signal_name} was not true.",
            }
        )
        missing.extend(missing_for(bundle, signal_name))

    for signal_name in ["debt_to_equity", "cash_to_debt"]:
        missing.extend(missing_for(bundle, signal_name))

    minimum = context.scoring_config["risk_penalty"]["min"]
    maximum = context.scoring_config["risk_penalty"]["max"]
    clamped = clamp(penalty, minimum, maximum)
    explanation = f"Risk penalty calculated {clamped:.2f} points from Phase 4 risk flags."
    critical_missing = 1 if missing_for(bundle, "missing_fundamentals_flag") else 0
    return component_result(
        bundle=bundle,
        context=context,
        component_name="risk_penalty",
        raw_score=clamped,
        input_signals=INPUT_SIGNALS,
        explanation=explanation,
        missing_inputs=missing,
        confidence=confidence_from_missing(missing, critical_missing),
        contributions=contributions,
    )

