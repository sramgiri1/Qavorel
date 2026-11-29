"""Rule-based news relevance and materiality scoring."""

from __future__ import annotations

from typing import Any

from .catalyst_rules import rules_by_category
from .news_types import NormalizedNewsItem


def score_relevance(item: NormalizedNewsItem, company_name: str = "") -> float:
    score = 0.0
    title_summary = f"{item.title} {item.summary}".lower()
    ticker = item.ticker.upper()
    if ticker in item.normalized_symbols:
        score += 0.35
    if ticker.lower() in title_summary:
        score += 0.20
    company_tokens = [token.lower() for token in company_name.split() if len(token) >= 4][:3]
    if company_tokens and any(token in title_summary for token in company_tokens):
        score += 0.15
    if item.catalyst_categories:
        score += 0.15
    if item.publisher:
        score += 0.05
    if item.summary and len(item.summary) >= 40:
        score += 0.05
    if item.age_days is not None:
        if item.age_days <= 2:
            score += 0.10
        elif item.age_days <= 7:
            score += 0.05
        elif item.age_days > 30:
            score -= 0.15
    if "duplicate_story" in item.warnings:
        score -= 0.15
    return round(max(0.0, min(1.0, score)), 3)


def score_materiality(
    item: NormalizedNewsItem,
    rules: dict[str, Any],
    *,
    volume_confirmation: bool = False,
    breakout_confirmation: bool = False,
) -> float:
    by_category = rules_by_category(rules)
    if not item.catalyst_categories:
        return 0.0
    base = max(float(by_category.get(category, {}).get("materiality_default", 0.35)) for category in item.catalyst_categories)
    if item.manual_review_required:
        base += 0.08
    if item.age_days is not None and item.age_days <= 2:
        base += 0.08
    if volume_confirmation:
        base += 0.05
    if breakout_confirmation:
        base += 0.05
    if item.relevance_score < 0.35:
        base *= 0.65
    return round(max(0.0, min(1.0, base)), 3)

