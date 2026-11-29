"""Collect deterministic industry tailwind evidence from score components."""

from __future__ import annotations

from claim_builder import ClaimBuilder
from evidence_types import EvidenceInputBundle, EvidenceItem
from source_linker import SourceLinker

from collectors._helpers import component, item_id, make_component_item


def collect(bundle: EvidenceInputBundle, claim_builder: ClaimBuilder, linker: SourceLinker, generated_at: str) -> list[EvidenceItem]:
    comp = component(bundle, "industry_tailwind")
    category = "positive" if comp and float(comp.get("score", 0)) > 0 else "neutral"
    item = make_component_item(
        bundle=bundle,
        linker=linker,
        claim_builder=claim_builder,
        generated_at=generated_at,
        component_name="industry_tailwind",
        template="tailwind",
        evidence_category=category,
        relevance=0.8,
    )
    item.evidence_id = item_id(bundle.ticker, "tailwind", "deterministic_rules")
    fields = {
        "sector": bundle.universe_record.get("sector"),
        "industry": bundle.universe_record.get("industry"),
        "description": bundle.universe_record.get("description"),
    }
    item.raw_value = {"source_fields": fields, "score": None if comp is None else comp.get("score")}
    item.notes.append("Industry tailwind evidence uses deterministic configured rules only.")
    return [item]
