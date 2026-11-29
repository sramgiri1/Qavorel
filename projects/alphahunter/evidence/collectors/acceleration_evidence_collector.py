"""Collect acceleration evidence from Phase 4 acceleration signals."""

from __future__ import annotations

from claim_builder import ClaimBuilder
from evidence_types import EvidenceInputBundle, EvidenceItem
from source_linker import SourceLinker

from collectors._helpers import make_signal_item, signal, signal_value

ACCELERATION_SIGNALS = [
    "revenue_growth_acceleration_3q",
    "revenue_growth_acceleration_consistency",
    "eps_growth_acceleration_3q",
    "gross_margin_acceleration_3q",
    "operating_margin_acceleration_3q",
    "free_cash_flow_margin_acceleration_3q",
    "revenue_growth_trend_slope",
]


def _category(bundle: EvidenceInputBundle, signal_name: str) -> str:
    record = signal(bundle, signal_name)
    if record is None or record.get("error_state", {}).get("has_error"):
        return "negative"
    value = signal_value(record)
    if isinstance(value, bool):
        return "positive" if value else "negative"
    if isinstance(value, str):
        return "positive" if value == "accelerating" else "negative"
    return "positive" if isinstance(value, (int, float)) and value > 0 else "negative"


def collect(bundle: EvidenceInputBundle, claim_builder: ClaimBuilder, linker: SourceLinker, generated_at: str) -> list[EvidenceItem]:
    return [
        make_signal_item(
            bundle=bundle,
            linker=linker,
            claim_builder=claim_builder,
            generated_at=generated_at,
            category="acceleration",
            signal_name=signal_name,
            template="acceleration",
            evidence_category=_category(bundle, signal_name),
            relevance=0.85,
        )
        for signal_name in ACCELERATION_SIGNALS
    ]
