"""Deterministic bucket rules for M7 watchlist triage."""

from __future__ import annotations

from typing import Any, Callable


BUCKET_ORDER = [
    "new_entrants",
    "rising_candidates",
    "confirmed_watchlist",
    "catalyst_watch",
    "breakout_watch",
    "volume_surge_watch",
    "upcoming_earnings_watch",
    "needs_review",
    "high_risk",
    "weak_outcome_candidates",
    "dropped_from_top_25",
    "data_issue_candidates",
    "cooling_off",
]

BUCKET_DISPLAY_NAMES = {
    "new_entrants": "New Entrants",
    "rising_candidates": "Rising Candidates",
    "confirmed_watchlist": "Confirmed Watchlist",
    "catalyst_watch": "Catalyst Watch",
    "breakout_watch": "Breakout Watch",
    "volume_surge_watch": "Volume Surge Watch",
    "upcoming_earnings_watch": "Upcoming Earnings Watch",
    "needs_review": "Needs Review",
    "high_risk": "High Risk",
    "weak_outcome_candidates": "Weak Outcome Candidates",
    "dropped_from_top_25": "Dropped From Top 25",
    "data_issue_candidates": "Data Issue Candidates",
    "cooling_off": "Cooling Off",
}

SEVERE_RISK_FLAGS = {"negative_free_cash_flow", "high_debt_to_equity", "low_liquidity", "provider_conflict", "data_fetch_error"}


