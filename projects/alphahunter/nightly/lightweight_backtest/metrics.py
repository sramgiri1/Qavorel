"""Metric calculations for lightweight backtest strategy results."""

from __future__ import annotations

from collections import Counter
from statistics import median
from typing import Any

from .backtest_types import WindowResult


def summarize_window(window_name: str, trading_days: int, returns: list[dict[str, Any]], selections: list[dict[str, Any]], minimum_completed: int = 10) -> dict[str, Any]:
    completed = [item for item in returns if item.get("window_name") == window_name and item.get("status") == "complete" and isinstance(item.get("forward_return"), (int, float))]
    pending = [item for item in returns if item.get("window_name") == window_name and item.get("status") == "pending"]
    values = [float(item["forward_return"]) for item in completed]
    excess_values = [float(item["excess_return"]) for item in completed if isinstance(item.get("excess_return"), (int, float))]
    benchmark_values = [float(item["benchmark_return"]) for item in completed if isinstance(item.get("benchmark_return"), (int, float))]
    drawdowns = [_number((item.get("candidate") or {}).get("outcome_context", {}).get("max_drawdown_since_selection")) for item in selections]
    drawdown_values = [value for value in drawdowns if value is not None]
    return WindowResult(
        window_name=window_name,
        trading_days=int(trading_days),
        completed_candidate_count=len(completed),
        pending_candidate_count=len(pending),
        average_return=_avg(values),
        median_return=median(values) if values else None,
        hit_rate=_hit_rate(values, 0.0),
        average_excess_return=_avg(excess_values),
        median_excess_return=median(excess_values) if excess_values else None,
        benchmark_average_return=_avg(benchmark_values),
        best_candidate=_best(completed),
        worst_candidate=_worst(completed),
        average_max_drawdown=_avg(drawdown_values),
        sample_size_warning="low_sample_size" if len(completed) < minimum_completed else None,
    ).to_dict()


def risk_flag_summary(selections: list[dict[str, Any]]) -> dict[str, int]:
    counter: Counter[str] = Counter()
    for selection in selections:
        candidate = selection.get("candidate") or selection
        for flag in candidate.get("risk_flags", []):
            counter[str(flag)] += 1
    return dict(counter)


def sector_summary(selections: list[dict[str, Any]]) -> dict[str, int]:
    counter: Counter[str] = Counter()
    for selection in selections:
        candidate = selection.get("candidate") or selection
        counter[str(candidate.get("sector") or "unknown")] += 1
    return dict(counter)


def average_score(selections: list[dict[str, Any]]) -> float | None:
    return _avg([_number((selection.get("candidate") or selection).get("brain_v2_score")) for selection in selections if _number((selection.get("candidate") or selection).get("brain_v2_score")) is not None])


def average_confidence(selections: list[dict[str, Any]]) -> float | None:
    return _avg([_number((selection.get("candidate") or selection).get("confidence")) for selection in selections if _number((selection.get("candidate") or selection).get("confidence")) is not None])


def _avg(values: list[float | None]) -> float | None:
    clean = [float(value) for value in values if isinstance(value, (int, float))]
    return sum(clean) / len(clean) if clean else None


def _hit_rate(values: list[float], threshold: float) -> float | None:
    return sum(1 for value in values if value > threshold) / len(values) if values else None


def _best(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not rows:
        return None
    item = max(rows, key=lambda row: row.get("forward_return", -999))
    return {"ticker": item.get("ticker"), "return": item.get("forward_return")}


def _worst(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not rows:
        return None
    item = min(rows, key=lambda row: row.get("forward_return", 999))
    return {"ticker": item.get("ticker"), "return": item.get("forward_return")}


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None
