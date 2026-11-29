"""Dataclasses for AlphaHunter lightweight outcome tracking."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class OutcomeWindow:
    window_name: str
    trading_days: int
    target_date: str | None = None
    target_price: float | None = None
    target_price_date: str | None = None
    return_value: float | None = None
    status: str = "pending"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PricePoint:
    date: str
    price: float
    provider: str = "unknown"
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CandidateSelection:
    selection_id: str
    ticker: str
    company_name: str
    selection_date: str
    selection_timestamp: str
    selection_rank: int
    brain_v2_score: float | None
    base_score: float | None
    confidence: float | None
    quality_status: str
    sector: str | None
    industry: str | None
    tailwind_category: str
    risk_flags: list[str]
    missing_data: list[str]
    positive_drivers: list[str]
    negative_drivers: list[str]
    provider_quality_band: str | None
    source_report_path: str
    selection_price: float | None
    selection_price_date: str | None
    selection_price_provider: str | None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CandidateOutcome:
    selection_id: str
    ticker: str
    company_name: str
    selection_date: str
    current_date: str
    selection_rank: int
    current_rank: int | None
    current_brain_v2_score: float | None
    selection_brain_v2_score: float | None
    brain_score_change: float | None
    selection_price: float | None
    current_price: float | None
    current_return: float | None
    outcome_windows: dict[str, dict[str, Any]]
    max_gain_since_selection: float | None
    max_drawdown_since_selection: float | None
    days_since_selection: int
    trading_days_since_selection: int
    stayed_in_top_25: bool
    dropped_from_top_25: bool
    current_quality_status: str | None
    original_quality_status: str
    risk_flags_at_selection: list[str]
    current_risk_flags: list[str]
    status: str
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CohortSummary:
    selection_date: str
    candidate_count: int
    average_brain_v2_score: float | None
    average_confidence: float | None
    average_current_return: float | None
    median_current_return: float | None
    one_day_hit_rate: float | None
    one_week_hit_rate: float | None
    one_month_hit_rate: float | None
    three_month_hit_rate: float | None
    average_max_gain: float | None
    average_max_drawdown: float | None
    best_candidate: dict[str, Any] | None
    weakest_candidate: dict[str, Any] | None
    pending_window_counts: dict[str, int]
    completed_window_counts: dict[str, int]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class OutcomeRunResult:
    generated_at: str
    tracker_name: str
    new_selections: list[dict[str, Any]]
    candidate_outcomes: list[dict[str, Any]]
    summary: dict[str, Any]
    cohort_summary: dict[str, Any]
    signal_attribution: dict[str, Any]
    risk_outcome_summary: dict[str, Any]
    tailwind_outcome_summary: dict[str, Any]
    output_paths: dict[str, str]
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class OutcomeStoreState:
    candidate_outcomes: list[dict[str, Any]]
    selection_history: list[dict[str, Any]]
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class OutcomeAttributionSummary:
    group_name: str
    groups: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


RiskOutcomeSummary = OutcomeAttributionSummary
TailwindOutcomeSummary = OutcomeAttributionSummary
OutcomeReport = OutcomeRunResult
OutcomeConfig = dict[str, Any]
