"""Priority and severity scoring for Smart Alerts."""

from __future__ import annotations

from typing import Any


BASE_PRIORITY = {
    "high_score_new_entrant": 82,
    "strong_new_entrant": 64,
    "score_surge": 74,
    "rank_surge": 66,
    "breakout_confirmed": 78,
    "volume_surge": 62,
    "confirmed_watchlist_entry": 66,
    "upcoming_earnings_soon": 62,
    "risk_worsened": 70,
    "data_quality_issue": 60,
    "weak_outcome_detected": 68,
    "dropped_sharply": 62,
    "review_queue_priority": 72,
    "positive_catalyst_detected": 70,
    "risk_catalyst_detected": 74,
    "catalyst_plus_volume": 78,
    "catalyst_plus_breakout": 80,
    "manual_news_review_required": 66,
}

SEVERITY_RANK = {"info": 0, "watch": 1, "important": 2, "critical": 3}


def priority_score(alert_type: str, context: dict[str, Any], config: dict[str, Any]) -> float:
    score = float(BASE_PRIORITY.get(alert_type, 50))
    brain_score = _number(context.get("brain_v2_score")) or 0
    current_rank = _number(context.get("current_rank"))
    score_change = _number(context.get("score_change")) or 0
    rank_change = _number(context.get("rank_change")) or 0
    confidence = _number(context.get("confidence"))
    data_quality = _number(context.get("data_quality"))
    outcome = context.get("outcome_context") or {}
    days_until_earnings = _number(context.get("days_until_earnings"))
    risk_flags = context.get("risk_flags") or []
    flags = context.get("flags") or {}

    score += min(10.0, brain_score / 10.0)
    if current_rank and current_rank <= 10:
        score += 6
    if score_change > 0:
        score += min(8.0, score_change * 0.6)
    if rank_change > 0:
        score += min(5.0, rank_change * 0.35)
    if flags.get("breakout", {}).get("strong_breakout_candidate"):
        score += 5
    catalysts = context.get("catalysts") or []
    if catalysts:
        score += min(8.0, max(abs(_number(item.get("catalyst_score_impact")) or 0) + abs(_number(item.get("risk_score_impact")) or 0) for item in catalysts))
    if isinstance(days_until_earnings, (int, float)) and days_until_earnings <= config["thresholds"].get("upcoming_earnings_days", 7):
        score += max(0, 5 - days_until_earnings * 0.5)
    if confidence is not None and confidence < 0.65:
        score -= 5
    if data_quality is not None and data_quality < 0.65:
        score -= 5
    score -= min(10, len(risk_flags) * 2)
    if isinstance(outcome.get("current_return"), (int, float)) and outcome["current_return"] <= config["thresholds"].get("weak_outcome_return", -0.05):
        score += 4
    if isinstance(outcome.get("max_drawdown_since_selection"), (int, float)) and outcome["max_drawdown_since_selection"] <= config["thresholds"].get("severe_drawdown", -0.10):
        score += 4
    return round(max(0.0, min(100.0, score)), 2)


def severity_for_priority(priority: float, config: dict[str, Any]) -> str:
    thresholds = config.get("severity", {})
    if priority >= thresholds.get("critical_min_priority", 90):
        return "critical"
    if priority >= thresholds.get("important_min_priority", 75):
        return "important"
    if priority >= thresholds.get("watch_min_priority", 55):
        return "watch"
    return "info"


def severity_increased(previous: str | None, current: str) -> bool:
    return SEVERITY_RANK.get(current, 0) > SEVERITY_RANK.get(previous or "info", 0)


def sort_alerts(alerts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(alerts, key=lambda item: (SEVERITY_RANK.get(item.get("severity", "info"), 0), item.get("priority_score", 0)), reverse=True)


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None
