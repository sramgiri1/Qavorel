"""Dataclasses for M5 calibration outputs."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class CalibrationConfig:
    calibration_name: str
    enabled: bool
    thresholds: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CandidateDiagnostic:
    ticker: str
    company_name: str
    brain_v2_score: float | None
    base_score: float | None
    confidence: float | None
    data_quality: float | None
    sector: str | None
    industry: str | None
    market_cap: float | None
    average_dollar_volume_30d: float | None
    distance_from_52w_high: float | None
    return_1m: float | None
    return_3m: float | None
    relative_volume_30d: float | None
    main_positive_drivers: list[str]
    main_risk_flags: list[str]
    missing_data: list[str]
    provider_warnings: list[str]
    quality_status: str
    diagnostic_notes: list[str]
    suggested_manual_review_action: str = "keep"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class UniverseDiagnostic:
    ticker: str
    reason: str
    evidence: list[str]
    severity: str
    suggested_action: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class WeightSuggestion:
    suggestion_id: str
    component: str
    current_value: Any
    suggested_value: Any
    reason: str
    severity: str
    expected_effect: str
    auto_apply_allowed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SectorDiagnostic:
    group_type: str
    name: str
    count: int
    percentage_top_25: float
    warning: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RiskDiagnostic:
    metric: str
    count: int
    tickers: list[str]
    severity: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ReportDiagnostic:
    check_name: str
    passed: bool
    severity: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CalibrationWarning:
    warning_type: str
    message: str
    severity: str = "medium"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CalibrationError:
    error_type: str
    message: str
    stage: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CalibrationRunResult:
    generated_at: str
    calibration_name: str
    quality_review: dict[str, Any]
    candidate_diagnostics: list[dict[str, Any]]
    universe_diagnostics: list[dict[str, Any]]
    weight_suggestions: list[dict[str, Any]]
    sector_diagnostics: dict[str, Any]
    risk_diagnostics: dict[str, Any]
    report_diagnostics: list[dict[str, Any]]
    output_paths: dict[str, str]
    warnings: list[dict[str, Any]] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

