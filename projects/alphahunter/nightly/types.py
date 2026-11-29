"""Shared types for the AlphaHunter nightly scanner MVP."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class UniverseTicker:
    ticker: str
    name_optional: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StockData:
    ticker: str
    company_name: str
    info: dict[str, Any]
    price_history: list[dict[str, Any]]
    fetched_at: str
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TickerFailure:
    ticker: str
    error_type: str
    error_message: str
    stage: str
    timestamp: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ScoredCandidate:
    ticker: str
    company_name: str
    score: float
    confidence: float
    passed_filters: bool
    filter_failures: list[str]
    signals: dict[str, Any]
    score_breakdown: dict[str, Any]
    risk_flags: list[str]
    missing_data: list[str]
    tailwind: dict[str, Any]
    reasons: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ScannerResult:
    generated_at: str
    config_used: dict[str, Any]
    tickers_loaded: int
    tickers_scanned: int
    passed_filters: int
    failed_filters: int
    failures: list[dict[str, Any]]
    filtered_out: list[dict[str, Any]]
    all_scored_candidates: list[dict[str, Any]]
    top_25: list[dict[str, Any]]
    output_paths: dict[str, str]
    disclaimer: str
    provider_summary: dict[str, Any] = field(default_factory=dict)
    brain_v2_summary: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
