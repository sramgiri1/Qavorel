"""Liquidity scoring for Core 50 candidates."""

from __future__ import annotations

from statistics import median
from typing import Any

from .core_watchlist_types import LiquidityScore


def score_liquidity(price_history: list[dict[str, Any]], config: dict[str, Any]) -> LiquidityScore:
    rows = [_row(row) for row in price_history]
    rows = [row for row in rows if row["close"] is not None and row["volume"] is not None]
    warnings: list[str] = []
    if len(rows) < 20:
        return LiquidityScore(score=0.0, warnings=["insufficient local OHLCV for liquidity scoring"])
    dollar = [row["close"] * row["volume"] for row in rows]
    vols = [row["volume"] for row in rows]
    med63 = median(dollar[-63:]) if len(dollar) >= 20 else None
    med252 = median(dollar[-252:]) if len(dollar) >= 20 else med63
    avg63 = sum(vols[-63:]) / min(len(vols), 63)
    avg20 = sum(vols[-20:]) / min(len(vols), 20)
    avg_prev63 = sum(vols[-83:-20]) / 63 if len(vols) >= 83 else avg63
    rel20 = avg20 / avg_prev63 if avg_prev63 else None
    consistency = _volume_consistency(vols[-63:])
    spike = bool(vols and avg63 and vols[-1] > avg63 * 4)
    eligibility = config.get("eligibility", {}) if isinstance(config.get("eligibility"), dict) else {}
    score = 0.0
    score += _threshold_score(med63, eligibility.get("minimum_median_dollar_volume_63d", 250_000_000)) * 40
    score += _threshold_score(med252, eligibility.get("minimum_median_dollar_volume_252d", 150_000_000)) * 25
    score += _threshold_score(avg63, eligibility.get("minimum_average_daily_volume_63d", 1_500_000)) * 15
    score += min(1.0, consistency) * 10
    score += (0.5 if spike else 1.0) * 10
    if spike:
        warnings.append("one-day volume spike detected; reliability score capped")
    return LiquidityScore(score=round(max(0.0, min(100.0, score)), 2), median_dollar_volume_63d=med63, median_dollar_volume_252d=med252, average_volume_63d=avg63, relative_volume_20d=rel20, volume_trend_20d_vs_63d=rel20, abnormal_volume_spike_flag=spike, warnings=warnings)


def _row(row: dict[str, Any]) -> dict[str, float | None]:
    close = row.get("adjusted_close") if row.get("adjusted_close") is not None else row.get("close")
    return {"close": _float(close), "volume": _float(row.get("volume"))}


def _float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _threshold_score(value: float | None, threshold: float) -> float:
    if value is None or threshold <= 0:
        return 0.0
    return max(0.0, min(1.0, value / threshold))


def _volume_consistency(volumes: list[float]) -> float:
    if len(volumes) < 5:
        return 0.0
    avg = sum(volumes) / len(volumes)
    if avg <= 0:
        return 0.0
    variance = sum((volume - avg) ** 2 for volume in volumes) / len(volumes)
    coefficient = (variance ** 0.5) / avg
    return max(0.0, min(1.0, 1.0 - coefficient))
