"""Technical price-level calculations for research plan cards."""

from __future__ import annotations

import math
from statistics import mean, pstdev
from typing import Any

from .research_plan_types import PriceHistoryBundle, PriceLevelContext


def calculate_price_levels(bundle: PriceHistoryBundle, config: dict[str, Any]) -> PriceLevelContext:
    decimals = int(config.get("price_levels", {}).get("round_price_decimals", 2))
    ctx = PriceLevelContext(ticker=bundle.ticker, price_history_days=bundle.price_history_days)
    rows = bundle.records
    if not bundle.dataframe_ready or not rows:
        ctx.blocked = True
        ctx.block_reason = "; ".join(bundle.errors) or "Price history unavailable."
        ctx.errors.extend(bundle.errors)
        return ctx
    if config.get("price_levels", {}).get("require_fresh_price", True) and not bundle.is_fresh:
        ctx.blocked = True
        ctx.block_reason = "Price data is stale."
        ctx.warnings.extend(bundle.warnings)
        return ctx
    closes = [_num(row.get("close")) for row in rows]
    highs = [_num(row.get("high")) for row in rows]
    lows = [_num(row.get("low")) for row in rows]
    volumes = [_num(row.get("volume")) or 0 for row in rows]
    if any(value is None for value in (closes[-1], highs[-1], lows[-1])):
        ctx.blocked = True
        ctx.block_reason = "Current price fields are missing."
        return ctx
    ctx.current_price = _r(closes[-1], decimals)
    ctx.latest_close = _r(closes[-1], decimals)
    ctx.latest_high = _r(highs[-1], decimals)
    ctx.latest_low = _r(lows[-1], decimals)
    atr = _atr(highs, lows, closes, int(config.get("price_levels", {}).get("atr_window", 14)))
    if atr is None or atr <= 0:
        ctx.blocked = True
        ctx.block_reason = "ATR is unavailable from local price history."
        return ctx
    ctx.atr_14 = _r(atr, decimals)
    ctx.atr_percent = _r((atr / closes[-1]) * 100, 2) if closes[-1] else None
    ctx.sma_20 = _r(_sma(closes, 20), decimals)
    ctx.sma_50 = _r(_sma(closes, 50), decimals)
    ctx.sma_200 = _r(_sma(closes, 200), decimals)
    ctx.ema_12 = _r(_ema(closes, 12), decimals)
    ctx.ema_26 = _r(_ema(closes, 26), decimals)
    ctx.vwap = _r(_vwap(rows[-20:]), decimals)
    mid = _sma(closes, 20)
    std = _std(closes[-20:]) if len(closes) >= 20 else None
    ctx.bollinger_mid = _r(mid, decimals)
    ctx.bollinger_high = _r(mid + 2 * std, decimals) if mid is not None and std is not None else None
    ctx.bollinger_low = _r(mid - 2 * std, decimals) if mid is not None and std is not None else None
    ctx.donchian_high = _r(_max(highs[-20:]), decimals)
    ctx.donchian_low = _r(_min(lows[-20:]), decimals)
    ctx.high_20d = _r(_max(highs[-20:]), decimals)
    ctx.low_20d = _r(_min(lows[-20:]), decimals)
    ctx.high_50d = _r(_max(highs[-50:]), decimals)
    ctx.low_50d = _r(_min(lows[-50:]), decimals)
    ctx.high_52w = _r(_max(highs[-252:]), decimals)
    ctx.low_52w = _r(_min(lows[-252:]), decimals)
    ctx.recent_swing_high = _r(_max(highs[-10:]), decimals)
    ctx.recent_swing_low = _r(_min(lows[-10:]), decimals)
    support_candidates = [
        ctx.sma_20,
        ctx.sma_50,
        ctx.sma_200,
        ctx.vwap,
        ctx.bollinger_mid,
        ctx.bollinger_low,
        ctx.low_20d,
        ctx.low_50d,
        ctx.recent_swing_low,
        ctx.donchian_low,
    ]
    resistance_candidates = [
        ctx.bollinger_high,
        ctx.high_20d,
        ctx.high_50d,
        ctx.high_52w,
        ctx.recent_swing_high,
        ctx.donchian_high,
    ]
    ctx.nearest_support = _r(_nearest_below(support_candidates, ctx.current_price), decimals)
    ctx.nearest_resistance = _r(_nearest_above(resistance_candidates, ctx.current_price), decimals)
    if ctx.nearest_resistance is None:
        ctx.warnings.append("No resistance above current price was available; targets may use R multiples.")
    if ctx.nearest_support is None:
        ctx.warnings.append("No support below current price was available; invalidation may use ATR fallback.")
    return ctx


def _atr(highs: list[float | None], lows: list[float | None], closes: list[float | None], window: int) -> float | None:
    if len(closes) < window + 1:
        return None
    true_ranges: list[float] = []
    for idx in range(1, len(closes)):
        if highs[idx] is None or lows[idx] is None or closes[idx - 1] is None:
            continue
        true_ranges.append(max(highs[idx] - lows[idx], abs(highs[idx] - closes[idx - 1]), abs(lows[idx] - closes[idx - 1])))
    if len(true_ranges) < window:
        return None
    return mean(true_ranges[-window:])


def _sma(values: list[float | None], window: int) -> float | None:
    clean = [value for value in values[-window:] if value is not None]
    return mean(clean) if len(clean) == window else None


def _ema(values: list[float | None], window: int) -> float | None:
    clean = [value for value in values if value is not None]
    if len(clean) < window:
        return None
    multiplier = 2 / (window + 1)
    ema = mean(clean[:window])
    for value in clean[window:]:
        ema = (value - ema) * multiplier + ema
    return ema


def _vwap(rows: list[dict[str, Any]]) -> float | None:
    total_volume = 0.0
    weighted = 0.0
    for row in rows:
        high = _num(row.get("high"))
        low = _num(row.get("low"))
        close = _num(row.get("close"))
        volume = _num(row.get("volume"))
        if None in (high, low, close, volume) or volume == 0:
            continue
        typical = (high + low + close) / 3
        weighted += typical * volume
        total_volume += volume
    return weighted / total_volume if total_volume else None


def _nearest_below(values: list[float | None], current: float | None) -> float | None:
    clean = sorted({value for value in values if value is not None and current is not None and value < current}, reverse=True)
    return clean[0] if clean else None


def _nearest_above(values: list[float | None], current: float | None) -> float | None:
    clean = sorted({value for value in values if value is not None and current is not None and value > current})
    return clean[0] if clean else None


def _max(values: list[float | None]) -> float | None:
    clean = [value for value in values if value is not None]
    return max(clean) if clean else None


def _min(values: list[float | None]) -> float | None:
    clean = [value for value in values if value is not None]
    return min(clean) if clean else None


def _std(values: list[float | None]) -> float | None:
    clean = [value for value in values if value is not None]
    if len(clean) < 2:
        return None
    return pstdev(clean)


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "" or (isinstance(value, float) and math.isnan(value)):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _r(value: Any, decimals: int) -> float | None:
    number = _num(value)
    return None if number is None else round(number, decimals)

