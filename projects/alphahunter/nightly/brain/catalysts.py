"""Deterministic provider-backed catalyst flags for Brain v2."""

from __future__ import annotations

from typing import Any

KEYWORDS = {
    "recent_product_news": ["launch", "product", "platform", "release"],
    "recent_partnership_news": ["partnership", "collaboration", "alliance"],
    "recent_customer_win_news": ["customer", "contract", "selected by", "awarded"],
    "recent_guidance_news": ["guidance", "outlook", "raises", "raises forecast", "increases forecast"],
    "recent_analyst_upgrade": ["upgrade", "initiated", "coverage"],
    "recent_price_target_raise": ["price target"],
}


def detect_catalyst_flags(candidate: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    signals = candidate.get("signals", {})
    news_items = signals.get("recent_news") or []
    analyst_events = signals.get("analyst_events") or []
    text_items = [_item_text(item) for item in [*news_items, *analyst_events]]
    flags: dict[str, Any] = {
        "recent_news_available": bool(news_items),
        "recent_news_count_7d": len(news_items),
        "catalyst_data_unavailable": not bool(news_items or analyst_events),
    }
    all_text = " ".join(text_items).lower()
    for flag, keywords in KEYWORDS.items():
        flags[flag] = any(keyword in all_text for keyword in keywords)
    return flags


def catalyst_score(flags: dict[str, Any], earnings_flags: dict[str, Any]) -> tuple[float, list[str]]:
    score = 0.0
    notes = []
    if earnings_flags.get("upcoming_earnings_within_14d"):
        score += 2
        notes.append("upcoming_earnings")
    if earnings_flags.get("recent_earnings_within_7d"):
        score += 3
        notes.append("recent_earnings")
    if any(flags.get(name) for name in ["recent_product_news", "recent_partnership_news", "recent_customer_win_news", "recent_guidance_news"]):
        score += 3
        notes.append("recent_company_catalyst")
    if flags.get("recent_analyst_upgrade") or flags.get("recent_price_target_raise"):
        score += 3
        notes.append("recent_analyst_event")
    if flags.get("catalyst_data_unavailable") and score == 0:
        score = 2
        notes.append("neutral_catalyst_points_missing_data")
    return min(score, 10.0), notes


def m14_catalyst_metadata(candidate: dict[str, Any], catalysts_by_ticker: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Return M14 catalyst metadata that Brain v2 can attach without reranking."""
    ticker = str(candidate.get("ticker", "")).upper()
    catalysts = catalysts_by_ticker.get(ticker, [])
    positive = [item for item in catalysts if (item.get("catalyst_score_impact") or 0) > 0]
    risk = [item for item in catalysts if (item.get("risk_score_impact") or 0) < 0]
    categories = sorted({str(item.get("category")) for item in catalysts if item.get("category")})
    top_titles = [str(item.get("title") or "") for item in catalysts[:3] if item.get("title")]
    providers = sorted({str(item.get("source_provider")) for item in catalysts if item.get("source_provider")})
    return {
        "catalyst_categories": categories,
        "catalyst_score_impact": round(sum(float(item.get("catalyst_score_impact") or 0) for item in positive), 2),
        "risk_catalyst_penalty": round(sum(float(item.get("risk_score_impact") or 0) for item in risk), 2),
        "news_manual_review_required": any(bool(item.get("manual_review_required")) for item in catalysts),
        "top_news_titles": top_titles,
        "news_source_providers": providers,
    }


def _item_text(item: Any) -> str:
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        return " ".join(str(item.get(key, "")) for key in ["title", "headline", "summary", "description", "event"])
    return ""
