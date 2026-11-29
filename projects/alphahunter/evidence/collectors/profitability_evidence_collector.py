"""Collect profitability evidence from Phase 4 quality signals."""

from __future__ import annotations

from claim_builder import ClaimBuilder
from evidence_types import EvidenceInputBundle, EvidenceItem
from source_linker import SourceLinker

from collectors._helpers import make_signal_item, signal, signal_value

PROFITABILITY_SIGNALS = [
    "gross_margin",
    "operating_margin",
    "net_margin",
    "free_cash_flow_margin",
    "operating_cash_flow_margin",
    "return_on_equity",
]


def _category(bundle: EvidenceInputBundle, signal_name: str) -> str:
    record = signal(bundle, signal_name)
    if record is None or record.get("error_state", {}).get("has_error"):
        return "negative"
    value = signal_value(record)
    return "positive" if isinstance(value, (int, float)) and value > 0 else "negative"


def collect(bundle: EvidenceInputBundle, claim_builder: ClaimBuilder, linker: SourceLinker, generated_at: str) -> list[EvidenceItem]:
    return [
        make_signal_item(
            bundle=bundle,
            linker=linker,
            claim_builder=claim_builder,
            generated_at=generated_at,
            category="profitability",
            signal_name=signal_name,
            template="profitability",
            evidence_category=_category(bundle, signal_name),
            relevance=0.78,
        )
        for signal_name in PROFITABILITY_SIGNALS
    ]
