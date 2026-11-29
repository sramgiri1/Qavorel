"""Valuation reasonableness component for Alpha Score v1."""

from __future__ import annotations

from scoring_types import ComponentScore, ScoreInputBundle, ScoringContext

from components._helpers import add_contribution, component_result, confidence_from_missing, missing_for, signal_value

INPUT_SIGNALS = [
    "price_to_sales_ttm",
    "price_to_free_cash_flow_ttm",
    "earnings_yield_ttm",
    "revenue_growth_adjusted_price_to_sales",
    "enterprise_value_to_sales",
]


def calculate(bundle: ScoreInputBundle, context: ScoringContext) -> ComponentScore:
    missing: list[str] = []
    contributions: list[dict] = []
    score = 0.0

    growth_adjusted_ps = signal_value(bundle, "revenue_growth_adjusted_price_to_sales")
    points = 0.0
    if isinstance(growth_adjusted_ps, float):
        points = 4.0 if growth_adjusted_ps < 0.15 else 3.0 if growth_adjusted_ps <= 0.30 else 2.0 if growth_adjusted_ps <= 0.60 else 1.0 if growth_adjusted_ps <= 1.0 else 0.0
    score += points
    add_contribution(contributions, "revenue_growth_adjusted_price_to_sales", points, 4, "Growth-adjusted P/S threshold contribution.")

    price_to_sales = signal_value(bundle, "price_to_sales_ttm")
    points = 0.0
    if isinstance(price_to_sales, float):
        points = 2.0 if price_to_sales < 5 else 1.0 if price_to_sales <= 10 else 0.0
    score += points
    add_contribution(contributions, "price_to_sales_ttm", points, 2, "Price-to-sales threshold contribution.")

    price_to_fcf = signal_value(bundle, "price_to_free_cash_flow_ttm")
    points = 0.0
    if isinstance(price_to_fcf, float) and price_to_fcf > 0:
        points = 2.0 if price_to_fcf < 30 else 1.0 if price_to_fcf <= 60 else 0.0
    score += points
    add_contribution(contributions, "price_to_free_cash_flow_ttm", points, 2, "Price-to-free-cash-flow threshold contribution.")

    earnings_yield = signal_value(bundle, "earnings_yield_ttm")
    points = 1.0 if isinstance(earnings_yield, float) and earnings_yield > 0 else 0.0
    score += points
    add_contribution(contributions, "earnings_yield_ttm", points, 1, "Positive earnings yield contribution.")

    ev_sales = signal_value(bundle, "enterprise_value_to_sales")
    points = 1.0 if isinstance(ev_sales, float) and ev_sales < 10 else 0.0
    score += points
    add_contribution(contributions, "enterprise_value_to_sales", points, 1, "EV/Sales below configured threshold contribution.")

    for signal_name in INPUT_SIGNALS:
        missing.extend(missing_for(bundle, signal_name))

    explanation = f"Valuation reasonableness component calculated {score:.2f} of 10 points from Phase 4 valuation signals."
    return component_result(
        bundle=bundle,
        context=context,
        component_name="valuation_reasonableness",
        raw_score=score,
        input_signals=INPUT_SIGNALS,
        explanation=explanation,
        missing_inputs=missing,
        confidence=confidence_from_missing(missing),
        contributions=contributions,
    )

