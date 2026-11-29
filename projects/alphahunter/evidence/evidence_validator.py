"""Validate AlphaHunter evidence packages."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from claim_builder import ClaimBuilder
from evidence_types import EvidenceValidationResult
from source_linker import dedupe_source_references

EVIDENCE_DIR = Path(__file__).resolve().parent
ALPHAHUNTER_DIR = EVIDENCE_DIR.parent
PROVIDERS_DIR = ALPHAHUNTER_DIR / "providers"

if str(PROVIDERS_DIR) not in sys.path:
    sys.path.insert(0, str(PROVIDERS_DIR))

from normalization.schema_validator import validate_record


VALID_AUDIT_STATUSES = {"pending", "passed", "failed", "needs_review"}


class EvidenceValidator:
    def __init__(self) -> None:
        self.claim_builder = ClaimBuilder()

    def validate(self, package: dict[str, Any]) -> EvidenceValidationResult:
        errors = validate_record(package, "evidence_package.schema.json")
        warnings: list[str] = []
        banned_hits: list[str] = []

        if not package.get("linked_score_id"):
            errors.append("linked_score_id is required")
        if package.get("audit_status") not in VALID_AUDIT_STATUSES:
            errors.append("audit_status is invalid")
        deduped = dedupe_source_references(package.get("source_references", []))
        if len(deduped) != len(package.get("source_references", [])):
            errors.append("source_references are not deduplicated")

        for section in ["positive_evidence", "negative_evidence", "neutral_evidence"]:
            for item in package.get(section, []):
                if not item.get("claim"):
                    errors.append(f"{section}: evidence item missing claim")
                if not item.get("evidence_type"):
                    errors.append(f"{section}: evidence item missing evidence_type")
                if "confidence" not in item:
                    errors.append(f"{section}: evidence item missing confidence")
                if "relevance" not in item:
                    errors.append(f"{section}: evidence item missing relevance")
                if not item.get("source_reference"):
                    errors.append(f"{section}: evidence item missing source_reference")
                hits = self.claim_builder.banned_language_hits(item.get("claim", ""))
                banned_hits.extend(hits)
        if banned_hits:
            errors.append(f"banned recommendation language detected: {sorted(set(banned_hits))}")
        if not package.get("missing_data"):
            warnings.append("No missing data entries were recorded.")

        return EvidenceValidationResult(
            passed=not errors,
            errors=errors,
            warnings=warnings,
            banned_language_hits=sorted(set(banned_hits)),
        )

