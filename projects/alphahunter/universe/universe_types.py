"""Typed structures for AlphaHunter universe builds."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class MarketCapBucket:
    name: str
    min_market_cap: float | None
    max_market_cap: float | None


@dataclass(frozen=True)
class UniverseConfig:
    universe_name: str
    schema_version: str
    input_mode: str
    provider_name: str
    seed_file: str
    filters: dict[str, Any]
    output: dict[str, Any]


@dataclass
class UniverseFilterResult:
    passed: bool
    reason_code: str
    reason_message: str
    observed_value: Any
    required_value: Any
    severity: str = "exclude"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class UniverseExclusionReason:
    reason_code: str
    reason_message: str
    observed_value: Any
    required_value: Any
    severity: str = "exclude"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class UniverseCandidate:
    ticker: str
    company: dict[str, Any] | None
    security: dict[str, Any] | None
    price_history: list[dict[str, Any]]
    company_result_status: str
    security_result_status: str
    price_result_status: str
    provider_errors: list[str] = field(default_factory=list)
    provider_warnings: list[str] = field(default_factory=list)


@dataclass
class UniverseRecord:
    ticker: str
    company_id: str | None
    security_id: str | None
    company_name: str | None
    exchange: str | None
    country: str | None
    sector: str | None
    industry: str | None
    security_type: str | None
    currency: str | None
    active: bool | None
    primary_listing: bool | None
    market_cap: float | None
    share_price: float | None
    average_daily_volume: float | None
    average_daily_dollar_volume: float | None
    price_history_days: int
    market_cap_bucket: str
    included: bool
    exclusion_reasons: list[dict[str, Any]]
    data_quality: dict[str, Any]
    confidence: float
    source_references: list[dict[str, Any]]
    generated_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class UniverseAuditRecord:
    universe_name: str
    generated_at: str
    config_hash: str
    seed_file_hash: str
    provider_name: str
    provider_status_summary: dict[str, int]
    total_candidates: int
    included_count: int
    excluded_count: int
    inclusion_summary: dict[str, int]
    exclusion_summary: dict[str, int]
    filter_results_by_ticker: dict[str, list[dict[str, Any]]]
    source_references_by_ticker: dict[str, list[dict[str, Any]]]
    warnings: list[str]
    errors: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class UniverseBuildResult:
    universe_name: str
    generated_at: str
    config_used: dict[str, Any]
    provider_name: str
    total_candidates: int
    included_count: int
    excluded_count: int
    included_records: list[UniverseRecord]
    excluded_records: list[UniverseRecord]
    summary_by_bucket: dict[str, int]
    summary_by_sector: dict[str, int]
    summary_by_exclusion_reason: dict[str, int]
    warnings: list[str]
    errors: list[str]
    audit_path: str | None
    output_paths: dict[str, str]
    filter_results_by_ticker: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    source_references_by_ticker: dict[str, list[dict[str, Any]]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["included_records"] = [record.to_dict() for record in self.included_records]
        data["excluded_records"] = [record.to_dict() for record in self.excluded_records]
        return data
