"""Technical indicators for single ticker reports."""

from __future__ import annotations

from typing import Any


def compute_technical_indicators(rows: list[dict[str, Any]]) -> dict[str, Any]:
    closes = _series(rows, "close")
    highs = _series(rows, "high")
    lows = _series(rows, "low")
    volumes = _series(rows, "volume")
    if not closes:
        return {"status": "unavailable", "missing_fields": ["close"]}
    sma20 = sma(closes, 20)
    sma50 = sma(closes, 50)
    sma100 = sma(closes, 100)
    sma200 = sma(closes, 200)
    ema12 = ema(closes, 12)
    ema26 = ema(closes, 26)
    macd_payload = macd(closes)
    rsi14 = rsi(closes, 14)
    atr14 = atr(highs, lows, closes, 14)
    current = closes[-1]
    swing_high = max(highs[-60:]) if highs else None
    swing_low = min(lows[-60:]) if lows else None
    bb_mid = sma20
    std20 = _std(closes[-20:]) if len(closes) >= 20 else None
    trend = _trend_label(current, sma20, sma50, sma200)
    return {
        "status": "available",
        "current_price": round(current, 4),
        "sma_20": _round(sma20),
        "sma_50": _round(sma50),
        "sma_100": _round(sma100),
        "sma_200": _round(sma200),
        "ema_12": _round(ema12),
        "ema_26": _round(ema26),
        "rsi_14": _round(rsi14),
        "macd_line": _round(macd_payload.get("macd_line")),
        "macd_signal": _round(macd_payload.get("macd_signal")),
        "macd_histogram": _round(macd_payload.get("macd_histogram")),
        "roc_5d": _round(pct_return(closes, 5)),
        "roc_20d": _round(pct_return(closes, 20)),
        "roc_60d": _round(pct_return(closes, 60)),
        "atr_14": _round(atr14),
        "atr_percent_of_price": _round((atr14 / current) * 100 if atr14 and current else None),
        "bollinger_upper": _round((bb_mid + 2 * std20) if bb_mid is not None and std20 is not None else None),
        "bollinger_mid": _round(bb_mid),
        "bollinger_lower": _round((bb_mid - 2 * std20) if bb_mid is not None and std20 is not None else None),
        "daily_range_percent": _round(((highs[-1] - lows[-1]) / current) * 100 if highs and lows and current else None),
        "price_above_sma20": current > sma20 if sma20 is not None else None,
        "price_above_sma50": current > sma50 if sma50 is not None else None,
        "price_above_sma200": current > sma200 if sma200 is not None else None,
        "sma50_above_sma200": sma50 > sma200 if sma50 is not None and sma200 is not None else None,
        "sma20_slope": _round(slope(closes, 20)),
        "sma50_slope": _round(slope(closes, 50)),
        "sma200_slope": _round(slope(closes, 200)),
        "trend_regime_label": trend,
        "recent_swing_high": _round(swing_high),
        "recent_swing_low": _round(swing_low),
        "support_zone": _round(max([value for value in [swing_low, sma50] if value is not None], default=None)),
        "resistance_zone": _round(swing_high),
        "breakout_trigger": _round(swing_high + (atr14 or 0) * 0.1 if swing_high else None),
        "volume_average_20": _round(sma(volumes, 20)),
        "volume_average_50": _round(sma(volumes, 50)),
    }


def sma(values: list[float], period: int) -> float | None:
    if len(values) < period:
        return None
    return sum(values[-period:]) / period


def ema(values: list[float], period: int) -> float | None:
    if len(values) < period:
        return None
    multiplier = 2 / (period + 1)
    result = sum(values[:period]) / period
    for value in values[period:]:
        result = (value - result) * multiplier + result
    return result


def rsi(values: list[float], period: int = 14) -> float | None:
    if len(values) <= period:
        return None
    gains: list[float] = []
    losses: list[float] = []
    for idx in range(1, len(values)):
        change = values[idx] - values[idx - 1]
        gains.append(max(change, 0))
        losses.append(abs(min(change, 0)))
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for gain, loss in zip(gains[period:], losses[period:]):
        avg_gain = ((avg_gain * (period - 1)) + gain) / period
        avg_loss = ((avg_loss * (period - 1)) + loss) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def macd(values: list[float]) -> dict[str, float | None]:
    if len(values) < 35:
        return {"macd_line": None, "macd_signal": None, "macd_histogram": None}
    line_series: list[float] = []
    for idx in range(26, len(values) + 1):
        fast = ema(values[:idx], 12)
        slow = ema(values[:idx], 26)
        if fast is not None and slow is not None:
            line_series.append(fast - slow)
    signal = ema(line_series, 9)
    line = line_series[-1] if line_series else None
    return {"macd_line": line, "macd_signal": signal, "macd_histogram": (line - signal) if line is not None and signal is not None else None}


def atr(highs: list[float], lows: list[float], closes: list[float], period: int = 14) -> float | None:
    if len(highs) <= period or len(lows) <= period or len(closes) <= period:
        return None
    ranges = []
    for idx in range(1, len(closes)):
        ranges.append(max(highs[idx] - lows[idx], abs(highs[idx] - closes[idx - 1]), abs(lows[idx] - closes[idx - 1])))
    return sma(ranges, period)


def pct_return(values: list[float], period: int) -> float | None:
    if len(values) <= period or values[-period - 1] == 0:
        return None
    return ((values[-1] - values[-period - 1]) / values[-period - 1]) * 100


def slope(values: list[float], period: int) -> float | None:
    if len(values) < period + 5:
        return None
    current = sma(values, period)
    previous = sma(values[:-5], period)
    if current is None or previous in {None, 0}:
        return None
    return ((current - previous) / previous) * 100


def _trend_label(current: float, sma20: float | None, sma50: float | None, sma200: float | None) -> str:
    if sma50 is not None and sma200 is not None and current > sma50 > sma200:
        return "uptrend"
    if sma50 is not None and sma200 is not None and current < sma50 < sma200:
        return "downtrend"
    if sma20 is not None and sma50 is not None and current > sma20 and current > sma50:
        return "constructive"
    return "mixed"


def _series(rows: list[dict[str, Any]], key: str) -> list[float]:
    output = []
    for row in rows:
        try:
            value = float(row.get(key))
        except (TypeError, ValueError):
            continue
        if value == value:
            output.append(value)
    return output


def _std(values: list[float]) -> float | None:
    if not values:
        return None
    mean = sum(values) / len(values)
    return (sum((value - mean) ** 2 for value in values) / len(values)) ** 0.5


def _round(value: Any) -> float | None:
    try:
        if value is None:
            return None
        value = float(value)
    except (TypeError, ValueError):
        return None
    if value != value:
        return None
    return round(value, 4)
