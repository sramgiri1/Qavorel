"""Deterministic catalyst classification from normalized news text."""

from __future__ import annotations

from typing import Any

from .news_types import NormalizedNewsItem


def classify_news_items(items: list[NormalizedNewsItem], rules: dict[str, Any]) -> list[NormalizedNewsItem]:
    return [classify_news_item(item, rules) for item in items]


def classify_news_item(item: NormalizedNewsItem, rules: dict[str, Any]) -> NormalizedNewsItem:
    text = f"{item.title} {item.summary}".lower()
    positive = 0
    negative = 0
    neutral = 0
    for rule in rules.get("categories", []):
        if not isinstance(rule, dict):
            continue
        matches = _matches(text, rule.get("keyword_patterns", []))
        if not matches:
            continue
        category = str(rule.get("category_name"))
        if category not in item.catalyst_categories:
            item.catalyst_categories.append(category)
        if bool(rule.get("risk_flag")) and category not in item.risk_categories:
            item.risk_categories.append(category)
        for keyword in matches:
            if keyword not in item.matched_keywords:
                item.matched_keywords.append(keyword)
        if rule.get("manual_review_required"):
            item.manual_review_required = True
        label = str(rule.get("positive_or_negative_or_neutral") or "neutral").lower()
        if label == "positive":
            positive += 1
        elif label == "negative":
            negative += 1
        else:
            neutral += 1
    item.sentiment_label = _sentiment(positive, negative, neutral)
    return item


def _matches(text: str, patterns: list[Any]) -> list[str]:
    output: list[str] = []
    padded = f" {text} "
    for pattern in patterns:
        keyword = str(pattern).lower().strip()
        if not keyword:
            continue
        if " " in keyword or "-" in keyword:
            if keyword in text:
                output.append(keyword)
        elif f" {keyword} " in padded or text.startswith(f"{keyword} ") or text.endswith(f" {keyword}"):
            output.append(keyword)
    return output


def _sentiment(positive: int, negative: int, neutral: int) -> str:
    if positive and negative:
        return "mixed"
    if negative:
        return "negative"
    if positive:
        return "positive"
    if neutral:
        return "neutral"
    return "unknown"