def apply_bucket_rules(candidate: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
    rules: list[tuple[str, Callable[[dict[str, Any], dict[str, Any]], tuple[bool, str]]]] = [
        ("new_entrants", new_entrant_rule),
        ("rising_candidates", rising_candidate_rule),
        ("confirmed_watchlist", confirmed_watchlist_rule),
        ("catalyst_watch", catalyst_watch_rule),
        ("breakout_watch", breakout_watch_rule),
        ("volume_surge_watch", volume_surge_rule),
        ("upcoming_earnings_watch", upcoming_earnings_rule),
        ("needs_review", needs_review_rule),
        ("high_risk", high_risk_rule),
        ("weak_outcome_candidates", weak_outcome_rule),
        ("dropped_from_top_25", dropped_rule),
        ("data_issue_candidates", data_issue_rule),
        ("cooling_off", cooling_off_rule),
    ]
    matched = {}
    for bucket_name, rule in rules:
        qualifies, reason = rule(candidate, config)
        if qualifies:
            matched[bucket_name] = reason
    return matched


def new_entrant_rule(candidate: dict[str, Any], config: dict[str, Any]) -> tuple[bool, str]:
    threshold = config["thresholds"].get("new_entrant_min_score", 65)
    current_rank = candidate.get("current_rank")
    previous_rank = candidate.get("previous_rank")
    score = candidate.get("brain_v2_score") or 0
    qualifies = bool(candidate.get("is_new_entrant")) or (current_rank and current_rank <= 25 and (previous_rank is None or previous_rank > 25))
    return qualifies and score >= threshold, "New entrant into the Brain v2 Top 25."


def rising_candidate_rule(candidate: dict[str, Any], config: dict[str, Any]) -> tuple[bool, str]:
    thresholds = config["thresholds"]
    score_change = candidate.get("brain_score_change") or 0
    rank_change = candidate.get("rank_change") or 0
    confidence_change = candidate.get("confidence_change") or 0
    if score_change >= thresholds.get("rising_score_change_min", 5):
        return True, f"Brain v2 score improved by {score_change:.1f} points versus previous run."
    if rank_change >= thresholds.get("rising_rank_improvement_min", 5):
        return True, f"Rank improved by {rank_change} positions versus previous run."
    if confidence_change >= 0.05:
        return True, "Confidence improved materially versus previous run."
    return False, ""


def confirmed_watchlist_rule(candidate: dict[str, Any], config: dict[str, Any]) -> tuple[bool, str]:
    thresholds = config["thresholds"]
    high_risk, _ = high_risk_rule(candidate, config)
    data_issue, _ = data_issue_rule(candidate, config)
    qualifies = (
        candidate.get("times_in_top_25", 0) >= thresholds.get("confirmed_min_appearances", 3)
        and (candidate.get("brain_v2_score") or 0) >= thresholds.get("confirmed_min_score", 70)
        and (candidate.get("confidence") or 0) >= thresholds.get("confirmed_min_confidence", 0.65)
        and not high_risk
        and not data_issue
    )
    return qualifies, f"Appeared in the Top 25 for {candidate.get('times_in_top_25', 0)} runs and remains above score/confidence thresholds."


def catalyst_watch_rule(candidate: dict[str, Any], config: dict[str, Any]) -> tuple[bool, str]:
    catalysts = candidate.get("catalysts") or []
    positive = [
        item for item in catalysts
        if (item.get("catalyst_score_impact") or 0) > 0
        and (item.get("relevance_score") or 0) >= 0.35
        and (item.get("materiality_score") or 0) >= 0.40
    ]
    risk = [item for item in catalysts if item.get("manual_review_required") or (item.get("risk_score_impact") or 0) < 0]
    if positive:
        return True, "Recent relevant catalyst detected for a Top 25 or review queue candidate."
    if risk:
        return True, "Risk-related catalyst detected and routed for manual review."
    return False, ""


def breakout_watch_rule(candidate: dict[str, Any], config: dict[str, Any]) -> tuple[bool, str]:
    breakout = candidate.get("flags", {}).get("breakout", {})
    volume = candidate.get("flags", {}).get("volume", {})
    rel_volume = candidate.get("relative_volume_30d") or 0
    qualifies = bool(breakout.get("fresh_breakout_candidate") or breakout.get("strong_breakout_candidate") or (breakout.get("near_52_week_high") and rel_volume >= 1.5))
    if not qualifies and volume.get("relative_volume_high") and breakout.get("near_52_week_high"):
        qualifies = True
    return qualifies, "Near 52-week high with elevated relative volume."


def volume_surge_rule(candidate: dict[str, Any], config: dict[str, Any]) -> tuple[bool, str]:
    volume = candidate.get("flags", {}).get("volume", {})
    rel_volume = candidate.get("relative_volume_30d") or 0
    qualifies = bool(volume.get("relative_volume_high") or volume.get("relative_volume_extreme") or rel_volume >= 1.5)
    return qualifies, "Relative volume is elevated compared with recent average."


def upcoming_earnings_rule(candidate: dict[str, Any], config: dict[str, Any]) -> tuple[bool, str]:
    earnings = candidate.get("flags", {}).get("earnings", {})
    days = candidate.get("days_until_earnings")
    window = config["thresholds"].get("upcoming_earnings_days", 14)
    qualifies = bool(earnings.get("upcoming_earnings_within_14d") or (isinstance(days, int) and days <= window))
    return qualifies, "Earnings event is within the configured watch window."


def needs_review_rule(candidate: dict[str, Any], config: dict[str, Any]) -> tuple[bool, str]:
    strong_score = (candidate.get("brain_v2_score") or 0) >= 65
    low_confidence = (candidate.get("confidence") or 1) < config["thresholds"].get("low_confidence_threshold", 0.65)
    has_missing = bool(candidate.get("missing_data"))
    has_risk = bool(candidate.get("risk_flags"))
    review_status = candidate.get("quality_status") == "needs_review"
    qualifies = review_status or (strong_score and (low_confidence or has_missing or has_risk))
    return qualifies, "Score is promising, but risk, confidence, or missing-data context requires manual review."


def high_risk_rule(candidate: dict[str, Any], config: dict[str, Any]) -> tuple[bool, str]:
    threshold = config["thresholds"].get("high_risk_max_risk_flags", 3)
    score_min = config["thresholds"].get("high_risk_min_score", 70)
    risk_flags = set(candidate.get("risk_flags") or [])
    low_quality_high_score = (candidate.get("data_quality") or 1) < config["thresholds"].get("low_data_quality_threshold", 0.65) and (candidate.get("brain_v2_score") or 0) >= score_min
    qualifies = candidate.get("quality_status") == "high_risk" or len(risk_flags) >= threshold or bool(risk_flags & SEVERE_RISK_FLAGS) or low_quality_high_score
    return qualifies, "Candidate has serious risk flags or low data quality despite ranking in the Top 25."


def weak_outcome_rule(candidate: dict[str, Any], config: dict[str, Any]) -> tuple[bool, str]:
    outcome = candidate.get("outcome_context") or {}
    current_return = outcome.get("current_return")
    drawdown = outcome.get("max_drawdown_since_selection")
    qualifies = (
        isinstance(current_return, (int, float)) and current_return <= config["thresholds"].get("weak_outcome_return_threshold", -0.05)
    ) or (
        isinstance(drawdown, (int, float)) and drawdown <= config["thresholds"].get("weak_outcome_drawdown_threshold", -0.10)
    ) or outcome.get("weak_outcome") is True
    return qualifies, "Tracked outcome is below the configured threshold after prior selection."


def dropped_rule(candidate: dict[str, Any], config: dict[str, Any]) -> tuple[bool, str]:
    qualifies = bool(candidate.get("dropped_from_top_25") or candidate.get("watchlist_status") == "dropped")
    return qualifies, "Candidate dropped from the Brain v2 Top 25."


def data_issue_rule(candidate: dict[str, Any], config: dict[str, Any]) -> tuple[bool, str]:
    missing = set(candidate.get("missing_data") or [])
    risk_flags = set(candidate.get("risk_flags") or [])
    data_quality = candidate.get("data_quality")
    provider_conflicts = candidate.get("provider_conflicts") or []
    issue_flags = {"missing_fundamentals", "missing_market_cap", "data_fetch_error", "provider_conflict", "stale_data", "missing_price"}
    qualifies = bool(missing or provider_conflicts or (risk_flags & issue_flags) or (isinstance(data_quality, (int, float)) and data_quality < config["thresholds"].get("low_data_quality_threshold", 0.65)))
    return qualifies, "Provider data quality is low or important fields are missing."


def cooling_off_rule(candidate: dict[str, Any], config: dict[str, Any]) -> tuple[bool, str]:
    score_change = candidate.get("brain_score_change")
    rank_change = candidate.get("rank_change")
    confidence_change = candidate.get("confidence_change") or 0
    qualifies = (
        isinstance(score_change, (int, float)) and score_change <= config["thresholds"].get("cooling_score_decline_threshold", -5)
    ) or (
        isinstance(rank_change, (int, float)) and rank_change <= -config["thresholds"].get("cooling_rank_decline_threshold", 8)
    ) or confidence_change <= -0.05
    return qualifies, "Score, rank, or confidence weakened versus prior run."
