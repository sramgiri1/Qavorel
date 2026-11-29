"""Provider data structures for AlphaHunter nightly provider layer."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class ProviderField:
    value: Any
    provider: str
    fetched_at: str
    confidence: float = 1.0
    notes: list[str] = field(default_factory=list)
    source_endpoint: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class FieldSource:
    field_name: str
    provider: str
    fetched_at: str
    source_endpoint: str | None = None
    confidence: float = 1.0
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ProviderConflict:
    field_name: str
    provider_a: str
    value_a: Any
    provider_b: str
    value_b: Any
    difference_percent: float
    severity: str
    resolution: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ProviderErrorRecord:
    ticker: str
    provider: str
    stage: str
    error_type: str
    error_message_sanitized: str
    timestamp: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DataQualitySummary:
    quality_score: float
    quality_band: str
    missing_fields: list[str]
    warning_fields: list[str]
    provider_conflicts: list[Any]
    confidence_adjustment: float
    notes: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TickerData:
    ticker: str
    company_name: str | None = None
    sector: str | None = None
    industry: str | None = None
    description: str | None = None
    exchange: str | None = None
    country: str | None = None
    currency: str | None = None
    latest_price: float | None = None
    latest_price_time: str | None = None
    market_cap: float | None = None
    shares_outstanding: float | None = None
    average_volume: float | None = None
    average_dollar_volume_30d: float | None = None
    price_history: list[dict[str, Any]] = field(default_factory=list)
    revenue: float | None = None
    revenue_ttm: float | None = None
    revenue_growth: float | None = None
    earnings_growth: float | None = None
    gross_margin: float | None = None
    operating_margin: float | None = None
    profit_margin: float | None = None
    free_cash_flow: float | None = None
    free_cash_flow_ttm: float | None = None
    total_debt: float | None = None
    total_cash: float | None = None
    shareholders_equity: float | None = None
    debt_to_equity: float | None = None
    return_on_equity: float | None = None
    earnings_date: str | None = None
    upcoming_earnings_date: str | None = None
    last_earnings_date: str | None = None
    recent_news: list[dict[str, Any]] = field(default_factory=list)
    analyst_events: list[dict[str, Any]] = field(default_factory=list)
    provider_sources: dict[str, dict[str, Any]] = field(default_factory=dict)
    field_sources: dict[str, dict[str, Any]] = field(default_factory=dict)
    formulas_used: dict[str, str] = field(default_factory=dict)
    missing_fields: list[str] = field(default_factory=list)
    stale_fields: list[str] = field(default_factory=list)
    provider_conflicts: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    data_quality_score: float | None = None
    data_quality_band: str | None = None
    confidence_adjustment: float = 0.0
    data_quality: dict[str, Any] = field(default_factory=dict)
    primary_provider: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "TickerData":
        fields = {field_name for field_name in cls.__dataclass_fields__}
        return cls(**{key: value for key, value in payload.items() if key in fields})


@dataclass
class ProviderResult:
    success: bool
    provider: str
    ticker: str
    data: TickerData | None = None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    fetched_at: str | None = None
    raw_payload_available: bool = False

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        if self.data:
            payload["data"] = self.data.to_dict()
        return payload


@dataclass
class ProviderRunSummary:
    generated_at: str
    provider_mode: str
    providers_enabled: list[str]
    providers_available: list[str]
    primary_provider: str
    fallback_providers: list[str]
    tickers_requested: int
    tickers_successful: int
    tickers_failed: int
    provider_failure_count: int
    provider_conflict_count: int
    field_source_counts: dict[str, int]
    fallback_counts: dict[str, int]
    cache_hit_count: int
    cache_miss_count: int
    low_quality_count: int
    warnings: list[str]
    errors: list[str]
    fmp_base_url: str | None = None
    fmp_endpoint_family: str | None = None
    fmp_requests_attempted: int = 0
    fmp_requests_succeeded: int = 0
    fmp_requests_failed: int = 0
    fmp_circuit_breaker_open: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
