"""Pre-breakout level and plan construction from local OHLCV."""

from __future__ import annotations

from statistics import mean
from typing import Any

from .emerging_universe import number, price


def build_pre_breakout_levels(history: list[dict[str, Any]], base: dict[str, Any]) -> dict[str, Any]:
    if len(history) < 20:
        return {"completion_reasons": ["missing_local_price_history"]}
    current = price(history[-1])
    atr = _atr(history[-15:])
    breakout = number(base.get("breakout_level"))
    base_low = number(base.get("base_low"))
    if current is None or atr is None or atr <= 0 or breakout is None or base_low is None:
        return {"completion_reasons": ["missing_price_fields", "missing_atr_check"]}
    trigger = breakout + 0.10 * atr
    entry_low = trigger
    entry_high = trigger + 0.50 * atr
    entry_mid = (entry_low + entry_high) / 2.0
    swing_low = min((number(row.get("low")) for row in history[-15:]), default=None)
    sma50 = _sma(history, 50)
    candidates = [value for value in (base_low - 0.10 * atr, (swing_low - 0.10 * atr) if swing_low else None, sma50 - 0.50 * atr if sma50 else None, entry_mid - 1.50 * atr) if value is not None]
    invalidation = min(candidates) if candidates else entry_mid - 1.50 * atr
    if invalidation >= entry_low:
        invalidation = entry_mid - 1.50 * atr
    risk = entry_mid - invalidation
    if risk <= 0:
        return {"completion_reasons": ["invalid_plan_geometry"]}
    if atr > 0 and risk / atr > 4.0:
        invalidation = entry_mid - 2.5 * atr
        risk = entry_mid - invalidation
    raw_target_1 = entry_mid + risk
    raw_target_2 = entry_mid + 2.0 * risk
    raw_stretch = entry_mid + 3.0 * risk
    target_1 = entry_mid + min(risk, 2.5 * atr)
    target_2_status = "realistic"
    if (raw_target_2 - entry_mid) / atr > 5.0:
        target_2 = entry_mid + 4.5 * atr
        stretch = raw_target_2
        target_2_status = "atr_capped"
    else:
        target_2 = raw_target_2
        stretch = raw_stretch
    if target_2 <= target_1:
        target_2 = target_1 + max(atr, 0.01)
    rr_entry = (target_2 - entry_mid) / risk if risk > 0 else None
    current_risk = current - invalidation
    rr_current = (target_2 - current) / current_risk if current_risk > 0 else None
    distance = ((breakout - current) / current) * 100.0 if current > 0 else None
    stage = str(base.get("pre_breakout_stage") or "Base forming")
    time_horizon = _time_horizon(stage)
    target_2_distance_atr = (target_2 - entry_mid) / atr if atr > 0 else None
    atr_check, atr_score, atr_bullets = _atr_check(risk, target_2 - entry_mid, atr, current, entry_high)
    activation_bullets = [
        f"Trigger when price closes above ${breakout:.2f}.",
        "Breakout should occur on above-normal volume or positive accumulation.",
        f"Preferred entry zone begins near ${entry_low:.2f}.",
    ]
    review_signals = [
        "Reassess near Target 1.",
        "Reassess near Target 2.",
        "Setup weakens below invalidation.",
        "Setup improves if breakout occurs on above-normal volume.",
    ]
    return {
        "current_price": round(current, 2),
        "breakout_level": round(breakout, 2),
        "distance_to_breakout_pct": round(distance, 2) if distance is not None else None,
        "ideal_entry_low": round(entry_low, 2),
        "ideal_entry_high": round(entry_high, 2),
        "ideal_entry_mid": round(entry_mid, 2),
        "entry_zone": f"${entry_low:.2f} - ${entry_high:.2f}",
        "trigger_price": round(trigger, 2),
        "target_1": round(target_1, 2),
        "target_2": round(target_2, 2),
        "stretch_target": round(stretch, 2),
        "target_2_status": target_2_status,
        "target_2_distance_atr": round(target_2_distance_atr, 2) if target_2_distance_atr is not None else None,
        "stretch_target_status": "oversized_scenario" if target_2_status == "atr_capped" else "standard_stretch",
        "invalidation_level": round(invalidation, 2),
        "invalidation": round(invalidation, 2),
        "reward_risk_from_entry": round(rr_entry, 2) if rr_entry is not None else None,
        "reward_risk_from_current": round(rr_current, 2) if rr_current is not None else None,
        "reward_risk": f"{rr_entry:.2f}R" if rr_entry is not None else "",
        "time_horizon": time_horizon,
        "activation_trigger": f"Close above ${breakout:.2f} on above-normal volume.",
        "activation_trigger_bullets": activation_bullets,
        "review_signals": review_signals,
        "atr_value": round(atr, 2),
        "atr_check": atr_check,
        "atr_check_score": round(atr_score, 2),
        "atr_check_bullets": atr_bullets,
        "completion_reasons": [],
    }


