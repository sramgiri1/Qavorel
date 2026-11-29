"""Fibonacci support/resistance context."""

from __future__ import annotations

from typing import Any


def compute_fibonacci(rows: list[dict[str, Any]], current_price: float | None = None) -> dict[str, Any]:
    if len(rows) < 20:
        return {"status": "unavailable", "warnings": ["not enough OHLCV bars for Fibonacci context"]}
    window = rows[-120:] if len(rows) >= 120 else rows
    lows = [(idx, float(row.get("low") or row.get("close") or 0)) for idx, row in enumerate(window)]
    highs = [(idx, float(row.get("high") or row.get("close") or 0)) for idx, row in enumerate(window)]
    low_idx, low_price = min(lows, key=lambda item: item[1])
    high_idx, high_price = max(highs, key=lambda item: item[1])
    uptrend = low_idx < high_idx
    start_idx, start_price = (low_idx, low_price) if uptrend else (high_idx, high_price)
    end_idx, end_price = (high_idx, high_price) if uptrend else (low_idx, low_price)
    diff = end_price - start_price
    ratios = [0.0, 0.236, 0.382, 0.5, 0.618, 0.786, 1.0, 1.272, 1.618]
    levels = {f"{ratio * 100:.1f}%": round(start_price + diff * ratio, 4) for ratio in ratios}
    current = current_price if current_price is not None else float(rows[-1].get("close") or 0)
    nearest_label = min(levels, key=lambda key: abs(levels[key] - current)) if current else None
    below = [value for value in levels.values() if value <= current]
    above = [value for value in levels.values() if value >= current]
    return {
        "status": "available",
        "swing_start_date": window[start_idx].get("date"),
        "swing_start_price": round(start_price, 4),
        "swing_end_date": window[end_idx].get("date"),
        "swing_end_price": round(end_price, 4),
        "trend_direction": "up" if uptrend else "down",
        "levels": levels,
        "nearest_fib_level": nearest_label,
        "current_price_relation": f"nearest Fibonacci level: {nearest_label}" if nearest_label else "unavailable",
        "fib_support": round(max(below), 4) if below else None,
        "fib_resistance": round(min(above), 4) if above else None,
        "warnings": ["Fibonacci levels are context, not certainty."],
    }

