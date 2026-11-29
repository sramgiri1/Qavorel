"""Growth signal calculators."""

from __future__ import annotations

from typing import Callable

from signal_math import percent_change, previous_quarter, same_quarter_prior_year
from signal_types import SignalCalculationContext, SignalInputBundle, SignalResult

from calculators._helpers import (
    error_signal,
    latest_quarter,
    metric,
    period_from_record,
    record_currency,
    source_field_for,
    success_signal,
)


def _period_growth(
    bundle: SignalInputBundle,
    context: SignalCalculationContext,
    *,
    signal_name: str,
    field: str,
    comparison: str,
) -> SignalResult:
    current = latest_quarter(bundle)
    if current is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=["quarterly_fundamentals"],
            message="Quarterly fundamentals are required for growth calculation.",
        )

    prior = same_quarter_prior_year(bundle.quarterly_fundamentals, current) if comparison == "yoy" else previous_quarter(bundle.quarterly_fundamentals, current)
    if prior is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=[f"{comparison}_comparison_{field}"],
            message=f"Comparison period is missing for {field} {comparison} growth.",
            period_record=current,
        )

    if record_currency(current) != record_currency(prior):
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=["matching_currency"],
            message="Current and comparison periods use different currencies.",
            period_record=current,
        )

    current_value = metric(current, field)
    prior_value = metric(prior, field)
    value = percent_change(current_value, prior_value)
    if value is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=[field],
            message=f"Cannot calculate {field} growth because inputs are missing or denominator is zero.",
            period_record=current,
            notes=[f"current_value={current_value}", f"prior_value={prior_value}"],
        )

    notes = [
        f"comparison={comparison}",
        f"current_period={current.get('fiscal_year')}Q{current.get('fiscal_quarter')}",
        f"prior_period={prior.get('fiscal_year')}Q{prior.get('fiscal_quarter')}",
    ]
    if current.get("restated") or prior.get("restated"):
        notes.append("One or more input periods are marked restated.")
    period_start, period_end = period_from_record(current, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name=signal_name,
        value=value,
        source_records=[current, prior],
        entity_type="quarterly_fundamentals",
        source_field=source_field_for([field]),
        period_start=period_start,
        period_end=period_end,
        notes=notes,
    )


def revenue_growth_yoy(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _period_growth(bundle, context, signal_name="revenue_growth_yoy", field="revenue", comparison="yoy")


def revenue_growth_qoq(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _period_growth(bundle, context, signal_name="revenue_growth_qoq", field="revenue", comparison="qoq")


def eps_diluted_growth_yoy(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _period_growth(bundle, context, signal_name="eps_diluted_growth_yoy", field="eps_diluted", comparison="yoy")


def free_cash_flow_growth_yoy(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _period_growth(bundle, context, signal_name="free_cash_flow_growth_yoy", field="free_cash_flow", comparison="yoy")


def operating_cash_flow_growth_yoy(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _period_growth(bundle, context, signal_name="operating_cash_flow_growth_yoy", field="operating_cash_flow", comparison="yoy")


def gross_profit_growth_yoy(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _period_growth(bundle, context, signal_name="gross_profit_growth_yoy", field="gross_profit", comparison="yoy")


def net_income_growth_yoy(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _period_growth(bundle, context, signal_name="net_income_growth_yoy", field="net_income", comparison="yoy")


CALCULATORS: dict[str, Callable[[SignalInputBundle, SignalCalculationContext], SignalResult]] = {
    "revenue_growth_yoy": revenue_growth_yoy,
    "revenue_growth_qoq": revenue_growth_qoq,
    "eps_diluted_growth_yoy": eps_diluted_growth_yoy,
    "free_cash_flow_growth_yoy": free_cash_flow_growth_yoy,
    "operating_cash_flow_growth_yoy": operating_cash_flow_growth_yoy,
    "gross_profit_growth_yoy": gross_profit_growth_yoy,
    "net_income_growth_yoy": net_income_growth_yoy,
}


def calculate_all(bundle: SignalInputBundle, context: SignalCalculationContext) -> list[SignalResult]:
    return [calculator(bundle, context) for calculator in CALCULATORS.values()]

