"""Composite scoring for Emerging Leader candidates."""

from __future__ import annotations

from statistics import median
from typing import Any

from .emerging_universe import price_history_from_core, window_return


def relative_strength_for(row: dict[str, Any], all_rows: list[dict[str, Any]]) -> dict[str, Any]:
    ticker = str(row.get("ticker") or "").upper()
    sector = str(row.get("sector") or "Unknown")
    history = price_history_from_core(row)
    stock_20 = window_return(history, 20)
    stock_63 = window_return(history, 63)
    peer_returns_20: list[float] = []
    peer_returns_63: list[float] = []
    market_returns_20: list[float] = []
    market_returns_63: list[float] = []
    for peer in all_rows:
        peer_ticker = str(peer.get("ticker") or "").upper()
        if peer_ticker == ticker:
            continue
        peer_history = price_history_from_core(peer)
        r20 = window_return(peer_history, 20)
        r63 = window_return(peer_history, 63)
        if r20 is not None:
            market_returns_20.append(r20)
            if str(peer.get("sector") or "Unknown") == sector:
                peer_returns_20.append(r20)
        if r63 is not None:
            market_returns_63.append(r63)
            if str(peer.get("sector") or "Unknown") == sector:
                peer_returns_63.append(r63)
    sector_20 = median(peer_returns_20) if peer_returns_20 else None
    sector_63 = median(peer_returns_63) if peer_returns_63 else None
    market_20 = median(market_returns_20) if market_returns_20 else None
    market_63 = median(market_returns_63) if market_returns_63 else None
    if stock_20 is None and stock_63 is None:
        return {
            "relative_strength": "Benchmark unavailable",
            "relative_strength_score": 35.0,
            "relative_strength_bullets": ["Stock return history is unavailable locally.", "Relative strength was penalized."],
        }
    if market_20 is None and sector_20 is None:
        return {
            "relative_strength": "Benchmark unavailable",
            "relative_strength_score": 45.0,
            "relative_strength_bullets": ["SPY/sector ETF cache was unavailable; peer benchmark fallback was also unavailable.", "Relative strength was penalized, but did not block the candidate."],
        }
    diffs = [value for value in (_diff(stock_20, market_20), _diff(stock_63, market_63), _diff(stock_20, sector_20), _diff(stock_63, sector_63)) if value is not None]
    market_20_diff = _diff(stock_20, market_20)
    market_63_diff = _diff(stock_63, market_63)
    sector_20_diff = _diff(stock_20, sector_20)
    sector_63_diff = _diff(stock_63, sector_63)
    primary20 = market_20_diff if market_20_diff is not None else sector_20_diff
    primary63 = market_63_diff if market_63_diff is not None else sector_63_diff
    positives = sum(1 for value in diffs if value > 2.0)
    negatives = sum(1 for value in diffs if value < -2.0)
    if primary20 is not None and primary63 is not None and primary20 < -2 and primary63 > 2:
        label = "Mixed, longer-term outperforming peer group"
        score = 66.0
    elif positives >= 3:
        label = "Leader"
        score = 90.0
    elif positives >= 1 and positives >= negatives:
        label = "Peer-relative outperforming"
        score = 74.0
    elif negatives >= 2:
        label = "Lagging"
        score = 30.0
    else:
        label = "Neutral"
        score = 55.0
    bullets = [f"Relative strength is {label.lower()} using local peer medians."]
    if stock_20 is not None and market_20 is not None:
        bullets.append(f"20-day performance vs local market peer median: {stock_20 - market_20:+.1f} percentage points.")
    if stock_63 is not None and market_63 is not None:
        bullets.append(f"63-day performance vs local market peer median: {stock_63 - market_63:+.1f} percentage points.")
    if stock_20 is not None and sector_20 is not None:
        bullets.append(f"20-day performance vs sector peer median: {stock_20 - sector_20:+.1f} percentage points.")
    return {
        "relative_strength": label,
        "relative_strength_score": round(score, 2),
        "stock_return_20d": _round(stock_20),
        "stock_return_63d": _round(stock_63),
        "relative_strength_vs_spy_20d": _round(_diff(stock_20, market_20)),
        "relative_strength_vs_spy_63d": _round(_diff(stock_63, market_63)),
        "relative_strength_vs_sector_20d": _round(_diff(stock_20, sector_20)),
        "relative_strength_vs_sector_63d": _round(_diff(stock_63, sector_63)),
        "relative_strength_bullets": bullets[:4],
    }


def composite_emerging_score(parts: dict[str, float], weights: dict[str, Any] | None = None, *, risk_penalty: float = 0.0) -> float:
    weights = weights or {}
    defaults = {
        "theme_strength": 18,
        "relative_strength": 16,
        "base_formation": 16,
        "accumulation": 14,
        "fundamental_acceleration": 14,
        "technical_setup": 10,
        "catalyst_context": 6,
        "data_quality": 6,
    }
    merged = {**defaults, **{key: float(value) for key, value in weights.items() if _num(value) is not None}}
    total_weight = sum(merged.values()) or 1.0
    score = 0.0
    for key, weight in merged.items():
        score += (_num(parts.get(key)) or 0.0) * weight
    return round(max(0.0, min(100.0, score / total_weight - risk_penalty)), 2)


def _diff(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else a - b


def _round(value: Any) -> float | None:
    number = _num(value)
    return None if number is None else round(number, 2)


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
