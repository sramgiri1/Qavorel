"""Typed objects for M14 News and Catalyst Intelligence Lite."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class NewsWarning:
    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class NewsError:
    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class NewsConfig:
    news_system_name: str
    enabled: bool
    provider_priority: list[str]
    input_files: dict[str, str]
    output: dict[str, str]
    windows: dict[str, int]
    limits: dict[str, int]
    classification: dict[str, Any]
    scoring: dict[str, Any]
    integration: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RawNewsItem:
    ticker: str
    source_provider: str
    source_endpoint: str
    payload: dict[str, Any]
    fetched_at: str
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class NormalizedNewsItem:
    news_id: str
    ticker: str
    title: str
    summary: str = ""
    publisher: str = ""
    published_at: str | None = None
    url: str = ""
    source_provider: str = ""
    source_endpoint: str = ""
    fetched_at: str = ""
    raw_symbols: list[str] = field(default_factory=list)
    normalized_symbols: list[str] = field(default_factory=list)
    age_days: float | None = None
    duplicate_group_id: str | None = None
    relevance_score: float = 0.0
    materiality_score: float = 0.0
    sentiment_label: str = "unknown"
    catalyst_categories: list[str] = field(default_factory=list)
    risk_categories: list[str] = field(default_factory=list)
    matched_keywords: list[str] = field(default_factory=list)
    manual_review_required: bool = False
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CatalystRecord:
    catalyst_id: str
    ticker: str
    company_name: str
    generated_at: str
    category: str
    sentiment_label: str
    title: str
    summary: str
    publisher: str
    published_at: str | None
    url: str
    age_days: float | None
    relevance_score: float
    materiality_score: float
    catalyst_score_impact: float
    risk_score_impact: float
    matched_keywords: list[str] = field(default_factory=list)
    supporting_news_ids: list[str] = field(default_factory=list)
    volume_confirmation: bool = False
    breakout_confirmation: bool = False
    manual_review_required: bool = False
    source_provider: str = ""
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TickerNewsSummary:
    ticker: str
    company_name: str = ""
    news_count: int = 0
    catalyst_count: int = 0
    positive_catalyst_count: int = 0
    risk_catalyst_count: int = 0
    manual_review_count: int = 0
    top_categories: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CatalystSummary:
    generated_at: str
    news_system_name: str
    tickers_requested: int
    tickers_with_news: int
    total_news_items: int
    unique_news_items: int
    catalyst_count: int
    positive_catalyst_count: int
    risk_catalyst_count: int
    manual_review_count: int
    catalyst_counts_by_category: dict[str, int]
    provider_status: dict[str, Any]
    provider_failure_count: int
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    output_paths: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class NewsRunResult:
    generated_at: str
    news_system_name: str
    tickers: list[str]
    news_items: list[dict[str, Any]]
    catalysts: list[dict[str, Any]]
    summary: dict[str, Any]
    provider_status: dict[str, Any]
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    output_paths: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

