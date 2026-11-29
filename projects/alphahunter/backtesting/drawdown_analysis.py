"""Drawdown analysis helpers."""

from __future__ import annotations

from datetime import datetime
from typing import Any


def drawdown_series(equity_curve: list[dict[str, Any]]) -> list[dict[str, Any]]:
    peak = None
    series = []
    for point in equity_curve:
        value = point["value"]
        peak = value if peak is None else max(peak, value)
        drawdown = value / peak - 1 if peak else 0.0
        series.append({"date": point["date"], "value": value, "drawdown": drawdown})
    return series


def max_drawdown(equity_curve: list[dict[str, Any]]) -> float:
    series = drawdown_series(equity_curve)
    return min((point["drawdown"] for point in series), default=0.0)


def drawdown_start_date(equity_curve: list[dict[str, Any]]) -> str | None:
    peak_value = None
    peak_date = None
    worst = 0.0
    start = None
    for point in equity_curve:
        if peak_value is None or point["value"] > peak_value:
            peak_value = point["value"]
            peak_date = point["date"]
        drawdown = point["value"] / peak_value - 1 if peak_value else 0
        if drawdown < worst:
            worst = drawdown
            start = peak_date
    return start


def drawdown_trough_date(equity_curve: list[dict[str, Any]]) -> str | None:
    series = drawdown_series(equity_curve)
    if not series:
        return None
    return min(series, key=lambda point: point["drawdown"])["date"]


def drawdown_recovery_date(equity_curve: list[dict[str, Any]]) -> str | None:
    start = drawdown_start_date(equity_curve)
    trough = drawdown_trough_date(equity_curve)
    if not start or not trough:
        return None
    peak = next((point["value"] for point in equity_curve if point["date"] == start), None)
    for point in equity_curve:
        if point["date"] > trough and peak is not None and point["value"] >= peak:
            return point["date"]
    return None


def longest_drawdown_duration(equity_curve: list[dict[str, Any]]) -> int:
    current = 0
    longest = 0
    for point in drawdown_series(equity_curve):
        if point["drawdown"] < 0:
            current += 1
            longest = max(longest, current)
        else:
            current = 0
    return longest


def top_n_drawdowns(equity_curve: list[dict[str, Any]], n: int = 3) -> list[dict[str, Any]]:
    series = sorted(drawdown_series(equity_curve), key=lambda point: point["drawdown"])
    return series[:n]
