"""Source typing and evidence records for selected tickers."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class SelectionSourceType(str, Enum):
    LIVE_GAINER = "live_gainer"
    LIVE_MARKET_GAINER = "live_market_gainer"
    LIVE_QUOTE_COMPUTED_MOVER = "live_quote_computed_mover"
    LIVE_QUOTE_REFRESHED_SETUP = "live_quote_refreshed_setup"
    LIVE_OHLCV_REBUILT_SETUP = "live_ohlcv_rebuilt_setup"
    REPAIRED_RESEARCH_PLAN = "repaired_research_plan"
    FRESH_NEWS_CATALYST = "fresh_news_catalyst"
    FRESH_TECHNICAL_COMPOSITE = "fresh_technical_composite"
    FRESH_EMERGING_RANKED = "fresh_emerging_ranked"
    FRESH_EMERGING_DIAGNOSTICS = "fresh_emerging_diagnostics"
    CORE_WATCHLIST = "core_watchlist"
    RESEARCH_PLAN_CANDIDATE = "research_plan_candidate"
    LATEST_RANKED_CANDIDATE = "latest_ranked_candidate"
    LOCAL_CACHE_COMPUTED = "local_cache_computed"
    CURRENT_EMAIL_SECTION = "current_email_section"
    PREVIOUS_EMAIL_FALLBACK = "previous_email_fallback"
    LATEST_ARTIFACT_ONLY = "latest_artifact_only"
    STALE_CACHE = "stale_cache"
    UNKNOWN = "unknown"


@dataclass
class SelectionEvidence:
    ticker: str
    section: str
    selected_source_pool: str = ""
    selected_source_type: str = SelectionSourceType.UNKNOWN.value
    selected_reason: str = ""
    source_rank: int | None = None
    source_score: float | None = None
    final_score: float | None = None
    live_market_data_used: bool = False
    fresh_quote_used: bool = False
    fresh_news_used: bool = False
    fresh_ohlcv_used: bool = False
    fresh_technical_rebuild_used: bool = False
    plan_repaired_today: bool = False
    current_price_revalidated: bool = False
    readiness_recalculated: bool = False
    selected_from_cache: bool = False
    selected_from_latest_artifact: bool = False
    selected_from_previous_email: bool = False
    fallback_used: bool = False
    fallback_reason: str = ""
    quote_provider: str = ""
    quote_freshness: str = ""
    news_provider: str = ""
    news_gate_status: str = ""
    ohlcv_provider: str = ""
    ohlcv_freshness: str = ""
    plan_source: str = ""
    plan_status: str = ""
    is_repeat_pick: bool = False
    repeat_count_2d: int = 0
    repeat_count_7d: int = 0
    last_selected_at: str = ""
    last_selected_section: str = ""
    repeat_reason: str = ""
    repeat_allowed_reason: str = ""
    warnings: list[str] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
