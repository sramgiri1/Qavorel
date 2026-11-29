"""Deterministic Smart Alert rules."""

from __future__ import annotations

from typing import Any

from .alert_priority import priority_score, severity_for_priority


RULE_ORDER = [
    "high_score_new_entrant",
    "strong_new_entrant",
    "score_surge",
    "rank_surge",
    "breakout_confirmed",
    "volume_surge",
    "confirmed_watchlist_entry",
    "upcoming_earnings_soon",
    "risk_worsened",
    "data_quality_issue",
    "weak_outcome_detected",
    "dropped_sharply",
    "review_queue_priority",
    "positive_catalyst_detected",
    "risk_catalyst_detected",
    "catalyst_plus_volume",
    "catalyst_plus_breakout",
    "manual_news_review_required",
]

ALERT_TITLES = {
    "high_score_new_entrant": "New high-score entrant",
    "strong_new_entrant": "Strong new entrant",
    "score_surge": "Score surge",
    "rank_surge": "Rank surge",
    "breakout_confirmed": "Breakout watch with volume confirmation",
    "volume_surge": "Volume surge",
    "confirmed_watchlist_entry": "Confirmed watchlist entry",
    "upcoming_earnings_soon": "Upcoming earnings window",
    "risk_worsened": "Risk worsened",
    "data_quality_issue": "Data quality issue",
    "weak_outcome_detected": "Weak outcome detected",
    "dropped_sharply": "Dropped sharply from Top 25",
    "review_queue_priority": "Review queue priority",
    "positive_catalyst_detected": "Positive catalyst detected",
    "risk_catalyst_detected": "Risk catalyst detected",
    "catalyst_plus_volume": "Catalyst with volume confirmation",
    "catalyst_plus_breakout": "Catalyst with breakout confirmation",
    "manual_news_review_required": "Manual news review required",
}


def run_alert_rules(contexts: list[dict[str, Any]], config: dict[str, Any], generated_at: str) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    for context in contexts:
        for alert_type in RULE_ORDER:
            reason = _rule_reason(alert_type, context, config)
            if reason:
                alerts.append(_alert(alert_type, context, reason, config, generated_at))
    return alerts


def _rule_reason(alert_type: str, context: dict[str, Any], config: dict[str, Any]) -> str | None:
    thresholds = config.get("thresholds", {})
    buckets = set(context.get("bucket_names") or [])
    score = _number(context.get("brain_v2_score")) or 0
    score_change = _number(context.get("score_change")) or 0
    rank_change = _number(context.get("rank_change")) or 0
    rank = _number(context.get("current_rank"))
    previous_rank = _number(context.get("previous_rank"))
    rel_volume = _number(context.get("relative_volume_30d")) or 0
    flags = context.get("flags") or {}
    outcome = context.get("outcome_context") or {}
    risk_flags = context.get("risk_flags") or []
    catalysts = context.get("catalysts") or []
    data_quality = _number(context.get("data_quality"))
    confidence_change = _number(context.get("confidence_change")) or 0
    data_quality_change = _number(context.get("data_quality_change")) or 0
    days_until_earnings = _number(context.get("days_until_earnings"))

    if alert_type == "high_score_new_entrant":
        if "new_entrants" in buckets and score >= thresholds.get("high_score_new_entrant", 80):
            return "New entrant with Brain v2 score above configured high-score threshold."
    if alert_type == "strong_new_entrant":
        if "new_entrants" in buckets and thresholds.get("strong_score_new_entrant", 70) <= score < thresholds.get("high_score_new_entrant", 80):
            return "New entrant with Brain v2 score above configured strong-score threshold."
    if alert_type == "score_surge":
        if score_change >= thresholds.get("moderate_score_surge_points", 5):
            return "Brain v2 score increased materially versus prior run."
    if alert_type == "rank_surge":
        if rank_change >= thresholds.get("rank_jump_positions", 10):
            return "Rank improved materially versus prior run."
    if alert_type == "breakout_confirmed":
        breakout = flags.get("breakout", {})
        if breakout.get("strong_breakout_candidate") or ("breakout_watch" in buckets and rel_volume >= thresholds.get("strong_breakout_relative_volume", 2.0)):
            return "Breakout watch conditions appeared with volume confirmation."
    if alert_type == "volume_surge":
        volume = flags.get("volume", {})
        if rel_volume >= thresholds.get("volume_surge_relative_volume", 2.0) or ("volume_surge_watch" in buckets and volume.get("relative_volume_extreme")):
            return "Relative volume reached the configured alert threshold."
    if alert_type == "confirmed_watchlist_entry":
        if "confirmed_watchlist" in buckets:
            return "Candidate has appeared repeatedly and remains above score/confidence thresholds."
    if alert_type == "upcoming_earnings_soon":
        if "upcoming_earnings_watch" in buckets or (isinstance(days_until_earnings, (int, float)) and days_until_earnings <= thresholds.get("upcoming_earnings_days", 7)):
            return "Earnings event is within configured alert window."
    if alert_type == "risk_worsened":
        high_risk = "high_risk" in buckets
        confidence_drop = confidence_change <= -thresholds.get("confidence_drop_points", 0.15)
        quality_drop = data_quality_change <= -thresholds.get("data_quality_drop_points", 0.15)
        risk_count_high = len(risk_flags) >= thresholds.get("risk_flag_count_high", 3)
        if high_risk or confidence_drop or quality_drop or risk_count_high:
            return "Risk profile worsened or candidate entered High Risk bucket."
    if alert_type == "data_quality_issue":
        provider_conflicts = context.get("provider_conflicts") or []
        missing = set(context.get("missing_data") or [])
        if "data_issue_candidates" in buckets or provider_conflicts or (data_quality is not None and data_quality < 0.65) or ("missing_fundamentals" in missing and score >= 70):
            return "Data quality or missing-field issue deserves review."
    if alert_type == "weak_outcome_detected":
        current_return = outcome.get("current_return")
        drawdown = outcome.get("max_drawdown_since_selection")
        if "weak_outcome_candidates" in buckets or (isinstance(current_return, (int, float)) and current_return <= thresholds.get("weak_outcome_return", -0.05)) or (isinstance(drawdown, (int, float)) and drawdown <= thresholds.get("severe_drawdown", -0.10)):
            return "Tracked outcome is below the configured threshold after prior selection."
    if alert_type == "dropped_sharply":
        dropped = "dropped_from_top_25" in buckets or context.get("dropped_from_top_25")
        sharp = (previous_rank is not None and previous_rank <= 10) or score_change <= -thresholds.get("moderate_score_surge_points", 5) or context.get("dropped_reason") not in (None, "unknown")
        if dropped and sharp:
            return "Candidate dropped from the Top 25 with material rank, score, risk, or data context."
    if alert_type == "review_queue_priority":
        review_priority = _number(context.get("review_queue_priority"))
        if review_priority is not None and review_priority >= thresholds.get("watch_min_priority", 55):
            return "Candidate appears near the top of the triage review queue."
        if rank and rank <= 5 and context.get("in_review_queue"):
            return "Candidate appears near the top of the triage review queue."
    if alert_type == "positive_catalyst_detected":
        if _positive_catalysts(catalysts):
            return "High-relevance positive catalyst detected for a Top 25 or review queue candidate."
    if alert_type == "risk_catalyst_detected":
        if _risk_catalysts(catalysts):
            return "Risk-related catalyst detected and should be reviewed."
    if alert_type == "catalyst_plus_volume":
        if _positive_catalysts(catalysts) and rel_volume >= thresholds.get("breakout_relative_volume", 1.5):
            return "Positive catalyst appeared alongside elevated relative volume."
    if alert_type == "catalyst_plus_breakout":
        breakout = flags.get("breakout", {})
        if _positive_catalysts(catalysts) and (breakout.get("fresh_breakout_candidate") or breakout.get("strong_breakout_candidate") or "breakout_watch" in buckets):
            return "Positive catalyst appeared alongside breakout watch conditions."
    if alert_type == "manual_news_review_required":
        if any(item.get("manual_review_required") for item in catalysts):
            return "Rule-based news classification marked this candidate for manual review."
    return None


