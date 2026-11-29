"""Profitability component for Alpha Score v1."""

from __future__ import annotations

from scoring_types import ComponentScore, ScoreInputBundle, ScoringContext

from components._helpers import add_contribution, component_result, confidence_from_missing, missing_for, signal_value

INPUT_SIGNALS = [
    "gross_margin",
    "operating_margin",
    "net_margin",
    "free_cash_flow_margin",
    "operating_cash_flow_margin",
    "return_on_equity",
]


def calculate(bundle: ScoreInputBundle, context: ScoringContext) -> ComponentScore:
    missing: list[str] = []
    warnings: list[str] = []
    contributions: list[dict] = []
    score = 0.0

    gross = signal_value(bundle, "gross_margin")
    points = 0.0 if not isinstance(gross, float) or gross < 0.20 else 1.0 if gross <= 0.40 else 2.0
    score += points
    add_contribution(contributions, "gross_margin", points, 2, "Gross margin threshold contribution.")

    operating = signal_value(bundle, "operating_margin")
    points = 0.0 if not isinstance(operating, float) or operating < 0 else 1.0 if operating <= 0.10 else 2.0
    score += points
    add_contribution(contributions, "operating_margin", points, 2, "Operating margin threshold contribution.")

    net = signal_value(bundle, "net_margin")
    points = 1.0 if isinstance(net, float) and net > 0 else 0.0
    score += points
    add_contribution(contributions, "net_margin", points, 1, "Positive net margin contribution.")

    fcf = signal_value(bundle, "free_cash_flow_margin")
    points = 0.0 if not isinstance(fcf, float) or fcf < 0 else 1.0 if fcf <= 0.10 else 2.0
    score += points
    add_contribution(contributions, "free_cash_flow_margin", points, 2, "Free cash flow margin threshold contribution.")

    ocf = signal_value(bundle, "operating_cash_flow_margin")
    points = 1.0 if isinstance(ocf, float) and ocf > 0 else 0.0
    score += points
    add_contribution(contributions, "operating_cash_flow_margin", points, 1, "Positive operating cash flow margin contribution.")

    roe = signal_value(bundle, "return_on_equity")
    points = 0.0 if not isinstance(roe, float) or roe <= 0 else 1.0 if roe <= 0.15 else 2.0
    if isinstance(roe, float) and roe < 0:
        warnings.append("Return on equity is negative; component kept formula-based score at zero for ROE.")
    score += points
    add_contribution(contributions, "return_on_equity", points, 2, "Return on equity threshold contribution.")

    for signal_name in INPUT_SIGNALS:
        missing.extend(missing_for(bundle, signal_name))

    explanation = f"Profitability component calculated {score:.2f} of 10 points from Phase 4 quality signals."
    return component_result(
        bundle=bundle,
        context=context,
        component_name="profitability",
        raw_score=score,
        input_signals=INPUT_SIGNALS,
        explanation=explanation,
        missing_inputs=missing,
        confidence=confidence_from_missing(missing),
        warnings=warnings,
        contributions=contributions,
    )

