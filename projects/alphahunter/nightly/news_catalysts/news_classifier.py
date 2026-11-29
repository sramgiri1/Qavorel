"""Rules-based news catalyst classifier."""

from __future__ import annotations

from dataclasses import dataclass

from .news_types import NewsCatalystEvent


@dataclass
class Classification:
    category: str
    sentiment_label: str
    severity: str
    relevance_score: int
    confidence: str
    manual_review_required: bool = False


POSITIVE_RULES: list[tuple[str, str, str]] = [
    ("guidance raised", "guidance_raise", "high"),
    ("raises guidance", "guidance_raise", "high"),
    ("raised outlook", "guidance_raise", "high"),
    ("earnings beat", "earnings_beat", "high"),
    ("beats estimates", "earnings_beat", "high"),
    ("buyback", "buyback", "medium"),
    ("share repurchase", "buyback", "medium"),
    ("dividend increase", "dividend_increase", "medium"),
    ("major contract", "major_contract", "medium"),
    ("contract win", "major_contract", "medium"),
    ("product launch", "product_launch", "medium"),
    ("regulatory approval", "regulatory_approval", "high"),
    ("analyst upgrade", "analyst_upgrade", "medium"),
    ("upgraded", "analyst_upgrade", "medium"),
    ("price target raised", "price_target_raise", "medium"),
    ("partnership", "partnership", "medium"),
    ("strategic investment", "strategic_investment", "medium"),
    ("acquisition", "acquisition", "medium"),
    ("insider purchase", "insider_purchase", "medium"),
]

NEGATIVE_RULES: list[tuple[str, str, str]] = [
    ("public offering", "dilution", "severe"),
    ("secondary offering", "dilution", "severe"),
    ("stock offering", "dilution", "severe"),
    ("share offering", "dilution", "severe"),
    ("offering", "dilution", "severe"),
    ("convertible notes", "dilution", "high"),
    ("dilution", "dilution", "severe"),
    ("guidance cut", "guidance_cut", "severe"),
    ("cuts guidance", "guidance_cut", "severe"),
    ("lowers guidance", "guidance_cut", "severe"),
    ("lowered outlook", "guidance_cut", "high"),
    ("earnings miss", "earnings_miss", "high"),
    ("misses estimates", "earnings_miss", "high"),
    ("going concern", "going_concern", "severe"),
    ("bankruptcy", "bankruptcy", "severe"),
    ("default", "debt_distress", "severe"),
    ("sec investigation", "fraud_investigation", "severe"),
    ("doj investigation", "fraud_investigation", "severe"),
    ("fraud", "fraud_investigation", "severe"),
    ("class action", "lawsuit", "high"),
    ("lawsuit", "lawsuit", "medium"),
    ("regulatory warning", "regulatory_warning", "high"),
    ("downgrade", "analyst_downgrade", "high"),
    ("analyst downgrade", "analyst_downgrade", "high"),
    ("downgraded", "analyst_downgrade", "high"),
    ("price target cut", "price_target_cut", "medium"),
    ("ceo resigns", "management_change", "high"),
    ("cfo resigns", "management_change", "high"),
    ("resigns", "management_change", "high"),
    ("resignation", "management_change", "high"),
    ("restatement", "accounting_restatement", "severe"),
    ("accounting issue", "accounting_restatement", "high"),
    ("cybersecurity breach", "cybersecurity_breach", "severe"),
    ("data breach", "cybersecurity_breach", "high"),
    ("recall", "product_recall", "high"),
    ("contract loss", "contract_loss", "high"),
]

UNCERTAIN_RULES: list[tuple[str, str]] = [
    ("merger rumor", "merger_rumor"),
    ("rumor", "rumor"),
    ("activist", "activist"),
    ("restructuring", "restructuring"),
    ("layoffs", "layoffs"),
    ("strategic alternatives", "strategic_alternatives"),
    ("tariff", "macro_sensitive"),
    ("geopolitical", "macro_sensitive"),
    ("mixed earnings", "mixed_earnings"),
    ("volatility", "unclear_volatility"),
    ("short report", "short_report"),
]


def classify_event(event: NewsCatalystEvent) -> NewsCatalystEvent:
    text = f"{event.headline} {event.summary}".lower()
    result = classify_text(text)
    event.category = result.category
    provider_sentiment = event.sentiment_label if event.sentiment_label in {"positive", "negative", "neutral"} else ""
    if result.category == "general_news" and provider_sentiment:
        event.sentiment_label = provider_sentiment
    else:
        event.sentiment_label = result.sentiment_label
    event.severity = result.severity
    event.relevance_score = max(int(event.relevance_score or 0), result.relevance_score)
    event.confidence = result.confidence
    event.material = result.relevance_score >= 50 or result.severity in {"medium", "high", "severe"}
    event.manual_review_required = bool(result.manual_review_required)
    if result.manual_review_required:
        event.warnings.append("manual_review_required")
    return event


def classify_text(text: str) -> Classification:
    lower = text.lower()
    for needle, category, severity in NEGATIVE_RULES:
        if needle in lower:
            score = 95 if severity == "severe" else 82 if severity == "high" else 68
            return Classification(category, "negative", severity, score, "high")
    for needle, category, severity in POSITIVE_RULES:
        if needle in lower:
            score = 86 if severity == "high" else 72
            return Classification(category, "positive", severity, score, "high")
    for needle, category in UNCERTAIN_RULES:
        if needle in lower:
            return Classification(category, "uncertain", "medium", 60, "medium", manual_review_required=True)
    if not lower.strip():
        return Classification("unclassified", "uncertain", "medium", 0, "low", manual_review_required=True)
    return Classification("general_news", "neutral", "low", 35, "low")
