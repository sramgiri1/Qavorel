"""Dataclasses for local data freshness checks."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class FreshnessFileStatus:
    label: str
    path: str
    exists: bool
    modified_at: str | None = None
    age_hours: float | None = None
    status: str = "unknown"
    severity: str = "warning"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CandidateFreshness:
    ticker: str
    price_stale: bool = False
    fundamentals_stale: bool = False
    news_stale: bool = False
    provider_validation_stale: bool = False
    stale_critical_data: bool = False
    stale_noncritical_data: bool = False
    stale_flags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class FreshnessRunResult:
    generated_at: str
    enabled: bool
    run_level: list[dict[str, Any]]
    candidate_freshness: list[dict[str, Any]]
    summary: dict[str, Any]
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    output_paths: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

