"""Build Phase 1 data_quality objects for provider outputs."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_data_quality(
    *,
    quality_status: str = "valid",
    completeness_score: float = 0.96,
    freshness_score: float = 0.94,
    consistency_score: float = 0.95,
    validation_errors: list[str] | None = None,
    warnings: list[str] | None = None,
    stale: bool = False,
    stale_reason: str | None = None,
    missing_fields: list[str] | None = None,
    provider_conflicts: list[dict[str, Any]] | None = None,
    last_validated_at: str | None = None,
) -> dict[str, Any]:
    data_quality: dict[str, Any] = {
        "quality_status": quality_status,
        "completeness_score": completeness_score,
        "freshness_score": freshness_score,
        "consistency_score": consistency_score,
        "validation_errors": validation_errors or [],
        "warnings": warnings or [],
        "stale": stale,
        "missing_fields": missing_fields or [],
        "provider_conflicts": provider_conflicts or [],
        "last_validated_at": last_validated_at or utc_now(),
    }
    if stale_reason is not None:
        data_quality["stale_reason"] = stale_reason
    return data_quality


def invalid_data_quality(errors: list[str], warnings: list[str] | None = None) -> dict[str, Any]:
    return build_data_quality(
        quality_status="invalid",
        completeness_score=0.0,
        freshness_score=0.0,
        consistency_score=0.0,
        validation_errors=errors,
        warnings=warnings or [],
    )
