"""Dataclasses for sector and catalyst watchlists."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class SectorWatchlistItem:
    ticker: str
    company_name: str = ""
    sector_group: str = "Other / Unknown"
    raw_sector: str = ""
    industry: str = ""
    directional_signal: str = "WATCH"
    score: float | None = None
    confidence: float | None = None
    data_quality: float | None = None
    top_catalyst: str = ""
    catalyst_count: int = 0
    risk_flags: list[str] = field(default_factory=list)
    stale_flags: list[str] = field(default_factory=list)
    review_priority: float | None = None
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SectorSummary:
    sector_group: str
    candidate_count: int = 0
    strong_buy_count: int = 0
    buy_count: int = 0
    watch_count: int = 0
    needs_review_count: int = 0
    sell_review_count: int = 0
    avoid_count: int = 0
    catalyst_count: int = 0
    risk_count: int = 0
    stale_data_count: int = 0
    top_candidate: str = ""
    highest_risk_candidate: str = ""
    top_catalyst_summary: str = ""
    items: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SectorWatchlistRunResult:
    generated_at: str
    enabled: bool
    sectors: list[dict[str, Any]]
    items: list[dict[str, Any]]
    summary: dict[str, Any]
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    output_paths: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

