"""Types and schema mappers for AlphaHunter evidence packages."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass
class EvidenceInputBundle:
    ticker: str
    company_id: str
    universe_record: dict[str, Any]
    score_record: dict[str, Any]
    signals_by_name: dict[str, dict[str, Any]]
    source_references: list[dict[str, Any]]
    score_explanation: dict[str, Any] | None = None


@dataclass
class EvidenceItem:
    evidence_id: str
    claim: str
    evidence_type: str
    evidence_category: str
    source_reference: dict[str, Any]
    signal_name: str | None = None
    score_component: str | None = None
    raw_value: dict[str, Any] | None = None
    derived_value: dict[str, Any] | None = None
    formula: str | None = None
    confidence: float = 0.8
    relevance: float = 0.8
    data_quality: dict[str, Any] | None = None
    notes: list[str] = field(default_factory=list)

    def to_schema(self) -> dict[str, Any]:
        payload = {
            "evidence_id": self.evidence_id,
            "claim": self.claim,
            "evidence_type": self.evidence_type,
            "source_reference": self.source_reference,
            "confidence": self.confidence,
            "relevance": self.relevance,
        }
        if self.raw_value is not None:
            payload["raw_value"] = self.raw_value
        if self.derived_value is not None:
            payload["derived_value"] = self.derived_value
        return payload


@dataclass
class SourceLinkResult:
    source_references: list[dict[str, Any]]
    primary_source_reference: dict[str, Any] | None
    missing_sources: list[str]
    warnings: list[str]


@dataclass
class MissingDataSummary:
    missing_critical_inputs: list[str]
    missing_non_critical_inputs: list[str]
    missing_source_references: list[str]
    stale_inputs: list[str]
    structured_signal_errors: list[str]
    unavailable_formulas: list[str]
    unavailable_raw_signal_values: list[str]
    validation_warnings: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EvidenceValidationResult:
    passed: bool
    errors: list[str]
    warnings: list[str]
    banned_language_hits: list[str]


@dataclass
class EvidencePackage:
    package: dict[str, Any]
    internal_items: list[EvidenceItem]
    missing_summary: MissingDataSummary

    def to_dict(self) -> dict[str, Any]:
        return self.package


@dataclass
class EvidenceAuditRecord:
    evidence_version: str
    generated_at: str
    config_hash: str
    score_file_hash: str
    signal_file_hash: str
    universe_file_hash: str
    total_tickers_requested: int
    packages_created: int
    packages_failed: int
    evidence_count_by_type: dict[str, int]
    evidence_count_by_category: dict[str, int]
    missing_data_summary: dict[str, int]
    source_reference_summary: dict[str, Any]
    validation_error_summary: dict[str, int]
    banned_language_check_summary: dict[str, Any]
    ticker_level_status: dict[str, dict[str, Any]]
    warnings: list[str]
    errors: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EvidenceBuildResult:
    generated_at: str
    evidence_version: str
    total_tickers: int
    packages_created: int
    packages_failed: int
    evidence_packages: list[dict[str, Any]]
    errors: list[dict[str, Any]]
    warnings: list[str]
    audit_path: str | None
    output_paths: dict[str, str]


def build_source_reference(source_id: str, generated_at: str, *, reliability_score: float = 0.9) -> dict[str, Any]:
    return {
        "schema_version": "1.0.0",
        "source_id": source_id,
        "source_provider": "alphahunter_evidence",
        "source_type": "calculated",
        "retrieved_at": generated_at,
        "title": "AlphaHunter Evidence Package Generator",
        "reliability_score": reliability_score,
        "notes": ["Calculated evidence package artifact."],
    }


def build_data_quality(
    *,
    generated_at: str,
    quality_status: str = "valid",
    confidence: float = 0.9,
    validation_errors: list[str] | None = None,
    warnings: list[str] | None = None,
    missing_fields: list[str] | None = None,
    stale: bool = False,
) -> dict[str, Any]:
    return {
        "quality_status": quality_status,
        "completeness_score": confidence,
        "freshness_score": confidence if not stale else 0.3,
        "consistency_score": confidence,
        "validation_errors": validation_errors or [],
        "warnings": warnings or [],
        "stale": stale,
        "missing_fields": missing_fields or [],
        "provider_conflicts": [],
        "last_validated_at": generated_at,
    }

