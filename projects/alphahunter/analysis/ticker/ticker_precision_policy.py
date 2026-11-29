"""Ticker-analysis display precision helpers."""

from __future__ import annotations

from typing import Any


def rounded_price(value: Any) -> float | None:
    number = _num(value)
    if number is None:
        return None
    if number >= 100:
        increment = 0.10
    elif number >= 10:
        increment = 0.05
    else:
        increment = 0.01
    return round(round(number / increment) * increment, 2)


def rounded_metric(value: Any, *, metric: str) -> float | None:
    number = _num(value)
    if number is None:
        return None
    if metric in {"beta", "atr", "forward_eps", "reward_risk"}:
        return round(number, 2)
    if metric == "atr_percent":
        return round(number, 1)
    if metric == "macd":
        return round(number, 3 if abs(number) < 0.01 else 2)
    if metric in {"price_to_sales", "ps"}:
        return round(number, 2)
    return round(number, 2)


def score_display(value: Any, *, scale_min: float = 0, scale_max: float = 100) -> dict[str, Any]:
    number = _num(value)
    return {
        "score_value": round(number, 1) if number is not None else None,
        "score_scale_min": scale_min,
        "score_scale_max": scale_max,
        "score_display": f"{round(number, 1)} / {int(scale_max)}" if number is not None else "Unavailable",
        "score_label": "Unavailable" if number is None else "Strong" if number >= 70 else "Mixed" if number >= 40 else "Weak",
    }


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
