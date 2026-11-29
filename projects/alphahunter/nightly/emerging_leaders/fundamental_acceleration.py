"""Local fundamental acceleration scoring."""

from __future__ import annotations

from typing import Any


def score_fundamental_acceleration(row: dict[str, Any]) -> dict[str, Any]:
    quality = _num(row.get("quality_score"))
    track_record = _num(row.get("track_record_score"))
    revenue_growth = _num(row.get("revenue_growth"))
    margin = _num(row.get("margin_stability"))
    if revenue_growth is not None and revenue_growth > 10:
        label = "Strong acceleration"
        score = 86.0
    elif quality is not None and quality >= 70:
        label = "Improving"
        score = min(82.0, quality)
    elif quality is not None and quality >= 50:
        label = "Stable"
        score = quality
    elif track_record is not None and track_record >= 65:
        label = "Stable"
        score = 55.0
    else:
        label = "Unknown"
        score = 42.0
    bullets = [f"Fundamental acceleration is {label.lower()} from saved local fields."]
    if quality is not None:
        bullets.append(f"Quality score input: {quality:.1f}/100.")
    if revenue_growth is not None:
        bullets.append(f"Revenue growth input: {revenue_growth:.1f}.")
    if margin is not None:
        bullets.append(f"Margin stability input: {margin:.1f}.")
    if len(bullets) == 1:
        bullets.append("Detailed fundamentals are unavailable locally; a small score penalty was applied.")
    return {
        "fundamental_acceleration_label": label,
        "fundamental_acceleration_score": round(score, 2),
        "fundamental_acceleration_bullets": bullets[:4],
    }


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
