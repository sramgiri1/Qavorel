"""Risk flags and confidence adjustments for nightly scanner candidates."""

from __future__ import annotations

from typing import Any


def build_risk_flags(signals: dict[str, Any], config: dict[str, Any], fetch_warnings: list[str] | None = None) -> tuple[list[str], list[str], float, float]:
    flags: list[str] = []
    missing: list[str] = []
    penalty = 0.0
    confidence = 1.0
    fetch_warnings = fetch_warnings or []

    if signals.get("price_above_200dma") is False:
        flags.append("price_below_200dma")
        penalty -= 5
    if _lt(signals.get("price_return_1m"), 0):
        flags.append("negative_1m_momentum")
        penalty -= 2
    if _lt(signals.get("distance_from_52_week_high"), -0.30):
        flags.append("far_below_52_week_high")
        penalty -= 4
    if _lt(signals.get("average_dollar_volume_30d"), config["min_avg_dollar_volume_30d"]):
        flags.append("low_liquidity")
        penalty -= 6
    if signals.get("market_cap") is None:
        flags.append("missing_market_cap")
        missing.append("market_cap")
        confidence -= 0.10
    elif _lt(signals["market_cap"], config["min_market_cap"]):
        flags.append("market_cap_too_small")
    elif _gt(signals["market_cap"], config["max_market_cap"]):
        flags.append("market_cap_too_large")
    if signals.get("free_cash_flow") is not None and _lt(signals["free_cash_flow"], 0):
        flags.append("negative_free_cash_flow")
        penalty -= 3
    if signals.get("debt_to_equity") is not None and _gt(signals["debt_to_equity"], 2.0):
        flags.append("high_debt_to_equity")
        penalty -= 4
    if signals.get("price_history_days", 0) < 120:
        flags.append("insufficient_price_history")
        penalty -= 5
        confidence -= 0.20
    if not any(signals.get(field) is not None for field in ["revenue_growth", "earnings_growth", "gross_margin", "operating_margin", "profit_margin", "return_on_equity"]):
        flags.append("missing_fundamentals")
        missing.append("fundamentals")
        confidence -= 0.15
    if not signals.get("sector") or not signals.get("industry"):
        missing.append("sector_or_industry")
        confidence -= 0.05
    if signals.get("average_volume_30d") is None:
        missing.append("volume_metrics")
        confidence -= 0.10
    if fetch_warnings:
        flags.append("partial_data_fetch_warning")
        confidence -= 0.20
    if flags:
        penalty -= min(8, max(0, len(fetch_warnings) * 2))

    return sorted(set(flags)), sorted(set(missing)), max(-20.0, penalty), max(0.0, min(1.0, confidence))


def _lt(value: Any, threshold: float) -> bool:
    return isinstance(value, (int, float)) and value < threshold


def _gt(value: Any, threshold: float) -> bool:
    return isinstance(value, (int, float)) and value > threshold

