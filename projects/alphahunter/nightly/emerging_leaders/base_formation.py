"""Pre-breakout base-formation detection from local OHLCV."""

from __future__ import annotations

from statistics import mean
from typing import Any

from .emerging_universe import number, price


def analyze_base_formation(history: list[dict[str, Any]]) -> dict[str, Any]:
    if len(history) < 35:
        return {
            "base_type": "No clean base",
            "pre_breakout_stage": "Watch only",
            "base_days": 0,
            "base_quality_score": 0.0,
            "completion_reason": "missing_local_price_history",
        }
    recent = history[-60:]
    window = history[-30:]
    current = price(history[-1])
    highs = [number(row.get("high")) for row in window]
    lows = [number(row.get("low")) for row in window]
    closes = [price(row) for row in window]
    highs = [value for value in highs if value is not None]
    lows = [value for value in lows if value is not None]
    closes = [value for value in closes if value is not None]
    if current is None or not highs or not lows or len(closes) < 20:
        return {
            "base_type": "No clean base",
            "pre_breakout_stage": "Watch only",
            "base_days": 0,
            "base_quality_score": 0.0,
            "completion_reason": "missing_price_fields",
        }
    base_high = max(highs)
    base_low = min(lows)
    base_mid = (base_high + base_low) / 2.0
    range_pct = ((base_high - base_low) / current) * 100.0 if current > 0 else 99.0
    distance = ((base_high - current) / current) * 100.0 if current > 0 else None
    atr20 = _atr(history[-21:])
    atr50 = _atr(history[-51:])
    contraction = (atr20 / atr50) if atr20 and atr50 and atr50 > 0 else None
    volatility_contraction_score = 70.0 if contraction is None else max(0.0, min(100.0, (1.25 - contraction) * 100.0))
    tightness_score = max(0.0, min(100.0, 100.0 - range_pct * 4.5))
    lows_last = [number(row.get("low")) for row in history[-15:]]
    lows_last = [value for value in lows_last if value is not None]
    higher_lows_score = 70.0 if len(lows_last) >= 10 and lows_last[-1] >= lows_last[0] else 40.0
    sma50 = _sma(history, 50)
    sma200 = _sma(history, 200)
    trend_score = 50.0
    if sma50 and current > sma50:
        trend_score += 20.0
    if sma200 and current > sma200:
        trend_score += 20.0
    if len(recent) >= 50:
        high_52_proxy = max(number(row.get("high")) or 0 for row in recent)
        if high_52_proxy and current >= high_52_proxy * 0.88:
            trend_score += 10.0
    base_days = _base_days(history, base_high)
    quality = (
        volatility_contraction_score * 0.30
        + tightness_score * 0.30
        + higher_lows_score * 0.15
        + min(100.0, trend_score) * 0.15
        + min(100.0, base_days * 2.0) * 0.10
    )
    base_type = _base_type(range_pct, distance, higher_lows_score)
    stage = _stage(distance, quality, base_days)
    bullets = [
        f"Base type: {base_type}.",
        f"Distance to breakout is {distance:.1f}%." if distance is not None else "Distance to breakout could not be calculated.",
        f"Base quality score is {quality:.1f}/100.",
    ]
    if contraction is not None:
        bullets.append(f"ATR contraction ratio is {contraction:.2f}.")
    return {
        "base_type": base_type,
        "pre_breakout_stage": stage,
        "base_days": int(base_days),
        "base_high": round(base_high, 2),
        "base_low": round(base_low, 2),
        "base_mid": round(base_mid, 2),
        "breakout_level": round(base_high, 2),
        "distance_to_breakout_pct": round(distance, 2) if distance is not None else None,
        "volatility_contraction_score": round(volatility_contraction_score, 2),
        "tightness_score": round(tightness_score, 2),
        "base_quality_score": round(quality, 2),
        "base_bullets": bullets[:4],
    }


def _stage(distance: float | None, quality: float, base_days: int) -> str:
    if distance is None:
        return "Watch only"
    if distance <= 2.0:
        return "Breakout trigger pending"
    if distance <= 5.0:
        return "Near breakout"
    if distance <= 8.0 and quality >= 60:
        return "Tight consolidation"
    if base_days >= 30:
        return "Base forming"
    return "Early accumulation"


def _base_type(range_pct: float, distance: float | None, higher_lows_score: float) -> str:
    if range_pct <= 6:
        return "Flat base"
    if distance is not None and distance <= 5 and higher_lows_score >= 65:
        return "Consolidation under resistance"
    if range_pct <= 12:
        return "Retest base"
    return "Cup / rounded base approximation"


def _base_days(history: list[dict[str, Any]], base_high: float) -> int:
    count = 0
    for row in reversed(history[-90:]):
        close = price(row)
        if close is None or close < base_high * 0.82:
            break
        count += 1
    return count


def _atr(history: list[dict[str, Any]]) -> float | None:
    if len(history) < 2:
        return None
    values: list[float] = []
    previous = price(history[0])
    for row in history[1:]:
        high = number(row.get("high"))
        low = number(row.get("low"))
        close = price(row)
        if high is None or low is None or previous is None:
            previous = close
            continue
        values.append(max(high - low, abs(high - previous), abs(low - previous)))
        previous = close
    return mean(values) if values else None


def _sma(history: list[dict[str, Any]], days: int) -> float | None:
    if len(history) < days:
        return None
    closes = [price(row) for row in history[-days:]]
    closes = [value for value in closes if value is not None]
    return mean(closes) if len(closes) == days else None
