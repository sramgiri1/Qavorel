"""Types for single ticker analysis."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class TickerResolution:
    input_text: str
    resolved_symbol: str = ""
    company_name: str = ""
    asset_type: str = "equity"
    exchange: str = ""
    currency: str = "USD"
    country: str = ""
    sector: str = "Unknown"
    industry: str = "Unknown"
    confidence: float = 0.0
    alternate_matches: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TickerAnalysisRequest:
    input_text: str
    run_id: str
    period: str = "1y"
    interval: str = "1d"
    provider: str = "auto"
    provider_mode: str = "live"
    include_charts: bool = True
    chart_pack: bool = True
    include_fundamentals: bool = True
    include_news: bool = True
    send_email: bool = False
    attachments_enabled: bool = False
    attach_combined_tearsheet: bool = True
    attach_individual_chart_images: bool = False
    attach_pdf_report: bool = True
    attach_self_contained_html: bool = True
    attach_report_zip: bool = False
    attach_json: bool = False
    attach_markdown: bool = False
    ticker_analysis_full_attachments: bool = False
    ticker_analysis_no_attachments: bool = False
    inline_tearsheet: bool = True
    output_only: bool = False
    allow_stale_cache: bool = False
    seed_price: float | None = None
    full_report: bool = False
    compact: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TickerDataBundle:
    resolution: TickerResolution
    quote: dict[str, Any] = field(default_factory=dict)
    ohlcv: list[dict[str, Any]] = field(default_factory=list)
    ohlcv_summary: dict[str, Any] = field(default_factory=dict)
    fundamentals: dict[str, Any] = field(default_factory=dict)
    analyst_forecasts: dict[str, Any] = field(default_factory=dict)
    ownership_profile: dict[str, Any] = field(default_factory=dict)
    peer_comparison: dict[str, Any] = field(default_factory=dict)
    earnings_event: dict[str, Any] = field(default_factory=dict)
    news: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
