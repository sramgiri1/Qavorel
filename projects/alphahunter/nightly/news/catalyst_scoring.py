"""Lightweight catalyst score impact calculation."""

from __future__ import annotations

from typing import Any

from .news_types import NormalizedNewsItem


POSITIVE_BASE = {
    "customer_win_contract": 4.5,
    "guidance_positive": 6.0,
    "earnings_positive": 4.5,
    "analyst_positive": 2.5,
    "ai_datacenter": 3.5,
    "defense_contract": 3.5,
    "product_launch": 2.0,
    "partnership": 2.0,
    "mna": 2.0,
    "healthcare_regulatory": 2.5,
}

RISK_BASE = {
    "guidance_negative": -6.0,
    "earnings_negative": -4.5,
    "financing_dilution_risk": -4.5,
    "legal_regulatory_risk": -6.0,
    "management_change": -3.0,
    "cybersecurity": -3.5,
    "analyst_negative": -2.5,
}


def score_catalyst(
    item: NormalizedNewsItem,
    scoring_config: dict[str, Any],
    *,
    volume_confirmation: bool = False,
    breakout_confirmation: bool = False,
) -> tuple[float, float]:
    positive = max([POSITIVE_BASE.get(category, 0.0) for category in item.catalyst_categories] or [0.0])
    risk = min([RISK_BASE.get(category, 0.0) for category in item.catalyst_categories] or [0.0])
    if item.age_days is not None and item.age_days <= 2:
        if positive:
            positive += float(scoring_config.get("freshness_bonus_max", 2)) * 0.5
        risk -= float(scoring_config.get("freshness_bonus_max", 2)) * 0.25 if risk else 0.0
    if volume_confirmation and positive:
        positive += float(scoring_config.get("volume_confirmation_bonus", 2))
    if breakout_confirmation and positive:
        positive += float(scoring_config.get("breakout_confirmation_bonus", 2))
    if item.manual_review_required and risk:
        risk -= float(scoring_config.get("manual_review_bonus", 1))
    relevance_factor = max(0.35, item.relevance_score)
    materiality_factor = max(0.40, item.materiality_score)
    if item.sentiment_label == "mixed":
        positive *= 0.75
        risk *= 0.75
    positive = positive * relevance_factor * materiality_factor
    risk = risk * relevance_factor * materiality_factor
    max_positive = float(scoring_config.get("max_catalyst_score", 10))
    max_risk = float(scoring_config.get("max_catalyst_score", 10))
    return round(max(0.0, min(max_positive, positive)), 2), round(min(0.0, max(-max_risk, risk)), 2)
