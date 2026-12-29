"""Candidate-level sentiment gate rules."""

from __future__ import annotations

from typing import Any

from .sector_mapping import sector_etf_for, sector_from_candidate
from .sentiment_config import SentimentConfig, sentiment_config_from_runtime
from .sentiment_types import CandidateSentimentEvidence, MarketSentimentSnapshot, SectorSentimentSnapshot


def sentiment_enabled_for_execution_mode(mode: str, config: SentimentConfig | dict[str, Any] | None = None) -> bool:
    cfg = config if isinstance(config, SentimentConfig) else sentiment_config_from_runtime(config or {})
    mode_value = str(mode or "")
    if mode_value == "sandbox_preview":
        return cfg.enabled_for_sandbox_preview
    if mode_value in {"sandbox_place", "finnhub_paper"}:
        return cfg.enabled_for_sandbox_place
    if mode_value == "production_preview":
        return cfg.enabled_for_production_preview
    if mode_value in {"live_canary_locked", "live_place_locked", "execution_manifest_only"}:
        return cfg.enabled_for_live_dry_run
    if mode_value == "earnings":
        return cfg.enabled_for_earnings
    if mode_value == "portfolio":
        return cfg.enabled_for_portfolio
    return cfg.enabled_for_research


def attach_sentiment_to_candidate(
    row: dict[str, Any],
    *,
    execution_mode: str,
    config: SentimentConfig | dict[str, Any] | None,
    market_snapshot: MarketSentimentSnapshot,
    sector_snapshot: SectorSentimentSnapshot | None,
) -> CandidateSentimentEvidence:
    cfg = config if isinstance(config, SentimentConfig) else sentiment_config_from_runtime(config or {})
    ticker = str(row.get("ticker") or "").upper()
    sector = sector_from_candidate(row)
    sector_snap = sector_snapshot
    evidence = CandidateSentimentEvidence(
        ticker=ticker,
        company_name=str(row.get("company_name") or "") or None,
        sector_name=sector,
        sector_etf=sector_snap.sector_etf if sector_snap else sector_etf_for(sector),
        market_regime_label=market_snapshot.market_regime_label,
        market_sentiment_score=market_snapshot.market_sentiment_score,
        market_action=market_snapshot.market_action,
        sector_regime_label=sector_snap.sector_regime_label if sector_snap else "Unknown",
        sector_sentiment_score=sector_snap.sector_sentiment_score if sector_snap else None,
        sector_action=sector_snap.sector_action if sector_snap else "warn",
        sentiment_evidence_required=_evidence_required(execution_mode, cfg),
        sentiment_evidence_available=_available(market_snapshot, sector_snap),
        fresh_sentiment_data_available=_fresh(market_snapshot, sector_snap),
    )
    _score_impact(evidence)
    _gate(evidence, execution_mode=execution_mode, cfg=cfg)
    _write_to_row(row, evidence)
    return evidence


def _gate(evidence: CandidateSentimentEvidence, *, execution_mode: str, cfg: SentimentConfig) -> None:
    mode = str(execution_mode or "")
    risk_mode = str(cfg.sentiment_risk_mode or "normal")
    current_live = mode in {"live_canary_locked", "live_place_locked", "execution_manifest_only"}
    sandbox = mode in {"sandbox_preview", "sandbox_place", "finnhub_paper"}
    production_preview = mode == "production_preview"
    unknown = evidence.market_regime_label == "Unknown" or evidence.sector_regime_label == "Unknown"
    if unknown and _unknown_blocks(mode, cfg):
        evidence.sentiment_gate_status = "blocked"
        evidence.sentiment_gate_reason = "Sentiment unavailable and strict sentiment is required for this execution mode."
        evidence.unavailable_reason = "unknown_sentiment_strict_block"
        evidence.candidate_action = "blocked"
        return
    if not evidence.fresh_sentiment_data_available and _fresh_required(mode, cfg):
        evidence.sentiment_gate_status = "blocked"
        evidence.sentiment_gate_reason = "Fresh sentiment data is required for this execution mode."
        evidence.unavailable_reason = "fresh_sentiment_required"
        evidence.candidate_action = "blocked"
        return
    if evidence.market_regime_label == "Severe Risk-Off":
        if sandbox and cfg.severe_risk_off_blocks_sandbox and not cfg.allow_sandbox_in_risk_off:
            evidence.sentiment_gate_status = "blocked"
            evidence.sentiment_gate_reason = "Market regime is Severe Risk-Off; new long sandbox entries are blocked in conservative mode."
            evidence.candidate_action = "blocked"
            return
        if production_preview and cfg.severe_risk_off_blocks_production_preview and not cfg.allow_preview_in_risk_off:
            evidence.sentiment_gate_status = "blocked"
            evidence.sentiment_gate_reason = "Market regime is Severe Risk-Off; production preview is blocked unless explicitly overridden."
            evidence.candidate_action = "blocked"
            return
        if current_live and cfg.severe_risk_off_blocks_future_live:
            evidence.sentiment_gate_status = "blocked"
            evidence.sentiment_gate_reason = "Market regime is Severe Risk-Off; future live tickets are blocked."
            evidence.candidate_action = "blocked"
            return
        evidence.sentiment_gate_status = "penalized"
        evidence.sentiment_gate_reason = "Market regime is Severe Risk-Off; candidate is penalized and remains subject to all hard gates."
        evidence.candidate_action = "penalize"
        return
    if evidence.sector_regime_label == "Sector Severe Headwind":
        if sandbox and risk_mode == "conservative" and cfg.sector_severe_headwind_blocks_sandbox_conservative and not cfg.allow_sandbox_in_sector_headwind:
            evidence.sentiment_gate_status = "blocked"
            evidence.sentiment_gate_reason = "Sector regime is Severe Headwind; conservative sandbox entries are blocked."
            evidence.candidate_action = "blocked"
            return
        if production_preview and risk_mode == "conservative" and cfg.sector_severe_headwind_blocks_production_preview_conservative:
            evidence.sentiment_gate_status = "blocked"
            evidence.sentiment_gate_reason = "Sector regime is Severe Headwind; conservative production preview is blocked."
            evidence.candidate_action = "blocked"
            return
        if current_live and cfg.sector_severe_headwind_blocks_future_live:
            evidence.sentiment_gate_status = "blocked"
            evidence.sentiment_gate_reason = "Sector regime is Severe Headwind; future live tickets are blocked."
            evidence.candidate_action = "blocked"
            return
        evidence.sentiment_gate_status = "penalized"
        evidence.sentiment_gate_reason = "Sector regime is Severe Headwind; candidate is penalized and remains subject to all hard gates."
        evidence.candidate_action = "penalize"
        return
    if unknown:
        evidence.sentiment_gate_status = "warning"
        evidence.sentiment_gate_reason = "Sentiment check attempted, but complete market/sector evidence was unavailable."
        evidence.unavailable_reason = "unknown_sentiment"
        evidence.candidate_action = "warn"
        evidence.warnings.append(evidence.sentiment_gate_reason)
        return
    if evidence.market_regime_label == "Risk-Off" or evidence.sector_regime_label == "Sector Headwind":
        evidence.sentiment_gate_status = "penalized"
        evidence.sentiment_gate_reason = "Risk-off market or sector headwind; candidate remains eligible only if hard execution gates pass."
        evidence.candidate_action = "penalize"
        return
    if evidence.market_regime_label == "Mixed" or evidence.sector_regime_label == "Sector Neutral":
        evidence.sentiment_gate_status = "warning"
        evidence.sentiment_gate_reason = "Mixed market or neutral sector backdrop; sentiment warning attached."
        evidence.candidate_action = "warn"
        return
    evidence.sentiment_gate_status = "passed"
    evidence.sentiment_gate_reason = "Market and sector sentiment do not block this candidate."
    evidence.candidate_action = "allow"


