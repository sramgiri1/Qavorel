"""Priority scoring for triage bucket items."""

from __future__ import annotations

from typing import Any


def priority_score(candidate: dict[str, Any], bucket_name: str, config: dict[str, Any]) -> float:
    score = float(config.get("priority", {}).get(bucket_name.rstrip("s"), config.get("priority", {}).get(_priority_key(bucket_name), 50)))
    score += (candidate.get("brain_v2_score") or 0) * 0.10
    score += max(candidate.get("brain_score_change") or 0, 0) * 0.75
    score += max(candidate.get("rank_change") or 0, 0) * 0.50
    if _is_breakout(candidate):
        score += 4
    if bucket_name == "catalyst_watch":
        score += _catalyst_bonus(candidate)
    if _has_upcoming_earnings(candidate):
        score += 3
    if len(candidate.get("risk_flags") or []) >= 3:
        score -= 6
    if (candidate.get("confidence") or 1) < 0.65:
        score -= 5
    if (candidate.get("data_quality") or 1) < 0.65:
        score -= 5
    outcome = candidate.get("outcome_context") or {}
    if isinstance(outcome.get("current_return"), (int, float)) and outcome["current_return"] < -0.05:
        score -= 8
    return round(max(0.0, min(100.0, score)), 2)


def review_action(bucket_name: str) -> str:
    actions = {
        "new_entrants": "review_report",
        "rising_candidates": "review_report",
        "confirmed_watchlist": "monitor_only",
        "catalyst_watch": "check_recent_news",
        "breakout_watch": "check_recent_news",
        "volume_surge_watch": "check_recent_news",
        "upcoming_earnings_watch": "check_earnings_date",
        "needs_review": "inspect_risk_flags",
        "high_risk": "inspect_risk_flags",
        "weak_outcome_candidates": "monitor_only",
        "dropped_from_top_25": "remove_from_manual_watchlist_candidate",
        "data_issue_candidates": "verify_data_quality",
        "cooling_off": "monitor_only",
    }
    return actions.get(bucket_name, "review_report")


def severity_for_bucket(bucket_names: list[str]) -> str:
    if any(bucket in bucket_names for bucket in ["high_risk", "data_issue_candidates", "weak_outcome_candidates"]):
        return "high"
    if any(bucket in bucket_names for bucket in ["needs_review", "dropped_from_top_25", "cooling_off"]):
        return "medium"
    return "low"


def _priority_key(bucket_name: str) -> str:
    mapping = {
        "new_entrants": "new_entrant",
        "rising_candidates": "rising_candidate",
        "confirmed_watchlist": "confirmed_watchlist",
        "catalyst_watch": "catalyst_watch",
        "breakout_watch": "breakout_watch",
        "volume_surge_watch": "volume_surge_watch",
        "upcoming_earnings_watch": "upcoming_earnings_watch",
        "needs_review": "needs_review",
        "high_risk": "high_risk",
        "weak_outcome_candidates": "weak_outcome",
        "dropped_from_top_25": "dropped_from_top_25",
        "data_issue_candidates": "data_issue",
        "cooling_off": "cooling_off",
    }
    return mapping.get(bucket_name, bucket_name)


def _is_breakout(candidate: dict[str, Any]) -> bool:
    breakout = candidate.get("flags", {}).get("breakout", {})
    return bool(breakout.get("fresh_breakout_candidate") or breakout.get("strong_breakout_candidate"))


def _has_upcoming_earnings(candidate: dict[str, Any]) -> bool:
    earnings = candidate.get("flags", {}).get("earnings", {})
    return bool(earnings.get("upcoming_earnings_within_14d"))


def _catalyst_bonus(candidate: dict[str, Any]) -> float:
    catalysts = candidate.get("catalysts") or []
    if not catalysts:
        return 0.0
    return min(7.0, max(abs(item.get("catalyst_score_impact") or 0) + abs(item.get("risk_score_impact") or 0) for item in catalysts))
