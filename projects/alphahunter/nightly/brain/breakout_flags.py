"""Momentum breakout flags for Brain v2."""

from __future__ import annotations

from typing import Any


def detect_breakout_flags(candidate: dict[str, Any], config: dict[str, Any]) -> dict[str, bool]:
    signals = candidate.get("signals", {})
    section = config.get("breakouts", {})
    near_threshold = -float(section.get("near_52w_high_threshold", 0.05))
    breakout_volume = float(section.get("breakout_volume_threshold", 1.5))
    strong_volume = float(section.get("strong_breakout_volume_threshold", 2.0))
    distance = signals.get("distance_from_52_week_high")
    rel_volume = signals.get("relative_volume_30d")
    near_high = isinstance(distance, (int, float)) and distance >= near_threshold
    above_50 = signals.get("price_above_50dma") is True
    above_200 = signals.get("price_above_200dma") is True
    rel = rel_volume if isinstance(rel_volume, (int, float)) else 0
    return_1m = signals.get("price_return_1m")
    return_3m = signals.get("price_return_3m")
    return {
        "near_52_week_high": bool(near_high),
        "fresh_breakout_candidate": bool(near_high and above_50 and above_200 and rel >= breakout_volume),
        "strong_breakout_candidate": bool(near_high and above_50 and above_200 and rel >= strong_volume and _positive(return_3m)),
        "extended_risk_flag": bool(_greater(return_1m, 0.50) or _greater(return_3m, 1.20)),
    }


def _positive(value: Any) -> bool:
    return isinstance(value, (int, float)) and value > 0


def _greater(value: Any, threshold: float) -> bool:
    return isinstance(value, (int, float)) and value > threshold

