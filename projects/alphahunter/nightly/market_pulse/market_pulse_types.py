"""Typed contracts for Home market-pulse artifacts."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class PulseQuote:
    symbol: str
    price: float | None = None
    change: float | None = None
    change_pct: float | None = None
    open: float | None = None
    high: float | None = None
    low: float | None = None
    previous_close: float | None = None
    volume: float | None = None
    average_volume: float | None = None
    provider: str = "unavailable"
    quote_timestamp: str = ""
    fetched_at: str = ""
    age_seconds: float | None = None
    freshness_status: str = "missing"
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PulseNewsItem:
    headline: str
    source: str = "unknown"
    published_at: str = ""
    age_minutes: float | None = None
    url: str = ""
    sentiment_label: str = "Unavailable"
    risk_label: str = "Unavailable"
    impacted_symbols: list[str] = field(default_factory=list)
    impacted_sectors: list[str] = field(default_factory=list)
    provider: str = "unavailable"
    freshness_status: str = "missing"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
