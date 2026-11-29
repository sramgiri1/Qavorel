"""Dataclasses for directional signal calibration v2."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class SignalCalibrationConfig:
    calibration_name: str
    enabled: bool
    mode: str
    provider_calls_allowed: bool
    input_files: dict[str, str]
    output: dict[str, str]
    weights: dict[str, float]
    thresholds: dict[str, float]
    risk_severity: dict[str, Any]
    decision_rules: dict[str, Any]
    distribution_warnings: dict[str, float]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CandidateCalibrationInput:
    ticker: str
    record: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EvidenceScoreBreakdown:
    positive_evidence_score: float
    negative_evidence_score: float
    trend_confirmation_score: float
    catalyst_score: float
    outcome_score: float
    backtest_score: float
    drivers: list[str] = field(default_factory=list)
    penalties: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RiskSeverityResult:
    severe_blockers: list[str] = field(default_factory=list)
    moderate_risks: list[str] = field(default_factory=list)
    mild_risks: list[str] = field(default_factory=list)
    informational: list[str] = field(default_factory=list)
    blocker_severity_score: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DataReliabilityResult:
    data_reliability_score: float
    reliability_band: str
    stale_critical_fields: list[str] = field(default_factory=list)
    stale_noncritical_fields: list[str] = field(default_factory=list)
    missing_critical_fields: list[str] = field(default_factory=list)
    missing_noncritical_fields: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SignalDecisionResult:
    calibrated_signal: str
    signal_strength: str
    signal_change_reason: str
    final_signal_confidence: float
    manual_checks_required: list[str] = field(default_factory=list)
    blocking_issues: list[str] = field(default_factory=list)
    signal_subtype: str = ""
    signal_grade: str = ""
    signal_explanation: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CalibratedSignalRecord:
    ticker: str
    company_name: str
    original_signal: str
    calibrated_signal: str
    signal_changed: bool
    signal_change_reason: str
    positive_evidence_score: float
    negative_evidence_score: float
    data_reliability_score: float
    trend_confirmation_score: float
    catalyst_score: float
    outcome_score: float
    backtest_score: float
    blocker_severity_score: float
    final_signal_confidence: float
    severe_blockers: list[str] = field(default_factory=list)
    moderate_risks: list[str] = field(default_factory=list)
    positive_drivers: list[str] = field(default_factory=list)
    manual_checks_required: list[str] = field(default_factory=list)
    signal_subtype: str = ""
    signal_grade: str = ""
    signal_explanation: str = ""
    confidence_explanation: dict[str, Any] = field(default_factory=dict)
    supporting_fields: dict[str, Any] = field(default_factory=dict)
    source_paths: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SignalDistributionSummary:
    counts: dict[str, int]
    ratios: dict[str, float]
    healthy_distribution: bool
    warning_flags: list[str] = field(default_factory=list)
    distribution_notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SignalCalibrationRunResult:
    generated_at: str
    calibration_name: str
    enabled: bool
    calibrated_records: list[dict[str, Any]]
    summary: dict[str, Any]
    threshold_suggestions: dict[str, Any]
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    output_paths: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SignalCalibrationWarning:
    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SignalCalibrationError:
    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
