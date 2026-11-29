"""Collect score-level evidence."""

from __future__ import annotations

from claim_builder import ClaimBuilder
from evidence_types import EvidenceInputBundle, EvidenceItem
from source_linker import SourceLinker

from collectors._helpers import make_component_item, item_id


def _note_value(score_record: dict, key: str):
    prefix = f"{key}="
    for note in score_record.get("notes", []):
        if note.startswith(prefix):
            try:
                return float(note.split("=", 1)[1])
            except ValueError:
                return note.split("=", 1)[1]
    return None


def collect(bundle: EvidenceInputBundle, claim_builder: ClaimBuilder, linker: SourceLinker, generated_at: str) -> list[EvidenceItem]:
    score = bundle.score_record
    source = linker.link_score(score).primary_source_reference
    items = [
        EvidenceItem(
            evidence_id=item_id(bundle.ticker, "score", "total"),
            claim=claim_builder.build("score_total", value=score["total_score"], confidence=score["confidence"]),
            evidence_type="score_component",
            evidence_category="neutral",
            source_reference=source,
            raw_value={"total_score": score["total_score"], "max_score": score["max_score"]},
            derived_value={"score_id": score["id"]},
            confidence=score["confidence"],
            relevance=0.95,
        ),
        EvidenceItem(
            evidence_id=item_id(bundle.ticker, "score", "normalization"),
            claim=claim_builder.build(
                "score_normalization",
                positive_score_raw=_note_value(score, "positive_score_raw"),
                positive_score_normalized=_note_value(score, "positive_score_normalized"),
            ),
            evidence_type="score_component",
            evidence_category="neutral",
            source_reference=source,
            raw_value={"positive_score_raw": _note_value(score, "positive_score_raw")},
            derived_value={"positive_score_normalized": _note_value(score, "positive_score_normalized")},
            confidence=score["confidence"],
            relevance=0.85,
        ),
    ]
    for component_name in [
        "growth",
        "acceleration",
        "profitability",
        "technical_momentum",
        "volume_accumulation",
        "valuation_reasonableness",
        "industry_tailwind",
        "risk_penalty",
    ]:
        items.append(
            make_component_item(
                bundle=bundle,
                linker=linker,
                claim_builder=claim_builder,
                generated_at=generated_at,
                component_name=component_name,
                template="score_component" if component_name != "risk_penalty" else "risk_total",
                evidence_category="neutral" if component_name != "risk_penalty" else "negative",
                extra_values={"risk_penalty": _note_value(score, "risk_penalty")},
            )
        )
    for formula in score.get("formulas_used", [])[:5]:
        items.append(
            EvidenceItem(
                evidence_id=item_id(bundle.ticker, "formula", formula["formula_name"]),
                claim=claim_builder.build("formula", signal_name=formula["formula_name"], formula=formula["formula"]),
                evidence_type="score_component",
                evidence_category="neutral",
                source_reference=source,
                raw_value={"input_fields": formula["input_fields"]},
                derived_value={"calculation_version": formula["calculation_version"]},
                formula=formula["formula"],
                confidence=score["confidence"],
                relevance=0.65,
            )
        )
    return items

