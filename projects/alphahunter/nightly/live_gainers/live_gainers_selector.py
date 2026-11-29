"""Rank and select live gainer candidates."""

from __future__ import annotations

from typing import Any

from .live_gainers_types import LiveGainerCandidate


def score_gainer(item: LiveGainerCandidate) -> float:
    pct_score = min(100.0, max(0.0, float(item.percent_change or 0) * 4.0))
    rv_score = min(100.0, max(0.0, float(item.relative_volume or 0) * 30.0))
    dollar_score = min(100.0, max(0.0, float(item.dollar_volume or 0) / 50_000_000.0))
    freshness_score = 100.0 if item.freshness_status == "live" else 65.0 if item.freshness_status == "cache" else 35.0
    catalyst_score = 85.0 if item.catalyst_headline else 45.0
    return round(pct_score * 0.30 + rv_score * 0.20 + dollar_score * 0.15 + pct_score * 0.15 + catalyst_score * 0.10 + freshness_score * 0.10, 2)


def apply_gainer_filters(rows: list[LiveGainerCandidate], *, min_price: float, min_dollar_volume: float) -> tuple[list[LiveGainerCandidate], list[dict[str, Any]]]:
    accepted: list[LiveGainerCandidate] = []
    diagnostics: list[dict[str, Any]] = []
    for item in rows:
        reasons: list[str] = []
        if item.current_price is None or item.current_price < min_price:
            reasons.append("below_min_price")
        if item.dollar_volume is None or item.dollar_volume < min_dollar_volume:
            reasons.append("below_min_dollar_volume")
        if item.percent_change is None:
            reasons.append("missing_percent_change")
        elif item.percent_change <= 0:
            reasons.append("not_positive_gainer")
        if reasons:
            item.errors.extend(reasons)
            diagnostics.append({"ticker": item.ticker, "status": "excluded", "reasons": reasons})
            continue
        item.eligible_for_market_movers = True
        item.eligible_for_sp500_movers = bool(item.sp500_member)
        item.eligible_for_emerging_review = True
        accepted.append(item)
    return accepted, diagnostics


def select_gainers(rows: list[LiveGainerCandidate], *, market_count: int = 25, sp500_count: int = 25) -> dict[str, list[LiveGainerCandidate]]:
    ranked = sorted(rows, key=lambda item: (score_gainer(item), item.percent_change or 0), reverse=True)
    market = ranked[:market_count]
    sp500 = [item for item in ranked if item.sp500_member][:sp500_count]
    return {"market_gainers": market, "sp500_gainers": sp500, "ranked": ranked}
