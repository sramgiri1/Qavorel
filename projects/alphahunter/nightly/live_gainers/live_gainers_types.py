"""Types for live gainer discovery."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class LiveGainerCandidate:
    ticker: str
    company_name: str = ""
    exchange: str = ""
    sector: str = "Unknown"
    industry: str = ""
    sp500_member: bool = False
    current_price: float | None = None
    previous_close: float | None = None
    change: float | None = None
    percent_change: float | None = None
    volume: float | None = None
    average_volume: float | None = None
    relative_volume: float | None = None
    dollar_volume: float | None = None
    intraday_high: float | None = None
    intraday_low: float | None = None
    open_price: float | None = None
    gap_percent: float | None = None
    catalyst_headline: str = ""
    catalyst_source: str = ""
    provider_source: str = ""
    provider_timestamp: str = ""
    freshness_status: str = "unknown"
    eligible_for_sp500_movers: bool = False
    eligible_for_market_movers: bool = False
    eligible_for_emerging_review: bool = False
    selected_as_mover: bool = False
    selected_as_setup_candidate: bool = False
    selected_as_emerging_candidate: bool = False
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
