"""Types for shared execution candidate fill."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class ExecutionMode(str, Enum):
    SANDBOX_PREVIEW = "sandbox_preview"
    SANDBOX_PLACE = "sandbox_place"
    FINNHUB_PAPER = "finnhub_paper"
    PRODUCTION_PREVIEW = "production_preview"
    LIVE_CANARY_LOCKED = "live_canary_locked"
    LIVE_PLACE_LOCKED = "live_place_locked"
    EXECUTION_DRY_RUN = "execution_dry_run"
    EXECUTION_MANIFEST_ONLY = "execution_manifest_only"


@dataclass
class ExecutionFillRequest:
    run_id: str
    profile_name: str
    execution_mode: ExecutionMode | str
    target_ticket_count: int
    quantity: int
    side: str = "BUY"
    broker_environment: str = "sandbox"
    preview_only: bool = False
    place_allowed: bool = False
    live_place_allowed: bool = False
    production_place_allowed: bool = False
    order_type: str = "LIMIT"
    order_term: str = "GOOD_FOR_DAY"
    market_session: str = "REGULAR"
    selection_mode: str = "live-first"
    source_sections: list[str] = field(default_factory=list)
    candidate_universe: str = "digest"
    exclude_existing_holdings: bool = False
    exclude_open_orders: bool = True
    open_order_tickers: list[str] = field(default_factory=list)
    open_orders_loaded: bool = False
    exclude_already_tested_tickers: bool = True
    allow_repeat_tickers: bool = False
    allow_partial_execution_batch: bool = False
    selected_section_groups: list[str] = field(default_factory=list)
    allow_unscored_fallback_pools: bool = False
    excluded_tickers: list[str] = field(default_factory=list)
    watchlist_tickers: list[str] = field(default_factory=list)
    require_fresh_quote: bool = True
    require_fresh_news: bool = True
    require_fresh_ohlcv: bool = False
    require_valid_plan: bool = True
    require_entry_ready: bool = True
    require_reward_risk: bool = True
    require_broker_preflight: bool = False
    max_total_candidates: int | None = None
    max_quote_calls: int | None = None
    max_news_calls: int | None = None
    max_ohlcv_calls: int | None = None
    max_runtime_seconds: int | None = None
    strict_live_source_requirement: bool = False
    market_sentiment_enabled: bool = True
    sector_sentiment_enabled: bool = True
    sentiment_risk_mode: str = "normal"
    sentiment_check_required: bool = True
    require_fresh_sentiment: bool = False
    unknown_sentiment_blocks: bool = False
    preflight_errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def mode_value(self) -> str:
        return self.execution_mode.value if isinstance(self.execution_mode, ExecutionMode) else str(self.execution_mode)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["execution_mode"] = self.mode_value()
        return payload


@dataclass
class ExecutionCandidateEvidence:
    ticker: str
    source_pool: str
    execution_mode: str
    source_section: str | None = None
    quote_status: str | None = None
    quote_provider: str | None = None
    quote_timestamp: str | None = None
    quote_age_seconds: float | None = None
    ohlcv_status: str | None = None
    ohlcv_provider: str | None = None
    plan_status: str | None = None
    plan_source: str | None = None
    news_gate_status: str | None = None
    news_provider: str | None = None
    entry_readiness_after_quote_refresh: str | None = None
    existing_holding_status: str = "not_checked"
    existing_quantity: int | None = None
    open_order_status: str = "not_checked"
    execution_eligibility: str = "not_attempted"
    rejection_reason: str | None = None
    fallback_cache_used: bool = False
    current_email_fallback_used: bool = False
    gates_passed: list[str] = field(default_factory=list)
    gates_failed: list[str] = field(default_factory=list)
    why_tradeable_now: str | None = None
    why_skipped: str | None = None
    producer_name: str | None = None
    repair_attempted: bool = False
    repair_succeeded: bool = False
    repair_failure_reason: str | None = None
    ohlcv_refresh_attempted: bool = False
    technical_rebuild_attempted: bool = False
    news_refresh_attempted: bool = False
    news_refresh_succeeded: bool = False
    news_refresh_failure_reason: str | None = None
    market_regime_label: str | None = None
    market_sentiment_score: float | None = None
    market_action: str | None = None
    sector_name: str | None = None
    sector_etf: str | None = None
    sector_regime_label: str | None = None
    sector_sentiment_score: float | None = None
    sector_action: str | None = None
    sentiment_boost: float | None = None
    sentiment_penalty: float | None = None
    sentiment_gate_status: str | None = None
    sentiment_gate_reason: str | None = None
    sentiment_check_attempted: bool = False
    sentiment_evidence_required: bool = False
    sentiment_evidence_available: bool = False
    fresh_sentiment_data_available: bool = False
    sentiment_unavailable_reason: str | None = None
    trend_view: str | None = None
    trade_action: str | None = None
    execution_readiness: str | None = None
    primary_timeframe: str | None = None
    stop_framework: dict[str, Any] = field(default_factory=dict)
    reward_risk_framework: dict[str, Any] = field(default_factory=dict)
    event_reaction: dict[str, Any] = field(default_factory=dict)
    news_reaction_state: str | None = None
    volatility_profile: dict[str, Any] = field(default_factory=dict)
    precision_policy: dict[str, Any] = field(default_factory=dict)
    decision_semantics: dict[str, Any] = field(default_factory=dict)
    ticker_validation_status: str | None = None
    ticker_validation_errors: list[str] = field(default_factory=list)
    ticker_first_failed_rule: str | None = None
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ExecutionFillResult:
    request: ExecutionFillRequest
    terminal_status: str
    search_terminal_status: str | None = None
    placement_release_status: str | None = None
    built_tickets: list[Any] = field(default_factory=list)
    tickets_for_broker: list[Any] = field(default_factory=list)
    evidence: list[ExecutionCandidateEvidence] = field(default_factory=list)
    rejections: list[dict[str, Any]] = field(default_factory=list)
    skipped_existing_holdings: list[dict[str, Any]] = field(default_factory=list)
    selected_source_pools: list[str] = field(default_factory=list)
    pools_scanned: list[str] = field(default_factory=list)
    candidates_attempted: int = 0
    candidate_seeds_loaded: int = 0
    unique_candidates_attempted: int = 0
    validation_attempts: int = 0
    duplicate_seed_skips: int = 0
    duplicate_ticket_skips: int = 0
    eligible_tickets_built: int = 0
    execution_rejections: int = 0
    candidate_producers: list[dict[str, Any]] = field(default_factory=list)
    producer_order_used: list[str] = field(default_factory=list)
    producers_exhausted_count: int = 0
    producers_not_started_count: int = 0
    producers_skipped_count: int = 0
    execution_candidate_attempt_limit: int | None = None
    execution_candidate_seeds_remaining_estimate: int | None = None
    budget_exhausted: str | None = None
    place_only_when_requested_count_filled: bool = True
    allow_partial_execution_batch: bool = False
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def execution_requested_count(self) -> int:
        return int(self.request.target_ticket_count)

    @property
    def execution_ticket_count(self) -> int:
        return len(self.tickets_for_broker)

    @property
    def execution_built_count(self) -> int:
        return len(self.built_tickets)

    def to_dict(self) -> dict[str, Any]:
        search_terminal_status = self.search_terminal_status or self.terminal_status
        placement_release_status = self.placement_release_status or "not_applicable_preview_only"
        return {
            "request": self.request.to_dict(),
            "terminal_status": search_terminal_status,
            "search_terminal_status": search_terminal_status,
            "placement_release_status": placement_release_status,
            "target_ticket_count": self.execution_requested_count,
            "requested_count": self.execution_requested_count,
            "execution_requested_count": self.execution_requested_count,
            "execution_filled_count": self.execution_built_count,
            "execution_built_count": self.execution_built_count,
            "execution_ticket_count": self.execution_ticket_count,
            "execution_tickets_built": self.execution_built_count,
            "tickets_built": self.execution_built_count,
            "tickets": [_ticket_to_dict(ticket) for ticket in self.built_tickets],
            "tickets_for_broker": [_ticket_to_dict(ticket) for ticket in self.tickets_for_broker],
            "evidence": [item.to_dict() for item in self.evidence],
            "rejections": self.rejections,
            "skipped_existing_holdings": self.skipped_existing_holdings,
            "selected_source_pools": self.selected_source_pools,
            "pools_scanned": self.pools_scanned,
            "candidates_attempted": self.candidates_attempted,
            "candidate_seeds_loaded": self.candidate_seeds_loaded,
            "unique_candidates_attempted": self.unique_candidates_attempted,
            "validation_attempts": self.validation_attempts,
            "duplicate_seed_skips": self.duplicate_seed_skips,
            "duplicate_ticket_skips": self.duplicate_ticket_skips,
            "eligible_tickets_built": self.eligible_tickets_built,
            "execution_rejections": self.execution_rejections,
            "candidate_producers": self.candidate_producers,
            "producer_order_used": self.producer_order_used,
            "producers_exhausted_count": self.producers_exhausted_count,
            "producers_not_started_count": self.producers_not_started_count,
            "producers_skipped_count": self.producers_skipped_count,
            "execution_candidate_attempt_limit": self.execution_candidate_attempt_limit,
            "max_total_candidates": self.request.max_total_candidates,
            "execution_candidate_seeds_remaining_estimate": self.execution_candidate_seeds_remaining_estimate,
            "budget_exhausted": self.budget_exhausted,
            "sentiment_enabled": bool(self.request.market_sentiment_enabled or self.request.sector_sentiment_enabled),
            "sentiment_risk_mode": self.request.sentiment_risk_mode,
            "allow_partial_execution_batch": self.allow_partial_execution_batch,
            "place_only_when_requested_count_filled": self.place_only_when_requested_count_filled,
            "warnings": self.warnings,
            "errors": self.errors,
        }


def _ticket_to_dict(ticket: Any) -> dict[str, Any]:
    if hasattr(ticket, "to_dict"):
        return ticket.to_dict()
    if isinstance(ticket, dict):
        return ticket
    return {"value": str(ticket)}
