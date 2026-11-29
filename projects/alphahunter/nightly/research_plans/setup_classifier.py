"""Classify AlphaHunter candidates into research-plan setup types."""

from __future__ import annotations

from typing import Any

from .research_plan_types import SetupClassification


def classify_setup(
    signal: dict[str, Any],
    technical: dict[str, Any],
    sector: dict[str, Any],
    catalyst: dict[str, Any],
    freshness: dict[str, Any],
) -> SetupClassification:
    directional = str(signal.get("signal") or signal.get("calibrated_signal") or "").upper()
    tech_label = str(technical.get("technical_confirmation_label") or "")
    tech_subtype = str(technical.get("technical_confirmation_subtype") or "")
    risks = _text(signal.get("risk_flags")) + " " + _text(signal.get("moderate_risks")) + " " + _text(technical.get("top_negative_technical_factors"))
    positives = _text(signal.get("positive_drivers")) + " " + _text(signal.get("signal_subtype")) + " " + _text(sector.get("sector_group"))
    buckets = _text(signal.get("alert_context", {}).get("review_queue_item", {}).get("bucket_names") if isinstance(signal.get("alert_context"), dict) else [])
    trend_score = _num(technical.get("trend_score"))
    volume_score = _num(technical.get("volume_confirmation_score"))
    volatility_risk = _num(technical.get("volatility_risk_score"))
    tech_factors = (risks + " " + positives + " " + _text(technical.get("top_positive_technical_factors"))).lower()
    if "earnings" in risks.lower() or "earnings" in buckets.lower():
        return _setup("Earnings Watch", "monitoring", "event_watch", "monitor_only", "Upcoming earnings context requires manual timing review.", 82)
    if directional == "SELL_REVIEW":
        return _setup("Deterioration Review", "risk_review", "deterioration_review", "risk_review_only", "Sell Review signal keeps deterioration context active.", 90)
    if "negative_free_cash_flow" in risks or "high_debt_to_equity" in risks:
        return _setup("Risk Review", "risk_review", "risk_review", "risk_review_only" if directional in {"SELL_REVIEW", "AVOID"} else "monitor_only", "Fundamental risk flags need manual review.", 78)
    if "Overextended Risk" in tech_label or "overextension" in risks or "With Risk" in tech_subtype:
        return _setup("Pullback Setup" if directional in {"BUY", "STRONG_BUY"} else "Technical Overextension", "pullback", "waiting_for_reset", "waiting_for_pullback", "Technical confirmation has overextension risk.", 76)
    if "partial_data" in risks or "medium_confidence" in risks or freshness.get("stale_critical_data"):
        return _setup("Data-Limited Watch", "monitoring", "data_limited", "monitor_only", "Confidence is limited by data caveats.", 65)
    if directional in {"BUY", "STRONG_BUY"} and ("breakout" in positives.lower() or "volume" in positives.lower()):
        return _setup("Breakout Watch", "breakout", "trigger_pending", "waiting_for_breakout", "Positive signal has breakout or volume confirmation.", 88)
    if directional in {"WATCH", "NEEDS_REVIEW"} and ("macd_improving" in tech_factors or "recovering" in tech_factors) and trend_score is not None and trend_score < 55:
        return _setup("Reversal", "reversal", "early_improvement", "monitor_only", "Prior weakness is showing early technical improvement.", 58)
    if trend_score is not None and trend_score >= 75 and volume_score is not None and volume_score >= 60 and (volatility_risk is None or volatility_risk < 50):
        return _setup("Continuation", "continuation", "trend_continuation", "active" if directional in {"BUY", "STRONG_BUY"} else "monitor_only", "Trend and volume are constructive without elevated volatility risk.", 80)
    if directional in {"BUY", "STRONG_BUY"} and sector.get("sector_group"):
        return _setup("Sector Momentum", "continuation", "sector_momentum", "active", "Candidate is part of an active sector watchlist.", 84)
    if directional == "WATCH" and tech_label in {"Strong Technical Confirmation", "Positive Technical Confirmation"}:
        return _setup("Technical Confirmation", "continuation", "confirmation_watch", "monitor_only", "Watch candidate has constructive technical confirmation.", 74)
    if "confirmed" in buckets.lower():
        return _setup("Watchlist Continuation", "continuation", "watchlist_continuation", "monitor_only", "Candidate has prior watchlist continuity.", 62)
    if "new" in buckets.lower() or "new entrant" in positives.lower():
        return _setup("New Entrant", "monitoring", "new_entrant", "monitor_only", "Candidate recently entered the review set.", 60)
    return _setup("Balanced Setup", "monitoring", "balanced", "monitor_only", "Balanced research setup using current price and ATR levels.", 50)


def _text(value: Any) -> str:
    if isinstance(value, list):
        return " ".join(str(item) for item in value)
    if isinstance(value, dict):
        return " ".join(str(item) for item in value.values())
    return str(value or "")


def _setup(setup_type: str, family: str, stage: str, actionability: str, reason: str, score: float) -> SetupClassification:
    return SetupClassification(
        setup_type=setup_type,
        setup_type_reason=reason,
        setup_priority=int(score),
        setup_family=family,
        setup_stage=stage,
        setup_actionability=actionability,
        setup_quality_score=round(float(score), 2),
    )


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
