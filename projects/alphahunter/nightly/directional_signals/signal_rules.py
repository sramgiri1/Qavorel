"""Deterministic rules for M15 professional directional signals."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from .signal_priority import resolve_signal
from .signal_types import DirectionalSignalCandidate


SEVERE_RISK_FLAGS = {
    "severe_low_liquidity",
    "low_liquidity",
    "data_fetch_error",
    "provider_failure_critical",
    "severe_provider_conflict",
    "legal_regulatory_risk",
    "financing_dilution_risk",
    "stale_critical_price",
    "stale_critical_data",
}
MODERATE_RISK_FLAGS = {
    "partial_data_fetch_warning",
    "negative_free_cash_flow",
    "high_debt_to_equity",
    "provider_conflict",
    "missing_fundamentals",
}
DATA_BLOCKING_MISSING = {"latest_price", "price_history", "missing_price", "missing_price_history", "critical_fields"}
SEVERE_NEGATIVE_CATEGORIES = {"legal_regulatory_risk", "financing_dilution_risk", "guidance_negative", "earnings_negative"}


def evaluate_candidate(candidate: DirectionalSignalCandidate, config: dict[str, Any]) -> dict[str, Any]:
    matches = []
    for rule in [
        data_blocked_rule,
        avoid_rule,
        sell_rule,
        sell_review_rule,
        needs_review_rule,
        strong_buy_rule,
        buy_rule,
        hold_rule,
        watch_rule,
    ]:
        result = rule(candidate, config)
        if result["matched"]:
            matches.append(result)
    return resolve_signal(matches)


def data_blocked_rule(candidate: DirectionalSignalCandidate, config: dict[str, Any]) -> dict[str, Any]:
    thresholds = config["thresholds"]
    blocking = []
    missing = {str(item) for item in candidate.missing_data}
    if isinstance(candidate.data_quality, (int, float)) and candidate.data_quality < thresholds.get("data_blocked_quality_threshold", 0.40):
        blocking.append("data quality below directional signal threshold")
    if missing & DATA_BLOCKING_MISSING:
        blocking.append("critical price or history data is missing")
    if any(flag in candidate.risk_flags for flag in ["data_fetch_error", "provider_failure_critical"]):
        blocking.append("critical provider failure recorded")
    if _provider_conflict_count(candidate) >= 2 or "severe_provider_conflict" in candidate.risk_flags:
        blocking.append("severe provider conflict")
    if candidate.brain_v2_score is None:
        blocking.append("no usable scanner score input")
    return _result(
        bool(blocking),
        "DATA_BLOCKED",
        "Critical data is missing or unreliable, so no directional signal should be assigned.",
        candidate,
        config,
        blocking_issues=blocking,
        manual_checks=["verify provider data", "rerun scanner after data issue is resolved"],
    )


def avoid_rule(candidate: DirectionalSignalCandidate, config: dict[str, Any]) -> dict[str, Any]:
    thresholds = config["thresholds"]
    severity = config.get("severity", {})
    negatives = []
    if isinstance(candidate.data_quality, (int, float)) and candidate.data_quality < thresholds.get("data_blocked_quality_threshold", 0.40):
        negatives.append("data quality below severe threshold")
    if len(candidate.risk_flags) >= thresholds.get("high_risk_flag_count", 3):
        negatives.append("risk flag count above threshold")
    if _has_severe_negative_catalyst(candidate):
        negatives.append("severe negative catalyst detected")
    if any(flag in SEVERE_RISK_FLAGS for flag in candidate.risk_flags):
        negatives.append("severe risk flag present")
    if "high_risk" in candidate.bucket_names or candidate.quality_status == "high_risk":
        if severity.get("avoid_requires_severe_blocker", True):
            if negatives or len(candidate.risk_flags) >= thresholds.get("high_risk_flag_count", 3):
                negatives.append("high risk bucket with severe blocker")
        else:
            negatives.append("high risk bucket or diagnostic status")
    if _weak_outcome(candidate, config) and _score_change(candidate) <= thresholds.get("sell_review_score_decline", -8):
        negatives.append("weak outcome plus score deterioration")
    return _result(
        bool(negatives),
        "AVOID",
        "Risk or data-quality evidence overrides positive directional evidence.",
        candidate,
        config,
        negative_drivers=negatives,
        blocking_issues=negatives,
        manual_checks=["inspect risk flags", "review negative catalyst context", "verify provider quality"],
    )


def strong_buy_rule(candidate: DirectionalSignalCandidate, config: dict[str, Any]) -> dict[str, Any]:
    thresholds = config["thresholds"]
    scoring = config["scoring"]
    positives = _positive_confirmations(candidate, config)
    negatives = _negative_confirmations(candidate, config)
    matched = (
        _score(candidate) >= thresholds.get("strong_buy_score", 88)
        and _confidence(candidate) >= thresholds.get("minimum_strong_buy_confidence", 0.80)
        and _data_quality(candidate) >= thresholds.get("minimum_strong_buy_data_quality", 0.75)
        and len(positives) >= scoring.get("positive_driver_min_for_strong_buy", 3)
        and len(negatives) <= scoring.get("negative_driver_max_for_strong_buy", 0)
        and not _has_data_issue(candidate)
        and not _blocks_positive_signal(candidate, config)
        and not _has_negative_catalyst(candidate)
        and _trend_confirmed(candidate)
    )
    return _result(
        matched,
        "STRONG_BUY",
        "Very strong evidence-backed setup with multiple confirmations and no major blockers.",
        candidate,
        config,
        positive_drivers=positives,
        negative_drivers=negatives,
        manual_checks=["verify latest news", "check upcoming earnings", "inspect risk flags", "verify provider quality"],
    )


def buy_rule(candidate: DirectionalSignalCandidate, config: dict[str, Any]) -> dict[str, Any]:
    thresholds = config["thresholds"]
    scoring = config["scoring"]
    positives = _positive_confirmations(candidate, config)
    negatives = _negative_confirmations(candidate, config)
    matched = (
        _score(candidate) >= thresholds.get("buy_score", 78)
        and _confidence(candidate) >= thresholds.get("minimum_buy_confidence", 0.70)
        and _data_quality(candidate) >= thresholds.get("minimum_buy_data_quality", 0.65)
        and len(positives) >= scoring.get("positive_driver_min_for_buy", 2)
        and len(negatives) <= scoring.get("negative_driver_max_for_buy", 1)
        and not _blocks_positive_signal(candidate, config)
        and not _has_negative_catalyst(candidate)
    )
    return _result(
        matched,
        "BUY",
        "Strong enough evidence-backed setup for a positive directional signal.",
        candidate,
        config,
        positive_drivers=positives,
        negative_drivers=negatives,
        manual_checks=["inspect risk flags", "verify catalyst/news", "verify provider quality", "check upcoming earnings"],
    )


def watch_rule(candidate: DirectionalSignalCandidate, config: dict[str, Any]) -> dict[str, Any]:
    matched = (
        _score(candidate) >= config["thresholds"].get("watch_score", 65)
        or bool(candidate.bucket_names)
        or bool(candidate.alert_context.get("alerts"))
        or bool(candidate.news_catalyst_context.get("catalysts"))
    )
    return _result(
        matched,
        "WATCH",
        "Interesting research candidate, but confirmation is incomplete or early.",
        candidate,
        config,
        positive_drivers=_positive_confirmations(candidate, config),
        negative_drivers=_negative_confirmations(candidate, config),
        manual_checks=["review scanner report", "monitor catalyst and risk context"],
    )


def hold_rule(candidate: DirectionalSignalCandidate, config: dict[str, Any]) -> dict[str, Any]:
    matched = (
        _previously_strong(candidate)
        and _score(candidate) >= config["thresholds"].get("hold_score", 70)
        and _score_change(candidate) > config["thresholds"].get("sell_review_score_decline", -8)
        and not _has_negative_catalyst(candidate)
        and not _weak_outcome(candidate, config)
    )
    return _result(
        matched,
        "HOLD",
        "Candidate remains valid to keep under research coverage without a stronger upgrade or downgrade trigger.",
        candidate,
        config,
        positive_drivers=_positive_confirmations(candidate, config),
        negative_drivers=_negative_confirmations(candidate, config),
        manual_checks=["continue monitoring", "review next scanner run"],
    )


def sell_review_rule(candidate: DirectionalSignalCandidate, config: dict[str, Any]) -> dict[str, Any]:
    thresholds = config["thresholds"]
    deterioration = _deterioration_factors(candidate, config)
    matched = bool(
        _previously_strong(candidate)
        and (
            _score_change(candidate) <= thresholds.get("sell_review_score_decline", -8)
            or "dropped_from_top_25" in candidate.bucket_names
            or _weak_outcome(candidate, config)
            or _has_negative_catalyst(candidate)
            or _risk_worsened(candidate)
            or _price_below_200dma(candidate)
        )
    )
    return _result(
        matched,
        "SELL_REVIEW",
        "Candidate deteriorated and requires manual review before any external action is considered.",
        candidate,
        config,
        negative_drivers=deterioration,
        manual_checks=["review deterioration", "inspect catalyst/news", "inspect risk flags", "decide manually outside AlphaHunter"],
    )


def sell_rule(candidate: DirectionalSignalCandidate, config: dict[str, Any]) -> dict[str, Any]:
    thresholds = config["thresholds"]
    deterioration = _deterioration_factors(candidate, config)
    matched = bool(
        _previously_strong(candidate)
        and len(deterioration) >= 2
        and (
            _score(candidate) < thresholds.get("sell_score_threshold", 58)
            or _score_change(candidate) <= thresholds.get("severe_score_decline", -12)
            or (_weak_outcome(candidate, config) and _has_negative_catalyst(candidate))
        )
    )
    return _result(
        matched,
        "SELL",
        "Multiple deterioration factors indicate the candidate has materially weakened under AlphaHunter rules.",
        candidate,
        config,
        negative_drivers=deterioration,
        manual_checks=["manual confirmation required", "review deterioration evidence", "verify data before any external decision"],
    )


def needs_review_rule(candidate: DirectionalSignalCandidate, config: dict[str, Any]) -> dict[str, Any]:
    thresholds = config["thresholds"]
    positives = _positive_confirmations(candidate, config)
    negatives = _negative_confirmations(candidate, config)
    mixed_catalysts = _has_positive_catalyst(candidate) and _has_negative_catalyst(candidate)
    upcoming_earnings = _days_until_earnings(candidate) is not None and _days_until_earnings(candidate) <= thresholds.get("earnings_watch_days", 7)
    high_score_missing = _score(candidate) >= thresholds.get("buy_score", 78) and bool(candidate.missing_data)
    missing_confidence = candidate.brain_v2_score is not None and candidate.confidence is None
    missing_data_quality = candidate.brain_v2_score is not None and candidate.confidence is not None and candidate.data_quality is None
    provider_conflict = _provider_conflict_count(candidate) > 0
    moderate_risk = _has_moderate_risk(candidate, config)
    moderate_confidence = 0.55 <= _confidence(candidate) < thresholds.get("minimum_buy_confidence", 0.70)
    matched = bool(mixed_catalysts or upcoming_earnings or high_score_missing or missing_confidence or missing_data_quality or provider_conflict or moderate_risk or moderate_confidence or (positives and negatives))
    reasons = []
    if mixed_catalysts:
        reasons.append("positive and negative catalyst evidence both present")
    if upcoming_earnings:
        reasons.append("upcoming earnings increases uncertainty")
    if high_score_missing:
        reasons.append("high score with missing data")
    if missing_confidence:
        reasons.append("confidence is missing")
    if missing_data_quality:
        reasons.append("data quality is missing")
    if provider_conflict:
        reasons.append("provider conflict exists")
    if moderate_risk:
        reasons.append("moderate risk flags require review")
    if moderate_confidence:
        reasons.append("confidence is moderate")
    return _result(
        matched,
        "NEEDS_REVIEW",
        "Evidence is mixed or uncertain, so manual review is required before assigning a cleaner directional view.",
        candidate,
        config,
        positive_drivers=positives,
        negative_drivers=negatives + reasons,
        manual_checks=["review mixed evidence", "verify data quality", "check upcoming earnings", "inspect recent catalysts"],
    )


def _result(
    matched: bool,
    signal: str,
    reason: str,
    candidate: DirectionalSignalCandidate,
    config: dict[str, Any],
    *,
    positive_drivers: list[str] | None = None,
    negative_drivers: list[str] | None = None,
    manual_checks: list[str] | None = None,
    blocking_issues: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "matched": matched,
        "signal": signal,
        "reason": reason,
        "supporting_fields": _supporting_fields(candidate),
        "positive_drivers": _dedupe((positive_drivers or []) + candidate.positive_drivers),
        "negative_drivers": _dedupe((negative_drivers or []) + candidate.negative_drivers),
        "manual_checks_required": _dedupe(manual_checks or ["review_report"]),
        "blocking_issues": _dedupe(blocking_issues or []),
        "candidate": asdict(candidate),
    }


def _supporting_fields(candidate: DirectionalSignalCandidate) -> dict[str, Any]:
    return {
        "brain_v2_score": candidate.brain_v2_score,
        "brain_score_change": candidate.brain_score_change,
        "confidence": candidate.confidence,
        "data_quality": candidate.data_quality,
        "rank": candidate.rank,
        "bucket_names": candidate.bucket_names,
        "alert_types": [item.get("alert_type") for item in candidate.alert_context.get("alerts", [])],
        "catalyst_categories": [item.get("category") for item in candidate.news_catalyst_context.get("catalysts", [])],
    }


def _positive_confirmations(candidate: DirectionalSignalCandidate, config: dict[str, Any]) -> list[str]:
    positives = []
    buckets = set(candidate.bucket_names)
    if "rising_candidates" in buckets:
        positives.append("rising candidate")
    if "breakout_watch" in buckets:
        positives.append("breakout confirmation")
    if "volume_surge_watch" in buckets:
        positives.append("volume surge confirmation")
    if "confirmed_watchlist" in buckets:
        positives.append("confirmed watchlist")
    if "catalyst_watch" in buckets or _has_positive_catalyst(candidate):
        positives.append("positive catalyst")
    if candidate.alert_context.get("review_queue_priority", 0) >= 75 or "new_entrants" in buckets:
        positives.append("strong review queue or new entrant priority")
    if _positive_outcome(candidate):
        positives.append("positive tracked outcome")
    if (candidate.rank or 99) <= 10:
        positives.append("top ten rank")
    if _trend_confirmed(candidate):
        positives.append("trend confirmation")
    return _dedupe(positives)


def _negative_confirmations(candidate: DirectionalSignalCandidate, config: dict[str, Any]) -> list[str]:
    negatives = []
    if _has_negative_catalyst(candidate):
        negatives.append("negative catalyst")
    if _weak_outcome(candidate, config):
        negatives.append("weak outcome")
    if "high_risk" in candidate.bucket_names:
        negatives.append("high risk bucket")
    if "data_issue_candidates" in candidate.bucket_names:
        negatives.append("data issue bucket")
    for flag in sorted(set(candidate.risk_flags) & MODERATE_RISK_FLAGS):
        negatives.append(flag.replace("_", " "))
    if _price_below_200dma(candidate):
        negatives.append("price below 200DMA")
    if _score_change(candidate) <= config["thresholds"].get("sell_review_score_decline", -8):
        negatives.append("score deterioration")
    return _dedupe(negatives)


def _deterioration_factors(candidate: DirectionalSignalCandidate, config: dict[str, Any]) -> list[str]:
    factors = []
    if _score(candidate) < config["thresholds"].get("sell_score_threshold", 58):
        factors.append("Brain v2 score below sell threshold")
    if _score_change(candidate) <= config["thresholds"].get("severe_score_decline", -12):
        factors.append("severe score decline")
    if "dropped_from_top_25" in candidate.bucket_names:
        factors.append("dropped from Top 25")
    if _weak_outcome(candidate, config):
        factors.append("weak outcome or severe drawdown")
    if _has_negative_catalyst(candidate):
        factors.append("negative catalyst")
    if _price_below_200dma(candidate):
        factors.append("price below 200DMA")
    if _risk_worsened(candidate):
        factors.append("risk worsened")
    if _has_data_issue(candidate):
        factors.append("provider/data quality worsened")
    return _dedupe(factors)


def _score(candidate: DirectionalSignalCandidate) -> float:
    return float(candidate.brain_v2_score or candidate.base_score or 0)


def _confidence(candidate: DirectionalSignalCandidate) -> float:
    return float(candidate.confidence if candidate.confidence is not None else 0)


def _data_quality(candidate: DirectionalSignalCandidate) -> float:
    return float(candidate.data_quality if candidate.data_quality is not None else 1)


def _score_change(candidate: DirectionalSignalCandidate) -> float:
    return float(candidate.brain_score_change or 0)


def _has_data_issue(candidate: DirectionalSignalCandidate) -> bool:
    return "data_issue_candidates" in candidate.bucket_names or candidate.quality_status == "data_issue" or bool({"missing_price", "data_fetch_error"} & set(candidate.risk_flags))


def _has_severe_risk(candidate: DirectionalSignalCandidate, config: dict[str, Any]) -> bool:
    return len(candidate.risk_flags) >= config["thresholds"].get("high_risk_flag_count", 3) or bool(set(candidate.risk_flags) & SEVERE_RISK_FLAGS)


def _has_moderate_risk(candidate: DirectionalSignalCandidate, config: dict[str, Any]) -> bool:
    flags = set(candidate.risk_flags)
    severity = config.get("severity", {})
    if "high_risk" in candidate.bucket_names or candidate.quality_status == "high_risk":
        return True
    if "partial_data_fetch_warning" in flags and not severity.get("partial_data_warning_causes_avoid", False):
        return True
    if "negative_free_cash_flow" in flags and not severity.get("single_negative_fcf_causes_avoid", False):
        return True
    if "high_debt_to_equity" in flags and not severity.get("single_high_debt_causes_avoid", False):
        return True
    return bool(flags & MODERATE_RISK_FLAGS)


def _blocks_positive_signal(candidate: DirectionalSignalCandidate, config: dict[str, Any]) -> bool:
    severity = config.get("severity", {})
    flags = set(candidate.risk_flags)
    if _has_severe_risk(candidate, config):
        return True
    if severity.get("partial_data_warning_blocks_buy", True) and "partial_data_fetch_warning" in flags:
        return True
    if "data_issue_candidates" in candidate.bucket_names or candidate.quality_status == "data_issue":
        return True
    if "high_risk" in candidate.bucket_names or candidate.quality_status == "high_risk":
        return True
    if "provider_conflict" in flags:
        return True
    return False


def _has_negative_catalyst(candidate: DirectionalSignalCandidate) -> bool:
    return any((item.get("risk_score_impact") or 0) < 0 or item.get("sentiment_label") == "negative" for item in candidate.news_catalyst_context.get("catalysts", []))


def _has_severe_negative_catalyst(candidate: DirectionalSignalCandidate) -> bool:
    return any(item.get("category") in SEVERE_NEGATIVE_CATEGORIES or (item.get("risk_score_impact") or 0) <= -4 for item in candidate.news_catalyst_context.get("catalysts", []))


def _has_positive_catalyst(candidate: DirectionalSignalCandidate) -> bool:
    return any((item.get("catalyst_score_impact") or 0) > 0 or item.get("sentiment_label") == "positive" for item in candidate.news_catalyst_context.get("catalysts", []))


def _weak_outcome(candidate: DirectionalSignalCandidate, config: dict[str, Any]) -> bool:
    outcome = candidate.outcome_context or {}
    current_return = outcome.get("current_return")
    drawdown = outcome.get("max_drawdown_since_selection") or outcome.get("max_drawdown")
    return (
        isinstance(current_return, (int, float)) and current_return <= config["thresholds"].get("weak_outcome_return", -0.05)
    ) or (
        isinstance(drawdown, (int, float)) and drawdown <= config["thresholds"].get("weak_outcome_drawdown", -0.10)
    ) or bool(outcome.get("weak_outcome"))


def _positive_outcome(candidate: DirectionalSignalCandidate) -> bool:
    outcome = candidate.outcome_context or {}
    current_return = outcome.get("current_return")
    return isinstance(current_return, (int, float)) and current_return > 0.03


def _trend_confirmed(candidate: DirectionalSignalCandidate) -> bool:
    fields = candidate.provider_quality_context or {}
    signals = fields.get("signals", {}) if isinstance(fields.get("signals"), dict) else fields
    above_50 = signals.get("price_above_50dma")
    above_200 = signals.get("price_above_200dma")
    return above_50 is not False and above_200 is not False


def _price_below_200dma(candidate: DirectionalSignalCandidate) -> bool:
    fields = candidate.provider_quality_context or {}
    signals = fields.get("signals", {}) if isinstance(fields.get("signals"), dict) else fields
    return signals.get("price_above_200dma") is False


def _previously_strong(candidate: DirectionalSignalCandidate) -> bool:
    return "confirmed_watchlist" in candidate.bucket_names or candidate.times_in_top_25 >= 3 or (candidate.previous_brain_v2_score or 0) >= 78


def _risk_worsened(candidate: DirectionalSignalCandidate) -> bool:
    return any(alert.get("alert_type") == "risk_worsened" for alert in candidate.alert_context.get("alerts", [])) or "high_risk" in candidate.bucket_names


def _provider_conflict_count(candidate: DirectionalSignalCandidate) -> int:
    context = candidate.provider_quality_context or {}
    conflicts = context.get("provider_conflicts")
    if isinstance(conflicts, list):
        return len(conflicts)
    return int(context.get("provider_conflict_count") or 0)


def _days_until_earnings(candidate: DirectionalSignalCandidate) -> int | None:
    days = candidate.earnings_context.get("days_until_earnings") if isinstance(candidate.earnings_context, dict) else None
    return int(days) if isinstance(days, int) else None


def _dedupe(items: list[str]) -> list[str]:
    output = []
    seen = set()
    for item in items:
        text = str(item)
        if text and text not in seen:
            seen.add(text)
            output.append(text)
    return output
