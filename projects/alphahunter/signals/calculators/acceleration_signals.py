"""Acceleration signal calculators."""

from __future__ import annotations

from typing import Any, Callable

from signal_math import linear_slope, percent_change, safe_divide, same_quarter_prior_year
from signal_types import SignalCalculationContext, SignalInputBundle, SignalResult

from calculators._helpers import (
    error_signal,
    metric,
    ordered_quarters,
    period_from_record,
    record_currency,
    source_field_for,
    success_signal,
)


def _yoy_series(
    bundle: SignalInputBundle,
    field: str,
    *,
    minimum: int = 3,
) -> tuple[list[dict[str, Any]], list[float]]:
    rows: list[tuple[dict[str, Any], dict[str, Any], float]] = []
    for current in ordered_quarters(bundle):
        prior = same_quarter_prior_year(bundle.quarterly_fundamentals, current)
        if prior is None or record_currency(current) != record_currency(prior):
            continue
        value = percent_change(metric(current, field), metric(prior, field))
        if value is not None:
            rows.append((current, prior, value))
    selected = rows[-minimum:]
    records: list[dict[str, Any]] = []
    values: list[float] = []
    for current, prior, value in selected:
        records.extend([current, prior])
        values.append(value)
    return records, values


def _trend_direction(values: list[float]) -> str:
    if len(values) < 3:
        return "insufficient_data"
    change = values[-1] - values[0]
    if abs(change) < 1e-9:
        return "flat"
    return "accelerating" if change > 0 else "decelerating"


def _growth_acceleration(
    bundle: SignalInputBundle,
    context: SignalCalculationContext,
    *,
    signal_name: str,
    field: str,
) -> SignalResult:
    records, values = _yoy_series(bundle, field)
    if len(values) < 3:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=[f"three_quarters_of_{field}_yoy_growth"],
            message=f"At least three quarters with same-quarter prior-year {field} are required.",
        )
    value = values[-1] - values[0]
    latest = records[-2]
    period_start, period_end = period_from_record(latest, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name=signal_name,
        value=value,
        source_records=records,
        entity_type="quarterly_fundamentals",
        source_field=source_field_for([field]),
        period_start=period_start,
        period_end=period_end,
        notes=[
            f"quarterly_yoy_growth_values={values}",
            f"trend_direction={_trend_direction(values)}",
        ],
    )


def revenue_growth_acceleration_3q(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _growth_acceleration(bundle, context, signal_name="revenue_growth_acceleration_3q", field="revenue")


def revenue_growth_acceleration_consistency(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    records, values = _yoy_series(bundle, "revenue")
    if len(values) < 3:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="revenue_growth_acceleration_consistency",
            missing_inputs=["three_quarters_of_revenue_yoy_growth"],
            message="At least three quarters of YoY revenue growth are required.",
        )
    value = all(values[index] > values[index - 1] for index in range(1, len(values)))
    latest = records[-2]
    period_start, period_end = period_from_record(latest, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name="revenue_growth_acceleration_consistency",
        value=value,
        source_records=records,
        entity_type="quarterly_fundamentals",
        source_field="revenue",
        period_start=period_start,
        period_end=period_end,
        notes=[
            f"quarterly_yoy_growth_values={values}",
            f"trend_direction={_trend_direction(values)}",
        ],
    )


def eps_growth_acceleration_3q(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _growth_acceleration(bundle, context, signal_name="eps_growth_acceleration_3q", field="eps_diluted")


def _margin_value(record: dict[str, Any], field: str) -> float | None:
    if field == "free_cash_flow_margin":
        return safe_divide(metric(record, "free_cash_flow"), metric(record, "revenue"))
    return metric(record, field)


def _margin_acceleration(
    bundle: SignalInputBundle,
    context: SignalCalculationContext,
    *,
    signal_name: str,
    field: str,
) -> SignalResult:
    quarters = ordered_quarters(bundle)
    if len(quarters) < 3:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=["three_quarters_of_fundamentals"],
            message="At least three quarterly fundamentals records are required.",
        )
    earliest = quarters[-3]
    latest = quarters[-1]
    latest_value = _margin_value(latest, field)
    earliest_value = _margin_value(earliest, field)
    if latest_value is None or earliest_value is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=[field],
            message=f"Cannot calculate {field} acceleration because required inputs are missing.",
            period_record=latest,
        )
    period_start, period_end = period_from_record(latest, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name=signal_name,
        value=latest_value - earliest_value,
        source_records=[earliest, latest],
        entity_type="quarterly_fundamentals",
        source_field=field,
        period_start=period_start,
        period_end=period_end,
        notes=[f"earliest_margin={earliest_value}", f"latest_margin={latest_value}"],
    )


def gross_margin_acceleration_3q(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _margin_acceleration(bundle, context, signal_name="gross_margin_acceleration_3q", field="gross_margin")


def operating_margin_acceleration_3q(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _margin_acceleration(bundle, context, signal_name="operating_margin_acceleration_3q", field="operating_margin")


def free_cash_flow_margin_acceleration_3q(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _margin_acceleration(bundle, context, signal_name="free_cash_flow_margin_acceleration_3q", field="free_cash_flow_margin")


def revenue_growth_trend_slope(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    records, values = _yoy_series(bundle, "revenue", minimum=10)
    if len(values) < 3:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="revenue_growth_trend_slope",
            missing_inputs=["three_quarters_of_revenue_yoy_growth"],
            message="At least three quarters of YoY revenue growth are required for slope.",
        )
    value = linear_slope(values)
    if value is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="revenue_growth_trend_slope",
            missing_inputs=["valid_yoy_growth_values"],
            message="Revenue growth trend slope could not be calculated.",
        )
    latest = records[-2]
    period_start, period_end = period_from_record(latest, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name="revenue_growth_trend_slope",
        value=value,
        source_records=records,
        entity_type="quarterly_fundamentals",
        source_field="revenue",
        period_start=period_start,
        period_end=period_end,
        notes=[f"quarterly_yoy_growth_values={values}"],
    )


CALCULATORS: dict[str, Callable[[SignalInputBundle, SignalCalculationContext], SignalResult]] = {
    "revenue_growth_acceleration_3q": revenue_growth_acceleration_3q,
    "revenue_growth_acceleration_consistency": revenue_growth_acceleration_consistency,
    "eps_growth_acceleration_3q": eps_growth_acceleration_3q,
    "gross_margin_acceleration_3q": gross_margin_acceleration_3q,
    "operating_margin_acceleration_3q": operating_margin_acceleration_3q,
    "free_cash_flow_margin_acceleration_3q": free_cash_flow_margin_acceleration_3q,
    "revenue_growth_trend_slope": revenue_growth_trend_slope,
}


def calculate_all(bundle: SignalInputBundle, context: SignalCalculationContext) -> list[SignalResult]:
    return [calculator(bundle, context) for calculator in CALCULATORS.values()]

