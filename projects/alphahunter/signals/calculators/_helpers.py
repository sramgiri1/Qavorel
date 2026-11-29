"""Shared helper functions for signal calculators."""

from __future__ import annotations

from typing import Any

from signal_math import metric_value, price_value
from signal_types import (
    SignalCalculationContext,
    SignalInputBundle,
    SignalResult,
    build_error_signal,
    build_signal,
    inputs_from_records,
)


def ordered_quarters(bundle: SignalInputBundle) -> list[dict[str, Any]]:
    return sorted(bundle.quarterly_fundamentals, key=lambda record: record["period_end"])


def ordered_prices(bundle: SignalInputBundle) -> list[dict[str, Any]]:
    return sorted(bundle.daily_prices, key=lambda record: record["date"])


def latest_quarter(bundle: SignalInputBundle) -> dict[str, Any] | None:
    quarters = ordered_quarters(bundle)
    return quarters[-1] if quarters else None


def period_from_record(record: dict[str, Any] | None, context: SignalCalculationContext) -> tuple[str, str]:
    if record is None:
        generated_date = context.generated_at[:10]
        return generated_date, generated_date
    return record.get("period_start", record.get("date")), record.get("period_end", record.get("date"))


def price_period(bundle: SignalInputBundle, context: SignalCalculationContext) -> tuple[str, str]:
    prices = ordered_prices(bundle)
    if not prices:
        generated_date = context.generated_at[:10]
        return generated_date, generated_date
    return prices[0]["date"], prices[-1]["date"]


def definition_fields(context: SignalCalculationContext, signal_name: str) -> dict[str, Any]:
    definition = context.signal_definitions[signal_name]
    return {
        "signal_name": definition.signal_name,
        "category": definition.signal_category,
        "unit": definition.unit,
        "formula": definition.formula,
        "input_fields": definition.required_inputs,
    }


def success_signal(
    *,
    bundle: SignalInputBundle,
    context: SignalCalculationContext,
    signal_name: str,
    value: Any,
    source_records: list[dict[str, Any]],
    entity_type: str,
    source_field: str,
    period_start: str,
    period_end: str,
    notes: list[str] | None = None,
    confidence: float = 0.9,
) -> SignalResult:
    meta = definition_fields(context, signal_name)
    return build_signal(
        bundle=bundle,
        context=context,
        signal_name=signal_name,
        value=value,
        unit=meta["unit"],
        formula=meta["formula"],
        input_fields=meta["input_fields"],
        source_inputs=inputs_from_records(source_records, entity_type, source_field),
        category=meta["category"],
        period_start=period_start,
        period_end=period_end,
        confidence=confidence,
        notes=notes or [],
    )


def error_signal(
    *,
    bundle: SignalInputBundle,
    context: SignalCalculationContext,
    signal_name: str,
    missing_inputs: list[str],
    message: str,
    period_record: dict[str, Any] | None = None,
    notes: list[str] | None = None,
) -> SignalResult:
    meta = definition_fields(context, signal_name)
    period_start, period_end = period_from_record(period_record, context)
    return build_error_signal(
        bundle=bundle,
        context=context,
        signal_name=signal_name,
        category=meta["category"],
        unit=meta["unit"],
        formula=meta["formula"],
        input_fields=meta["input_fields"],
        missing_inputs=missing_inputs,
        message=message,
        period_start=period_start,
        period_end=period_end,
        notes=notes,
    )


def record_currency(record: dict[str, Any] | None) -> str | None:
    return None if record is None else record.get("currency")


def metric(record: dict[str, Any] | None, field: str) -> float | None:
    return metric_value(record, field)


def adjusted_price(record: dict[str, Any]) -> float | None:
    return price_value(record)


def source_field_for(fields: list[str]) -> str:
    return ",".join(fields)

