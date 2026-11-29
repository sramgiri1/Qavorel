"""Collect explicit missing-data entries for evidence packages."""

from __future__ import annotations

from evidence_types import EvidenceInputBundle, MissingDataSummary
from missing_data_analyzer import analyze_missing_data


def collect(bundle: EvidenceInputBundle, missing_sources: list[str] | None = None) -> tuple[list[dict], MissingDataSummary]:
    summary = analyze_missing_data(bundle, missing_sources)
    missing_data: list[dict] = []

    for field in summary.missing_critical_inputs:
        missing_data.append({"field": field, "reason": "critical input unavailable", "impact": "confidence reduced"})
    for field in summary.missing_non_critical_inputs:
        missing_data.append({"field": field, "reason": "non-critical input unavailable", "impact": "confidence reduced"})
    for field in summary.missing_source_references:
        missing_data.append({"field": field, "reason": "source reference unavailable", "impact": "evidence confidence reduced"})
    for field in summary.stale_inputs:
        missing_data.append({"field": field, "reason": "input data marked stale", "impact": "data quality reduced"})
    for field in summary.structured_signal_errors:
        missing_data.append({"field": field, "reason": "structured signal error", "impact": "signal evidence treated as incomplete"})
    for field in summary.unavailable_formulas:
        missing_data.append({"field": field, "reason": "formula unavailable", "impact": "reproducibility reduced"})
    for field in summary.unavailable_raw_signal_values:
        missing_data.append({"field": field, "reason": "raw signal value unavailable", "impact": "component evidence incomplete"})
    for warning in summary.validation_warnings:
        missing_data.append({"field": "validation_warning", "reason": warning, "impact": "manual review may be needed"})

    deduped = []
    seen = set()
    for item in missing_data:
        key = (item["field"], item["reason"], item["impact"])
        if key not in seen:
            seen.add(key)
            deduped.append(item)
    return deduped, summary
