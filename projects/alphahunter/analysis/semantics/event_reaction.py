"""Event and post-news reaction analysis."""

from __future__ import annotations

from typing import Any

from .decision_types import EventReactionAnalysis


EVENT_KEYWORDS = {
    "earnings": "earnings",
    "guidance": "guidance",
    "upgrade": "analyst_upgrade",
    "downgrade": "analyst_downgrade",
    "price target": "price_target_change",
    "fda": "FDA_or_regulatory",
    "lawsuit": "lawsuit_or_investigation",
    "investigation": "lawsuit_or_investigation",
    "offering": "offering_or_dilution",
    "dilution": "offering_or_dilution",
    "merger": "M&A",
    "acquisition": "M&A",
}


def analyze_event_reaction(news: dict[str, Any], quote: dict[str, Any] | None = None, ohlcv_rows: list[dict[str, Any]] | None = None, earnings_event: dict[str, Any] | None = None) -> EventReactionAnalysis:
    quote = quote or {}
    rows = ohlcv_rows or []
    headlines = news.get("top_headlines") or news.get("headlines") or []
    event_type = _event_type(headlines, earnings_event or {})
    recent = bool(event_type != "unknown" or (earnings_event or {}).get("report_date"))
    severe = int(_num(news.get("severe_negative_count")) or 0)
    negative = int(_num(news.get("negative_count")) or 0)
    positive = int(_num(news.get("positive_count")) or 0)
    event_result = "positive" if positive and not severe and positive >= negative else "negative" if severe or negative > positive else "mixed" if positive and negative else "unknown"
    reaction_return = _reaction_return(rows, quote)
    reaction_label = _reaction_label(reaction_return)
    risk = "none"
    action = "Clear"
    warnings: list[str] = []
    summary = "No recent event reaction risk detected."
    if severe:
        risk = "severe"
        action = "Severe Negative Catalyst"
        summary = "Severe negative catalyst evidence is active."
    elif recent and event_result == "positive" and reaction_label == "negative reaction":
        risk = "elevated"
        action = "Post-Event Reaction Risk"
        summary = "Positive event/news did not receive a positive price reaction; expectation or valuation risk is elevated."
    elif recent and event_result == "negative" and reaction_label == "negative reaction":
        risk = "severe"
        action = "Severe Negative Catalyst"
        summary = "Negative event/news and negative price reaction are aligned."
    elif recent and event_result == "negative" and reaction_label == "positive reaction":
        risk = "watch"
        action = "Manual Review Required"
        summary = "Negative event/news with positive reaction may be a relief rally; manual review required."
    elif recent and reaction_label == "unavailable":
        risk = "unavailable"
        action = "Manual Review Required"
        warnings.append("Post-event price reaction unavailable; do not label news clean.")
    elif recent and event_result in {"positive", "mixed"}:
        risk = "watch" if event_result == "mixed" else "none"
        action = "Mixed Catalyst" if event_result == "mixed" else "Positive Catalyst"
        summary = "Recent event/news requires context in trade action."
    evidence = [_headline_evidence(item) for item in headlines[:5] if isinstance(item, dict)]
    return EventReactionAnalysis(
        recent_event_detected=recent,
        event_type=event_type,
        event_date=str((earnings_event or {}).get("report_date") or "") or None,
        event_time=str((earnings_event or {}).get("report_time") or "") or None,
        event_result_label=event_result,
        price_reaction_label=reaction_label,
        reaction_return_1d=reaction_return,
        expectation_gap_label="expectation_risk" if action == "Post-Event Reaction Risk" else "none" if recent else "unknown",
        post_event_risk_label=risk,
        catalyst_action=action,
        summary=summary,
        evidence=evidence,
        warnings=warnings,
    )


def suppress_clean_news_label(news: dict[str, Any], reaction: EventReactionAnalysis) -> str:
    if reaction.post_event_risk_label in {"elevated", "severe", "unavailable"}:
        return reaction.catalyst_action
    gate = str(news.get("news_gate_status") or news.get("status") or "News Unavailable")
    if gate.lower() in {"passed", "checked"}:
        return "Clear"
    return gate


def _event_type(headlines: list[Any], earnings_event: dict[str, Any]) -> str:
    if earnings_event.get("report_date"):
        return "earnings"
    text = " ".join(str((item or {}).get("headline") or item) for item in headlines).lower()
    for key, label in EVENT_KEYWORDS.items():
        if key in text:
            return label
    return "unknown"


def _reaction_return(rows: list[dict[str, Any]], quote: dict[str, Any]) -> float | None:
    try:
        current = float(quote.get("current_price") or quote.get("regularMarketPrice"))
    except Exception:
        current = None
    closes = []
    for row in rows[-3:]:
        try:
            closes.append(float(row.get("close")))
        except Exception:
            continue
    if current is None or not closes:
        return None
    prev = closes[-1]
    if prev <= 0:
        return None
    return round(((current - prev) / prev) * 100, 2)


def _reaction_label(value: float | None) -> str:
    if value is None:
        return "unavailable"
    if value >= 1.0:
        return "positive reaction"
    if value <= -1.0:
        return "negative reaction"
    if abs(value) < 0.35:
        return "no reaction"
    return "mixed reaction"


def _headline_evidence(item: dict[str, Any]) -> dict[str, Any]:
    return {"headline": item.get("headline"), "source": item.get("source"), "published_at": item.get("published_at") or item.get("datetime"), "url": item.get("url")}


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
