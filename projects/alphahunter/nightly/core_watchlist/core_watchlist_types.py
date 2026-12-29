"""Typed records for Core 50 watchlist generation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class CoreWatchlistConfig:
    payload: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return dict(self.payload)


@dataclass
class SP500Constituent:
    ticker: str
    company_name: str
    sector: str
    industry: str = ""
    source: str = "local_cache"
    added_date: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class LiquidityScore:
    score: float
    median_dollar_volume_63d: float | None = None
    median_dollar_volume_252d: float | None = None
    average_volume_63d: float | None = None
    relative_volume_20d: float | None = None
    volume_trend_20d_vs_63d: float | None = None
    abnormal_volume_spike_flag: bool = False
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TrackRecordScore:
    score: float
    one_year_return: float | None = None
    three_year_return: float | None = None
    five_year_return: float | None = None
    max_drawdown_3y: float | None = None
    max_drawdown_5y: float | None = None
    volatility_1y: float | None = None
    volatility_adjusted_return: float | None = None
    years_of_price_history: float = 0.0
    price_history_completeness: float = 0.0
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class QualityScore:
    score: float
    positive_free_cash_flow: bool | None = None
    positive_earnings: bool | None = None
    revenue_growth_positive: bool | None = None
    margin_stability: bool | None = None
    debt_control: bool | None = None
    data_completeness: float = 0.0
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TechnicalVolumeScore:
    score: float
    obv_rising: bool = False
    cmf_positive: bool = False
    volume_confirmed: bool = False
    vwap_support: bool = False
    relative_volume_20d: float | None = None
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CoreWatchlistCandidate:
    constituent: SP500Constituent
    provider_data: dict[str, Any] = field(default_factory=dict)
    price_history: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "constituent": self.constituent.to_dict(),
            "provider_data": self.provider_data,
            "price_history_days": len(self.price_history),
            "warnings": self.warnings,
        }


@dataclass
class SectorBalanceResult:
    selected_tickers: list[str]
    sector_counts: dict[str, int]
    rejected_due_to_sector_cap: list[str] = field(default_factory=list)
    sector_gaps: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TurnoverDecision:
    ticker: str
    status: str
    reason: str = ""
    retained_from_previous: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CoreWatchlistRecord:
    ticker: str
    company_name: str
    sector: str
    industry: str
    sp500_member: bool
    sp500_source: str
    market_cap: float | None
    latest_price: float | None
    median_dollar_volume_63d: float | None
    median_dollar_volume_252d: float | None
    average_volume_63d: float | None
    liquidity_score: float
    track_record_score: float
    quality_score: float
    technical_volume_score: float
    data_reliability_score: float
    core_watchlist_score: float
    sector_rank: int | None = None
    overall_rank: int | None = None
    selected: bool = False
    selection_reason: str = ""
    turnover_status: str = "candidate_not_selected"
    added_at: str | None = None
    retained_from_previous: bool = False
    warnings: list[str] = field(default_factory=list)
    source_paths: dict[str, str] = field(default_factory=dict)
    eligible: bool = True
    exclusion_reasons: list[str] = field(default_factory=list)
    price_history_days: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CoreWatchlistSummary:
    generated_at: str
    selected_count: int
    provider_calls_made: int = 0
    fmp_calls_made: int = 0
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CoreWatchlistRunResult:
    summary: dict[str, Any]
    records: list[dict[str, Any]]
    output_paths: dict[str, str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CoreWatchlistWarning:
    message: str
    ticker: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CoreWatchlistError:
    message: str
    error_type: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
