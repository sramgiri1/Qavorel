"""ATR realism checks for beginner-friendly research setup cards."""

from __future__ import annotations

from typing import Any


def apply_atr_realism(card: dict[str, Any], atr_value: float | None, atr_percent: float | None = None) -> dict[str, Any]:
    updated = dict(card)
    atr = _num(atr_value)
    current = _num(updated.get("current_price"))
    entry_mid = _num(updated.get("ideal_entry_mid"))
    entry_high = _num(updated.get("ideal_entry_high"))
    invalidation = _num(updated.get("invalidation_level"))
    target_1 = _num(updated.get("target_1"))
    target_2 = _num(updated.get("target_2"))
    updated["atr_value"] = _round(atr)
    updated["atr_percent"] = _round(atr_percent)
    bullets: list[str] = []
    warnings: list[str] = []
    labels: list[str] = []
    score = 50.0
    if not atr or atr <= 0 or entry_mid is None:
        updated.update({"atr_check_label": "Unknown", "atr_check_score": None, "atr_check_bullets": ["ATR is unavailable from local price history."], "atr_warnings": ["ATR check unavailable."]})
        return updated
    if invalidation is not None:
        stop_atr = (entry_mid - invalidation) / atr
        updated["entry_to_invalidation_atr"] = _round(stop_atr)
        updated["stop_distance_percent"] = _round(((entry_mid - invalidation) / entry_mid) * 100) if entry_mid else None
        if stop_atr < 0.75:
            labels.append("Too Tight")
            warnings.append("Invalidation is less than 0.75 ATR from entry.")
            score -= 25
        elif stop_atr <= 2.5:
            labels.append("Realistic")
            score += 20
        elif stop_atr <= 4.0:
            labels.append("Wide")
            warnings.append("Invalidation is wider than a typical ATR range.")
            score -= 5
        else:
            labels.append("Too Wide")
            warnings.append("Invalidation is more than 4 ATR from entry.")
            score -= 20
        bullets.append(f"Invalidation is {_fmt(stop_atr)} ATR from planned entry.")
    if target_1 is not None:
        t1_atr = (target_1 - entry_mid) / atr
        updated["entry_to_target_1_atr"] = _round(t1_atr)
        updated["target_1_distance_percent"] = _round(((target_1 - entry_mid) / entry_mid) * 100) if entry_mid else None
        if t1_atr < 0.75:
            warnings.append("Target 1 is very close to entry.")
            score -= 10
        bullets.append(f"Target 1 is {_fmt(t1_atr)} ATR from planned entry.")
    if target_2 is not None:
        t2_atr = (target_2 - entry_mid) / atr
        updated["entry_to_target_2_atr"] = _round(t2_atr)
        updated["target_2_distance_percent"] = _round(((target_2 - entry_mid) / entry_mid) * 100) if entry_mid else None
        if 1.5 <= t2_atr <= 4.0:
            score += 15
        elif t2_atr > 5.0:
            labels.append("Target Too Stretched")
            warnings.append("Target 2 is more than 5 ATR from planned entry.")
            score -= 15
        bullets.append(f"Target 2 is {_fmt(t2_atr)} ATR from planned entry.")
    if current is not None and entry_high is not None:
        current_to_entry = (entry_high - current) / atr
        updated["current_to_entry_atr"] = _round(current_to_entry)
        far = current > entry_high + 1.5 * atr or (current > entry_high and ((current - entry_high) / current) * 100 > 8)
        if far:
            labels.append("Current Price Too Far From Entry")
            warnings.append("Current price is far above the entry zone.")
            score -= 15
            bullets.append(f"Current price is {_fmt(abs(current_to_entry))} ATR above the entry zone.")
    if current is not None and target_1 is not None:
        updated["current_to_target_1_atr"] = _round((target_1 - current) / atr)
    if current is not None and invalidation is not None:
        updated["current_to_invalidation_atr"] = _round((current - invalidation) / atr)
    label = _choose_label(labels)
    updated["atr_check_label"] = label
    updated["atr_check_score"] = max(0, min(100, round(score, 2)))
    updated["atr_check_bullets"] = bullets or ["ATR check is available but limited."]
    updated["atr_warnings"] = _dedupe(warnings)
    return updated


def _choose_label(labels: list[str]) -> str:
    for label in ("Invalid Geometry", "Current Price Too Far From Entry", "Too Tight", "Too Wide", "Target Too Stretched", "Wide"):
        if label in labels:
            return label
    return "Realistic" if "Realistic" in labels else "Unknown"


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _round(value: Any) -> float | None:
    number = _num(value)
    return None if number is None else round(number, 2)


def _fmt(value: Any) -> str:
    number = _num(value)
    return "n/a" if number is None else f"{number:.2f}"


def _dedupe(values: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value and value not in seen:
            result.append(value)
            seen.add(value)
    return result
