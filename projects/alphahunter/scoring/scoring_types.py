"""Dataclasses and score record builders for AlphaHunter scoring."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class ComponentDefinition:
    component_name: str
    max_score: float
    description: str
    input_signals: list[str]
    scoring_formula: str
    thresholds: dict[str, Any]
    missing_data_behavior: str
    confidence_impact: str
    calculation_version: str


@dataclass
class ScoreInputBundle:
    ticker: str
    company_id: str
    universe_record: dict[str, Any]
    signals_by_name: dict[str, dict[str, Any]]
    signal_quality_summary: dict[str, Any]
    source_references: list[dict[str, Any]]


@dataclass(frozen=True)
class ScoringContext:
    generated_at: str
    score_name: str
    score_version: str
    calculation_version: str
    component_definitions: dict[str, ComponentDefinition]
    scoring_config: dict[str, Any]
    industry_tailwind_rules: dict[str, Any]


@dataclass
class ComponentScore:
    component_name: str
    raw_score: float
    max_score: float
    normalized_score: float | None
    input_signals: list[str]
    formula: str
    explanation: str
    missing_inputs: list[str] = field(default_factory=list)
    confidence: float = 1.0
    data_quality: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    contributions: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ScoreExplanation:
    ticker: str
    total_score: float
    component_summary: list[dict[str, Any]]
    top_positive_contributors: list[str]
    top_negative_contributors: list[str]
    risk_penalties: list[str]
    missing_data_notes: list[str]
    confidence_explanation: str
    reproducibility_notes: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ScoringError:
    ticker: str
    error_state: dict[str, Any]
    missing_inputs: list[str]
    available_inputs: list[str]
    data_quality: dict[str, Any]
    confidence: float
    notes: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AlphaScoreResult:
    ticker: str
    company_id: str
    score_name: str
    score_version: str
    total_score: float
    max_score: float
    positive_score_raw: float
    positive_score_normalized: float
    risk_penalty: float
    component_scores: list[ComponentScore]
    raw_signal_values: list[dict[str, Any]]
    formulas_used: list[dict[str, Any]]
    missing_data_notes: list[str]
    confidence: float
    confidence_band: str
    data_quality: dict[str, Any]
    generated_at: str
    score_record: dict[str, Any]
    explanation: ScoreExplanation

    def to_dict(self) -> dict[str, Any]:
        return self.score_record


@dataclass
class ScoreAuditRecord:
    score_name: str
    score_version: str
    generated_at: str
    config_hash: str
    signal_file_hash: str
    universe_file_hash: str
    calculation_version: str
    total_tickers: int
    scored_tickers: int
    partial_tickers: int
    failed_tickers: int
    score_distribution: dict[str, int]
    component_score_distribution: dict[str, dict[str, float]]
    risk_penalty_distribution: dict[str, int]
    confidence_distribution: dict[str, int]
    missing_data_summary: dict[str, int]
    validation_error_summary: dict[str, int]
    ticker_level_status: dict[str, dict[str, Any]]
    warnings: list[str]
    errors: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ScoreBatchResult:
    generated_at: str
    score_name: str
    score_version: str
    universe_name: str
    total_tickers: int
    scored_tickers: int
    partial_tickers: int
    failed_tickers: int
    scores: list[dict[str, Any]]
    errors: list[dict[str, Any]]
    warnings: list[str]
    audit_path: str | None
    output_paths: dict[str, str]


ScoreComponentCalculator = Callable[[ScoreInputBundle, ScoringContext], ComponentScore]


def build_source_reference(source_id: str, generated_at: str, reliability_score: float = 0.9) -> dict[str, Any]:
    return {
        "schema_version": "1.0.0",
        "source_id": source_id,
        "source_provider": "alphahunter_scoring",
        "source_type": "calculated",
        "retrieved_at": generated_at,
        "title": "AlphaHunter Alpha Score v1 Calculation",
        "reliability_score": reliability_score,
        "notes": ["Formula-based Alpha Score v1 calculation."],
    }


def build_data_quality(
    *,
    generated_at: str,
    quality_status: str,
    completeness_score: float,
    freshness_score: float,
    consistency_score: float,
    validation_errors: list[str] | None = None,
    warnings: list[str] | None = None,
    missing_fields: list[str] | None = None,
    stale: bool = False,
) -> dict[str, Any]:
    return {
        "quality_status": quality_status,
        "completeness_score": completeness_score,
        "freshness_score": freshness_score,
        "consistency_score": consistency_score,
        "validation_errors": validation_errors or [],
        "warnings": warnings or [],
        "stale": stale,
        "missing_fields": missing_fields or [],
        "provider_conflicts": [],
        "last_validated_at": generated_at,
    }
