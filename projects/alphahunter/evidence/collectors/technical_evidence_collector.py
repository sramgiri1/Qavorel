"""Collect technical momentum evidence from Phase 4 technical signals."""

from __future__ import annotations

from claim_builder import ClaimBuilder
from evidence_types import EvidenceInputBundle, EvidenceItem
from source_linker import SourceLinker

from collectors._helpers import make_signal_item, signal, signal_value

TECHNICAL_SIGNALS = [
    "price_above_50dma",
    "price_above_200dma",
    "distance_from_52_week_high",
    "percent_return_1m",
    "percent_return_3m",
    "percent_return_6m",
    "percent_return_12m",
]


def _category(bundle: EvidenceInputBundle, signal_name: str) -> str:
    record = signal(bundle, signal_name)
    if record is None or record.get("error_state", {}).get("has_error"):
        return "negative"
    value = signal_value(record)
    if isinstance(value, bool):
        return "positive" if value else "negative"
    if signal_name == "distance_from_52_week_high":
        return "positive" if isinstance(value, (int, float)) and value >= -0.10 else "negative"
    return "positive" if isinstance(value, (int, float)) and value > 0 else "negative"


def collect(bundle: EvidenceInputBundle, claim_builder: ClaimBuilder, linker: SourceLinker, generated_at: str) -> list[EvidenceItem]:
    items = []
    for signal_name in TECHNICAL_SIGNALS:
        items.append(
            make_signal_item(
                bundle=bundle,
                linker=linker,
                claim_builder=claim_builder,
                generated_at=generated_at,
                category="technical",
                signal_name=signal_name,
                template="technical_distance" if signal_name == "distance_from_52_week_high" else "technical",
                evidence_category=_category(bundle, signal_name),
                relevance=0.75,
            )
        )
    return items
