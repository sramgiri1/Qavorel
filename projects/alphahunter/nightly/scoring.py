"""Simple 0-100 MVP scoring for Qavorel nightly scanner candidates.

This operational scorer is distinct from the phase package in ``scoring/``.
Both emit records that can be normalized through
``projects.alphahunter.contracts.research_contracts``.
"""

from __future__ import annotations

from typing import Any

from projects.alphahunter.contracts.research_contracts import CONTRACT_VERSION


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def score_candidate(signals: dict[str, Any], tailwind: dict[str, Any], risk_penalty: float, confidence: float, config: dict[str, Any]) -> dict[str, Any]:
    growth = growth_score(signals)
    momentum = momentum_score(signals)
    volume = volume_score(signals, config)
    quality = quality_score(signals)
    tailwind_score = float(tailwind.get("score", 0))
    risk_penalty = clamp(risk_penalty, -float(config["scoring"]["risk_penalty_max"]), 0)
    raw = growth + momentum + volume + quality + tailwind_score + risk_penalty
    final = clamp(raw, 0, 100)
    return {
        "growth_score": growth,
        "momentum_score": momentum,
        "volume_score": volume,
        "quality_score": quality,
        "tailwind_score": tailwind_score,
        "risk_penalty": risk_penalty,
        "raw_score": round(raw, 2),
        "final_score": round(final, 2),
        "confidence": round(clamp(confidence, 0, 1), 3),
        "provider_quality_score": signals.get("provider_quality_score"),
        "provider_quality_band": signals.get("provider_quality_band"),
        "provider_sources": signals.get("provider_sources", {}),
        "provider_warnings": signals.get("provider_warnings", []),
        "provider_conflicts": signals.get("provider_conflicts", []),
        "contract_version": CONTRACT_VERSION,
        "score_source": "nightly_operational",
    }


def growth_score(signals: dict[str, Any]) -> float:
    revenue_growth = signals.get("revenue_growth")
    earnings_growth = signals.get("earnings_growth")
    if isinstance(revenue_growth, (int, float)):
        if revenue_growth < 0:
            return 0
        if revenue_growth < 0.10:
            return 5
        if revenue_growth < 0.25:
            return 12
        if revenue_growth < 0.40:
            return 18
        return 25
    if isinstance(earnings_growth, (int, float)):
        if earnings_growth < 0:
            return 0
        if earnings_growth < 0.20:
            return 5
        if earnings_growth < 0.50:
            return 10
        return 15
    return 8


def momentum_score(signals: dict[str, Any]) -> float:
    score = 0.0
    if signals.get("price_above_50dma") is True:
        score += 5
    if signals.get("price_above_200dma") is True:
        score += 7
    high_distance = signals.get("distance_from_52_week_high")
    if isinstance(high_distance, (int, float)):
        if high_distance >= -0.05:
            score += 6
        elif high_distance >= -0.10:
            score += 4
    if _positive(signals.get("price_return_3m")):
        score += 4
    if _positive(signals.get("price_return_6m")):
        score += 3
    return clamp(score, 0, 25)


def volume_score(signals: dict[str, Any], config: dict[str, Any]) -> float:
    score = 0.0
    relative_volume = signals.get("relative_volume_30d")
    if isinstance(relative_volume, (int, float)):
        if relative_volume > 2.0:
            score += 12
        elif relative_volume > 1.5:
            score += 8
        elif relative_volume > 1.2:
            score += 5
    if _positive(signals.get("dollar_volume_change_30d_vs_90d")):
        score += 4
    avg_dollar_volume = signals.get("average_dollar_volume_30d")
    if isinstance(avg_dollar_volume, (int, float)) and avg_dollar_volume >= config["min_avg_dollar_volume_30d"] * 2:
        score += 4
    return clamp(score, 0, 20)


def quality_score(signals: dict[str, Any]) -> float:
    score = 0.0
    if _positive(signals.get("profit_margin")):
        score += 3
    if _positive(signals.get("operating_margin")):
        score += 3
    if _positive(signals.get("free_cash_flow")) or _positive(signals.get("free_cash_flow_ttm")):
        score += 2
    debt_to_equity = signals.get("debt_to_equity")
    if debt_to_equity is None or (isinstance(debt_to_equity, (int, float)) and debt_to_equity <= 2.0):
        score += 2
    return clamp(score, 0, 10)


def _positive(value: Any) -> bool:
    return isinstance(value, (int, float)) and value > 0
