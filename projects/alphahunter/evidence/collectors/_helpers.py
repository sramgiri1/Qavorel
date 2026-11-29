"""Shared collector helpers."""

from __future__ import annotations

from typing import Any

from claim_builder import ClaimBuilder
from evidence_types import EvidenceInputBundle, EvidenceItem, build_data_quality
from source_linker import SourceLinker


def component(bundle: EvidenceInputBundle, component_name: str) -> dict[str, Any] | None:
    for item in bundle.score_record.get("component_scores", []):
        if item.get("component_name") == component_name:
            return item
    return None


def signal(bundle: EvidenceInputBundle, signal_name: str) -> dict[str, Any] | None:
    return bundle.signals_by_name.get(signal_name)


def signal_value(record: dict[str, Any] | None) -> Any:
    if record is None:
        return None
    return record.get("value", {}).get("normalized_value")


def score_component_source(bundle: EvidenceInputBundle, linker: SourceLinker, component_name: str) -> dict[str, Any]:
    return linker.link_score(bundle.score_record, component_name).primary_source_reference


def signal_source(bundle: EvidenceInputBundle, linker: SourceLinker, signal_name: str) -> dict[str, Any]:
    return linker.link_signal(bundle.signals_by_name, signal_name).primary_source_reference


def item_id(ticker: str, category: str, name: str) -> str:
    return f"evidence_{ticker}_{category}_{name}".replace(".", "_").replace(" ", "_")


def make_signal_item(
    *,
    bundle: EvidenceInputBundle,
    linker: SourceLinker,
    claim_builder: ClaimBuilder,
    generated_at: str,
    category: str,
    signal_name: str,
    template: str,
    evidence_category: str,
    relevance: float = 0.8,
    extra_values: dict[str, Any] | None = None,
) -> EvidenceItem:
    record = signal(bundle, signal_name)
    source_reference = signal_source(bundle, linker, signal_name)
    value = signal_value(record)
    values = {
        "signal_label": signal_name.replace("_", " "),
        "value": value,
        "signal_name": signal_name,
        **(extra_values or {}),
    }
    claim = claim_builder.build(template, **values)
    confidence = float(record.get("confidence", 0.35)) if record else 0.35
    if record and record.get("error_state", {}).get("has_error"):
        confidence = min(confidence, 0.35)
    return EvidenceItem(
        evidence_id=item_id(bundle.ticker, category, signal_name),
        claim=claim,
        evidence_type="derived_signal",
        evidence_category=evidence_category,
        source_reference=source_reference,
        signal_name=signal_name,
        raw_value={"value": value, "unit": None if record is None else record.get("unit")},
        derived_value={
            "formula": None if record is None else record.get("formula"),
            "calculation_version": None if record is None else record.get("calculation_version"),
        },
        formula=None if record is None else record.get("formula"),
        confidence=confidence,
        relevance=relevance,
        data_quality=build_data_quality(
            generated_at=generated_at,
            quality_status="valid" if record and not record.get("error_state", {}).get("has_error") else "partial",
            confidence=confidence,
            missing_fields=[] if record else [signal_name],
        ),
        notes=[] if record else [f"Missing signal: {signal_name}"],
    )


def make_component_item(
    *,
    bundle: EvidenceInputBundle,
    linker: SourceLinker,
    claim_builder: ClaimBuilder,
    generated_at: str,
    component_name: str,
    template: str,
    evidence_category: str,
    evidence_type: str = "score_component",
    relevance: float = 0.8,
    extra_values: dict[str, Any] | None = None,
) -> EvidenceItem:
    comp = component(bundle, component_name)
    source_reference = score_component_source(bundle, linker, component_name)
    points = None if comp is None else comp.get("score")
    max_points = None if comp is None else comp.get("max_score")
    claim = claim_builder.build(
        template,
        component_name=component_name,
        points=points,
        max_points=max_points,
        **(extra_values or {}),
    )
    confidence = float(bundle.score_record.get("confidence", 0.35))
    return EvidenceItem(
        evidence_id=item_id(bundle.ticker, component_name, "component"),
        claim=claim,
        evidence_type=evidence_type,
        evidence_category=evidence_category,
        source_reference=source_reference,
        score_component=component_name,
        raw_value={"score": points, "max_score": max_points},
        derived_value={"score_id": bundle.score_record.get("id")},
        confidence=confidence,
        relevance=relevance,
        data_quality=build_data_quality(generated_at=generated_at, confidence=confidence),
    )

