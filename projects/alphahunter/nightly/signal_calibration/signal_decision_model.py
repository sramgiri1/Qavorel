"""Calibrated signal decision model."""

from __future__ import annotations

from .calibration_types import DataReliabilityResult, EvidenceScoreBreakdown, RiskSeverityResult, SignalDecisionResult


def decide_signal(
    *,
    original_signal: str,
    evidence: EvidenceScoreBreakdown,
    risk: RiskSeverityResult,
    reliability: DataReliabilityResult,
    config: dict,
    raw_score: float | None = None,
    raw_confidence: float | None = None,
) -> SignalDecisionResult:
    thresholds = config.get("thresholds", {})
    rules = config.get("decision_rules", {})
    positive = evidence.positive_evidence_score
    negative = evidence.negative_evidence_score
    reliability_score = reliability.data_reliability_score
    blocker = risk.blocker_severity_score
    confidence = _final_confidence(positive, negative, reliability_score, blocker)
    checks = ["review latest report", "verify provider quality", "inspect risk flags"]
    blocking = list(risk.severe_blockers)

    if reliability.missing_critical_fields or reliability_score < 35:
        return _decision("DATA_BLOCKED", "blocked", "Critical data reliability is too low for a directional signal.", confidence, checks, reliability.missing_critical_fields, "critical_data_missing", "Blocked")

    if blocker >= thresholds.get("avoid_blocker_score", 80) or (risk.severe_blockers and rules.get("severe_blocker_overrides_positive", True)):
        return _decision("AVOID", "blocked", "Severe blocker overrides positive evidence.", confidence, checks, blocking, "severe_blocker", "Blocked")

    deterioration = negative >= thresholds.get("sell_negative_score", 75)
    review_deterioration = negative >= thresholds.get("sell_review_negative_score", 55)
    if deterioration and positive < thresholds.get("watch_positive_score", 55):
        return _decision("SELL", "high", "Severe deterioration score and weak positive evidence.", confidence, checks, evidence.penalties[:4], "severe_deterioration", "D")
    if deterioration or (review_deterioration and original_signal in {"SELL_REVIEW", "SELL", "HOLD"}):
        return _decision("SELL_REVIEW", "medium", "Deterioration evidence requires manual review.", confidence, checks, evidence.penalties[:4], "deterioration_review", "D+")

    buy_candidate = positive >= thresholds.get("buy_positive_score", 72)
    strong_candidate = positive >= thresholds.get("strong_buy_positive_score", 85)
    moderate_count = len(risk.moderate_risks)
    upcoming = "upcoming_earnings" in risk.moderate_risks
    mixed = positive >= thresholds.get("watch_positive_score", 55) and negative >= thresholds.get("needs_review_uncertainty_score", 50)
    confidence_missing = "confidence" in reliability.missing_noncritical_fields
    moderate_set = set(risk.moderate_risks)
    deterioration_tags = set(str(item).lower().replace(" ", "_") for item in evidence.penalties + risk.moderate_risks)
    preserve_sell_review = (
        original_signal == "SELL_REVIEW"
        and bool(deterioration_tags & {"dropped_from_top_25", "score_deterioration", "weak_outcome", "risk_deterioration", "price_below_200dma", "dropped", "dropped_top_25"})
        and positive < thresholds.get("buy_positive_score", 72)
    )

    if preserve_sell_review:
        return _decision("SELL_REVIEW", "medium", "Prior SELL_REVIEW is preserved because deterioration context remains and positive evidence has not clearly offset it.", confidence, checks, evidence.penalties[:4], "deterioration_review", "D+")

    if strong_candidate and negative < 35 and reliability_score >= thresholds.get("minimum_strong_buy_data_reliability", 75) and not risk.moderate_risks:
        return _decision("STRONG_BUY", "high", "Very strong positive evidence with clean risk and reliable data.", confidence, checks, [], "confirmed_strength", "A")

    if confidence_missing and positive >= thresholds.get("watch_positive_score", 55):
        return _decision("NEEDS_REVIEW", "medium", "Score evidence is usable, but confidence is missing and requires manual review.", confidence, checks, ["confidence missing"], "data_limited", "C")

    if _buy_upgrade_allowed(
        positive=positive,
        negative=negative,
        reliability_score=reliability_score,
        raw_score=raw_score,
        raw_confidence=raw_confidence,
        risk=moderate_set,
        thresholds=thresholds,
    ):
        return _decision("BUY", "medium", "Calibrated BUY: score, evidence, reliability, and confidence meet the local-output threshold with only limited moderate risk.", confidence, checks, [], "calibrated_buy", "B")

    if buy_candidate and negative < 45 and reliability_score >= thresholds.get("minimum_buy_data_reliability", 65):
        if upcoming and rules.get("upcoming_earnings_forces_needs_review_if_buy_candidate", True):
            return _decision("NEEDS_REVIEW", "medium", "Positive evidence is strong, but near-term earnings require manual review.", confidence, checks + ["check earnings timing"], risk.moderate_risks, "event_risk", "C+")
        if moderate_count >= 2 or ("partial_data_fetch_warning" in risk.moderate_risks and not rules.get("partial_data_warning_can_allow_buy", False)):
            return _decision("NEEDS_REVIEW", "medium", "Positive evidence is near BUY level, but multiple moderate risks remain.", confidence, checks, risk.moderate_risks, "risk_limited", "C+")
        return _decision("BUY", "medium", "Strong calibrated evidence with acceptable risk and data reliability.", confidence, checks, [], "calibrated_buy", "B")

    if original_signal == "HOLD" and positive >= thresholds.get("hold_positive_score", 60) and negative < 50:
        return _decision("HOLD", "medium", "Prior confirmed candidate remains stable under calibrated evidence.", confidence, checks, [], "stable_hold", "B-")

    if mixed or (buy_candidate and reliability_score < thresholds.get("minimum_buy_data_reliability", 65)):
        return _decision("NEEDS_REVIEW", "medium", "Evidence is mixed or data reliability is not high enough for a positive signal.", confidence, checks, risk.moderate_risks, "risk_conflict", "C")

    if positive >= thresholds.get("watch_positive_score", 55):
        subtype = _watch_subtype(positive, reliability_score, moderate_set)
        grade = {"near_buy": "B-", "risk_limited": "C+", "data_limited": "C", "early_setup": "C+"}.get(subtype, "C+")
        return _decision("WATCH", "low", "Valid candidate with enough evidence to monitor, but not enough for BUY.", confidence, checks, risk.moderate_risks[:2], subtype, grade)

    return _decision("WATCH", "low", "Candidate remains valid but has limited calibrated positive evidence.", confidence, checks, risk.moderate_risks[:2], "early_setup", "C")


