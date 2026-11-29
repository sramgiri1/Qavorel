"""Types for Qavorel live news and catalyst gating."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class NewsCatalystEvent:
    ticker: str
    headline: str
    summary: str = ""
    source: str = ""
    source_url: str = ""
    published_at: str | None = None
    fetched_at: str | None = None
    provider: str = ""
    category: str = "unclassified"
    sentiment_label: str = "uncertain"
    severity: str = "medium"
    relevance_score: int = 0
    provider_sentiment_score: float | None = None
    match_score: float | None = None
    image_url: str = ""
    language: str = ""
    entities: list[dict[str, Any]] = field(default_factory=list)
    confidence: str = "low"
    material: bool = False
    manual_review_required: bool = False
    freshness_status: str = "unknown"
    raw_event_id: str | None = None
    symbols: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class NewsCatalystSummary:
    ticker: str
    latest_news_checked: bool
    latest_news_checked_at: str | None = None
    news_provider_used: str = ""
    news_lookback_hours: int = 72
    headline_count: int = 0
    material_headline_count: int = 0
    positive_catalyst_count: int = 0
    negative_catalyst_count: int = 0
    uncertain_catalyst_count: int = 0
    severe_negative_count: int = 0
    latest_material_headline: str = ""
    catalyst_summary_bullets: list[str] = field(default_factory=list)
    catalyst_risk_label: str = "News Unavailable"
    catalyst_action: str = "block_sandbox"
    news_gate_status: str = "unavailable"
    news_gate_reason: str = "latest news was not checked"
    source_paths: list[str] = field(default_factory=list)
    top_headlines: list[dict[str, Any]] = field(default_factory=list)
    provider_status: str = "unavailable"
    provider_attempts: list[dict[str, Any]] = field(default_factory=list)
    news_source_mode: str = "provider_unavailable"
    live_news_verified: bool = False
    catalyst_score: float = 30.0
    catalyst_score_reason: str = "news unavailable"
    catalyst_score_components: dict[str, Any] = field(default_factory=dict)
    news_rank_adjustment: float = -20.0
    catalyst_risk_penalty: float = 20.0
    catalyst_boost: float = 0.0
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def utc_now() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
