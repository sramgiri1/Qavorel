"""Dataclasses for watchlist triage."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class TriageCandidate:
    ticker: str
    company_name: str
    current_rank: int | None
    previous_rank: int | None
    brain_v2_score: float | None
    previous_brain_v2_score: float | None
    brain_score_change: float | None
    base_score: float | None
    confidence: float | None
    data_quality: float | None
    quality_status: str
    sector: str | None
    industry: str | None
    tailwind_category: str
    flags: dict[str, Any]
    risk_flags: list[str]
    missing_data: list[str]
    positive_drivers: list[str]
    negative_drivers: list[str]
    outcome_context: dict[str, Any]
    days_in_watchlist: int
    times_in_top_25: int
    first_seen_date: str | None
    last_seen_date: str | None
    upcoming_earnings_date: str | None
    days_until_earnings: int | None
    provider_quality_band: str | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TriageBucketItem:
    ticker: str
    company_name: str
    bucket_name: str
    priority_score: float
    rank_in_bucket: int
    reason: str
    supporting_fields: dict[str, Any]
    risk_flags: list[str]
    missing_data: list[str]
    outcome_context: dict[str, Any]
    recommended_review_action: str
    source_paths: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TriageBucket:
    bucket_name: str
    display_name: str
    items: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ReviewQueueItem:
    review_id: str
    ticker: str
    company_name: str
    reason: str
    severity: str
    bucket_names: list[str]
    priority_score: float
    risk_flags: list[str]
    missing_data: list[str]
    outcome_context: dict[str, Any]
    created_at: str
    status: str = "open"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class WatchlistMemoryRecord:
    ticker: str
    company_name: str
    first_seen_date: str
    last_seen_date: str
    days_seen: int
    times_in_top_25: int
    times_in_new_entrants: int
    times_in_rising_candidates: int
    times_in_confirmed_watchlist: int
    times_in_high_risk: int
    highest_brain_v2_score: float | None
    latest_brain_v2_score: float | None
    highest_rank: int | None
    latest_rank: int | None
    latest_bucket_names: list[str]
    latest_status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DroppedCandidateRecord:
    ticker: str
    company_name: str
    last_seen_date: str | None
    last_rank: int | None
    last_brain_v2_score: float | None
    current_rank: int | None
    current_brain_v2_score: float | None
    score_change: float | None
    reason_inferred: str
    risk_flags: list[str]
    outcome_context: dict[str, Any]
    status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TriageRunResult:
    generated_at: str
    triage_name: str
    buckets: dict[str, list[dict[str, Any]]]
    review_queue: list[dict[str, Any]]
    summary: dict[str, Any]
    watchlist_memory: list[dict[str, Any]]
    dropped_candidates: list[dict[str, Any]]
    output_paths: dict[str, str]
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


TriageConfig = dict[str, Any]
TriageSummary = dict[str, Any]
TriageWarning = dict[str, Any]
TriageError = dict[str, Any]
