"""Alpha Score v1 assembly from component scores."""

from __future__ import annotations

from collections import Counter
from typing import Any

from score_explanation import build_score_explanation
from scoring_math import calculate_confidence, clamp, confidence_band, normalize_positive_score, safe_get_signal_value
from scoring_types import (
    AlphaScoreResult,
    ComponentScore,
    ScoreInputBundle,
    ScoringContext,
    build_data_quality,
    build_source_reference,
)

POSITIVE_COMPONENTS = [
    "growth",
    "acceleration",
    "profitability",
    "technical_momentum",
    "volume_accumulation",
    "valuation_reasonableness",
    "industry_tailwind",
]


def _numeric_signal_value(signal: dict[str, Any]) -> float | None:
    value = safe_get_signal_value(signal)
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    return None


def raw_signal_values(bundle: ScoreInputBundle, component_scores: list[ComponentScore]) -> list[dict[str, Any]]:
    names = sorted({name for component in component_scores for name in component.input_signals})
    values = []
    for name in names:
        signal = bundle.signals_by_name.get(name)
        if signal is None:
            continue
        numeric_value = _numeric_signal_value(signal)
        if numeric_value is None:
            continue
        values.append(
            {
                "signal_id": signal["id"],
                "signal_name": name,
                "value": numeric_value,
                "unit": signal["unit"],
                "calculation_version": signal["calculation_version"],
                "source_reference": signal["source_reference"],
            }
        )
    return values


def formulas_used(context: ScoringContext, component_scores: list[ComponentScore]) -> list[dict[str, Any]]:
    formulas = []
    for component in component_scores:
        formulas.append(
            {
                "formula_name": f"{component.component_name}_{context.calculation_version}",
                "formula": component.formula,
                "input_fields": component.input_signals,
                "calculation_version": context.calculation_version,
            }
        )
    formulas.append(
        {
            "formula_name": "alpha_score_v1_normalization",
            "formula": "clamp((sum_positive_components / 95 * 100) + risk_penalty, 0, 100)",
            "input_fields": ["component_scores", "risk_penalty"],
            "calculation_version": context.calculation_version,
        }
    )
    return formulas


def score_component_records(
    context: ScoringContext,
    component_scores: list[ComponentScore],
) -> list[dict[str, Any]]:
    records = []
    for component in component_scores:
        source_reference = build_source_reference(
            f"src_{component.component_name}_{context.calculation_version}",
            context.generated_at,
            reliability_score=component.confidence,
        )
        records.append(
            {
                "component_name": component.component_name,
                "score": component.raw_score,
                "max_score": component.max_score,
                "weight": 0.0 if component.component_name == "risk_penalty" else component.max_score / 95.0,
                "formula": component.formula,
                "input_signals": component.input_signals,
                "evidence_references": [
                    contribution["signal_name"] for contribution in component.contributions
                ],
                "source_reference": source_reference,
            }
        )
    return records


def missing_data_notes(component_scores: list[ComponentScore]) -> list[str]:
    notes = []
    for component in component_scores:
        if component.missing_inputs:
            notes.append(f"{component.component_name}: missing {', '.join(component.missing_inputs)}")
    return notes


def score_data_quality(
    *,
    context: ScoringContext,
    component_scores: list[ComponentScore],
    confidence: float,
    validation_errors: list[str] | None = None,
) -> dict[str, Any]:
    missing = sorted({field for component in component_scores for field in component.missing_inputs})
    warnings = sorted({warning for component in component_scores for warning in component.warnings})
    structured_errors = sum(1 for component in component_scores if component.missing_inputs)
    status = "valid"
    if missing:
        status = "partial"
    if validation_errors:
        status = "invalid"
    return build_data_quality(
        generated_at=context.generated_at,
        quality_status=status,
        completeness_score=confidence,
        freshness_score=1.0,
        consistency_score=max(0.0, 1.0 - 0.05 * structured_errors),
        validation_errors=validation_errors or [],
        warnings=warnings,
        missing_fields=missing,
        stale=False,
    )


