"""Evidence helpers for execution fill."""

from __future__ import annotations

from typing import Any

from .execution_fill_types import ExecutionCandidateEvidence


def evidence_from_candidate(candidate: dict[str, Any], *, execution_mode: str) -> ExecutionCandidateEvidence:
    row = candidate.get("row") if isinstance(candidate.get("row"), dict) else {}
    source_pool = str(candidate.get("source_pool") or "unknown")
    evidence = ExecutionCandidateEvidence(
        ticker=str(row.get("ticker") or "").upper(),
        source_pool=source_pool,
        source_section=str(candidate.get("source_section") or ""),
        execution_mode=execution_mode,
        quote_status=str(row.get("quote_validation_status") or row.get("quote_freshness_status") or row.get("final_quote_status") or ""),
        quote_provider=str(row.get("final_quote_provider") or row.get("quote_provider") or ""),
        quote_timestamp=str(row.get("final_quote_fetched_at") or row.get("quote_fetched_at") or ""),
        quote_age_seconds=_number(row.get("quote_age_seconds")),
        ohlcv_status=str(row.get("ohlcv_freshness_status") or row.get("technical_freshness_status") or ""),
        ohlcv_provider=str(row.get("ohlcv_provider") or row.get("technical_data_source") or ""),
        plan_status=str(row.get("plan_repair_status") or row.get("plan_status") or row.get("readiness_badge") or ""),
        plan_source=str(row.get("plan_source") or ""),
        news_gate_status=str(row.get("news_gate_status") or ""),
        news_provider=str(row.get("news_provider_used") or row.get("news_provider") or ""),
        entry_readiness_after_quote_refresh=str(row.get("readiness_after_refresh") or row.get("readiness_badge") or row.get("plan_status") or ""),
        fallback_cache_used=source_pool in {"latest_artifact_only", "stale_cache", "core_watchlist"},
        current_email_fallback_used=source_pool == "current_email_section",
    )
    evidence.producer_name = str(candidate.get("producer_name") or "")
    evidence.repair_attempted = bool(row.get("repair_attempted") or row.get("plan_repair_status"))
    evidence.repair_succeeded = str(row.get("plan_repair_status") or "").lower() in {"repaired", "reanchored", "passed", "succeeded"}
    evidence.repair_failure_reason = str(row.get("repair_failure_reason") or row.get("plan_repair_reason") or "") or None
    evidence.ohlcv_refresh_attempted = bool(row.get("ohlcv_refresh_attempted"))
    evidence.technical_rebuild_attempted = bool(row.get("technical_rebuild_attempted"))
    evidence.news_refresh_attempted = bool(row.get("news_refresh_attempted"))
    evidence.news_refresh_succeeded = bool(row.get("news_refresh_succeeded"))
    evidence.news_refresh_failure_reason = str(row.get("news_refresh_failure_reason") or "") or None
    evidence.market_regime_label = _optional(row.get("market_regime_label"))
    evidence.market_sentiment_score = _number(row.get("market_sentiment_score"))
    evidence.market_action = _optional(row.get("market_action"))
    evidence.sector_name = _optional(row.get("sector_name"))
    evidence.sector_etf = _optional(row.get("sector_etf"))
    evidence.sector_regime_label = _optional(row.get("sector_regime_label"))
    evidence.sector_sentiment_score = _number(row.get("sector_sentiment_score"))
    evidence.sector_action = _optional(row.get("sector_action"))
    evidence.sentiment_boost = _number(row.get("sentiment_boost"))
    evidence.sentiment_penalty = _number(row.get("sentiment_penalty"))
    evidence.sentiment_gate_status = _optional(row.get("sentiment_gate_status"))
    evidence.sentiment_gate_reason = _optional(row.get("sentiment_gate_reason"))
    evidence.sentiment_check_attempted = bool(row.get("sentiment_check_attempted"))
    evidence.sentiment_evidence_required = bool(row.get("sentiment_evidence_required"))
    evidence.sentiment_evidence_available = bool(row.get("sentiment_evidence_available"))
    evidence.fresh_sentiment_data_available = bool(row.get("fresh_sentiment_data_available"))
    evidence.sentiment_unavailable_reason = _optional(row.get("unavailable_reason"))
    validation = row.get("ticker_validation_status") if isinstance(row.get("ticker_validation_status"), dict) else {}
    evidence.ticker_validation_status = _optional(validation.get("validation_status") or row.get("validation_status"))
    evidence.ticker_validation_errors = list(validation.get("fatal_errors") or row.get("ticker_validation_errors") or [])
    evidence.ticker_first_failed_rule = _optional(validation.get("first_failed_rule") or row.get("ticker_first_failed_rule"))
    return evidence


def mark_tradeable(evidence: ExecutionCandidateEvidence, *, ticket: Any) -> None:
    evidence.execution_eligibility = "eligible"
    evidence.gates_passed = ["fresh_quote", "valid_plan", "entry_ready", "news_gate", "broker_safety"]
    if evidence.sentiment_check_attempted:
        evidence.gates_passed.append("sentiment_gate")
    evidence.why_tradeable_now = (
        f"{evidence.ticker} passed final quote validation, entry readiness, plan geometry, news gate, "
        "sentiment gate, and execution-mode safety checks."
    )


def mark_skipped(evidence: ExecutionCandidateEvidence, reason: str) -> None:
    evidence.execution_eligibility = "rejected"
    evidence.rejection_reason = reason
    evidence.gates_failed = [part.strip() for part in reason.split(";") if part.strip()]
    evidence.why_skipped = f"{evidence.ticker or 'candidate'} skipped: {reason}"


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _optional(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None
