"""Typed records for M19 technical signal outcome tracking."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class TechnicalPerformanceWarning:
    message: str
    ticker: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TechnicalPerformanceError:
    message: str
    ticker: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TechnicalSignalEvent:
    event_id: str
    ticker: str
    company_name: str
    event_date: str
    generated_at: str
    directional_signal: str | None = None
    technical_label: str | None = None
    technical_subtype: str | None = None
    technical_composite_score: float | None = None
    trend_score: float | None = None
    momentum_score: float | None = None
    volume_confirmation_score: float | None = None
    volatility_risk_score: float | None = None
    technical_risks: list[str] = field(default_factory=list)
    technical_conflicts: list[str] = field(default_factory=list)
    indicator_flags: list[str] = field(default_factory=list)
    alignment_category: str | None = None
    brain_v2_score: float | None = None
    confidence: float | None = None
    data_quality: float | None = None
    sector_group: str | None = None
    price_at_event: float | None = None
    price_date: str | None = None
    source_paths: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TechnicalOutcomeWindow:
    event_id: str
    ticker: str
    event_date: str
    window_name: str
    trading_days: int
    entry_price: float | None = None
    target_price: float | None = None
    target_date: str | None = None
    forward_return: float | None = None
    max_gain: float | None = None
    max_drawdown: float | None = None
    status: str = "pending"
    pending_reason: str | None = None
    source: str = "unknown"
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TechnicalCohortResult:
    cohort_name: str
    cohort_type: str
    window_name: str
    completed_count: int = 0
    pending_count: int = 0
    unavailable_count: int = 0
    average_return: float | None = None
    median_return: float | None = None
    hit_rate: float | None = None
    average_max_gain: float | None = None
    average_max_drawdown: float | None = None
    best_ticker: str | None = None
    worst_ticker: str | None = None
    limited_sample_warning: bool = False
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TechnicalAlignmentPerformance:
    category: str
    window_name: str
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TechnicalIndicatorEffectiveness:
    indicator_flag: str
    window_name: str
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TechnicalCalibrationSuggestion:
    suggestion_id: str
    suggestion_type: str
    evidence_basis: str
    sample_size: int
    affected_labels: list[str]
    suggestion: str
    confidence: str
    apply_automatically: bool = False
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TechnicalPerformanceSummary:
    generated_at: str
    technical_performance_system_name: str
    enabled: bool
    mode: str
    provider_calls_made: int
    fmp_calls_made: int
    local_only_mode: bool
    events_total: int
    events_added_this_run: int
    outcome_windows_total: int
    completed_windows: int
    pending_windows: int
    unavailable_windows: int
    technical_label_cohort_count: int
    alignment_cohort_count: int
    indicator_effectiveness_count: int
    strongest_completed_cohort: str | None = None
    weakest_completed_cohort: str | None = None
    largest_drawdown_cohort: str | None = None
    limited_sample_warnings: list[str] = field(default_factory=list)
    calibration_suggestion_count: int = 0
    output_paths: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TechnicalPerformanceRunResult:
    generated_at: str
    enabled: bool
    mode: str
    events: list[dict[str, Any]] = field(default_factory=list)
    outcome_windows: list[dict[str, Any]] = field(default_factory=list)
    cohorts: list[dict[str, Any]] = field(default_factory=list)
    alignment_performance: list[dict[str, Any]] = field(default_factory=list)
    indicator_effectiveness: list[dict[str, Any]] = field(default_factory=list)
    calibration_suggestions: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)
    output_paths: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


TechnicalPerformanceConfig = dict[str, Any]
