"""Dataclasses for Qavorel market and sector sentiment."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class MarketSentimentSnapshot:
    run_id: str
    generated_at: str
    trading_session: str
    market_date: str
    provider_mode: str
    quote_provider: str
    data_freshness: str
    spy_price: float | None = None
    spy_return_1d: float | None = None
    spy_return_5d: float | None = None
    spy_return_20d: float | None = None
    qqq_return_1d: float | None = None
    qqq_return_5d: float | None = None
    qqq_return_20d: float | None = None
    iwm_return_1d: float | None = None
    iwm_return_5d: float | None = None
    dia_return_1d: float | None = None
    spy_above_sma20: bool | None = None
    spy_above_sma50: bool | None = None
    spy_above_sma200: bool | None = None
    qqq_above_sma20: bool | None = None
    qqq_above_sma50: bool | None = None
    qqq_above_sma200: bool | None = None
    iwm_above_sma20: bool | None = None
    iwm_above_sma50: bool | None = None
    vix_level: float | None = None
    vix_change_1d: float | None = None
    vix_change_5d: float | None = None
    market_breadth_score: float | None = None
    risk_on_score: float | None = None
    volatility_score: float | None = None
    macro_score: float | None = None
    headline_score: float | None = None
    market_sentiment_score: float | None = None
    market_regime_label: str = "Unknown"
    market_action: str = "allow_with_warning"
    confidence: str = "low"
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SectorSentimentSnapshot:
    run_id: str
    generated_at: str
    sector_name: str
    sector_etf: str
    quote_provider: str
    data_freshness: str
    etf_price: float | None = None
    sector_return_1d: float | None = None
    sector_return_5d: float | None = None
    sector_return_20d: float | None = None
    sector_vs_spy_1d: float | None = None
    sector_vs_spy_5d: float | None = None
    sector_vs_spy_20d: float | None = None
    sector_above_sma20: bool | None = None
    sector_above_sma50: bool | None = None
    sector_above_sma200: bool | None = None
    sector_volume_confirmation: str = "unknown"
    sector_breadth_score: float | None = None
    sector_news_score: float | None = None
    sector_sentiment_score: float | None = None
    sector_regime_label: str = "Unknown"
    sector_action: str = "warn"
    confidence: str = "low"
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CandidateSentimentEvidence:
    ticker: str
    company_name: str | None = None
    sector_name: str = "Unknown"
    sector_etf: str = "SPY"
    market_regime_label: str = "Unknown"
    market_sentiment_score: float | None = None
    market_action: str = "allow_with_warning"
    sector_regime_label: str = "Unknown"
    sector_sentiment_score: float | None = None
    sector_action: str = "warn"
    ticker_vs_sector_relative_strength: float | None = None
    ticker_vs_spy_relative_strength: float | None = None
    sentiment_boost: float = 0.0
    sentiment_penalty: float = 0.0
    sentiment_gate_status: str = "unavailable"
    sentiment_gate_reason: str = "Sentiment evidence unavailable."
    sentiment_check_attempted: bool = True
    sentiment_evidence_required: bool = False
    sentiment_evidence_available: bool = False
    fresh_sentiment_data_available: bool = False
    unavailable_reason: str | None = None
    candidate_action: str = "warn"
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
