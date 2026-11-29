"""News/catalyst normalization for ticker analysis."""

from __future__ import annotations

from typing import Any


def summarize_news(news: dict[str, Any]) -> dict[str, Any]:
    if not news or news.get("status") in {"disabled", "unavailable"}:
        return {
            "status": news.get("status", "unavailable") if isinstance(news, dict) else "unavailable",
            "news_gate_status": "unavailable",
            "news_impact_on_view": "News unavailable - manual review required.",
            "top_headlines": [],
            "provider": news.get("provider") if isinstance(news, dict) else "unavailable",
        }
    severe = int(news.get("severe_negative_count") or 0)
    negative = int(news.get("negative_count") or 0)
    positive = int(news.get("positive_count") or 0)
    impact = "Severe negative catalyst found - risk block for execution review." if severe else "Negative news risk present." if negative else "Positive catalyst tone present." if positive else "No severe negative catalyst found."
    return {
        "status": news.get("status"),
        "provider": news.get("provider"),
        "latest_news_checked": bool(news.get("latest_news_checked")),
        "news_gate_status": news.get("news_gate_status"),
        "top_headlines": list(news.get("headlines") or [])[:5],
        "positive_count": positive,
        "negative_count": negative,
        "severe_negative_count": severe,
        "mixed_count": int(news.get("mixed_count") or 0),
        "news_impact_on_view": impact,
    }

