"""Reusable math helpers for AlphaHunter signal calculations."""

from __future__ import annotations

from typing import Any


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def safe_divide(numerator: float | int | None, denominator: float | int | None) -> float | None:
    if not is_number(numerator) or not is_number(denominator) or denominator == 0:
        return None
    return numerator / denominator


def handle_zero_denominator(denominator: float | int | None) -> bool:
    return denominator == 0 or denominator is None


def percent_change(current: float | int | None, prior: float | int | None) -> float | None:
    if not is_number(current) or not is_number(prior) or prior == 0:
        return None
    return (current - prior) / abs(prior)


def basis_point_change(current: float | int | None, prior: float | int | None) -> float | None:
    if not is_number(current) or not is_number(prior):
        return None
    return current - prior


def simple_average(values: list[float | int]) -> float | None:
    valid = [value for value in values if is_number(value)]
    if not valid:
        return None
    return sum(valid) / len(valid)


def simple_moving_average(values: list[float | int], window: int) -> float | None:
    if len(values) < window:
        return None
    return simple_average(values[-window:])


def trailing_sum(values: list[float | int], window: int) -> float | None:
    valid = [value for value in values if is_number(value)]
    if len(valid) < window:
        return None
    return sum(valid[-window:])


def linear_slope(values: list[float | int]) -> float | None:
    valid = [float(value) for value in values if is_number(value)]
    n = len(valid)
    if n < 2:
        return None
    x_values = list(range(n))
    x_mean = sum(x_values) / n
    y_mean = sum(valid) / n
    denominator = sum((x - x_mean) ** 2 for x in x_values)
    if denominator == 0:
        return None
    numerator = sum((x - x_mean) * (y - y_mean) for x, y in zip(x_values, valid))
    return numerator / denominator


def latest_record_by_date(records: list[dict[str, Any]], date_field: str = "period_end") -> dict[str, Any] | None:
    if not records:
        return None
    return sorted(records, key=lambda record: record[date_field])[-1]


def same_quarter_prior_year(
    records: list[dict[str, Any]],
    current_record: dict[str, Any],
) -> dict[str, Any] | None:
    fiscal_year = current_record.get("fiscal_year")
    fiscal_quarter = current_record.get("fiscal_quarter")
    for record in records:
        if record.get("fiscal_year") == fiscal_year - 1 and record.get("fiscal_quarter") == fiscal_quarter:
            return record
    return None


def previous_quarter(
    records: list[dict[str, Any]],
    current_record: dict[str, Any],
) -> dict[str, Any] | None:
    year = current_record.get("fiscal_year")
    quarter = current_record.get("fiscal_quarter")
    previous_year = year if quarter > 1 else year - 1
    previous_q = quarter - 1 if quarter > 1 else 4
    for record in records:
        if record.get("fiscal_year") == previous_year and record.get("fiscal_quarter") == previous_q:
            return record
    return None


def trailing_twelve_months(
    records: list[dict[str, Any]],
    field: str,
) -> float | None:
    ordered = sorted(records, key=lambda record: record["period_end"])
    if len(ordered) < 4:
        return None
    values = [metric_value(record, field) for record in ordered[-4:]]
    if any(value is None for value in values):
        return None
    return sum(values)


def normalize_percentage(value: float | int | None) -> float | None:
    if not is_number(value):
        return None
    return value * 100


def metric_value(record: dict[str, Any] | None, field: str) -> float | None:
    if record is None:
        return None
    value = record.get(field)
    if isinstance(value, dict):
        raw = value.get("normalized_value", value.get("reported_value"))
    else:
        raw = value
    return float(raw) if is_number(raw) else None


def price_value(record: dict[str, Any]) -> float | None:
    adjusted = metric_value(record, "adjusted_close")
    if adjusted is not None:
        return adjusted
    return metric_value(record, "close")
