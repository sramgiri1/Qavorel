"""Collect valuation reasonableness evidence from Phase 4 valuation signals."""

from __future__ import annotations

from claim_builder import ClaimBuilder
from evidence_types import EvidenceInputBundle, EvidenceItem
from source_linker import SourceLinker

from collectors._helpers import make_signal_item, signal, signal_value

VALUATION_SIGNALS = [
    "price_to_sales_ttm",
    "price_to_free_cash_flow_ttm",
    "earnings_yield_ttm",
    "revenue_growth_adjusted_price_to_sales",
    "enterprise_value_to_sales",
]


def _category(bundle: EvidenceInputBundle, signal_name: str) -> str:
    record = signal(bundle, signal_name)
    if record is None or record.get("error_state", {}).get("has_error"):
        return "negative"
    value = signal_value(record)
    if signal_name == "earnings_yield_ttm":
        return "positive" if isinstance(value, (int, float)) and value > 0 else "negative"
    return "positive" if isinstance(value, (int, float)) and value >= 0 else "negative"


def collect(bundle: EvidenceInputBundle, claim_builder: ClaimBuilder, linker: SourceLinker, generated_at: str) -> list[EvidenceItem]:
    return [
        make_signal_item(
            bundle=bundle,
            linker=linker,
            claim_builder=claim_builder,
            generated_at=generated_at,
            category="valuation",
            signal_name=signal_name,
            template="valuation",
            evidence_category=_category(bundle, signal_name),
            relevance=0.72,
        )
        for signal_name in VALUATION_SIGNALS
    ]