def _score_impact(evidence: CandidateSentimentEvidence) -> None:
    market = float(evidence.market_sentiment_score or 0.0)
    sector = float(evidence.sector_sentiment_score or 0.0)
    raw = (market * 0.10) + (sector * 0.15)
    if raw >= 0:
        evidence.sentiment_boost = round(raw, 2)
        evidence.sentiment_penalty = 0.0
    else:
        evidence.sentiment_boost = 0.0
        evidence.sentiment_penalty = round(abs(raw), 2)


def _evidence_required(mode: str, cfg: SentimentConfig) -> bool:
    if mode in {"sandbox_preview", "sandbox_place", "finnhub_paper"}:
        return cfg.sentiment_check_required_for_sandbox_ticket
    if mode == "production_preview":
        return cfg.sentiment_check_required_for_production_preview_ticket
    if mode in {"live_canary_locked", "live_place_locked", "execution_manifest_only"}:
        return cfg.sentiment_check_required_for_future_live_ticket
    return False


def _unknown_blocks(mode: str, cfg: SentimentConfig) -> bool:
    if mode in {"sandbox_preview", "sandbox_place", "finnhub_paper"}:
        return cfg.unknown_sentiment_blocks_sandbox
    if mode == "production_preview":
        return cfg.unknown_sentiment_blocks_production_preview
    if mode in {"live_canary_locked", "live_place_locked", "execution_manifest_only"}:
        return cfg.unknown_sentiment_blocks_future_live
    return cfg.unknown_sentiment_blocks_research


def _fresh_required(mode: str, cfg: SentimentConfig) -> bool:
    if mode in {"sandbox_preview", "sandbox_place", "finnhub_paper"}:
        return cfg.fresh_sentiment_data_required_for_sandbox
    if mode == "production_preview":
        return cfg.fresh_sentiment_data_required_for_production_preview
    if mode in {"live_canary_locked", "live_place_locked", "execution_manifest_only"}:
        return cfg.fresh_sentiment_data_required_for_future_live
    return cfg.fresh_sentiment_data_required_for_research


def _available(market: MarketSentimentSnapshot, sector: SectorSentimentSnapshot | None) -> bool:
    return market.market_regime_label != "Unknown" and bool(sector and sector.sector_regime_label != "Unknown")


def _fresh(market: MarketSentimentSnapshot, sector: SectorSentimentSnapshot | None) -> bool:
    good = {"fresh", "fresh_cache"}
    return str(market.data_freshness) in good and bool(sector and str(sector.data_freshness) in good)


def _write_to_row(row: dict[str, Any], evidence: CandidateSentimentEvidence) -> None:
    payload = evidence.to_dict()
    row["sentiment_evidence"] = payload
    for key, value in payload.items():
        row[key] = value
    row["market_regime_label"] = evidence.market_regime_label
    row["sector_regime_label"] = evidence.sector_regime_label
    row["sentiment_gate_status"] = evidence.sentiment_gate_status
    row["sentiment_gate_reason"] = evidence.sentiment_gate_reason
