"""Typed records for shadow-mode technical indicator outputs."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class TechnicalWarning:
    message: str
    ticker: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TechnicalError:
    message: str
    ticker: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class OHLCVRecord:
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    raw_close: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class OHLCVBundle:
    ticker: str
    company_name: str = ""
    price_history_days: int = 0
    dataframe_ready: bool = False
    close_source: str = "unknown"
    adjusted_close_used: bool = False
    freshness_status: str = "unknown"
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    provider_calls_made: int = 0
    local_only_mode: bool = True
    records: list[OHLCVRecord] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["records"] = [record.to_dict() if hasattr(record, "to_dict") else record for record in self.records]
        return payload


@dataclass
class RawIndicatorRecord:
    ticker: str
    indicator_group: str
    indicator_name: str
    latest_value: float | None = None
    previous_value: float | None = None
    five_day_change: float | None = None
    twenty_day_change: float | None = None
    nan_count: int = 0
    error: str | None = None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TechnicalSignalRecord:
    ticker: str
    company_name: str
    generated_at: str
    mode: str
    price_history_days: int
    price_data_freshness: str
    trend_signals: list[str] = field(default_factory=list)
    momentum_signals: list[str] = field(default_factory=list)
    volume_signals: list[str] = field(default_factory=list)
    volatility_signals: list[str] = field(default_factory=list)
    technical_risks: list[str] = field(default_factory=list)
    technical_risk_evidence_count: dict[str, int] = field(default_factory=dict)
    raw_indicator_refs: list[str] = field(default_factory=list)
    indicator_errors: list[str] = field(default_factory=list)
    provider_calls_made: int = 0
    local_only_mode: bool = True
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TechnicalCompositeRecord:
    ticker: str
    company_name: str
    trend_score: float = 0.0
    momentum_score: float = 0.0
    volume_confirmation_score: float = 0.0
    volatility_risk_score: float = 0.0
    technical_composite_score: float = 0.0
    technical_confirmation_label: str = "Insufficient Technical Data"
    technical_confirmation_subtype: str = ""
    technical_risk_category: str = ""
    technical_signal_summary: str = ""
    top_positive_technical_factors: list[str] = field(default_factory=list)
    top_negative_technical_factors: list[str] = field(default_factory=list)
    technical_risk_evidence_count: dict[str, int] = field(default_factory=dict)
    technical_conflicts: list[str] = field(default_factory=list)
    technical_conflict_count: int = 0
    technical_conflict_summary: str = ""
    insufficient_data: bool = False
    price_history_days: int = 0
    provider_calls_made: int = 0
    history_available: bool = False
    technical_composite_change: float | None = None
    trend_score_change: float | None = None
    momentum_score_change: float | None = None
    volume_score_change: float | None = None
    volatility_risk_change: float | None = None
    label_changed: bool = False
    risk_increased: bool = False
    risk_decreased: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TechnicalSummary:
    generated_at: str
    technical_system_name: str
    enabled: bool
    mode: str
    ta_available: bool
    ta_version: str | None
    provider_calls_made: int
    local_only_mode: bool
    candidates_requested: int
    candidates_processed: int
    insufficient_history_count: int
    indicator_error_count: int
    strong_technical_confirmation_count: int
    positive_technical_confirmation_count: int
    mixed_technical_setup_count: int
    weak_technical_setup_count: int
    overextended_risk_count: int
    deterioration_risk_count: int
    output_paths: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TechnicalRunResult:
    generated_at: str
    enabled: bool
    mode: str
    ta_available: bool
    ta_version: str | None
    indicators: list[dict[str, Any]] = field(default_factory=list)
    signals: list[dict[str, Any]] = field(default_factory=list)
    composites: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)
    output_paths: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


TechnicalIndicatorConfig = dict[str, Any]
