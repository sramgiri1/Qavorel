"""Accumulation and volume dry-up scoring for pre-breakout candidates."""

from __future__ import annotations

from statistics import median
from typing import Any

from .emerging_universe import number, price


def score_accumulation(history: list[dict[str, Any]]) -> dict[str, Any]:
    if len(history) < 25:
        return {
            "accumulation_label": "Unknown",
            "accumulation_score": 0.0,
            "volume_confirmation": "Unknown",
            "accumulation_bullets": ["Local volume history is insufficient."],
        }
    recent = history[-20:]
    prior = history[-60:-20] if len(history) >= 60 else history[:-20]
    recent_volumes = [number(row.get("volume")) for row in recent]
    prior_volumes = [number(row.get("volume")) for row in prior]
    recent_volumes = [value for value in recent_volumes if value is not None and value > 0]
    prior_volumes = [value for value in prior_volumes if value is not None and value > 0]
    latest_volume = number(history[-1].get("volume"))
    median_recent = median(recent_volumes) if recent_volumes else None
    median_prior = median(prior_volumes) if prior_volumes else median_recent
    relative_volume = (latest_volume / median_recent) if latest_volume and median_recent else None
    obv_delta = _obv_delta(history[-30:])
    up_days = _up_volume_days(history[-20:])
    dry_up = bool(median_recent and median_prior and median_recent < median_prior * 0.85)
    score = 45.0
    if obv_delta > 0:
        score += 20.0
    if up_days >= 10:
        score += 15.0
    if dry_up:
        score += 10.0
    if relative_volume and relative_volume > 2.5:
        score -= 12.0
    score = max(0.0, min(100.0, score))
    if score >= 80:
        label = "Strong accumulation"
    elif score >= 65:
        label = "Positive accumulation"
    elif score >= 45:
        label = "Mixed accumulation"
    elif obv_delta < 0:
        label = "Distribution risk"
    else:
        label = "Weak accumulation"
    volume_confirmation = "Strong" if score >= 80 else "Positive" if score >= 65 else "Mixed" if score >= 45 else "Weak"
    bullets = [
        f"Accumulation label: {label}.",
        "OBV-style volume trend is positive." if obv_delta > 0 else "OBV-style volume trend is not yet positive.",
        "Volume dry-up inside the base is visible." if dry_up else "Volume dry-up is not clear.",
    ]
    if relative_volume is not None:
        bullets.append(f"Latest relative volume is {relative_volume:.2f}x.")
    return {
        "accumulation_label": label,
        "accumulation_score": round(score, 2),
        "volume_confirmation": volume_confirmation,
        "relative_volume_20d": round(relative_volume, 2) if relative_volume is not None else None,
        "accumulation_bullets": bullets[:4],
    }


def _obv_delta(history: list[dict[str, Any]]) -> float:
    total = 0.0
    previous = price(history[0]) if history else None
    for row in history[1:]:
        close = price(row)
        volume = number(row.get("volume")) or 0.0
        if close is not None and previous is not None:
            total += volume if close > previous else -volume if close < previous else 0.0
        previous = close
    return total


def _up_volume_days(history: list[dict[str, Any]]) -> int:
    count = 0
    previous = price(history[0]) if history else None
    for row in history[1:]:
        close = price(row)
        if close is not None and previous is not None and close >= previous:
            count += 1
        previous = close
    return count
