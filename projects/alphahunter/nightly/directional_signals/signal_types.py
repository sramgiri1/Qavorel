"""Dataclasses for professional directional signals."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


SIGNALS = {"STRONG_BUY", "BUY", "WATCH", "HOLD", "SELL_REVIEW", "SELL", "AVOID", "NEEDS_REVIEW", "DATA_BLOCKED"}
SIGNAL_STRENGTHS = {"high", "medium", "low", "blocked"}


@dataclass
class DirectionalSignalWarning:
    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DirectionalSignalError:
    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DirectionalSignalConfig:
    signal_system_name: str
    enabled: bool
    explicit_opt_in_required: bool
    environment_flag: str
    input_files: dict[str, str]
    output: dict[str, str]
    thresholds: dict[str, Any]
    scoring: dict[str, Any]
    safety: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DirectionalSignalCandidate:
    ticker: str
    company_name: str = ""
    rank: int | None = None
    previous_rank: int | None = None
    brain_v2_score: float | None = None
    previous_brain_v2_score: float | None = None
    brain_score_change: float | None = None
    base_score: float | None = None
    confidence: float | None = None
    data_quality: float | None = None
    quality_status: str = "unknown"
    sector: str | None = None
    industry: str | None = None
    tailwind_category: str | None = None
    risk_flags: list[str] = field(default_factory=list)
    missing_data: list[str] = field(default_factory=list)
    positive_drivers: list[str] = field(default_factory=list)
    negative_drivers: list[str] = field(default_factory=list)
    bucket_names: list[str] = field(default_factory=list)
    alert_context: dict[str, Any] = field(default_factory=dict)
    outcome_context: dict[str, Any] = field(default_factory=dict)
    backtest_context: dict[str, Any] = field(default_factory=dict)
    provider_quality_context: dict[str, Any] = field(default_factory=dict)
    news_catalyst_context: dict[str, Any] = field(default_factory=dict)
    earnings_context: dict[str, Any] = field(default_factory=dict)
    days_in_watchlist: int = 0
    times_in_top_25: int = 0
    first_seen_date: str | None = None
    last_seen_date: str | None = None
    source_paths: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DirectionalSignalRecord:
    ticker: str
    company_name: str
    generated_at: str
    directional_signal_mode_enabled: bool
    signal: str
    signal_strength: str
    signal_reason: str
    supporting_fields: dict[str, Any]
    positive_drivers: list[str]
    negative_drivers: list[str]
    manual_checks_required: list[str]
    blocking_issues: list[str]
    brain_v2_score: float | None
    confidence: float | None
    data_quality: float | None
    rank: int | None
    risk_flags: list[str]
    missing_data: list[str]
    alert_context: dict[str, Any]
    triage_context: dict[str, Any]
    outcome_context: dict[str, Any]
    news_catalyst_context: dict[str, Any]
    provider_quality_context: dict[str, Any]
    source_paths: dict[str, str]
    manual_confirmation_required: bool
    no_trade_execution: bool
    no_broker_integration: bool
    disclaimer: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DirectionalSignalSummary:
    generated_at: str
    signal_system_name: str
    enabled: bool
    explicit_opt_in_detected: bool
    candidate_count: int
    signal_counts: dict[str, int]
    manual_confirmation_required: bool = True
    no_trade_execution: bool = True
    no_broker_integration: bool = True
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    output_paths: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        for signal in ["STRONG_BUY", "BUY", "WATCH", "HOLD", "SELL_REVIEW", "SELL", "AVOID", "NEEDS_REVIEW", "DATA_BLOCKED"]:
            payload[f"{signal.lower()}_count"] = self.signal_counts.get(signal, 0)
        return payload


@dataclass
class DirectionalSignalRunResult:
    generated_at: str
    signal_system_name: str
    enabled: bool
    signals: list[dict[str, Any]]
    summary: dict[str, Any]
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    output_paths: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