def calculate_alpha_score(
    bundle: ScoreInputBundle,
    context: ScoringContext,
    component_scores: list[ComponentScore],
) -> AlphaScoreResult:
    positive_score_raw = sum(
        component.raw_score for component in component_scores if component.component_name in POSITIVE_COMPONENTS
    )
    positive_score_normalized = normalize_positive_score(positive_score_raw, 95)
    risk_component = next(component for component in component_scores if component.component_name == "risk_penalty")
    risk_penalty = risk_component.raw_score
    total_score = clamp(positive_score_normalized + risk_penalty, 0, 100)
    missing_notes = missing_data_notes(component_scores)
    total_required_signals = len({name for component in component_scores for name in component.input_signals})
    valid_signals = sum(
        1
        for signal_name in {name for component in component_scores for name in component.input_signals}
        if bundle.signals_by_name.get(signal_name)
        and not bundle.signals_by_name[signal_name].get("error_state", {}).get("has_error")
    )
    structured_error_count = sum(
        1 for signal in bundle.signals_by_name.values() if signal.get("error_state", {}).get("has_error")
    )
    validation_warning_count = sum(
        len(signal.get("data_quality", {}).get("validation_errors", []))
        for signal in bundle.signals_by_name.values()
    )
    missing_counter = Counter(field for component in component_scores for field in component.missing_inputs)
    confidence = calculate_confidence(
        total_signals=total_required_signals,
        valid_signals=valid_signals,
        missing_critical_count=1 if missing_counter.get("revenue_growth_yoy") else 0,
        missing_secondary_count=sum(missing_counter.values()),
        stale_data_flag=bool(bundle.signals_by_name.get("stale_data_flag", {}).get("value", {}).get("normalized_value")),
        structured_error_count=structured_error_count,
        validation_warning_count=validation_warning_count,
        config=context.scoring_config["confidence"],
    )
    quality = score_data_quality(context=context, component_scores=component_scores, confidence=confidence)
    signal_values = raw_signal_values(bundle, component_scores)
    formula_records = formulas_used(context, component_scores)
    component_records = score_component_records(context, component_scores)
    score_id = f"score_{bundle.ticker}_{context.score_name}_{context.score_version.replace('.', '_')}"
    source_reference = build_source_reference(score_id, context.generated_at, reliability_score=confidence)
    score_record = {
        "id": score_id,
        "schema_version": "1.0.0",
        "created_at": context.generated_at,
        "updated_at": context.generated_at,
        "company_id": bundle.company_id,
        "ticker": bundle.ticker,
        "score_name": context.score_name,
        "score_version": context.score_version,
        "total_score": total_score,
        "max_score": 100,
        "component_scores": component_records,
        "raw_signal_values": signal_values,
        "formulas_used": formula_records,
        "missing_data_notes": missing_notes,
        "confidence": confidence,
        "data_quality": quality,
        "evidence_package_id": None,
        "generated_at": context.generated_at,
        "source_provider": "alphahunter_scoring",
        "source_reference": source_reference,
        "fetched_at": context.generated_at,
        "notes": [
            f"positive_score_raw={positive_score_raw}",
            f"positive_score_normalized={positive_score_normalized}",
            f"risk_penalty={risk_penalty}",
            f"confidence_band={confidence_band(confidence)}",
            "Alpha Score v1 is research prioritization, not investment advice.",
        ],
    }
    explanation = build_score_explanation(
        ticker=bundle.ticker,
        total_score=total_score,
        component_scores=component_scores,
        missing_data_notes=missing_notes,
        confidence=confidence,
        positive_score_raw=positive_score_raw,
        positive_score_normalized=positive_score_normalized,
        risk_penalty=risk_penalty,
    )
    return AlphaScoreResult(
        ticker=bundle.ticker,
        company_id=bundle.company_id,
        score_name=context.score_name,
        score_version=context.score_version,
        total_score=total_score,
        max_score=100,
        positive_score_raw=positive_score_raw,
        positive_score_normalized=positive_score_normalized,
        risk_penalty=risk_penalty,
        component_scores=component_scores,
        raw_signal_values=signal_values,
        formulas_used=formula_records,
        missing_data_notes=missing_notes,
        confidence=confidence,
        confidence_band=confidence_band(confidence),
        data_quality=quality,
        generated_at=context.generated_at,
        score_record=score_record,
        explanation=explanation,
    )

