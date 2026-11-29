"""Collect growth evidence from Phase 4 growth signals."""

from __future__ import annotations

from claim_builder import ClaimBuilder
from evidence_types import EvidenceInputBundle, EvidenceItem
from source_linker import SourceLinker

from collectors._helpers import make_signal_item, signal, signal_value

GROWTH_SIGNALS = [
    "revenue_growth_yoy",
    "revenue_growth_qoq",
    "eps_diluted_growth_yoy",
    "free_cash_flow_growth_yoy",
    "gross_profit_growth_yoy",
    "net_income_growth_yoy",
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
            category="growth",
            signal_name=signal_name,
            template="growth",
            evidence_category=_category(bundle, signal_name),
            relevance=0.9 if signal_name == "revenue_growth_yoy" else 0.75,
        )
        for signal_name in GROWTH_SIGNALS
    ]
