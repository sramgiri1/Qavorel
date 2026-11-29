"""Typed state contract for the Qavorel dashboard."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class DashboardActionDefinition:
    action_type: str
    label: str
    smart_profile: str | None = None
    safety_level: str = "read_only"
    confirmation_required: bool = False
    enabled_in_mockup: bool = False
    enabled_in_static_mode: bool = False
    enabled_in_action_server_mode: bool = False
    forbidden_in_this_phase: bool = False
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ResearchCandidateView:
    ticker: str
    company_name: str = ""
    sector: str = ""
    trend_view: str = "Unknown"
    research_action: str = "Needs Data"
    execution_readiness: str = "Research Only"
    current_price: str = "--"
    entry_low: str = ""
    entry_high: str = ""
    rr_display: str = "R/R unavailable"
    rr_basis: str = "R/R unavailable"
    market_regime: str = "Unknown"
    sector_regime: str = "Unknown"
    news_label: str = "Unavailable"
    news_status: str = "unknown"
    quote_freshness: str = "unknown"
    news_freshness: str = "unknown"
    ohlcv_freshness: str = "unknown"
    source_display: str = "Artifact"
    source_pools: list[str] = field(default_factory=list)
    is_repeat: bool = False
    repeat_reason: str = ""
    is_cache_fallback: bool = False
    is_live_source: bool = False
    next_step: str = "Manual review"
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    raw_evidence_refs: list[str] = field(default_factory=list)
    raw_evidence: list[dict[str, Any]] = field(default_factory=list)
    duplicate_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DashboardState:
    generated_at: str
    environment: str
    dashboard_mode: str
    artifact_root: str
    latest_run_summary: dict[str, Any]
    qavorel_version: str
    live_trading_status: str
    production_place_enabled: bool
    sandbox_enabled: bool
    provider_mode: str
    selection_mode: str
    home: dict[str, Any]
    analyze: dict[str, Any]
    research: dict[str, Any]
    execution_fill: dict[str, Any]
    sandbox: dict[str, Any]
    live: dict[str, Any]
    portfolio: dict[str, Any]
    earnings: dict[str, Any]
    sentiment: dict[str, Any]
    provider_health: list[dict[str, Any]]
    broker_connections: dict[str, Any]
    reports: list[dict[str, Any]]
    action_log: list[dict[str, Any]]
    actions: list[DashboardActionDefinition] = field(default_factory=list)
    dashboard_actions_enabled: bool = False
    dashboard_action_token: str = ""
    dashboard_action_endpoint: str = "/api/actions"
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    artifacts: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["executionFill"] = payload.pop("execution_fill")
        payload["provider_health"] = payload.pop("provider_health")
        payload["brokerConnections"] = payload.pop("broker_connections")
        payload["action_log"] = payload.pop("action_log")
        payload["providers"] = payload["provider_health"]
        payload["actionLog"] = payload["action_log"]
        payload["actions"] = [action.to_dict() if hasattr(action, "to_dict") else action for action in self.actions]
        return payload
