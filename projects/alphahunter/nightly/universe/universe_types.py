"""Typed objects for M9 universe management."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal


ExclusionSeverity = Literal["info", "warning", "hard"]


@dataclass
class UniverseConfig:
    schema_version: str
    universe_name: str
    enabled: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class UniverseSourceRecord:
    ticker: str
    name_optional: str = ""
    source: str = ""
    notes: str = ""
    row_number: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class UniverseCandidate:
    ticker: str
    normalized_ticker: str
    company_name: str = ""
    source: str = ""
    manually_included: bool = False
    manually_excluded: bool = False
    persistent_exclusion: bool = False
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class UniverseEnrichedRecord:
    ticker: str
    company_name: str = ""
    exchange: str | None = None
    sector: str | None = None
    industry: str | None = None
    security_type: str | None = None
    latest_price: float | None = None
    market_cap: float | None = None
    average_dollar_volume_30d: float | None = None
    price_history_days: int | None = None
    provider_quality_score: float | None = None
    provider_quality_band: str | None = None
    provider_sources: dict[str, Any] = field(default_factory=dict)
    missing_fields: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    source: str = ""
    notes: str = ""
    manually_included: bool = False
    manually_excluded: bool = False
    persistent_exclusion: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class UniverseFilterResult:
    ticker: str
    passed: bool
    reason_code: str = ""
    reason: str = ""
    severity: ExclusionSeverity = "info"
    evidence: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class UniverseExclusion:
    ticker: str
    reason_code: str
    reason: str
    severity: ExclusionSeverity
    source: str
    evidence: dict[str, Any] = field(default_factory=dict)
    suggested_action: str = "review"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class UniverseSummary:
    generated_at: str
    universe_name: str
    source_symbol_count: int
    unique_symbol_count: int
    enriched_symbol_count: int
    eligible_count: int
    excluded_count: int
    final_universe_path: str
    final_compat_universe_path: str
    exclusion_counts_by_reason: dict[str, int]
    sector_counts: dict[str, int]
    industry_counts: dict[str, int]
    market_cap_distribution: dict[str, int]
    liquidity_distribution: dict[str, int]
    provider_quality_distribution: dict[str, int]
    manual_include_count: int
    manual_exclude_count: int
    persistent_exclusion_count: int
    warnings: list[str]
    errors: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class UniverseBuildResult:
    generated_at: str
    eligible: list[dict[str, Any]]
    excluded: list[dict[str, Any]]
    summary: dict[str, Any]
    cleanup_suggestions: list[dict[str, Any]]
    output_paths: dict[str, str]
    warnings: list[str]
    errors: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class UniverseWarning:
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class UniverseError:
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