def _final_confidence(positive: float, negative: float, reliability: float, blocker: float) -> float:
    score = (positive * 0.45) + (reliability * 0.40) + max(0.0, 100 - negative) * 0.15 - blocker * 0.10
    return round(max(0.0, min(100.0, score)), 2)


def _buy_upgrade_allowed(
    *,
    positive: float,
    negative: float,
    reliability_score: float,
    raw_score: float | None,
    raw_confidence: float | None,
    risk: set[str],
    thresholds: dict,
) -> bool:
    allowed_moderate = {"partial_data_fetch_warning", "medium_confidence"}
    confidence = raw_confidence * 100 if raw_confidence is not None and raw_confidence <= 1 else raw_confidence
    return (
        (raw_score is None or raw_score >= thresholds.get("calibrated_buy_raw_score", 75))
        and (confidence is None or confidence >= thresholds.get("calibrated_buy_confidence", 65))
        and positive >= thresholds.get("calibrated_buy_positive_score", 60)
        and reliability_score >= thresholds.get("calibrated_buy_data_reliability", 75)
        and negative <= thresholds.get("calibrated_buy_negative_max", 38)
        and risk.issubset(allowed_moderate)
    )


def _watch_subtype(positive: float, reliability_score: float, risk: set[str]) -> str:
    if reliability_score < 65 or "partial_data_fetch_warning" in risk:
        if positive >= 60:
            return "near_buy"
        return "data_limited"
    if risk:
        return "risk_limited"
    if positive >= 60:
        return "near_buy"
    return "early_setup"


def _decision(
    signal: str,
    strength: str,
    reason: str,
    confidence: float,
    checks: list[str],
    blocking: list[str],
    subtype: str,
    grade: str,
) -> SignalDecisionResult:
    return SignalDecisionResult(
        signal,
        strength,
        reason,
        confidence,
        checks,
        blocking,
        signal_subtype=subtype,
        signal_grade=grade,
        signal_explanation=f"{signal} / {subtype}: {reason}",
    )