def _time_horizon(stage: str) -> str:
    if stage in {"Breakout trigger pending", "Near breakout"}:
        return "1-5 trading days"
    if stage in {"Tight consolidation", "Base forming", "Retest forming"}:
        return "5-21 trading days"
    if stage in {"Early accumulation", "Theme acceleration"}:
        return "21-63 trading days"
    return "Manual timing review"


def _atr_check(risk: float, target_distance: float, atr: float, current: float, entry_high: float) -> tuple[str, float, list[str]]:
    stop_atr = risk / atr if atr > 0 else None
    target_atr = target_distance / atr if atr > 0 else None
    current_to_entry_atr = (entry_high - current) / atr if atr > 0 else None
    label = "Realistic"
    score = 78.0
    warnings: list[str] = []
    if stop_atr is not None and stop_atr < 0.75:
        label = "Too Tight"
        score -= 35.0
        warnings.append("Invalidation is less than 0.75 ATR from entry.")
    elif stop_atr is not None and stop_atr > 4.0:
        label = "Too Wide"
        score -= 30.0
        warnings.append("Invalidation is more than 4 ATR from entry.")
    elif stop_atr is not None and stop_atr > 2.5:
        label = "Wide"
        score -= 10.0
        warnings.append("Invalidation is wider than a typical near-breakout plan.")
    if target_atr is not None and target_atr > 5.0:
        label = "Target Too Stretched"
        score -= 15.0
        warnings.append("Target 2 is more than 5 ATR from the planned entry.")
    if current_to_entry_atr is not None and current_to_entry_atr > 1.5:
        label = "Current Price Too Far From Entry"
        score -= 12.0
        warnings.append("Current price is more than 1.5 ATR below the trigger/entry zone.")
    bullets = [
        f"Entry-to-invalidation distance is {stop_atr:.2f} ATR." if stop_atr is not None else "ATR distance could not be measured.",
        f"Entry-to-Target 2 distance is {target_atr:.2f} ATR." if target_atr is not None else "Target distance could not be measured.",
    ]
    bullets.extend(warnings[:2])
    return label, max(0.0, min(100.0, score)), bullets[:4]


def _atr(history: list[dict[str, Any]]) -> float | None:
    if len(history) < 2:
        return None
    ranges: list[float] = []
    previous = price(history[0])
    for row in history[1:]:
        high = number(row.get("high"))
        low = number(row.get("low"))
        close = price(row)
        if high is None or low is None or previous is None:
            previous = close
            continue
        ranges.append(max(high - low, abs(high - previous), abs(low - previous)))
        previous = close
    return mean(ranges) if ranges else None


def _sma(history: list[dict[str, Any]], days: int) -> float | None:
    if len(history) < days:
        return None
    closes = [price(row) for row in history[-days:]]
    closes = [value for value in closes if value is not None]
    return mean(closes) if len(closes) == days else None
