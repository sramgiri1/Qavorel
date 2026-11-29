"""Types for requested-count fill results."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


FILL_STATUSES = {
    "not_started",
    "scanning_initial_pool",
    "expanding_sp500_pool",
    "expanding_market_pool",
    "expanding_emerging_pool",
    "refreshing_quotes",
    "repairing_plans",
    "applying_news_gate",
    "applying_sandbox_gate",
    "filled",
    "exhausted_all_pools",
    "provider_budget_exhausted",
    "user_hard_timeout_reached",
    "failed_internal_error",
}


@dataclass
class FillSectionStatus:
    section: str
    requested_count: int
    filled_count: int
    selected_tickers: list[str] = field(default_factory=list)
    candidate_pool_size: int = 0
    candidates_scanned: int = 0
    candidates_repaired: int = 0
    candidates_rejected: int = 0
    rejection_reasons: dict[str, int] = field(default_factory=dict)
    status: str = "filled"
    required: bool = True
    pools_scanned: list[dict[str, Any]] = field(default_factory=list)
    terminal_reason: str = ""
    gate_mode: str = "research"
    quote_source: str = ""
    news_gate_influence: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "section": self.section,
            "requested_count": self.requested_count,
            "filled_count": self.filled_count,
            "selected_tickers": self.selected_tickers,
            "candidate_pool_size": self.candidate_pool_size,
            "candidates_scanned": self.candidates_scanned,
            "candidates_repaired": self.candidates_repaired,
            "candidates_rejected": self.candidates_rejected,
            "rejection_reasons": self.rejection_reasons,
            "status": self.status,
            "required": self.required,
            "pools_scanned": self.pools_scanned,
            "terminal_reason": self.terminal_reason,
            "gate_mode": self.gate_mode,
            "quote_source": self.quote_source,
            "news_gate_influence": self.news_gate_influence,
        }


@dataclass
class FillResult:
    enabled: bool
    status: str
    sections: dict[str, FillSectionStatus] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    output_paths: dict[str, Any] = field(default_factory=dict)
    heartbeat_path: str | None = None

    @property
    def filled(self) -> bool:
        return self.status == "filled"

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "status": self.status,
            "sections": {key: value.to_dict() for key, value in self.sections.items()},
            "errors": self.errors,
            "warnings": self.warnings,
            "output_paths": self.output_paths,
            "heartbeat_path": self.heartbeat_path,
        }
