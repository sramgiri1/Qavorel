"""Quality scoring from local fundamental/provider cache fields."""

from __future__ import annotations

from typing import Any

from .core_watchlist_types import QualityScore


def score_quality(provider_data: dict[str, Any], config: dict[str, Any]) -> QualityScore:
    warnings: list[str] = []
    fcf = _float(provider_data.get("free_cash_flow_ttm") or provider_data.get("free_cash_flow"))
    earnings = _float(provider_data.get("earnings_growth") or provider_data.get("net_income") or provider_data.get("profit_margin"))
    revenue_growth = _float(provider_data.get("revenue_growth"))
    gross_margin = _float(provider_data.get("gross_margin"))
    operating_margin = _float(provider_data.get("operating_margin"))
    debt = _float(provider_data.get("debt_to_equity"))
    fields = [fcf, earnings, revenue_growth, gross_margin, operating_margin, debt]
    completeness = sum(1 for item in fields if item is not None) / len(fields)
    if completeness < 0.5:
        warnings.append("missing optional fundamentals")
    positive_fcf = fcf is not None and fcf > 0
    positive_earnings = earnings is not None and earnings > 0
    revenue_positive = revenue_growth is not None and revenue_growth > 0
    margin_stable = any(value is not None and value > 0 for value in [gross_margin, operating_margin])
    debt_control = debt is None or debt <= 2.5
    score = 0.0
    score += 25 if positive_fcf else 5 if fcf is None else 0
    score += 20 if positive_earnings else 5 if earnings is None else 0
    score += 15 if revenue_positive else 5 if revenue_growth is None else 0
    score += 15 if margin_stable else 5 if gross_margin is None and operating_margin is None else 0
    score += 15 if debt_control else 0
    score += completeness * 10
    return QualityScore(score=round(max(0.0, min(100.0, score)), 2), positive_free_cash_flow=positive_fcf if fcf is not None else None, positive_earnings=positive_earnings if earnings is not None else None, revenue_growth_positive=revenue_positive if revenue_growth is not None else None, margin_stability=margin_stable, debt_control=debt_control if debt is not None else None, data_completeness=round(completeness, 3), warnings=warnings)


def _float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