def _alert(alert_type: str, context: dict[str, Any], reason: str, config: dict[str, Any], generated_at: str) -> dict[str, Any]:
    priority = priority_score(alert_type, context, config)
    severity = severity_for_priority(priority, config)
    action = _review_action(alert_type)
    title = ALERT_TITLES.get(alert_type, alert_type.replace("_", " "))
    ticker = context.get("ticker", "")
    return {
        "alert_id": f"{ticker}_{alert_type}_{generated_at[:10]}",
        "alert_type": alert_type,
        "ticker": ticker,
        "company_name": context.get("company_name") or ticker,
        "generated_at": generated_at,
        "severity": severity,
        "priority_score": priority,
        "title": title,
        "summary": f"{ticker}: {title}.",
        "reason": reason,
        "supporting_fields": {
            "brain_v2_score": context.get("brain_v2_score"),
            "score_change": context.get("score_change"),
            "rank_change": context.get("rank_change"),
            "relative_volume_30d": context.get("relative_volume_30d"),
            "days_until_earnings": context.get("days_until_earnings"),
            "catalyst_categories": sorted({item.get("category") for item in context.get("catalysts", []) if item.get("category")}),
        },
        "current_rank": context.get("current_rank"),
        "previous_rank": context.get("previous_rank"),
        "brain_v2_score": context.get("brain_v2_score"),
        "previous_brain_v2_score": context.get("previous_brain_v2_score"),
        "score_change": context.get("score_change"),
        "confidence": context.get("confidence"),
        "data_quality": context.get("data_quality"),
        "risk_flags": list(context.get("risk_flags") or []),
        "bucket_names": list(context.get("bucket_names") or []),
        "outcome_context": context.get("outcome_context") or {},
        "catalysts": context.get("catalysts") or [],
        "source_paths": context.get("source_paths") or {},
        "recommended_review_action": action,
        "suppressed": False,
        "suppression_reason": None,
    }


def _review_action(alert_type: str) -> str:
    if alert_type in {"risk_worsened", "risk_catalyst_detected"}:
        return "inspect_risk_flags"
    if alert_type == "weak_outcome_detected":
        return "review_outcome_history"
    if alert_type == "data_quality_issue":
        return "verify_data_quality"
    if alert_type == "upcoming_earnings_soon":
        return "check_earnings_date"
    if alert_type in {"breakout_confirmed", "volume_surge"}:
        return "review_report"
    if alert_type in {"positive_catalyst_detected", "catalyst_plus_volume", "catalyst_plus_breakout", "manual_news_review_required"}:
        return "check_recent_news"
    return "review_report"


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None


def _positive_catalysts(catalysts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [item for item in catalysts if (item.get("catalyst_score_impact") or 0) > 0 and (item.get("relevance_score") or 0) >= 0.35]


def _risk_catalysts(catalysts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [item for item in catalysts if (item.get("risk_score_impact") or 0) < 0 or item.get("sentiment_label") == "negative"]
