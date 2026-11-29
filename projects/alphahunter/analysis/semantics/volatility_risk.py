"""Volatility and beta risk labels."""

from __future__ import annotations

from math import sqrt
from typing import Any

from .decision_types import VolatilityRiskProfile


def build_volatility_profile(candidate: dict[str, Any], rows: list[dict[str, Any]] | None = None) -> VolatilityRiskProfile:
    current = _num(candidate.get("current_price") or candidate.get("final_quote_price"))
    atr = _num(candidate.get("atr_14") or candidate.get("atr"))
    beta = _num(candidate.get("beta") or candidate.get("raw_beta"))
    atr_pct = round((atr / current) * 100, 2) if atr and current else None
    vol20 = _realized_vol(rows or [], 20)
    vol60 = _realized_vol(rows or [], 60)
    warnings: list[str] = []
    high_beta = "Unknown"
    if beta is not None:
        high_beta = "High Beta" if beta > 2 else "Elevated Beta" if beta > 1.4 else "Normal Beta"
    label = "Unknown"
    if atr_pct is not None:
        label = "Extreme Volatility" if atr_pct >= 8 else "High Volatility" if atr_pct >= 5 else "Normal Volatility" if atr_pct >= 1.5 else "Low Volatility"
    if beta is not None and beta > 2:
        label = "High Volatility" if label in {"Unknown", "Normal Volatility"} else label
        warnings.append("Beta above 2; market/sector sensitivity is elevated.")
    if label in {"High Volatility", "Extreme Volatility"}:
        warnings.append("High volatility requires wider rounding and stronger R/R for execution readiness.")
    return VolatilityRiskProfile(
        beta=beta,
        beta_source="fundamentals/provider" if beta is not None else "unavailable",
        atr_percent=atr_pct,
        realized_volatility_20d=vol20,
        realized_volatility_60d=vol60,
        high_beta_label=high_beta,
        volatility_risk_label=label,
        precision_rounding_mode="high_volatility" if label in {"High Volatility", "Extreme Volatility"} else "normal",
        market_sensitivity_note="Market/sector sensitivity elevated." if warnings else "Volatility risk normal or unavailable.",
        warnings=warnings,
    )


def _realized_vol(rows: list[dict[str, Any]], lookback: int) -> float | None:
    closes = []
    for row in rows[-lookback - 1 :]:
        try:
            closes.append(float(row.get("close")))
        except Exception:
            continue
    if len(closes) < 3:
        return None
    returns = [(cur / prev) - 1 for prev, cur in zip(closes, closes[1:]) if prev > 0]
    if not returns:
        return None
    mean = sum(returns) / len(returns)
    variance = sum((value - mean) ** 2 for value in returns) / len(returns)
    return round(sqrt(variance) * sqrt(252) * 100, 2)


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
