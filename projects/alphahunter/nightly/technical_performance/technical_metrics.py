"""Metric helpers for technical performance cohorts."""

from __future__ import annotations

from statistics import median
from typing import Any

from .technical_performance_types import TechnicalCohortResult


def calculate_cohort_metrics(
    cohort_name: str,
    cohort_type: str,
    window_name: str,
    windows: list[dict[str, Any]],
    *,
    minimum_completed: int = 5,
) -> dict[str, Any]:
    completed = [row for row in windows if row.get("status") == "completed" and _number(row.get("forward_return")) is not None]
    pending = [row for row in windows if row.get("status") == "pending"]
    unavailable = [row for row in windows if row.get("status") == "unavailable"]
    returns = [_number(row.get("forward_return")) for row in completed]
    returns = [value for value in returns if value is not None]
    gains = [_number(row.get("max_gain")) for row in completed if _number(row.get("max_gain")) is not None]
    drawdowns = [_number(row.get("max_drawdown")) for row in completed if _number(row.get("max_drawdown")) is not None]
    best = max(completed, key=lambda row: _number(row.get("forward_return")) or -999, default={})
    worst = min(completed, key=lambda row: _number(row.get("forward_return")) or 999, default={})
    limited = len(completed) < minimum_completed
    notes = ["sample too small"] if limited else []
    result = TechnicalCohortResult(
        cohort_name=cohort_name,
        cohort_type=cohort_type,
        window_name=window_name,
        completed_count=len(completed),
        pending_count=len(pending),
        unavailable_count=len(unavailable),
        average_return=round(sum(returns) / len(returns), 6) if returns else None,
        median_return=round(median(returns), 6) if returns else None,
        hit_rate=round(sum(1 for value in returns if value > 0) / len(returns), 6) if returns else None,
        average_max_gain=round(sum(gains) / len(gains), 6) if gains else None,
        average_max_drawdown=round(sum(drawdowns) / len(drawdowns), 6) if drawdowns else None,
        best_ticker=best.get("ticker"),
        worst_ticker=worst.get("ticker"),
        limited_sample_warning=limited,
        notes=notes,
    )
    return result.to_dict()


def _number(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
