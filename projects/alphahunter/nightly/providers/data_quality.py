"""Data quality scoring for nightly provider outputs."""

from __future__ import annotations

from typing import Any

from .provider_types import DataQualitySummary, TickerData


def evaluate_data_quality(ticker_data: TickerData, provider_config: dict[str, Any], *, provider_failures: list[str] | None = None, fallback_used: bool = False, conflicts: list[Any] | None = None) -> DataQualitySummary:
    provider_failures = provider_failures or []
    conflicts = conflicts or []
    quality_config = provider_config.get("data_quality", {})
    validation_config = provider_config.get("validation", {})
    required = quality_config.get("minimum_required_fields", ["ticker", "latest_price", "price_history", "average_dollar_volume_30d"])
    missing = set(ticker_data.missing_fields)
    if not ticker_data.ticker:
        missing.add("ticker")
    if ticker_data.latest_price is None:
        missing.add("latest_price")
    if not ticker_data.price_history:
        missing.add("price_history")
    if ticker_data.market_cap is None:
        missing.add("market_cap")
    if ticker_data.average_dollar_volume_30d is None and ticker_data.average_volume is None:
        missing.add("average_dollar_volume_30d")
    fundamentals = ["revenue_growth", "earnings_growth", "gross_margin", "operating_margin", "profit_margin", "free_cash_flow", "free_cash_flow_ttm", "debt_to_equity", "return_on_equity"]
    if not any(getattr(ticker_data, field) is not None for field in fundamentals):
        missing.add("fundamentals")
    if ticker_data.revenue_growth is None:
        missing.add("revenue_growth")
    if ticker_data.free_cash_flow is None and ticker_data.free_cash_flow_ttm is None:
        missing.add("free_cash_flow")
    if ticker_data.debt_to_equity is None:
        missing.add("debt_to_equity")
    if not ticker_data.sector or not ticker_data.industry:
        missing.add("sector_or_industry")
    minimum_days = int(validation_config.get("minimum_price_history_days", quality_config.get("minimum_price_history_days", 120)))
    if len(ticker_data.price_history) < minimum_days:
        missing.add("price_history")

    score = 1.0
    penalties = {
        "latest_price": 0.40,
        "price_history": 0.30,
        "average_dollar_volume_30d": 0.10,
        "market_cap": 0.10,
        "fundamentals": 0.15,
        "revenue_growth": 0.10,
        "free_cash_flow": 0.05,
        "debt_to_equity": 0.05,
        "sector_or_industry": 0.05,
    }
    for field in required:
        if field in missing:
            score -= penalties.get(field, 0.12)
    if "fundamentals" in missing:
        score -= penalties["fundamentals"]
    for field in ["market_cap", "sector_or_industry", "revenue_growth", "free_cash_flow", "debt_to_equity"]:
        if field in missing:
            score -= penalties[field]
    if fallback_used:
        score -= 0.05
    providers = {source.get("provider") for source in ticker_data.provider_sources.values() if isinstance(source, dict)}
    if "fmp" not in providers and any(field in ticker_data.provider_sources for field in fundamentals):
        score -= 0.05
    else:
        if "fmp" in providers and ticker_data.revenue_growth is not None:
            score += 0.03
        if "fmp" in providers and (ticker_data.free_cash_flow is not None or ticker_data.free_cash_flow_ttm is not None):
            score += 0.02
        if "fmp" in providers and ticker_data.debt_to_equity is not None:
            score += 0.02
    if "earnings_date" in missing or (ticker_data.earnings_date is None and ticker_data.upcoming_earnings_date is None):
        score -= 0.02
    score -= min(0.20, 0.05 * len(provider_failures))
    high_conflicts = sum(1 for conflict in ticker_data.provider_conflicts if conflict.get("severity") == "high")
    score -= min(0.30, 0.10 * (high_conflicts or len(conflicts)))
    if any("cache_hit" in warning for warning in ticker_data.warnings):
        score -= 0.02
    score = max(0.0, min(1.0, score))
    band = "high" if score >= 0.85 else "medium" if score >= 0.65 else "low" if score >= 0.40 else "very_low"
    return DataQualitySummary(
        quality_score=round(score, 3),
        quality_band=band,
        missing_fields=sorted(missing),
        warning_fields=sorted(set(ticker_data.warnings)),
        provider_conflicts=conflicts,
        confidence_adjustment=round(score - 1.0, 3),
        notes=["fallback provider used"] if fallback_used else [],
    )
