"""Volume confirmation labels for research setup cards."""

from __future__ import annotations

from statistics import mean
from typing import Any


def apply_volume_confirmation(card: dict[str, Any], technical: dict[str, Any], price_records: list[dict[str, Any]]) -> dict[str, Any]:
    updated = dict(card)
    signals = [str(item) for item in technical.get("volume_signals", []) if item]
    positives = set(str(item) for item in technical.get("top_positive_technical_factors", []) if item)
    negatives = set(str(item) for item in technical.get("top_negative_technical_factors", []) if item)
    score = _num(technical.get("volume_confirmation_score"))
    rel_volume = _relative_volume(price_records)
    positive_count = 0
    negative_count = 0
    bullets: list[str] = []
    warnings: list[str] = []
    text = " ".join(signals + list(positives) + list(negatives)).lower()
    for token, bullet in [
        ("obv_rising", "OBV is rising."),
        ("cmf_positive", "Chaikin Money Flow is positive."),
        ("vpt_rising", "Volume Price Trend is rising."),
        ("vwap_support", "Price is holding above VWAP."),
        ("volume_confirmed", "Volume confirmation is supportive."),
    ]:
        if token in text:
            positive_count += 1
            bullets.append(bullet)
    for token, bullet in [
        ("obv_falling", "OBV is weakening."),
        ("cmf_negative", "Chaikin Money Flow is negative."),
        ("vpt_falling", "Volume Price Trend is weakening."),
        ("weak_volume", "Volume confirmation is weak."),
    ]:
        if token in text:
            negative_count += 1
            bullets.append(bullet)
    if rel_volume is not None:
        bullets.append(f"Relative volume is {rel_volume:.1f}x its 20-day average.")
        if rel_volume >= 3.0:
            warnings.append("Volume may reflect a one-day spike.")
    if rel_volume is not None and rel_volume >= 4.0 and positive_count < 2:
        label = "Spike Risk"
    elif positive_count >= 4 and negative_count == 0 and (score is None or score >= 70):
        label = "Strong"
    elif positive_count >= 2 and negative_count == 0:
        label = "Positive"
    elif positive_count and negative_count:
        label = "Mixed"
    elif negative_count >= 2 or (score is not None and score < 45):
        label = "Weak"
    elif score is not None and score >= 60:
        label = "Positive"
    else:
        label = "Unknown"
    updated["volume_confirmation_label"] = label
    updated["volume_confirmation_score"] = round(float(score), 2) if score is not None else _score_from_label(label)
    updated["volume_confirmation_bullets"] = bullets[:5] or ["Volume confirmation is not available from local data."]
    updated["volume_confirmation_warnings"] = warnings
    return updated


def _relative_volume(records: list[dict[str, Any]]) -> float | None:
    if len(records) < 21:
        return None
    volumes = [_num(row.get("volume")) for row in records[-21:]]
    if any(value is None for value in volumes):
        return None
    base = mean([float(value) for value in volumes[:-1]])
    return float(volumes[-1]) / base if base else None


def _score_from_label(label: str) -> float | None:
    return {"Strong": 90.0, "Positive": 70.0, "Mixed": 50.0, "Weak": 25.0, "Spike Risk": 35.0}.get(label)


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
