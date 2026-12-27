"""Lightweight technical rebuild for refreshed earnings OHLCV."""

from __future__ import annotations

from statistics import mean
from typing import Any


def rebuild_earnings_technicals(candidates: list[dict[str, Any]]) -> dict[str, Any]:
    rows = []
    for row in candidates:
        if row.get("ohlcv_freshness_status") != "fresh" or row.get("setup_refresh_blocked"):
            row["technical_refresh_status"] = "skipped"
            row["technical_freshness_status"] = row.get("ohlcv_freshness_status") or "unavailable"
            rows.append(_diag(row))
            continue
        technical, missing = _technical_from_history(row.get("price_history") or [])
        row["earnings_technical_context"] = technical
        row["technical_refresh_status"] = "succeeded" if not missing else "partial"
        row["technical_freshness_status"] = "fresh" if not missing else "partial"
        row["technical_inputs_available"] = not missing
        row["missing_technical_fields"] = missing
        row["technical_source"] = "earnings_ohlcv_refresh"
        rows.append(_diag(row))
    return {
        "technical_rebuild_succeeded": sum(1 for row in candidates if row.get("technical_refresh_status") == "succeeded"),
        "technical_rebuild_partial": sum(1 for row in candidates if row.get("technical_refresh_status") == "partial"),
        "technical_rebuild_skipped": sum(1 for row in candidates if row.get("technical_refresh_status") == "skipped"),
        "diagnostics": rows,
    }


def _technical_from_history(history: list[dict[str, Any]]) -> tuple[dict[str, Any], list[str]]:
    closes = [_num(row.get("adjusted_close") or row.get("close")) for row in history]
    highs = [_num(row.get("high")) for row in history]
    lows = [_num(row.get("low")) for row in history]
    volumes = [_num(row.get("volume")) for row in history]
    missing = []
    atr = _atr(highs, lows, closes, 14)
    sma20 = _sma(closes, 20)
    sma50 = _sma(closes, 50)
    sma200 = _sma(closes, 200)
    ema12 = _ema(closes, 12)
    ema26 = _ema(closes, 26)
    rsi = _rsi(closes, 14)
    avg_volume = _sma(volumes, 20)
    rel_volume = (volumes[-1] / avg_volume) if avg_volume and volumes and volumes[-1] else None
    for name, value in {
        "ATR": atr,
        "SMA20": sma20,
        "SMA50": sma50,
        "EMA12": ema12,
        "EMA26": ema26,
        "average volume": avg_volume,
        "support/resistance": _max(highs[-20:]) if len(highs) >= 20 else None,
    }.items():
        if value is None:
            missing.append(name)
    latest = closes[-1] if closes else None
    trend_score = 50.0
    factors: list[str] = []
    negatives: list[str] = []
    if latest and sma20 and latest > sma20:
        trend_score += 12
        factors.append("price_above_sma20")
    if latest and sma50 and latest > sma50:
        trend_score += 12
        factors.append("price_above_sma50")
    if sma20 and sma50 and sma20 > sma50:
        trend_score += 8
        factors.append("sma20_above_sma50")
    if rsi and rsi > 70:
        negatives.append("overbought_rsi")
    if rsi and rsi < 40:
        negatives.append("weak_rsi")
    volume_score = 70.0 if rel_volume and rel_volume >= 1.1 else 55.0 if rel_volume else 45.0
    label = "Strong Technical Confirmation" if trend_score >= 76 and not negatives else "Positive Technical Confirmation" if trend_score >= 62 else "Mixed Technical Setup"
    return {
        "technical_confirmation_label": label,
        "technical_confirmation_subtype": "Earnings OHLCV Refresh",
        "trend_score": round(trend_score, 2),
        "volume_confirmation_score": round(volume_score, 2),
        "volatility_risk_score": 35.0 if atr and latest and atr / latest < 0.06 else 55.0,
        "atr_14": _round(atr),
        "sma_20": _round(sma20),
        "sma_50": _round(sma50),
        "sma_200": _round(sma200),
        "ema_12": _round(ema12),
        "ema_26": _round(ema26),
        "rsi": _round(rsi),
        "macd": _round((ema12 - ema26) if ema12 and ema26 else None),
        "average_volume_20d": _round(avg_volume),
        "relative_volume": _round(rel_volume),
        "recent_swing_high": _round(_max(highs[-20:])),
        "recent_swing_low": _round(_min(lows[-20:])),
        "high_52w": _round(_max(highs[-252:])),
        "low_52w": _round(_min(lows[-252:])),
        "volume_signals": ["volume_confirmed"] if volume_score >= 60 else [],
        "top_positive_technical_factors": factors,
        "top_negative_technical_factors": negatives,
    }, missing


def _diag(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "ticker": row.get("ticker"),
        "technical_status": row.get("technical_refresh_status"),
        "technical_freshness_status": row.get("technical_freshness_status"),
        "technical_source": row.get("technical_source"),
        "missing_technical_fields": row.get("missing_technical_fields", []),
    }


def _atr(highs: list[float | None], lows: list[float | None], closes: list[float | None], window: int) -> float | None:
    if len(closes) < window + 1:
        return None
    ranges = []
    for idx in range(1, len(closes)):
        if highs[idx] is None or lows[idx] is None or closes[idx - 1] is None:
            continue
        ranges.append(max(highs[idx] - lows[idx], abs(highs[idx] - closes[idx - 1]), abs(lows[idx] - closes[idx - 1])))
    return mean(ranges[-window:]) if len(ranges) >= window else None


def _sma(values: list[float | None], window: int) -> float | None:
    clean = [value for value in values[-window:] if value is not None]
    return mean(clean) if len(clean) == window else None


def _ema(values: list[float | None], window: int) -> float | None:
    clean = [value for value in values if value is not None]
    if len(clean) < window:
        return None
    current = mean(clean[:window])
    multiplier = 2 / (window + 1)
    for value in clean[window:]:
        current = (value - current) * multiplier + current
    return current


def _rsi(values: list[float | None], window: int) -> float | None:
    clean = [value for value in values if value is not None]
    if len(clean) < window + 1:
        return None
    gains = []
    losses = []
    for idx in range(1, len(clean)):
        change = clean[idx] - clean[idx - 1]
        gains.append(max(change, 0))
        losses.append(abs(min(change, 0)))
    avg_gain = mean(gains[-window:])
    avg_loss = mean(losses[-window:])
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def _max(values: list[float | None]) -> float | None:
    clean = [value for value in values if value is not None]
    return max(clean) if clean else None


def _min(values: list[float | None]) -> float | None:
    clean = [value for value in values if value is not None]
    return min(clean) if clean else None


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if number != number else number


def _round(value: Any) -> float | None:
    number = _num(value)
    return None if number is None else round(number, 2)

