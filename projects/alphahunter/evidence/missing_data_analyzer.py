"""Missing data analysis for evidence packages."""

from __future__ import annotations

from evidence_types import EvidenceInputBundle, MissingDataSummary

CRITICAL_FIELDS = {"revenue_growth_yoy", "linked_score_id", "source_reference", "score_record"}


def analyze_missing_data(bundle: EvidenceInputBundle, missing_sources: list[str] | None = None) -> MissingDataSummary:
    missing_sources = missing_sources or []
    missing_critical = []
    missing_non_critical = []
    structured_errors = []
    stale_inputs = []
    unavailable_formulas = []
    unavailable_raw_signal_values = []
    validation_warnings = []

    for note in bundle.score_record.get("missing_data_notes", []):
        field = note.split("missing", 1)[-1].strip() if "missing" in note else note
        for part in field.split(","):
            cleaned = part.strip()
            if not cleaned:
                continue
            if cleaned in CRITICAL_FIELDS or "revenue_growth_yoy" in cleaned:
                missing_critical.append(cleaned)
            else:
                missing_non_critical.append(cleaned)

    for signal_name, signal in bundle.signals_by_name.items():
        if signal.get("error_state", {}).get("has_error"):
            structured_errors.append(signal_name)
            for field in signal.get("data_quality", {}).get("missing_fields", []):
                if field in CRITICAL_FIELDS or "revenue_growth_yoy" in field:
                    missing_critical.append(field)
                else:
                    missing_non_critical.append(field)
        if signal.get("data_quality", {}).get("stale"):
            stale_inputs.append(signal_name)
        if not signal.get("formula"):
            unavailable_formulas.append(signal_name)
        if signal.get("value", {}).get("normalized_value") is None:
            unavailable_raw_signal_values.append(signal_name)
        validation_warnings.extend(signal.get("data_quality", {}).get("validation_errors", []))

    return MissingDataSummary(
        missing_critical_inputs=sorted(set(missing_critical)),
        missing_non_critical_inputs=sorted(set(missing_non_critical)),
        missing_source_references=sorted(set(missing_sources)),
        stale_inputs=sorted(set(stale_inputs)),
        structured_signal_errors=sorted(set(structured_errors)),
        unavailable_formulas=sorted(set(unavailable_formulas)),
        unavailable_raw_signal_values=sorted(set(unavailable_raw_signal_values)),
        validation_warnings=sorted(set(validation_warnings)),
    )

