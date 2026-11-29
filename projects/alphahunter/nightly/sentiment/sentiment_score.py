"""Scoring helpers for market and sector sentiment."""

from __future__ import annotations

from typing import Any


def clamp_score(value: float | int | None) -> float:
    if value is None:
        return 0.0
    return round(max(-100.0, min(100.0, float(value))), 2)


def market_label(score: float | None, *, insufficient_data: bool = False) -> str:
    if insufficient_data or score is None:
        return "Unknown"
    if score >= 60:
        return "Strong Risk-On"
    if score >= 25:
        return "Constructive"
    if score >= -24:
        return "Mixed"
    if score >= -59:
        return "Risk-Off"
    return "Severe Risk-Off"


def market_action(label: str) -> str:
    return {
        "Strong Risk-On": "allow",
        "Constructive": "allow",
        "Mixed": "allow_with_warning",
        "Risk-Off": "penalize",
        "Severe Risk-Off": "block_new_long_entries",
        "Unknown": "allow_with_warning",
    }.get(label, "allow_with_warning")


def sector_label(score: float | None, *, insufficient_data: bool = False) -> str:
    if insufficient_data or score is None:
        return "Unknown"
    if score >= 60:
        return "Sector Leadership"
    if score >= 25:
        return "Sector Supportive"
    if score >= -24:
        return "Sector Neutral"
    if score >= -59:
        return "Sector Headwind"
    return "Sector Severe Headwind"


def sector_action(label: str) -> str:
    return {
        "Sector Leadership": "boost",
        "Sector Supportive": "allow",
        "Sector Neutral": "warn",
        "Sector Headwind": "penalize",
        "Sector Severe Headwind": "block_in_conservative_mode",
        "Unknown": "warn",
    }.get(label, "warn")


def pct_return(values: list[float], periods: int) -> float | None:
    if len(values) <= periods:
        return None
    old = values[-periods - 1]
    new = values[-1]
    if old == 0:
        return None
    return round(((new - old) / old) * 100.0, 2)


def sma(values: list[float], period: int) -> float | None:
    if len(values) < period:
        return None
    return sum(values[-period:]) / period


def above_sma(values: list[float], period: int) -> bool | None:
    average = sma(values, period)
    if average is None or not values:
        return None
    return values[-1] >= average


def trend_component(values: list[float]) -> float:
    score = 0.0
    checks = [above_sma(values, 20), above_sma(values, 50), above_sma(values, 200)]
    weights = [20.0, 20.0, 20.0]
    for check, weight in zip(checks, weights):
        if check is True:
            score += weight
        elif check is False:
            score -= weight
    for periods, weight in [(1, 8.0), (5, 12.0), (20, 20.0)]:
        ret = pct_return(values, periods)
        if ret is None:
            continue
        score += max(-weight, min(weight, ret * 2.0))
    return clamp_score(score)


def relative_component(primary: list[float], benchmark: list[float]) -> float:
    score = 0.0
    for periods, weight in [(1, 15.0), (5, 25.0), (20, 40.0)]:
        first = pct_return(primary, periods)
        second = pct_return(benchmark, periods)
        if first is None or second is None:
            continue
        score += max(-weight, min(weight, (first - second) * 4.0))
    return clamp_score(score)


def number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
